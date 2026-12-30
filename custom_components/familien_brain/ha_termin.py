"""Bestehende Termine in den Kalendern von Home Assistant ändern und löschen.

Kann der Kalender das in Home Assistant selbst (zum Beispiel „Lokaler Kalender“), läuft es darüber. Die CalDAV-Integration bietet dort
nur das Anlegen an; dafür schreibt das Familien Brain über deren bestehende Verbindung selbst zurück. Zugangsdaten braucht es dazu keine.
"""

from __future__ import annotations

from copy import deepcopy
from datetime import UTC, date, datetime, timedelta
import re
from typing import TYPE_CHECKING, Any
import uuid

from homeassistant.components.calendar import CalendarEntity, CalendarEntityFeature as F
from homeassistant.components.calendar.const import DATA_COMPONENT
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .const import DOMAIN, LOGGER
from .hilfen import AufgabeFehler, abstand, arr, ist_tag, ist_uhr, plus, text

if TYPE_CHECKING:
    from . import Brain

ALLES = F.UPDATE_EVENT | F.DELETE_EVENT
WOTAGE = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")
_FUER = re.compile(r"^Für ([^\d\n:.!?]{1,200})$")
SERIE_TAG = "Bei dieser Serie lässt sich nur die Uhrzeit für alle ändern. Verschiebe den Tag einzeln oder im Kalender selbst."
WEG = "Der Termin steht so nicht mehr im Kalender. Gleiche den Kalender noch einmal ab."


@callback
def aenderbar(hass: HomeAssistant, e: str) -> bool:
    """Lassen sich bestehende Termine dieses Kalenders ändern und löschen?"""
    z, x = hass.states.get(e), er.async_get(hass).async_get(e)
    f = z.attributes.get("supported_features") if z else x.supported_features if x else 0
    return (int(f or 0) & ALLES) == ALLES or bool(x and x.platform == "caldav")


def entitaet(hass: HomeAssistant, e: str) -> CalendarEntity | None:
    """Der Kalender selbst."""
    k = hass.data[DATA_COMPONENT].get_entity(e) if DATA_COMPONENT in hass.data else None
    return k if isinstance(k, CalendarEntity) else None


def wer(x: Any) -> tuple[list[str], str]:
    """Personen aus der ersten Zeile einer Beschreibung („Für Mia, Ben“) und der übrige Text."""
    kopf, _, rest = str(x or "").replace("\r", "").strip().partition("\n")
    if (m := _FUER.match(kopf.strip())) and (not rest or rest.startswith("\n")):
        l = [n.strip() for n in m[1].split(",")]
        if len(l) <= 8 and all(n and n[0].isupper() and len(n.split()) <= 2 for n in l):
            return l, rest.strip()
    return [], str(x or "").strip()


def beschreibung(namen: list[str], rest: str) -> str:
    """Gegenstück zu wer()."""
    return "\n\n".join(x for x in ("Für " + ", ".join(namen) if namen else "", rest) if x)


def zeiten(t: dict[str, Any], a: str) -> tuple[Any, Any]:
    """Beginn und Ende (ausschließlich) eines Termins am Tag a."""
    letzter = plus(a, max(0, abstand(t["date"], t["until"])) if ist_tag(t.get("until")) else 0)
    if not t.get("time"):
        return date.fromisoformat(a), date.fromisoformat(plus(letzter, 1))
    zone = dt_util.get_default_time_zone()

    def um(tag: str, h: str) -> datetime:
        return (datetime.fromisoformat(plus(tag, 1) + "T00:00") if h == "24:00" else datetime.fromisoformat(f"{tag}T{h}")).replace(tzinfo=zone)

    von = um(a, t["time"])
    bis = um(letzter, t["end"]) if t.get("end") else um(letzter, t["time"]) + timedelta(hours=1)
    return von, bis if bis > von else von + timedelta(hours=1)


def _behalte(alt: Any, neu: str, n: int) -> str:
    """Was die App nur gekürzt zeigt, bleibt unverändert, solange niemand es ändert."""
    return str(alt) if alt and text(alt, n) == neu else neu


