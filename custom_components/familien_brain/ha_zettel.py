"""Den Einkaufszettel mit Überschriften in eine andere To-do-Liste übertragen, zum Beispiel in eine Liste der iCloud-Integration.

Ist ein Ziel gewählt, gibt es die Liste „Einkauf“ (todo.py) in Home Assistant nicht mehr; sie dient hier nur noch dazu, Reihenfolge und Überschriften zu berechnen. Haken und neue Artikel kommen von drüben zurück. Die Zielliste kann nur anhängen: Passt die Reihenfolge nicht mehr,
werden alle Einträge ab dieser Stelle gelöscht und neu angelegt. Die iCloud-Integration blendet Erledigtes aus, ein verschwundener Eintrag gilt deshalb als abgehakt.

Stand in settings/einkauf_ziel: r Registry-Kennung des Ziels; l Einträge in der Reihenfolge ihrer Anlage {k: Kennung hier, u: uid drüben, leer bis sie bekannt ist, t: Titel, at};
weg {uid: [k, at]} Einträge, die hier erledigt (k) oder entfernt (leer) sind, damit ein veralteter Abruf sie nicht als neu meldet.
"""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import TYPE_CHECKING, Any

import voluptuous as vol

from homeassistant.components.todo import TodoItem, TodoItemStatus, TodoListEntity
from homeassistant.components.todo.const import DATA_COMPONENT
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_call_later, async_track_state_change_event

from . import eintraege
from .const import DOMAIN, LOGGER
from .hilfen import ms
from .todo import KOEPFE, Einkauf, kern

if TYPE_CHECKING:
    from . import Brain

STAND = "einkauf_ziel"
# Mehrere Änderungen kurz hintereinander gehen zusammen hinüber
SAMMELN = 15
# So lange darf ein Abruf drüben noch den alten Stand zeigen
VERZUG = 120_000
# Danach gilt ein angelegter, aber nie aufgetauchter Eintrag als verloren
VERLOREN = 900_000


def _offen(x: TodoItem) -> bool:
    return x.status != TodoItemStatus.COMPLETED


def _titel(x: TodoItem) -> str:
    return (x.summary or "").strip()


