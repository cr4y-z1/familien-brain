"""Ausgewählte To-do-Listen aus Home Assistant bei Toni zeigen und in beide Richtungen abgleichen.

Die To-dos selbst liegen in Home Assistant. todos ist die Kopie für die App, das Feld liste nennt die Entität; ohne liste wartet ein To-do noch auf seine Liste. Wer und Wiederholung kennt nur die App.
Den zuletzt abgeglichenen Stand hält settings/todo_sync {t: {id: {l, u, t, d, f}}}; d ist JJJJ-MM-TT oder JJJJ-MM-TTTHH:MM. Haben sich beide Seiten geändert, gewinnt Home Assistant.
"""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import TYPE_CHECKING, Any

import voluptuous as vol

from homeassistant.components.todo import TodoItem, TodoItemStatus, TodoListEntity, TodoListEntityFeature
from homeassistant.components.todo.const import DATA_COMPONENT
from homeassistant.core import Event, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_call_later, async_track_state_change_event
from homeassistant.util import dt as dt_util

from .const import DOMAIN, LOGGER
from .ha_wahl import auswahl, beschreibe
from .hilfen import heute, ist_uhr, ms, text
from .kalender import WIEDERHOLT, naechster

if TYPE_CHECKING:
    from . import Brain

F = TodoListEntityFeature


def _tag(x: TodoItem) -> str:
    if x.due is None:
        return ""
    return dt_util.as_local(x.due).strftime("%Y-%m-%dT%H:%M") if isinstance(x.due, datetime) else x.due.isoformat()


def _wann(tag: str, zeit: Any) -> str:
    return f"{tag}T{zeit}" if tag and ist_uhr(zeit) else tag


def _felder(d: str) -> dict[str, Any]:
    """Fälligkeit in den Feldern der App."""
    return {"due": d[:10], "time": d[11:], "day": int(d[8:10] or 0)}


def _werte(x: TodoItem) -> dict[str, Any]:
    return {"t": text(x.summary) or "Ohne Titel", "d": _tag(x), "f": x.status == TodoItemStatus.COMPLETED}


def _eigene(d: dict[str, Any]) -> dict[str, Any]:
    return {"t": text(d.get("title")), "d": _wann(d.get("due") or "", d.get("time")), "f": bool(d.get("done"))}


def _frist(d: str, kann: int) -> dict[str, str]:
    """Fälligkeit in den Feldern von Home Assistant."""
    if len(d) > 10 and kann & F.SET_DUE_DATETIME_ON_ITEM:
        return {"due_datetime": d.replace("T", " ") + ":00"}
    return {"due_date": d[:10]} if d else {}


