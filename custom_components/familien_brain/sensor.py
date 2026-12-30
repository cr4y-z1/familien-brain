"""Kleine Übersicht für Dashboards und Automationen."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_time_change

from .bericht import bericht, kurzfassung
from .const import DOMAIN
from .entity import BrainEntity
from .hilfen import heute


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddConfigEntryEntitiesCallback) -> None:
    """Sensoren anlegen."""
    b = hass.data[DOMAIN]
    add([Essen(b, "essen"), Post(b, "post"), Tag(b, "tag")])


class _Sensor(BrainEntity, SensorEntity):
    async def async_added_to_hass(self) -> None:
        """Auch um Mitternacht neu rechnen."""
        await super().async_added_to_hass()

        @callback
        def neu(_: datetime) -> None:
            self.aktualisiere()
            self.async_write_ha_state()

        self.async_on_remove(async_track_time_change(self.hass, neu, hour=0, minute=0, second=2))


class Essen(_Sensor):
    """Was es heute gibt."""

    sammlungen = ("plan", "recipes")

    @callback
    def aktualisiere(self) -> None:
        """Gericht des Tages."""
        s = self.b.speicher
        p = s.hole("plan", heute()) or {}
        r = s.hole("recipes", str(p.get("recipeId") or "")) or {}
        self._attr_native_value = (str(r.get("title") or p.get("text") or "") or None) and str(r.get("title") or p.get("text"))[:255]
        self._attr_extra_state_attributes = {"minuten": r.get("minutes")} if r.get("minutes") else {}


class Post(_Sensor):
    """Wichtige, nicht abgelegte Nachrichten."""

    sammlungen = ("mails",)

    @callback
    def aktualisiere(self) -> None:
        """Zählen."""
        self._attr_native_value = sum(1 for m in self.b.speicher.alle("mails") if not m.get("ok") and m.get("prio") == "wichtig")


class Tag(_Sensor):
    """Der Tag in einer Zeile, der ganze Bericht als Attribut."""

    sammlungen = ("termine", "kalender", "outings", "plan", "recipes", "todos", "chores", "mails", "settings")
    _unrecorded_attributes = frozenset({"bericht"})

    @callback
    def aktualisiere(self) -> None:
        """Bericht rechnen."""
        self._attr_native_value = kurzfassung(self.b.speicher)
        self._attr_extra_state_attributes: dict[str, Any] = {"bericht": bericht(self.b.speicher)}