def _dauer(t: dict[str, Any], von: Any, bis: Any, alt: Any) -> Any:
    """Termine ohne Dauer behalten das, solange kein Ende eingetragen ist."""
    return von if t["time"] and not t["end"] and not t["until"] and not alt else bis


def _pruefe(x: dict[str, Any]) -> dict[str, Any]:
    zeit = x.get("time") or ""
    t = {
        "title": text(x.get("title"), 160), "date": x.get("date"), "time": zeit, "end": x.get("end") or "" if zeit else "", "until": x.get("until") or "", "place": text(x.get("place"), 200),
        "who": [n for n in (text(n, 40).replace(",", " ") for n in arr(x.get("who"))) if n][:8], "rrule": "",
    }
    if not t["title"] or not ist_tag(t["date"]) or (zeit and not ist_uhr(zeit)) or (t["end"] and t["end"] != "24:00" and not ist_uhr(t["end"])) or (t["until"] and not ist_tag(t["until"])):
        raise AufgabeFehler("Titel, Tag oder Uhrzeit stimmen nicht.", "invalid_argument")
    if x.get("repeat"):
        from .kalender import WIEDERHOLT, regel  # noqa: PLC0415

        if x["repeat"] in WIEDERHOLT:
            t["rrule"] = regel({**t, "repeat": x["repeat"], "every": max(1, min(52, int(x.get("every") or 1)))}, x["stop"] if ist_tag(x.get("stop")) else "")
    return t


def _gleich(a: Any, b: Any) -> bool:
    """Derselbe Zeitpunkt oder derselbe Tag."""
    if isinstance(a, datetime) != isinstance(b, datetime):
        return False
    return dt_util.as_utc(a) == dt_util.as_utc(b) if isinstance(a, datetime) else a == b


def _punkt(r: str) -> Any:
    """Kennung eines Serientermins als Tag oder Zeitpunkt."""
    try:
        if len(r) in (8, 10):
            return date.fromisoformat(r)
        d = datetime.fromisoformat(r)
    except ValueError as f:
        raise AufgabeFehler(WEG) from f
    return d if d.tzinfo else d.replace(tzinfo=dt_util.get_default_time_zone())


def _tag(x: Any) -> date:
    return dt_util.as_local(x).date() if isinstance(x, datetime) else x


def _regel_um(r: str, alt: date, neu: date) -> str:
    """Regel einer Serie an einen anderen Wochentag oder Monatstag anpassen."""
    if alt == neu:
        return r
    teile = [t.split("=", 1) for t in r.split(";") if "=" in t]
    d = dict(teile)
    if d.get("FREQ") == "WEEKLY" and set(d.get("BYDAY", "MO").split(",")) <= set(WOTAGE):
        n = (neu - alt).days
        return ";".join(f"{k}={','.join(WOTAGE[(WOTAGE.index(w) + n) % 7] for w in v.split(',')) if k == 'BYDAY' else v}" for k, v in teile)
    if d.get("FREQ") == "MONTHLY" and d.get("BYMONTHDAY") == str(alt.day) and not {"BYDAY", "BYSETPOS"} & set(d) and neu.day < 29:
        return ";".join(f"{k}={neu.day if k == 'BYMONTHDAY' else v}" for k, v in teile)
    if any(k.startswith("BY") for k in d):
        raise AufgabeFehler(SERIE_TAG)
    return r


