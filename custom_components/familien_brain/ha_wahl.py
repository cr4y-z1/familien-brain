"""Welche Kalender und To-do-Listen aus Home Assistant das Familien Brain nutzt."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er

from .ha_termin import aenderbar

SCHLUESSEL = {"calendar": ("ha_kalender", "lesen"), "todo": ("todo_listen", "listen")}


def _option(entry: ConfigEntry, art: str) -> dict[str, Any] | None:
    """Gespeicherte Auswahl; None heißt: noch nichts gewählt. Bis 1.2.0 war sie bei Kalendern eine Liste."""
    name, feld = SCHLUESSEL[art]
    o = entry.options.get(name)
    return {feld: o} if isinstance(o, list) else o


@callback
def auswahl(hass: HomeAssistant, entry: ConfigEntry, art: str) -> list[str]:
    """Die gewählten Entitäten, ohne Auswahl alle Kalender und alle lokalen To-do-Listen."""
    if (o := _option(entry, art)) is not None:
        return list(o.get(SCHLUESSEL[art][1]) or [])
    r = er.async_get(hass)
    out = [e.entity_id for e in r.entities.values() if e.domain == art and e.config_entry_id != entry.entry_id and not e.disabled_by and not e.hidden_by and (art == "calendar" or e.platform == "local_todo")]
    if art == "calendar":
        out += [z.entity_id for z in hass.states.async_all(art) if z.entity_id not in r.entities]
    return sorted(out)


@callback
def nimmt_neues(hass: HomeAssistant, e: str) -> bool:
    """Lässt sich dort etwas anlegen? Bei Kalendern wie bei Listen ist das die Eins."""
    z, x = hass.states.get(e), er.async_get(hass).async_get(e)
    f = z.attributes.get("supported_features") if z else None
    return bool(int((x.supported_features if x and f is None else f) or 0) & 1)


@callback
def ziel(hass: HomeAssistant, entry: ConfigEntry, art: str, wahl: list[str]) -> str:
    """Wohin Neues kommt. Ohne Festlegung nur dann von selbst, wenn es genau eine Möglichkeit gibt."""
    kann = [e for e in wahl if nimmt_neues(hass, e)]
    neu = (_option(entry, art) or {}).get("neu")
    return neu if neu in kann else kann[0] if len(kann) == 1 else ""


@callback
def beschreibe(hass: HomeAssistant, wahl: list[str], alt: Any) -> list[dict[str, Any]]:
    """Kennung, Name und ob Neues hineindarf, für die Seite."""
    namen = {x["id"]: x["name"] for x in alt if isinstance(x, dict)} if isinstance(alt, list) else {}

    def name(e: str) -> str:
        z, x = hass.states.get(e), er.async_get(hass).async_get(e)
        return (z and z.attributes.get("friendly_name")) or namen.get(e) or (x and (x.name or x.original_name)) or e.split(".", 1)[-1].replace("_", " ")

    return [{"id": e, "name": name(e), "neu": nimmt_neues(hass, e), **({"aendern": aenderbar(hass, e)} if e.startswith("calendar.") else {})} for e in wahl]