class Listen:
    """Hält die Listen aktuell, solange die Integration läuft."""

    def __init__(self, b: Brain) -> None:
        """Einstellungen lesen."""
        self.b, self.hass, self.s = b, b.hass, b.speicher
        self.listen: list[str] = auswahl(b.hass, b.entry, "todo")
        self._ab: list[Any] = []
        self._abo: dict[str, tuple[TodoListEntity, Any]] = {}
        self._bald: Any = None
        self._schloss = asyncio.Lock()
        self._angelegt: set[str] = set()

    def _liste(self, e: str) -> TodoListEntity | None:
        """Die Entität, sofern sie gerade Einträge kennt."""
        k = self.hass.data.get(DATA_COMPONENT)
        x = k.get_entity(e) if k else None
        return x if isinstance(x, TodoListEntity) and x.available and x.todo_items is not None else None

    @callback
    def starte(self) -> None:
        """Beobachten und einmal abgleichen."""
        self.vorgabe()
        if self.listen:
            self._ab += [async_track_state_change_event(self.hass, self.listen, self._zustand), self.s.beobachte("todos", lambda _: self.bald())]
            self._abonniere()
        if self.listen or self.s.einstellung("todo_sync").get("t"):
            self.bald(1)

    @callback
    def halt(self) -> None:
        """Alles abmelden."""
        for f in [*self._ab, *(a for _, a in self._abo.values())]:
            f()
        self._ab.clear()
        self._abo.clear()
        if self._bald:
            self._bald()
            self._bald = None

    @callback
    def vorgabe(self) -> None:
        """Namen und Ziel für neue To-dos an die Seite geben."""
        neu = {"listen": beschreibe(self.hass, self.listen, self.s.einstellung("todo_listen").get("listen")), "neu": self.b.ziel("todo")}
        if self.s.einstellung("todo_listen") != neu:
            self.s.setze("settings", "todo_listen", neu)

    @callback
    def _abonniere(self) -> None:
        for e in self.listen:
            x, alt = self._liste(e), self._abo.get(e)
            if x is None or (alt and alt[0] is x):
                continue
            if alt:
                alt[1]()
            self._abo[e] = (x, x.async_subscribe_updates(lambda _: self.bald()))

    @callback
    def _zustand(self, _: Event) -> None:
        self._abonniere()
        self.vorgabe()
        self.bald()

    @callback
    def bald(self, nach: float = 0.4) -> None:
        """Kurz sammeln, dann abgleichen."""
        if self._bald:
            self._bald()

        @callback
        def los(_: datetime) -> None:
            self._bald = None
            self.b.entry.async_create_background_task(self.hass, self.abgleichen(), f"{DOMAIN}_todo_listen")

        self._bald = async_call_later(self.hass, nach, los)

    async def _ruf(self, dienst: str, e: str, daten: dict[str, Any]) -> bool:
        try:
            await self.hass.services.async_call("todo", dienst, daten, target={"entity_id": e}, blocking=True)
        except (HomeAssistantError, vol.Invalid) as f:
            LOGGER.warning("To-do-Liste %s: %s", e, f)
            return False
        return True

    async def abgleichen(self) -> None:
        """Ein vollständiger Abgleich."""
        async with self._schloss:
            s = self.s
            st: dict[str, dict[str, Any]] = dict(s.einstellung("todo_sync").get("t") or {})
            vorher = dict(st)
            try:
                # Nicht mehr ausgewählte Listen verschwinden aus der App, in Home Assistant bleibt alles
                for i in [i for i, z in st.items() if z["l"] not in self.listen]:
                    if (s.hole("todos", i) or {}).get("liste") == st[i]["l"]:
                        s.loesche("todos", i)
                    del st[i]
                ziel = self.b.ziel("todo")
                for d in s.alle("todos"):
                    # Früher Erledigtes ohne Liste bleibt als Rückblick in der App
                    if d.get("liste") not in self.listen and not (d.get("done") and not d.get("liste")) and (d.get("liste") or "") != ziel:
                        s.aendere("todos", d["id"], {"liste": ziel})
                for i in list(st):
                    if (x := self._liste(st[i]["l"])) is not None:
                        await self._bekannt(st, i, x)
                for e in self.listen:
                    if (x := self._liste(e)) is not None:
                        await self._unbekannt(st, e, x)
            finally:
                if st != vorher:
                    s.setze("settings", "todo_sync", {"t": st})

    async def _bekannt(self, st: dict[str, dict[str, Any]], i: str, e: TodoListEntity) -> None:
        """Ein To-do, das schon auf beiden Seiten steht."""
        s, z = self.s, st[i]
        d = s.hole("todos", i)
        x = next((x for x in e.todo_items or [] if x.uid == z["u"]), None)
        if d is None or d.get("liste") != z["l"]:
            # In der App gelöscht oder auf eine andere Liste gelegt
            if x is None or (e.supported_features or 0) & F.DELETE_TODO_ITEM and await self._ruf("remove_item", z["l"], {"item": [z["u"]]}):
                del st[i]
            return
        if x is None:
            del st[i]
            s.loesche("todos", i)
            return
        kann = e.supported_features or 0
        basis, dort, hier = {k: z[k] for k in "tdf"}, _werte(x), _eigene(d)
        if not kann & F.SET_DUE_DATE_ON_ITEM:
            dort["d"] = basis["d"] = hier["d"]
        elif not kann & F.SET_DUE_DATETIME_ON_ITEM and dort["d"] == basis["d"][:10]:
            # Diese Liste kennt nur Tage, die Uhrzeit merkt sich die App
            dort["d"] = basis["d"]
        soll = {k: dort[k] if dort[k] != basis[k] or not kann & F.UPDATE_TODO_ITEM else hier[k] for k in "tdf"}
        mehr: dict[str, Any] = _felder(soll["d"]) if soll["d"] != hier["d"] else {}
        if soll["f"] and not hier["f"]:
            mehr["doneAt"] = ms()
            if d.get("repeat") in WIEDERHOLT and kann & F.UPDATE_TODO_ITEM:
                # Wiederkehrendes rückt wie in der App auf den nächsten Termin
                soll.update(f=False, d=_wann(naechster(d), d.get("time")))
                mehr = {**_felder(soll["d"]), "lastDone": heute()}
        if soll != hier or (x.description or "") != (d.get("notiz") or ""):
            s.aendere("todos", i, {"title": soll["t"], "done": soll["f"], **mehr, "notiz": text(x.description, 1000)})
        if soll != dort and not await self._aendere(z["l"], z["u"], dort, soll, kann):
            return
        st[i] = {"l": z["l"], "u": z["u"], **soll}

    async def _aendere(self, e: str, uid: str, alt: dict[str, Any], neu: dict[str, Any], kann: int) -> bool:
        daten: dict[str, Any] = {"item": uid}
        if neu["t"] != alt["t"]:
            daten["rename"] = neu["t"]
        if neu["f"] != alt["f"]:
            daten["status"] = "completed" if neu["f"] else "needs_action"
        if neu["d"] != alt["d"]:
            daten |= _frist(neu["d"], kann) or {"due_date": None}
        return await self._ruf("update_item", e, daten)

    async def _unbekannt(self, st: dict[str, dict[str, Any]], e: str, x: TodoListEntity) -> None:
        """Neues aus der App in die Liste legen, danach Neues aus der Liste holen."""
        s = self.s
        kann = x.supported_features or 0

        def frei() -> list[TodoItem]:
            belegt = {z["u"] for z in st.values() if z["l"] == e}
            return [t for t in x.todo_items or [] if t.uid and t.uid not in belegt]

        for d in [d for d in s.alle("todos") if d.get("liste") == e and d["id"] not in st]:
            i, soll = d["id"], _eigene(d)
            if not soll["t"]:
                continue
            da = next((t for t in frei() if _werte(t)["t"] == soll["t"] and _werte(t)["f"] == soll["f"]), None)
            if da is None and i not in self._angelegt:
                if not kann & F.CREATE_TODO_ITEM:
                    if (ziel := self.b.ziel("todo")) != e:
                        s.aendere("todos", i, {"liste": ziel})
                    continue
                vor = {t.uid for t in x.todo_items or []}
                frist = _frist(soll["d"], kann) if kann & F.SET_DUE_DATE_ON_ITEM else {}
                if not await self._ruf("add_item", e, {"item": soll["t"], **frist}):
                    continue
                self._angelegt.add(i)
                da = next((t for t in frei() if t.uid not in vor), None)
            if da is None:
                # Manche Listen melden den neuen Eintrag erst später; dann findet ihn der nächste Abgleich am Titel
                continue
            self._angelegt.discard(i)
            # Der Rest, zum Beispiel ein erledigter Haken, geht beim nächsten Durchgang mit
            st[i] = {"l": e, "u": da.uid, **_werte(da)}
            if _werte(da) != soll:
                self.bald()
        wartet = {text(d.get("title")) for d in s.alle("todos") if d["id"] in self._angelegt}
        for t in frei():
            w = _werte(t)
            # Längst Erledigtes bleibt, wo es ist
            if w["f"] or w["t"] in wartet:
                continue
            i = s.neu("todos", {"title": w["t"], "who": "", **_felder(w["d"]), "repeat": "", "every": 1, "done": False, "liste": e, "notiz": text(t.description, 1000), "at": ms()})
            st[i] = {"l": e, "u": t.uid, **w}