# Weg 1: Home Assistant kann es selbst
async def _selbst(b: Brain, k: CalendarEntity, uid: str, rid: str, umfang: str, tag: str, t: dict[str, Any] | None) -> None:
    mehr = {"recurrence_id": rid or None, "recurrence_range": "THISANDFUTURE" if rid and umfang == "ab" else None}
    if t is None:
        await k.async_delete_event(uid, **mehr)
        return
    a = datetime.fromisoformat(tag + "T00:00").replace(tzinfo=dt_util.get_default_time_zone())
    alt = next((x for x in await k.async_get_events(b.hass, a, a + timedelta(days=1)) if x.uid == uid and (x.recurrence_id or "") == rid), None)
    if alt is None:
        raise AufgabeFehler(WEG)
    von, bis = zeiten(t, t["date"])
    bis = _dauer(t, von, bis, alt.end - alt.start)
    e: dict[str, Any] = {"summary": _behalte(alt.summary, t["title"], 160), "dtstart": von, "dtend": bis}
    if d := beschreibung(t["who"], wer(alt.description)[1]) if wer(alt.description)[0] != t["who"] else alt.description:
        e["description"] = d
    if t["place"]:
        e["location"] = _behalte(alt.location, t["place"], 200)
    if rid and umfang == "ab" and alt.rrule:
        e["rrule"] = _regel_um(alt.rrule, _tag(alt.start), _tag(von))
    elif not rid and t["rrule"]:
        e["rrule"] = t["rrule"]
    await k.async_update_event(uid, e, **mehr)


# Weg 2: über die Verbindung der CalDAV-Integration, in einem eigenen Faden
def _setze(v: Any, name: str, wert: Any) -> None:
    v.pop(name, None)
    if wert not in (None, ""):
        v.add(name, wert)


def _bis(v: Any) -> Any:
    if "DTEND" in v:
        return v["DTEND"].dt
    von = v["DTSTART"].dt
    return von + v["DURATION"].dt if "DURATION" in v else von if isinstance(von, datetime) else von + timedelta(days=1)


def _wie(muster: Any, x: Any) -> Any:
    """x in der Schreibweise des Serienbeginns; nur so erkennt der Server den Serientermin wieder."""
    if not isinstance(muster, datetime) or not isinstance(x, datetime):
        return x
    return x.astimezone(muster.tzinfo) if muster.tzinfo else dt_util.as_local(x).replace(tzinfo=None)


def _liste(v: Any, name: str) -> list[Any]:
    x = v.get(name)
    return [d.dt for y in (x if isinstance(x, list) else [x] if x is not None else []) for d in y.dts]


def _ausnahmen(v: Any, l: list[Any]) -> None:
    v.pop("EXDATE", None)
    for d in l:
        v.add("exdate", d, None if isinstance(d, datetime) else {"VALUE": "DATE"})


def _regel(v: Any) -> str:
    r = v["RRULE"]
    return (r[0] if isinstance(r, list) else r).to_ical().decode()


def _setze_regel(v: Any, r: str) -> None:
    from icalendar import vRecur  # noqa: PLC0415

    v.pop("RRULE", None)
    v.add("rrule", vRecur.from_ical(r))


def _fuelle(v: Any, t: dict[str, Any], von: Any, bis: Any) -> None:
    """Felder aus der App eintragen; alles, was sie nicht kennt, bleibt (Erinnerungen, Notizen, Eingeladene)."""
    if text(v.get("SUMMARY"), 160) != t["title"]:
        _setze(v, "summary", t["title"])
    if text(v.get("LOCATION"), 200) != t["place"]:
        _setze(v, "location", t["place"])
        v.pop("X-APPLE-STRUCTURED-LOCATION", None)
    namen, rest = wer(v.get("DESCRIPTION"))
    if namen != t["who"]:
        _setze(v, "description", beschreibung(t["who"], rest))
    bis = _dauer(t, von, bis, _bis(v) - v["DTSTART"].dt)
    if not (_gleich(v["DTSTART"].dt, von) and _gleich(_bis(v), bis)):
        v.pop("DURATION", None)
        _setze(v, "dtstart", von)
        _setze(v, "dtend", bis)


def _stempel(v: Any) -> None:
    jetzt = datetime.now(UTC).replace(microsecond=0)
    _setze(v, "dtstamp", jetzt)
    _setze(v, "last-modified", jetzt)
    n = int(v.get("SEQUENCE") or 0) + 1
    v.pop("SEQUENCE", None)
    v.add("sequence", n)


