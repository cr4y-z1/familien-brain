"""Der von Hand geführte Teil des Einkaufszettels als Liste. To-dos liegen in den Listen von Home Assistant (ha_listen.py)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.todo import TodoItem, TodoItemStatus, TodoListEntity, TodoListEntityFeature
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import eintraege
from .const import DOMAIN
from .entity import BrainEntity
from .hilfen import montag, plus


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddConfigEntryEntitiesCallback) -> None:
    """Listen anlegen."""
    b = hass.data[DOMAIN]
    add([Einkauf(b, "einkauf")])


KANN = TodoListEntityFeature.CREATE_TODO_ITEM | TodoListEntityFeature.UPDATE_TODO_ITEM | TodoListEntityFeature.DELETE_TODO_ITEM


class _Liste(BrainEntity, TodoListEntity):
    _attr_supported_features = KANN

    async def async_delete_todo_items(self, uids: list[str]) -> None:
        """Einträge löschen."""
        for i in uids:
            self.b.speicher.loesche(self.sammlungen[0], i)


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
