"""Der von Hand geführte Teil des Einkaufszettels als Liste. To-dos liegen in den Listen von Home Assistant (ha_listen.py).

Die Liste ist für die Übergabe an Apple Erinnerungen gebaut: Vor jeder Abteilung steht ein Eintrag „_____ Name“, in der Reihenfolge des Markts. In der App gibt es diese Einträge nicht.
Erinnerungen kennt keine Reihenfolge von außen und hängt Neues hinten an; die App von Home Assistant legt Neues nach uid sortiert an. Deshalb beginnt jede uid mit einer laufenden Nummer,
die über die Liste hinweg steigt. Kommt etwas dazwischen, bekommen dieser und alle folgenden Einträge neue Nummern und werden dadurch in der richtigen Reihenfolge neu angelegt.
"""

from __future__ import annotations

from datetime import datetime
import re
from typing import Any
import unicodedata

from homeassistant.components.todo import TodoItem, TodoItemStatus, TodoListEntity, TodoListEntityFeature
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_call_later

from . import eintraege
from .const import DOMAIN
from .eintraege import SECT
from .entity import BrainEntity
from .hilfen import arr, montag, plus

KOPF = "_____"
# Bis 1.10.0 begannen Überschriften mit ###; solche Reste sind auch keine Artikel
KOEPFE = (KOPF, "###")
FOLGE = "einkauf_folge"


def kern(uid: str | None) -> str:
    """uid ohne laufende Nummer: die Kennung des Artikels oder #n für eine Abteilung. Auch überholte Nummern gelten weiter."""
    return re.sub(r"^\d{8}-", "", uid or "")


def _abc(x: dict[str, Any]) -> str:
    return unicodedata.normalize("NFKD", str(x.get("name") or "")).encode("ascii", "ignore").decode().lower()


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddConfigEntryEntitiesCallback) -> None:
    """Liste anlegen. Geht der Zettel direkt in eine andere Liste, wäre sie dort nur doppelt und entfällt."""
    b = hass.data[DOMAIN]
    if b.zettel.aktiv:
        r = er.async_get(hass)
        if e := r.async_get_entity_id("todo", DOMAIN, f"{DOMAIN}_einkauf"):
            r.async_remove(e)
        return
    add([Einkauf(b, "einkauf")])


KANN = TodoListEntityFeature.CREATE_TODO_ITEM | TodoListEntityFeature.UPDATE_TODO_ITEM | TodoListEntityFeature.DELETE_TODO_ITEM