def _schiebe(x: Any, alt: Any, neu: Any) -> Any:
    """Verschiebt einen Serientermin so, wie sich der Serienbeginn verschoben hat."""
    if not isinstance(alt, datetime) and not isinstance(neu, datetime):
        return x + (neu - alt)
    if not isinstance(alt, datetime) or not isinstance(neu, datetime):
        tag = (x if not isinstance(x, datetime) else dt_util.as_local(x).date()) + (_tag(neu) - _tag(alt))
        return datetime.combine(tag, neu.time(), neu.tzinfo) if isinstance(neu, datetime) else tag
    hier = dt_util.as_local(x).replace(tzinfo=None) + (dt_util.as_local(neu).replace(tzinfo=None) - dt_util.as_local(alt).replace(tzinfo=None))
    return hier.replace(tzinfo=dt_util.get_default_time_zone())


def _nach(a: Any, b: Any) -> bool:
    """Liegt a auf oder nach b?"""
    if isinstance(a, datetime) and isinstance(b, datetime):
        return dt_util.as_utc(a) >= dt_util.as_utc(b)
    return _tag(a) >= _tag(b)


def _ende_vor(r: str, rid: Any) -> str:
    ende = (dt_util.as_utc(rid) - timedelta(seconds=1)).strftime("%Y%m%dT%H%M%SZ") if isinstance(rid, datetime) else (rid - timedelta(days=1)).strftime("%Y%m%d")
    return ";".join([t for t in r.split(";") if not t.startswith(("COUNT=", "UNTIL="))] + ["UNTIL=" + ende])


def _rest(r: str, start: Any, rid: Any) -> str:
    """Bei Serien mit fester Anzahl zählt nur, was ab rid noch übrig ist."""
    if not (m := re.search(r"COUNT=(\d+)", r)):
        return r
    from dateutil.rrule import rrulestr  # noqa: PLC0415

    def nackt(x: Any) -> datetime:
        return x.replace(tzinfo=None) if isinstance(x, datetime) else datetime.combine(x, datetime.min.time())

    vorher = sum(1 for d in rrulestr(r, dtstart=nackt(start)) if d < nackt(rid))
    return r.replace(m[0], f"COUNT={max(1, int(m[1]) - vorher)}")


