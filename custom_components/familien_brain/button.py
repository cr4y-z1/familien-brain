"""Knöpfe, die Mitarbeiter in den Dienst rufen."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .entity import BrainEntity
from .hilfen import AufgabeFehler


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddConfigEntryEntitiesCallback) -> None:
    """Knöpfe anlegen."""
    add(Knopf(hass.data[DOMAIN], n) for n in ("post", "kalender", "angebote", "ausfluege", "runde", "bericht"))


class Knopf(BrainEntity, ButtonEntity):
    """Startet eine Aufgabe."""

    async def async_press(self) -> None:
        """Aufgabe anstoßen, ohne auf das Ende zu warten."""
        try:
            self.b.aufgaben.starte(self.translation_key or "")
        except AufgabeFehler as e:
            raise HomeAssistantError(str(e)) from e
