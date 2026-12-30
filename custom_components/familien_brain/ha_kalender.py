"""Ausgewählte Kalender aus Home Assistant lesen, zum Beispiel aus der CalDAV-Integration. Hier wird nie geschrieben."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

import voluptuous as vol

from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from .const import LOGGER
from .hilfen import AufgabeFehler, arr, heute, ist_tag, jetzt, ms, plus, text

if TYPE_CHECKING:
    from . import Brain

VOR = "ha_"


def eintrag(x: dict[str, Any]) -> dict[str, str] | None:
    """Ereignis aus calendar.get_events in der Form der App. Das Ende ist dort ausschließlich."""
    a, z = str(x.get("start") or ""), str(x.get("end") or "")
    kopf = {"t": text(x.get("summary"), 160) or "Ohne Titel", "p": text(x.get("location"), 100)}
    if ist_tag(a):
        letzter = plus(z, -1) if ist_tag(z) else a
        return {**kopf, "d": a, "s": "", "e": "", "x": letzter if letzter > a else ""}
    try:
        b = dt_util.as_local(datetime.fromisoformat(a))
        e = dt_util.as_local(datetime.fromisoformat(z)) if z else b
    except ValueError:
        return None
    tag, letzter, ende = b.date().isoformat(), e.date().isoformat(), e.strftime("%H:%M")
    if letzter > tag and ende == "00:00":
        letzter, ende = plus(letzter, -1), "24:00"
    return {**kopf, "d": tag, "s": b.strftime("%H:%M"), "e": ende if e > b else "", "x": letzter if letzter > tag else ""}


def putze(b: Brain) -> None:
    """Abgewählte Kalender aus der App nehmen, ebenso übernommene Apple-Kopien, die niemand mehr auffrischt."""
    s, wahl = b.speicher, b.entry.options.get("ha_kalender") or []
    for c in s.alle("kalender"):
        if (c.get("kind") == "ha" and c.get("quelle") not in wahl) or (c.get("kind") == "apple" and wahl and not b.entry.options.get("kalender")):
            s.loesche("kalender", c["id"])


async def lesen(b: Brain) -> dict[str, Any]:
    """Alle ausgewählten Kalender holen, einen Monat zurück und gut ein Jahr voraus."""
    s, wahl = b.speicher, b.entry.options.get("ha_kalender") or []
    von, bis = plus(heute(), -31), plus(heute(), 400)
    start = jetzt().replace(hour=0, minute=0, second=0, microsecond=0)
    fehlt = []
    for e in wahl:
        z = b.hass.states.get(e)
        name = (z and z.attributes.get("friendly_name")) or e
        try:
            r = await b.hass.services.async_call(
                "calendar", "get_events", {"start_date_time": start - timedelta(days=31), "end_date_time": start + timedelta(days=401)}, target={"entity_id": e}, blocking=True, return_response=True,
            )
        except (HomeAssistantError, vol.Invalid) as f:
            LOGGER.warning("Kalender %s: %s", e, f)
            r = None
        if not r or e not in r:
            fehlt.append(name)
            continue
        items = [x for x in map(eintrag, arr(r[e].get("events"))) if x][:1500]
        items.sort(key=lambda x: (x["d"], x["s"], x["t"]))
        i = VOR + e.split(".", 1)[-1]
        alt = s.hole("kalender", i) or {}
        neu = {"name": alt.get("name") or name, "kind": "ha", "quelle": e, "who": arr(alt.get("who")), "hidden": bool(alt.get("hidden")), "from": von, "to": bis, "items": items}
        # Ohne Änderung nur einmal am Tag speichern, damit offene Seiten nicht dauernd neu laden
        if any(alt.get(k) != v for k, v in neu.items()):
            s.setze("kalender", i, {**neu, "at": ms()})
    if fehlt and len(fehlt) == len(wahl):
        raise AufgabeFehler("Die Kalender in Home Assistant antworten gerade nicht: " + ", ".join(fehlt) + ".")
    return {"gelesen": len(wahl) - len(fehlt), "nicht_gefunden": fehlt}