def bearbeite(cal: Any, rid: str, umfang: str, t: dict[str, Any] | None) -> tuple[Any, Any]:
    """Kalenderobjekt ändern. Liefert, was davon bleibt (None: löschen), und bei einer geteilten Serie das neue Objekt."""
    alle = [c for c in cal.subcomponents if c.name == "VEVENT"]
    haupt = next((v for v in alle if "RECURRENCE-ID" not in v), None)
    if not rid:
        if haupt is None:
            raise AufgabeFehler(WEG)
        if t is None:
            return None, None
        _fuelle(haupt, t, *zeiten(t, t["date"]))
        if t["rrule"]:
            _setze_regel(haupt, t["rrule"])
        _stempel(haupt)
        return cal, None

    r = _punkt(rid)
    einzeln = next((v for v in alle if "RECURRENCE-ID" in v and _gleich(v["RECURRENCE-ID"].dt, r)), None)
    if haupt is None:
        # Nur zu einzelnen Terminen einer fremden Serie eingeladen
        if einzeln is None:
            raise AufgabeFehler(WEG)
        if t is None:
            cal.subcomponents.remove(einzeln)
            return (cal if len(alle) > 1 else None), None
        _fuelle(einzeln, t, *zeiten(t, t["date"]))
        _stempel(einzeln)
        return cal, None
    beginn = haupt["DTSTART"].dt
    r = _wie(beginn, r)

    if umfang != "ab" or "RRULE" not in haupt:
        if t is None:
            if einzeln is not None:
                cal.subcomponents.remove(einzeln)
            _ausnahmen(haupt, [*_liste(haupt, "EXDATE"), r])
            _stempel(haupt)
            return cal, None
        if einzeln is None:
            einzeln = deepcopy(haupt)
            for n in ("RRULE", "RDATE", "EXDATE", "EXRULE", "DURATION", "RECURRENCE-ID"):
                einzeln.pop(n, None)
            laenge = _bis(haupt) - beginn
            _setze(einzeln, "dtstart", r)
            _setze(einzeln, "dtend", r + laenge)
            einzeln.add("recurrence-id", r)
            cal.add_component(einzeln)
        _fuelle(einzeln, t, *zeiten(t, t["date"]))
        _stempel(einzeln)
        return cal, None

    r_alt = _regel(haupt)
    erster = _gleich(beginn, r)
    if t is None:
        if erster:
            return None, None
        for v in alle:
            if "RECURRENCE-ID" in v and _nach(v["RECURRENCE-ID"].dt, r):
                cal.subcomponents.remove(v)
        _setze_regel(haupt, _ende_vor(r_alt, r))
        _stempel(haupt)
        return cal, None

    von, bis = zeiten(t, t["date"])
    war = einzeln["DTSTART"].dt if einzeln is not None else r
    # Ist nur dieser eine Termin schon einmal verschoben worden, zählt die Verschiebung gegenüber dem, was angezeigt war
    if _gleich(war, von):
        von_neu, regel_neu = r, r_alt
        bis = r + (bis - von)
    else:
        von_neu, regel_neu = von, _regel_um(r_alt, _tag(r), _tag(von))
        if isinstance(r, datetime) != isinstance(von, datetime) and "UNTIL=" in regel_neu:
            u = re.search(r"UNTIL=(\d{8})[^;]*", regel_neu)
            assert u
            regel_neu = regel_neu.replace(u[0], "UNTIL=" + u[1] + ("T225959Z" if isinstance(von, datetime) else ""))
    ziel = cal if erster else deepcopy(cal)
    zv = [c for c in ziel.subcomponents if c.name == "VEVENT"]
    zh = next(v for v in zv if "RECURRENCE-ID" not in v)
    for v in zv:
        if "RECURRENCE-ID" not in v:
            continue
        x = v["RECURRENCE-ID"].dt
        if _gleich(x, r) or not _nach(x, r):
            ziel.subcomponents.remove(v)
        else:
            _setze(v, "recurrence-id", _wie(von_neu, _schiebe(x, r, von_neu)))
    aus = [_wie(von_neu, _schiebe(x, r, von_neu)) for x in _liste(haupt, "EXDATE") if _nach(x, r)]
    zh.pop("RDATE", None)
    _fuelle(zh, t, von_neu, bis)
    _setze_regel(zh, _rest(regel_neu, beginn, r))
    _ausnahmen(zh, aus)
    _stempel(zh)
    if erster:
        return ziel, None
    uid = str(uuid.uuid4()).upper()
    for v in ziel.subcomponents:
        if v.name == "VEVENT":
            _setze(v, "uid", uid)
    for v in alle:
        if "RECURRENCE-ID" in v and _nach(v["RECURRENCE-ID"].dt, r):
            cal.subcomponents.remove(v)
    _setze_regel(haupt, _ende_vor(r_alt, r))
    _stempel(haupt)
    return cal, ziel


def _ical(cal: Any) -> bytes:
    if hasattr(cal, "add_missing_timezones"):
        cal.add_missing_timezones()
    return cal.to_ical()