class Uebertrag:
    """Hält die Zielliste aktuell, solange die Integration läuft."""

    def __init__(self, b: Brain) -> None:
        """Ziel lesen."""
        self.b, self.hass, self.s = b, b.hass, b.speicher
        self.ziel: str = (b.entry.options.get("einkauf") or {}).get("liste") or ""
        self._quelle = Einkauf(b, "einkauf")
        self._ab: list[Any] = []
        self._abo: tuple[TodoListEntity, Any] | None = None
        self._bald: Any = None
        self._schloss = asyncio.Lock()
        self._leer = 0

    def _entitaet(self, e: str | None) -> TodoListEntity | None:
        k = self.hass.data.get(DATA_COMPONENT)
        x = k.get_entity(e) if k and e else None
        return x if isinstance(x, TodoListEntity) and x.available and x.todo_items is not None else None

    def _dort(self) -> TodoListEntity | None:
        return self._entitaet(er.async_resolve_entity_id(er.async_get(self.hass), self.ziel))

    @property
    def aktiv(self) -> bool:
        """Gibt es die gewählte Zielliste?"""
        return bool(self.ziel and er.async_resolve_entity_id(er.async_get(self.hass), self.ziel))

    @callback
    def starte(self) -> None:
        """Beobachten und einmal übertragen."""
        if not self.ziel or not (e := er.async_resolve_entity_id(er.async_get(self.hass), self.ziel)):
            return

        @callback
        def zustand(_: Any) -> None:
            self._abonniere()
            self.bald(1)

        self._ab += [self.s.beobachte(n, lambda _: self.bald()) for n in ("extras", "settings")]
        self._ab.append(async_track_state_change_event(self.hass, [e], zustand))
        self._abonniere()
        self.bald(1)

    @callback
    def halt(self) -> None:
        """Alles abmelden."""
        for f in [*self._ab, *([self._abo[1]] if self._abo else []), *([self._bald] if self._bald else [])]:
            f()
        self._ab.clear()
        self._abo = self._bald = None

    @callback
    def _abonniere(self) -> None:
        x = self._dort()
        if x is None or (self._abo and self._abo[0] is x):
            return
        if self._abo:
            self._abo[1]()
        self._abo = (x, x.async_subscribe_updates(lambda _: self.bald(1)))

    @callback
    def bald(self, nach: float = SAMMELN) -> None:
        """Kurz sammeln, dann übertragen. Was während eines Laufs geschieht, prüft der Lauf am Ende selbst."""
        if self._schloss.locked():
            return
        if self._bald:
            self._bald()

        @callback
        def los(_: datetime) -> None:
            self._bald = None
            self.b.entry.async_create_background_task(self.hass, self.uebertragen(), f"{DOMAIN}_einkauf_ziel")

        self._bald = async_call_later(self.hass, nach, los)

    def _stand(self) -> dict[str, Any]:
        z = self.s.einstellung(STAND)
        if z.get("r") != self.ziel:
            return {"r": self.ziel, "l": [], "weg": {}}
        return {"r": self.ziel, "l": [dict(r) for r in z.get("l") or []], "weg": dict(z.get("weg") or {})}

    def _merke(self, z: dict[str, Any]) -> None:
        z["weg"] = dict(list(z["weg"].items())[-300:])
        if z != self.s.einstellung(STAND):
            self.s.setze("settings", STAND, {"r": z["r"], "l": [dict(r) for r in z["l"]], "weg": dict(z["weg"])})

    def _soll(self) -> list[tuple[str, str]]:
        self._quelle.aktualisiere()
        return [(kern(x.uid), _titel(x)) for x in self._quelle.todo_items or [] if _offen(x)]

    @staticmethod
    def _fremd(z: dict[str, Any], dort: TodoListEntity) -> list[TodoItem]:
        """Offene Einträge drüben, die hier niemand kennt. Gerade erst Entferntes kann dort noch kurz auftauchen."""
        da = {r["u"] for r in z["l"]}
        return [x for x in dort.todo_items or [] if x.uid and x.uid not in da and _offen(x) and (x.uid not in z["weg"] or ms() - z["weg"][x.uid][1] > VERZUG)]

    def _gleich(self, dort: TodoListEntity) -> bool:
        """Steht drüben genau das, was hier steht?"""
        z = self._stand()
        offen = {x.uid: _titel(x) for x in dort.todo_items or [] if _offen(x)}
        return [(r["k"], r["t"]) for r in z["l"]] == self._soll() and all(offen.get(r["u"]) == r["t"] for r in z["l"]) and not self._fremd(z, dort)

    async def _frisch(self, dort: TodoListEntity) -> bool:
        """Den Stand drüben jetzt abrufen, nicht erst beim nächsten Takt."""
        if (k := getattr(dort, "coordinator", None)) is not None and hasattr(k, "async_refresh"):
            await k.async_refresh()
        return dort.available and dort.todo_items is not None

    async def _ruf(self, dienst: str, **daten: Any) -> None:
        await self.hass.services.async_call("todo", dienst, daten, target={"entity_id": er.async_resolve_entity_id(er.async_get(self.hass), self.ziel)}, blocking=True)

    async def uebertragen(self) -> None:
        """Ein vollständiger Abgleich."""
        if self._schloss.locked():
            return
        nach: float | None = None
        async with self._schloss:
            dort = self._dort()
            if dort is None or self._gleich(dort):
                return
            z = self._stand()
            try:
                if await self._frisch(dort):
                    nach = await self._lauf(z, dort)
            except (HomeAssistantError, vol.Invalid) as f:
                LOGGER.warning("Einkaufszettel übertragen: %s", f)
                nach = 300
            finally:
                self._merke(z)
        if nach is None and (dort := self._dort()) and not self._gleich(dort):
            nach = SAMMELN
        if nach is not None and self._ab:
            self.bald(nach)

    async def _lauf(self, z: dict[str, Any], dort: TodoListEntity) -> float | None:
        """Erst holen, was sich drüben getan hat, dann hinüberbringen. Liefert, wann es weitergehen soll."""
        self._ordne_zu(z, dort)
        if any(r["u"] and r["u"] not in {x.uid for x in dort.todo_items or []} for r in z["l"]) and not await self._frisch(dort):
            return 300
        da = {x.uid: x for x in dort.todo_items or []}
        bekannt = [r for r in z["l"] if r["u"]]
        if len(bekannt) > 2 and not any(r["u"] in da for r in bekannt):
            # Alles auf einmal weg kann auch eine Störung sein, darum erst beim zweiten Blick glauben
            if not self._leer or ms() - self._leer < 200_000:
                self._leer = self._leer or ms()
                return 240
        self._leer = 0
        await self._holen(z, da)
        for x in self._fremd(z, dort):
            await self._fremdes(z, x)
        if any(not r["u"] for r in z["l"]):
            return 60
        return await self._bringen(z)

    def _ordne_zu(self, z: dict[str, Any], dort: TodoListEntity) -> None:
        """uid zu den neu angelegten Einträgen finden; das Anlegen selbst liefert keine."""
        for r in [r for r in z["l"] if not r["u"]]:
            belegt = {q["u"] for q in z["l"]} | set(z["weg"])
            if x := next((x for x in dort.todo_items or [] if x.uid and x.uid not in belegt and _titel(x) == r["t"]), None):
                r["u"] = x.uid
            elif ms() - r["at"] > VERLOREN:
                z["l"].remove(r)

    async def _holen(self, z: dict[str, Any], da: dict[str | None, TodoItem]) -> None:
        """Haken und neue Namen von drüben übernehmen."""
        for r in [r for r in z["l"] if r["u"]]:
            x = da.get(r["u"])
            if x is None or not _offen(x):
                z["l"].remove(r)
                z["weg"][r["u"]] = [r["k"], ms()]
                if r["k"].startswith("#"):
                    await self._quelle.async_update_todo_item(TodoItem(uid=r["k"], summary=r["t"], status=TodoItemStatus.COMPLETED))
                elif (self.s.hole("extras", r["k"]) or {"done": True}).get("done") is not True:
                    self.s.aendere("extras", r["k"], {"done": True})
            elif (t := _titel(x)) and t != r["t"]:
                r["t"] = t
                e = self.s.hole("extras", r["k"])
                if e and not e.get("done"):
                    await self._quelle.async_update_todo_item(TodoItem(uid=r["k"], summary=t, status=TodoItemStatus.NEEDS_ACTION))

    async def _fremdes(self, z: dict[str, Any], x: TodoItem) -> None:
        """Ein Eintrag, der hier fehlt: drüben ergänzt, drüben wieder geöffnet oder ein Rest von uns."""
        k, t = (z["weg"].pop(x.uid) or [""])[0] if x.uid in z["weg"] else None, _titel(x)
        if k is None and t and not t.startswith(KOEPFE):
            k = eintraege.zettel(self.s, t).split("/", 1)[1]
        elif k and not k.startswith("#") and (self.s.hole("extras", k) or {}).get("done") and all(r["k"] != k for r in z["l"]):
            self.s.aendere("extras", k, {"done": False})
        else:
            z["weg"][x.uid] = ["", ms()]
            await self._ruf("remove_item", item=[x.uid])
            return
        z["l"].append({"k": k, "u": x.uid, "t": t, "at": ms()})

    async def _bringen(self, z: dict[str, Any]) -> float | None:
        """Die Zielliste auf den Stand von hier bringen."""
        soll = self._soll()
        titel, platz = dict(soll), {r["k"]: i for i, r in enumerate(z["l"])}
        # So weit stimmt die Reihenfolge noch
        bleibt: set[str] = set()
        letzter = -1
        for k, _ in soll:
            if platz.get(k, -1) <= letzter:
                break
            letzter = platz[k]
            bleibt.add(k)
        fort = []
        for r in list(z["l"]):
            if r["k"] in bleibt:
                if r["t"] != titel[r["k"]]:
                    await self._ruf("update_item", item=r["u"], rename=titel[r["k"]])
                    r["t"] = titel[r["k"]]
            elif r["k"] not in titel and (self.s.hole("extras", r["k"]) or {}).get("done"):
                await self._ruf("update_item", item=r["u"], status="completed")
                z["l"].remove(r)
                z["weg"][r["u"]] = [r["k"], ms()]
            else:
                fort.append(r)
        if fort:
            # Erst merken, dann löschen: Bricht es ab, darf das Gelöschte nicht als abgehakt gelten
            for r in fort:
                z["l"].remove(r)
                z["weg"][r["u"]] = ["", ms()]
            self._merke(z)
            await self._ruf("remove_item", item=[r["u"] for r in fort])
        neu = [(k, t) for k, t in soll if k not in bleibt]
        for k, t in neu:
            r = {"k": k, "u": "", "t": t, "at": ms()}
            z["l"].append(r)
            self._merke(z)
            try:
                await self._ruf("add_item", item=t)
            except (HomeAssistantError, vol.Invalid):
                # Vielleicht kam er trotzdem an. In zwei Minuten ist das klar, dann folgt der Rest
                r["at"] = ms() - VERLOREN + VERZUG
                raise
        return 5 if neu else None