class Einkauf(BrainEntity, TodoListEntity):
    """Von Hand ergänzte Artikel dieser Woche. Zutaten aus dem Essensplan stehen nur in der App."""

    _attr_supported_features = KANN
    sammlungen = ("extras", "settings")

    def _abteilungen(self) -> list[str]:
        """Reihenfolge im Markt, wie order() in kueche.js."""
        o = [x for x in arr(self.b.speicher.einstellung("household").get("order")) if x in SECT]
        return [*o, *(x for x in SECT if x not in o)]

    def _artikel(self) -> list[dict[str, Any]]:
        """Diese Woche und Offenes von früher."""
        m = montag()
        return [{**x, "section": x.get("section") if x.get("section") in SECT else "Sonstiges"} for x in self.b.speicher.alle("extras") if (x.get("woche") or m) <= m and (not x.get("done") or (x.get("woche") or m) > plus(m, -7))]

    @callback
    def aktualisiere(self) -> None:
        """Liste bauen: Offenes nach Abteilungen, danach das Erledigte."""
        alle = sorted(self._artikel(), key=lambda x: (_abc(x), x["id"]))
        folge: list[tuple[str, str]] = []
        for a in self._abteilungen():
            if l := [x for x in alle if not x.get("done") and x["section"] == a]:
                folge.append((f"#{SECT.index(a)}", f"{KOPF} {a}"))
                folge += [(x["id"], self._titel(x)) for x in l]
        fertig = [(x["id"], self._titel(x)) for x in alle if x.get("done")]

        alt = self.b.speicher.einstellung(FOLGE)
        vorher, n, letzte = dict(alt.get("nr") or {}), int(alt.get("n") or 0), 0
        nr: dict[str, int] = {}
        for k, _ in folge:
            if (z := vorher.get(k, 0)) <= letzte:
                n += 1
                z = n
            nr[k] = letzte = z
        for k, _ in fertig:
            if not (z := vorher.get(k, 0)):
                n += 1
                z = n
            nr[k] = z
        # Abgehakte oder gelöschte Überschriften bleiben es, bis ihre Abteilung neu angelegt wird
        kopf = {k: v for k, v in (alt.get("kopf") or {}).items() if nr.get(k) == v[0]}

        def eintrag(k: str, titel: str, done: bool) -> TodoItem:
            return TodoItem(uid=f"{nr[k]:08d}-{k}", summary=titel, status=TodoItemStatus.COMPLETED if done else TodoItemStatus.NEEDS_ACTION)

        self._attr_todo_items = [eintrag(k, t, k in kopf) for k, t in folge if not (k in kopf and kopf[k][1] == "weg")] + [eintrag(k, t, True) for k, t in fertig]
        neu = {"n": n, "nr": nr, "kopf": kopf}
        if neu != alt:
            self.b.speicher.setze("settings", FOLGE, neu)

    @staticmethod
    def _titel(x: dict[str, Any]) -> str:
        return " ".join(t for t in (str(x.get("qty") or ""), str(x.get("name") or "")) if t)

    @callback
    def _kopf(self, k: str, was: str) -> None:
        """Überschrift abhaken (fertig), löschen (weg) oder wieder öffnen (leer)."""
        alt = self.b.speicher.einstellung(FOLGE)
        kopf = {a: v for a, v in (alt.get("kopf") or {}).items() if a != k}
        if was and k in (alt.get("nr") or {}):
            kopf[k] = [alt["nr"][k], was]
        self.b.speicher.setze("settings", FOLGE, {**alt, "kopf": kopf})

    async def async_create_todo_item(self, item: TodoItem) -> None:
        """Artikel ergänzen. Überschriften, die von drüben zurückkommen, sind keine Artikel."""
        name = (item.summary or "").strip()
        if not name or name.startswith(KOEPFE):
            return
        da = {x["section"] for x in self._artikel() if not x.get("done")}
        i = eintraege.zettel(self.b.speicher, name).split("/", 1)[1]
        if (self.b.speicher.hole("extras", i) or {}).get("section") in da:
            return

        @callback
        def einreihen(_: datetime) -> None:
            """In Erinnerungen steht der Artikel schon, seine neue Überschrift käme dahinter. Mit neuer Nummer folgt er ihr."""
            alt = self.b.speicher.einstellung(FOLGE)
            if i in (alt.get("nr") or {}):
                self.b.speicher.setze("settings", FOLGE, {**alt, "nr": {k: v for k, v in alt["nr"].items() if k != i}})

        self.async_on_remove(async_call_later(self.hass, 60, einreihen))

    async def async_update_todo_item(self, item: TodoItem) -> None:
        """Abhaken oder umbenennen."""
        s, k = self.b.speicher, kern(item.uid)
        if k.startswith("#"):
            self._kopf(k, "fertig" if item.status == TodoItemStatus.COMPLETED else "")
            return
        if (x := s.hole("extras", k)) is None:
            return
        d: dict[str, Any] = {"done": item.status == TodoItemStatus.COMPLETED}
        name = (item.summary or "").strip().removeprefix(str(x.get("qty") or "")).strip()
        if name and name != x.get("name"):
            d["name"] = name[:100]
        s.aendere("extras", x["id"], d)

    async def async_delete_todo_items(self, uids: list[str]) -> None:
        """Einträge löschen."""
        for k in map(kern, uids):
            if k.startswith("#"):
                self._kopf(k, "weg")
            else:
                self.b.speicher.loesche("extras", k)