def _caldav(k: Any, uid: str, rid: str, umfang: str, tag: str, t: dict[str, Any] | None) -> None:
    from icalendar import Calendar  # noqa: PLC0415

    a = datetime.fromisoformat(tag + "T00:00").replace(tzinfo=dt_util.get_default_time_zone())
    for o in k.search(start=a, end=a + timedelta(days=1), event=True, expand=False):
        if any(str(c.get("UID")) == uid for c in Calendar.from_ical(o.data).walk("VEVENT")):
            break
    else:
        raise AufgabeFehler(WEG)
    c, url = o.client, str(o.url)

    def rufe(was: str, ziel: str, inhalt: bytes = b"", **kopf: str) -> Any:
        try:
            r = c.request(ziel, was, inhalt.decode(), {k.replace("_", "-"): v for k, v in kopf.items()})
        except Exception as f:
            LOGGER.warning("Kalender %s: %s", was, type(f).__name__)
            if type(f).__name__ == "AuthorizationError":
                raise AufgabeFehler("Dieser Kalender ist schreibgeschützt.") from f
            raise AufgabeFehler("Der Kalender hat die Änderung nicht angenommen. Versuch es später noch einmal.") from f
        if r.status == 412:
            raise AufgabeFehler("Der Termin wurde gerade woanders geändert. Gleiche den Kalender ab und versuch es noch einmal.")
        if r.status in (401, 403):
            raise AufgabeFehler("Dieser Kalender ist schreibgeschützt.")
        if r.status >= 300:
            LOGGER.warning("Kalender %s: HTTP %s", was, r.status)
            raise AufgabeFehler("Der Kalender hat die Änderung nicht angenommen. Versuch es später noch einmal.")
        return r

    r = rufe("GET", url)
    marke = r.headers.get("ETag") or ""
    nur = {"If_Match": marke} if marke and not marke.startswith("W/") else {}
    bleibt, neu = bearbeite(Calendar.from_ical(r.raw), rid, umfang, t)
    if bleibt is None:
        rufe("DELETE", url, **nur)
        return
    inhalt, art = _ical(bleibt), {"Content_Type": "text/calendar; charset=utf-8"}
    neue_url = ""
    if neu is not None:
        neue_url = url.rsplit("/", 1)[0] + "/" + str(next(v for v in neu.subcomponents if v.name == "VEVENT")["UID"]) + ".ics"
        rufe("PUT", neue_url, _ical(neu), If_None_Match="*", **art)
    try:
        rufe("PUT", url, inhalt, **art, **nur)
    except AufgabeFehler:
        if neue_url:
            rufe("DELETE", neue_url)
        raise


@callback
def _streiche(b: Brain, e: str, uid: str, rid: str, umfang: str, tag: str) -> None:
    """Gelöschtes gleich aus der Kopie für die App nehmen."""
    s = b.speicher
    for c in s.alle("kalender"):
        if c.get("kind") == "ha" and c.get("quelle") == e:
            s.aendere("kalender", c["id"], {"items": [x for x in arr(c.get("items")) if x.get("u") != uid or (rid and (x["d"] < tag if umfang == "ab" else x.get("r") != rid))]})


async def bearbeiten(b: Brain, e: str, uid: str, rid: str, umfang: str, tag: str, felder: dict[str, Any] | None) -> None:
    """Termin ändern oder ohne Felder löschen, danach den Kalender neu lesen. tag ist ein Tag, an dem der Termin bisher liegt."""
    from .ha_kalender import lies  # noqa: PLC0415

    if e not in b.kalender or not ist_tag(tag) or not uid:
        raise AufgabeFehler(WEG)
    t = _pruefe(felder) if felder is not None else None
    async with b.kalender_schloss:
        if (k := entitaet(b.hass, e)) is None:
            raise AufgabeFehler("Der Kalender antwortet gerade nicht.")
        try:
            if (int(k.supported_features or 0) & ALLES) == ALLES:
                await _selbst(b, k, uid, rid, umfang, tag, t)
            elif (cal := getattr(getattr(k, "coordinator", None), "calendar", None)) is not None and k.platform.platform_name == "caldav":
                await b.hass.async_add_executor_job(_caldav, cal, uid, rid, umfang, tag, t)
                # Die Anzeige in Home Assistant selbst zieht nach, darauf muss hier niemand warten
                b.entry.async_create_background_task(b.hass, k.coordinator.async_request_refresh(), f"{DOMAIN}_kalender_frisch")
            else:
                raise AufgabeFehler("In diesem Kalender lassen sich Termine nur anlegen, nicht ändern.")
        except AufgabeFehler:
            await lies(b, e)
            raise
        except Exception as f:
            LOGGER.exception("Termin in %s bearbeiten", e)
            raise AufgabeFehler("Der Kalender hat die Änderung nicht angenommen. Versuch es später noch einmal.") from f
        if t is None:
            # Das ganze Jahr neu zu lesen dauert; das holt der nächste Abgleich gesammelt nach
            _streiche(b, e, uid, rid, umfang, tag)
            b.aufgaben.kalender_bald()
        else:
            await lies(b, e)
