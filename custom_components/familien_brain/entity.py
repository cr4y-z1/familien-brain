"""Gemeinsame Grundlage der Entitäten."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN, TITEL

if TYPE_CHECKING:
    from . import Brain


class BrainEntity(Entity):
    """Eine Entität, die sich bei Änderungen in ihren Sammlungen meldet."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    sammlungen: tuple[str, ...] = ()

    def __init__(self, b: Brain, schluessel: str) -> None:
        """Entität anlegen."""
        self.b = b
        self._attr_translation_key = schluessel
        self._attr_unique_id = f"{DOMAIN}_{schluessel}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, DOMAIN)}, name=TITEL, entry_type=DeviceEntryType.SERVICE)

    async def async_added_to_hass(self) -> None:
        """Beobachten."""

        @callback
        def neu(_: dict[str, Any]) -> None:
            self.aktualisiere()
            self.async_write_ha_state()

        for n in self.sammlungen:
            self.async_on_remove(self.b.speicher.beobachte(n, neu))
        self.aktualisiere()

    @callback
    def aktualisiere(self) -> None:
        """Zustand neu berechnen."""
