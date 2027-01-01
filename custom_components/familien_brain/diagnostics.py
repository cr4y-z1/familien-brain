"""Diagnose ohne Inhalte und ohne Zugangsdaten."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import DOMAIN

GEHEIM = {"konto", "nutzer", "bezeichnung", "schluessel", "passwort", "benutzer", "server", "lesen", "schreiben", "ziele", "wetter", "name", "url", "filiale", "id", "ordner", "repo"}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any]:
    """Nur Einrichtung und Anzahlen."""
    b = hass.data.get(DOMAIN)
    return {"optionen": async_redact_data(dict(entry.options), GEHEIM), "version": b.version if b else None, "eintraege": {n: len(d) for n, d in b.speicher.daten.items()} if b else None}
