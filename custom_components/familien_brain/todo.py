"""To-dos und der von Hand geführte Teil des Einkaufszettels als Listen."""

from __future__ import annotations

from datetime import date
from typing import Any

from homeassistant.components.todo import TodoItem, TodoItemStatus, TodoListEntity, TodoListEntityFeature
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import eintraege
from .const import DOMAIN
from .entity import BrainEntity
from .hilfen import heute, monatstag, montag, ms, plus
from .kalender import WIEDERHOLT, schritt


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddConfigEntryEntitiesCallback) -> None:
    """Listen anlegen."""
    b = hass.data[DOMAIN]
    add([Todos(b, "todos"), Einkauf(b, "einkauf")])


def _weiter(k: str, art: str, n: int, tag: int) -> str:
    """Nächster Termin; monatlich und jährlich bleibt der ursprüngliche Tag im Monat maßgeblich."""
    if art in ("tag", "woche") or not tag:
        return schritt(k, art, n)
    d = date.fromisoformat(k)
    return monatstag(d.year, d.month - 1 + n * (12 if art == "jahr" else 1), tag)


KANN = TodoListEntityFeature.CREATE_TODO_ITEM | TodoListEntityFeature.UPDATE_TODO_ITEM | TodoListEntityFeature.DELETE_TODO_ITEM


class _Liste(BrainEntity, TodoListEntity):
    _attr_supported_features = KANN

    async def async_delete_todo_items(self, uids: list[str]) -> None:
        """Einträge löschen."""
        for i in uids:
            self.b.speicher.loesche(self.sammlungen[0], i)


class Todos(_Liste):
    """Aufgaben der Erwachsenen."""

    _attr_supported_features = KANN | TodoListEntityFeature.SET_DUE_DATE_ON_ITEM
    sammlungen = ("todos",)

    @callback
    def aktualisiere(self) -> None:
        """Liste bauen."""
        self._attr_todo_items = [
            TodoItem(uid=x["id"], summary=str(x.get("title") or "") + (f" ({x['who']})" if x.get("who") else ""), status=TodoItemStatus.COMPLETED if x.get("done") else TodoItemStatus.NEEDS_ACTION, due=date.fromisoformat(x["due"]) if x.get("due") else None)
            for x in sorted(self.b.speicher.alle("todos"), key=lambda x: (bool(x.get("done")), x.get("due") or "9", x.get("at") or 0))
        ]

    async def async_create_todo_item(self, item: TodoItem) -> None:
        """To-do anlegen."""
        eintraege.todo(self.b.speicher, item.summary or "", item.due.isoformat()[:10] if item.due else "")

    async def async_update_todo_item(self, item: TodoItem) -> None:
        """Ändern oder abhaken. Wiederkehrendes rückt wie in der App auf den nächsten Termin."""
        s = self.b.speicher
        if (x := s.hole("todos", item.uid or "")) is None:
            return
        titel = (item.summary or "").strip()
        if x.get("who"):
            titel = titel.removesuffix(f"({x['who']})").strip()
        d: dict[str, Any] = {"title": titel or x["title"]}
        faellig = item.due.isoformat()[:10] if item.due else ""
        if faellig != (x.get("due") or ""):
            d.update(due=faellig, day=int(faellig[8:]) if faellig else 0)
        fertig = item.status == TodoItemStatus.COMPLETED
        if fertig != bool(x.get("done")):
            if fertig and x.get("repeat") in WIEDERHOLT:
                b, n = x.get("due") or heute(), int(x.get("every") or 1)
                d.update(due=next((k for i in range(1, 4000) if (k := _weiter(b, x["repeat"], i * n, int(x.get("day") or 0))) > heute()), heute()), lastDone=heute())
            else:
                d.update(done=fertig, doneAt=ms() if fertig else 0)
        s.aendere("todos", x["id"], d)


class Einkauf(_Liste):
    """Von Hand ergänzte Artikel dieser Woche. Zutaten aus dem Essensplan stehen nur in der App."""

    sammlungen = ("extras",)

    @callback
    def aktualisiere(self) -> None:
        """Liste bauen: diese Woche und Offenes von früher."""
        m = montag()
        self._attr_todo_items = [
            TodoItem(uid=x["id"], summary=" ".join(t for t in (str(x.get("qty") or ""), str(x.get("name") or "")) if t), status=TodoItemStatus.COMPLETED if x.get("done") else TodoItemStatus.NEEDS_ACTION)
            for x in sorted(self.b.speicher.alle("extras"), key=lambda x: (bool(x.get("done")), x.get("section") or "", x.get("name") or ""))
            if (x.get("woche") or m) <= m and (not x.get("done") or (x.get("woche") or m) > plus(m, -7))
        ]

    async def async_create_todo_item(self, item: TodoItem) -> None:
        """Artikel ergänzen."""
        eintraege.zettel(self.b.speicher, item.summary or "")

    async def async_update_todo_item(self, item: TodoItem) -> None:
        """Abhaken oder umbenennen."""
        s = self.b.speicher
        if (x := s.hole("extras", item.uid or "")) is None:
            return
        d: dict[str, Any] = {"done": item.status == TodoItemStatus.COMPLETED}
        name = (item.summary or "").strip().removeprefix(str(x.get("qty") or "")).strip()
        if name and name != x.get("name"):
            d["name"] = name[:100]
        s.aendere("extras", x["id"], d)
