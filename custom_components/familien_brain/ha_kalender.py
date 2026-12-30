"""Termine liegen in den Kalendern von Home Assistant, zum Beispiel aus der CalDAV-Integration.

Gelesen wird in die Sammlung kalender (kind 'ha'). Was die App oder Karl neu anlegt, steht nur kurz in termine und wandert von dort
in den Kalender unter ziel. Ändern und Löschen steht in ha_termin.py.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.util import dt as dt_util

from .const import LOGGER
from .ha_termin import beschreibung, entitaet, wer, zeiten
from .hilfen import AufgabeFehler, arr, heute, ist_tag, jetzt, ms, norm, plus, text
from .kalender import WIEDERHOLT, regel, schritt

if TYPE_CHECKING:
    from . import Brain

VOR = "ha_"
# So lange lässt sich ein Eintrag in der App noch zurücknehmen, bevor er in den Kalender geht
RUHE = 9000


def eintrag(x: CalendarEvent) -> dict[str, Any]:
    """Ereignis in der Form der App. Das Ende ist in Home Assistant ausschließlich. u und r (Serientermin) führen beim Ändern zurück."""
    kopf = {"t": text(x.summary, 160) or "Ohne Titel", "p": text(x.location, 200), **({"w": w} if (w := wer(x.description)[0]) else {}), **({"u": x.uid} if x.uid else {}), **({"r": str(x.recurrence_id)} if x.recurrence_id else {})}
    if not isinstance(x.start, datetime):
        a, z = x.start.isoformat(), x.end.isoformat()
        letzter = plus(z, -1)
        return {**kopf, "d": a, "s": "", "e": "", "x": letzter if letzter > a else ""}
    b, e = dt_util.as_local(x.start), dt_util.as_local(x.end)
    tag, letzter, ende = b.date().isoformat(), e.date().isoformat(), e.strftime("%H:%M")
    if letzter > tag and ende == "00:00":
        letzter, ende = plus(letzter, -1), "24:00"
    return {**kopf, "d": tag, "s": b.strftime("%H:%M"), "e": ende if e > b else "", "x": letzter if letzter > tag else ""}


def putze(b: Brain) -> None:
    """Abgewählte Kalender aus der App nehmen, ebenso übernommene Apple-Kopien, die niemand mehr auffrischt."""
    s = b.speicher
    for c in s.alle("kalender"):
        if (c.get("kind") == "ha" and c.get("quelle") not in b.kalender) or (c.get("kind") == "apple" and b.kalender):
            s.loesche("kalender", c["id"])


async def lies(b: Brain, e: str) -> bool:
    """Einen Kalender holen, einen Monat zurück und gut ein Jahr voraus."""
    s = b.speicher
    z = b.hass.states.get(e)
    name = (z and z.attributes.get("friendly_name")) or e
    start = jetzt().replace(hour=0, minute=0, second=0, microsecond=0)
    k = entitaet(b.hass, e)
    if k is None or not k.available:
        return False
    try:
        l = await k.async_get_events(b.hass, start - timedelta(days=31), start + timedelta(days=401))
    except Exception as f:  # noqa: BLE001 - jede Kalender-Integration wirft ihre eigenen Fehler
        LOGGER.warning("Kalender %s: %s", e, f)
        return False
    items = [x for x in map(eintrag, l) if x][:1500]
    items.sort(key=lambda x: (x["d"], x["s"], x["t"]))
    i = VOR + e.split(".", 1)[-1]
    alt = s.hole("kalender", i) or {}
    neu = {"name": alt.get("name") or name, "kind": "ha", "quelle": e, "who": arr(alt.get("who")), "hidden": bool(alt.get("hidden")), "from": plus(heute(), -31), "to": plus(heute(), 400), "items": items}
    if any(alt.get(k) != v for k, v in neu.items()):
        s.setze("kalender", i, {**neu, "at": ms()})
    return True


def _naechster(t: dict[str, Any], ab: str) -> str:
    """Erster Tag eines Termins ab einem Tag; leer, wenn keiner mehr kommt."""
    if t.get("repeat") not in WIEDERHOLT:
        return t["date"] if max(t["date"], t.get("until") or "") >= ab else ""
    n, aus = int(t.get("every") or 1), set(arr(t.get("skip")))
    for i in range(20000):
        k = schritt(t["date"], t["repeat"], i * n)
        if t.get("stop") and k > t["stop"]:
            break
        if k >= ab and k not in aus:
            return k
    return ""


def _steht(b: Brain, t: dict[str, Any]) -> bool:
    """Steht der Termin schon in einem der gelesenen Kalender? Das verhindert Doppelte beim Übernehmen."""
    k, n = _naechster(t, heute()), norm(t["title"])
    return any(x["d"] == k and x["s"] == (t.get("time") or "") and norm(x["t"]) == n for c in b.speicher.alle("kalender") if c.get("kind") == "ha" for x in arr(c.get("items")))


def _teile(t: dict[str, Any]) -> list[tuple[str, str]]:
    """Erster und letzter Tag je Abschnitt: Ausgefallene Tage teilen eine Serie, weil sich Ausnahmen nicht mitgeben lassen."""
    if t.get("repeat") not in WIEDERHOLT:
        return [(t["date"], t["date"])]
    n, aus = int(t.get("every") or 1), sorted(k for k in set(arr(t.get("skip"))) if ist_tag(k) and k >= t["date"])
    out: list[tuple[str, str]] = []
    a = z = ""
    i = 0
    while True:
        k = schritt(t["date"], t["repeat"], i * n)
        i += 1
        if (t.get("stop") and k > t["stop"]) or i > 20000:
            break
        if k in aus:
            if a:
                out.append((a, z))
            a = ""
            continue
        a, z = a or k, k
        if k > (aus[-1] if aus else ""):
            # Danach fällt nichts mehr aus, der Rest ist ein Abschnitt
            return [*out, (a, t.get("stop") or "")]
    return [*out, (a, z)] if a else out


async def _lege_an(b: Brain, k: CalendarEntity, t: dict[str, Any]) -> None:
    """Termin über Home Assistant im Kalender anlegen."""
    teile = _teile(t)
    for nr, (a, z) in enumerate(teile):
        von, bis = zeiten(t, a)
        mehr: dict[str, Any] = {}
        if t.get("place"):
            mehr["location"] = t["place"]
        if arr(t.get("who")):
            mehr["description"] = beschreibung(t["who"], "")
        if t.get("repeat") in WIEDERHOLT and a != z:
            mehr["rrule"] = regel(t, z)
        await k.async_create_event(summary=t["title"], dtstart=von, dtend=bis, **mehr)
        if nr + 1 < len(teile):
            # Bricht es danach ab, geht es beim nächsten Mal mit dem Rest weiter
            b.speicher.aendere("termine", t["id"], {"skip": sorted({*arr(t.get("skip")), *_alle_bis(t, z)})})


def _alle_bis(t: dict[str, Any], z: str) -> list[str]:
    n, out = int(t.get("every") or 1), []
    for i in range(20000):
        if (k := schritt(t["date"], t["repeat"], i * n)) > z:
            break
        out.append(k)
    return out


async def _uebertrage(b: Brain, gelesen: set[str]) -> bool:
    """Neue Termine in ihren Kalender legen. True, wenn etwas noch reifen muss."""
    s, bald, frisch = b.speicher, False, set()
    for t in s.alle("termine"):
        if not text(t.get("title")) or not ist_tag(t.get("date")) or t.get("ok"):
            continue
        jung = ms() - int(t.get("at") or 0)
        # Längst Vergangenes bleibt als Rückblick in der App
        k = _naechster(t, heute())
        # Weiter voraus wird nicht gelesen, ein Doppel fiele dort nicht auf; Älteres wartet, bis es in Sicht kommt
        if (not k or k > plus(heute(), 399)) and jung > 86_400_000:
            continue
        if 0 <= jung < RUHE:
            bald = True
            continue
        if _steht(b, t):
            s.loesche("termine", t["id"])
            continue
        e = t.get("ziel") if t.get("ziel") in b.kalender else b.ziel("calendar")
        if not e or e not in gelesen:
            continue
        kal = entitaet(b.hass, e)
        if kal is None:
            continue
        try:
            await _lege_an(b, kal, t)
        except Exception as f:  # noqa: BLE001 - jede Kalender-Integration wirft ihre eigenen Fehler; der Termin bleibt stehen
            LOGGER.warning("„%s“ ließ sich in %s nicht anlegen: %s", t["title"], e, f)
            continue
        if s.hole("termine", t["id"]):
            s.aendere("termine", t["id"], {"ok": ms()})
        frisch.add(e)
    for e in frisch:
        await lies(b, e)
    for t in s.alle("termine"):
        # Manche Kalender zeigen Neues erst später; bis dahin zeigt es die App selbst
        if t.get("ok") and (_steht(b, t) or ms() - t["ok"] > 3_600_000):
            s.loesche("termine", t["id"])
    return bald


async def abgleichen(b: Brain) -> dict[str, Any]:
    """Alle Kalender lesen und Neues eintragen."""
    async with b.kalender_schloss:
        b.vorgaben()
        gelesen = {e for e in b.kalender if await lies(b, e)}
        fehlt = [e for e in b.kalender if e not in gelesen]
        if b.kalender and not gelesen:
            raise AufgabeFehler("Die Kalender in Home Assistant antworten gerade nicht.")
        if await _uebertrage(b, gelesen):
            b.aufgaben.kalender_bald()
        return {"gelesen": len(gelesen), "nicht_gefunden": fehlt}
