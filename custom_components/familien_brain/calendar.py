"""Familienkalender als Kalender in Home Assistant."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.components.calendar import CalendarEntity, CalendarEntityFeature, CalendarEvent
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import eintraege
from .const import DOMAIN
from .entity import BrainEntity
from .hilfen import heute, jetzt, plus
from .kalender import tage


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddConfigEntryEntitiesCallback) -> None:
    """Kalender anlegen."""
    add([Familienkalender(hass.data[DOMAIN], "familie")])


def _zeit(k: str, h: str) -> datetime:
    if h == "24:00":
        k, h = plus(k, 1), "00:00"
    return datetime.fromisoformat(f"{k}T{h}").replace(tzinfo=dt_util.get_default_time_zone())


def ereignis(e: dict[str, Any], letzter: str, ende: str) -> CalendarEvent:
    """Termin der App als Ereignis; e ist sein erster Tag."""
    mehr = {"summary": e["title"], "location": e["place"] or None, "description": "Für " + ", ".join(e["who"]) if e["who"] else None}
    if not e["time"]:
        return CalendarEvent(start=date.fromisoformat(e["first"]), end=date.fromisoformat(letzter) + timedelta(days=1), **mehr)
    a = _zeit(e["first"], e["time"])
    z = _zeit(letzter, ende) if ende else a + timedelta(hours=1)
    return CalendarEvent(start=a, end=z if z > a else a + timedelta(minutes=1), **mehr)


class Familienkalender(BrainEntity, CalendarEntity):
    """Alle Termine der App: eigene, Apple und geplante Ausflüge."""

    _attr_supported_features = CalendarEntityFeature.CREATE_EVENT
    sammlungen = ("termine", "kalender", "outings")
    _naechstes: CalendarEvent | None = None

    def _alle(self, a: str, b: str) -> list[CalendarEvent]:
        # Mehrtägiges steht an jedem Tag; der letzte Tag trägt die Endzeit
        t = tage(self.b.speicher, plus(a, -31), plus(b, 31))
        gruppen: dict[tuple, list[dict[str, Any]]] = {}
        for l in t.values():
            for e in l:
                gruppen.setdefault((e["src"], e.get("id"), e["title"], e["first"], e["last"], e["time"] if e["day"] == e["first"] else None) if e["first"] == e["last"] else (e["src"], e.get("id"), e["title"], e["first"], e["last"]), []).append(e)
        out = [ereignis(g[0], g[-1]["last"], g[-1]["end"]) for g in gruppen.values() if g[0]["day"] == g[0]["first"]]
        out.sort(key=lambda e: e.start_datetime_local)
        return out

    @callback
    def aktualisiere(self) -> None:
        """Nächstes Ereignis merken."""
        n = jetzt()
        self._naechstes = next((e for e in self._alle(heute(), plus(heute(), 60)) if e.end_datetime_local > n), None)

    @property
    def event(self) -> CalendarEvent | None:
        """Laufendes oder nächstes Ereignis."""
        if self._naechstes and self._naechstes.end_datetime_local <= jetzt():
            self.aktualisiere()
        return self._naechstes

    async def async_get_events(self, hass: HomeAssistant, start_date: datetime, end_date: datetime) -> list[CalendarEvent]:
        """Ereignisse im Zeitraum."""
        a, b = dt_util.as_local(start_date), dt_util.as_local(end_date)
        return [e for e in self._alle(a.date().isoformat(), b.date().isoformat()) if e.end_datetime_local > a and e.start_datetime_local < b]

    async def async_create_event(self, **kw: Any) -> None:
        """Termin anlegen."""
        a, z = kw["dtstart"], kw["dtend"]
        ganz = not isinstance(a, datetime)
        if ganz:
            tag, letzter, zeit, ende = a.isoformat(), (z - timedelta(days=1)).isoformat(), "", ""
        else:
            a, z = dt_util.as_local(a), dt_util.as_local(z)
            tag, letzter, zeit, ende = a.date().isoformat(), z.date().isoformat(), a.strftime("%H:%M"), z.strftime("%H:%M")
        eintraege.termin(self.b.speicher, kw["summary"], tag, zeit, ende, kw.get("location") or "", until=letzter if letzter > tag else "")
