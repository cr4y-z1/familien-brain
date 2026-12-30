"""Abgleich mit Apple-Kalendern (CalDAV).

Termine der App gehen in EINEN ausgewählten Kalender, danach werden alle ausgewählten Kalender geholt.
Angefasst werden nur Dateien, die das Familien Brain selbst angelegt hat (familienbrain-<id>.ics).
Was in Apple geändert oder gelöscht wurde, gewinnt. Den Stand hält settings/apple_sync {t: {id: {h, e, n, k}}}.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
import json
import re
from typing import Any
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree as ET

import aiohttp

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .hilfen import arr, heute, ist_tag, jetzt, kurz, ms, plus
from .kalender import WIEDERHOLT, ics
from .store import Speicher

START = "https://caldav.icloud.com/"
EIGEN = re.compile(r"/familienbrain-([\w-]+)\.ics$")
C = "{urn:ietf:params:xml:ns:caldav}"
D = "{DAV:}"


class KalenderFehler(Exception):
    """Verständlicher Fehler. zugang: Anmeldung abgelehnt."""

    def __init__(self, satz: str, zugang: bool = False) -> None:
        """Satz merken."""
        super().__init__(satz)
        self.zugang = zugang


@dataclass
class Kalender:
    """Ein Kalender beim Anbieter."""

    url: str
    name: str


def _z(k: str) -> str:
    return re.sub(r"[-:]", "", k)


def _text(s: Any) -> str:
    return re.sub(r"([,;])", r"\\\1", str(s).replace("\\", "\\\\").replace("\r\n", "\n").replace("\n", "\\n"))


def _falte(zeile: str) -> str:
    r, c = [], ""
    for x in zeile:
        if len((c + x).encode()) > 73:
            r.append(c)
            c = " "
        c += x
    return "\r\n".join([*r, c])


def _mitteleuropa() -> str | None:
    """Name der Zeitzone, wenn sie den Regeln Mitteleuropas folgt."""
    z = jetzt().tzinfo
    j = datetime.now().year
    if [datetime(j, m, 15, tzinfo=z).utcoffset() for m in (1, 7)] == [timedelta(hours=1), timedelta(hours=2)]:
        return getattr(z, "key", "Europe/Berlin")
    return None


def _vtz(name: str) -> list[str]:
    return ["BEGIN:VTIMEZONE", f"TZID:{name}", "BEGIN:DAYLIGHT", "TZOFFSETFROM:+0100", "TZOFFSETTO:+0200", "TZNAME:CEST", "DTSTART:19700329T020000", "RRULE:FREQ=YEARLY;BYMONTH=3;BYDAY=-1SU", "END:DAYLIGHT", "BEGIN:STANDARD", "TZOFFSETFROM:+0200", "TZOFFSETTO:+0100", "TZNAME:CET", "DTSTART:19701025T030000", "RRULE:FREQ=YEARLY;BYMONTH=10;BYDAY=-1SU", "END:STANDARD", "END:VTIMEZONE"]


def kern(kennung: str, t: dict[str, Any], zone: str | None) -> list[str]:
    """Die Zeilen eines Termins ohne Zeitstempel; daraus entsteht auch die Prüfsumme."""
    zeit = t.get("time") or ""
    letzter = t["until"] if t.get("until") and t["until"] > t["date"] else t["date"]

    def utc(k: str, h: str) -> str:
        return datetime.fromisoformat(f"{k}T{h}").replace(tzinfo=jetzt().tzinfo).astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")

    def am(k: str, h: str) -> str:
        if h == "24:00":
            return am(plus(k, 1), "00:00")
        return f";TZID={zone}:{_z(k)}T{_z(h)}00" if zone else ":" + utc(k, h)

    ab = am(t["date"], zeit) if zeit else ";VALUE=DATE:" + _z(t["date"])
    if zeit:
        k, h = letzter, t.get("end")
        if not h:
            m = int(zeit[:2]) * 60 + int(zeit[3:]) + 60
            h = f"{m // 60 % 24:02}:{m % 60:02}"
            if m >= 1440:
                k = plus(k, 1)
        ende = am(k, h)
    else:
        ende = ";VALUE=DATE:" + _z(plus(letzter, 1))
    zeilen = [f"UID:familienbrain-{kennung}", "SUMMARY:" + _text(t["title"]), "DTSTART" + ab, "DTEND" + ende]
    if t.get("repeat") in WIEDERHOLT:
        rep, tag = t["repeat"], int(t["date"][8:])
        r = "RRULE:FREQ=" + {"tag": "DAILY", "woche": "WEEKLY", "monat": "MONTHLY", "jahr": "YEARLY"}[rep]
        if (t.get("every") or 1) > 1:
            r += f";INTERVAL={t['every']}"
        # Die App nimmt am Monatsende den letzten vorhandenen Tag, Apple würde den Monat überspringen
        if tag > 28 and (rep == "monat" or t["date"][5:] == "02-29"):
            r += (";BYMONTH=2" if rep == "jahr" else "") + ";BYMONTHDAY=" + ",".join(str(x) for x in range(28, tag + 1)) + ";BYSETPOS=-1"
        if t.get("stop"):
            r += ";UNTIL=" + (datetime.fromisoformat(t["stop"] + "T23:59:59").replace(tzinfo=jetzt().tzinfo).astimezone(UTC).strftime("%Y%m%dT%H%M%SZ") if zeit else _z(t["stop"]))
        zeilen.append(r)
        zeilen.extend("EXDATE" + (am(k, zeit) if zeit else ";VALUE=DATE:" + _z(k)) for k in arr(t.get("skip")))
    if t.get("place"):
        zeilen.append("LOCATION:" + _text(t["place"]))
    if arr(t.get("who")):
        zeilen.append("DESCRIPTION:" + _text("Für " + ", ".join(t["who"])))
    return zeilen


def datei(kennung: str, t: dict[str, Any], zone: str | None) -> str:
    """Vollständige Kalenderdatei für einen Termin."""
    stempel = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    z = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Familien Brain//DE", *(_vtz(zone) if t.get("time") and zone else []), "BEGIN:VEVENT", "DTSTAMP:" + stempel, *kern(kennung, t, zone), "END:VEVENT", "END:VCALENDAR", ""]
    return "\r\n".join(_falte(x) for x in z)


class CalDAV:
    """Schmaler CalDAV-Zugang."""

    def __init__(self, hass: HomeAssistant, benutzer: str, passwort: str, start: str = START) -> None:
        """Zugang merken."""
        self._s = async_get_clientsession(hass)
        self._auth = aiohttp.BasicAuth(benutzer, passwort, "utf-8")
        self._start = start

    def _erlaubt(self, url: str) -> bool:
        """Das Passwort geht nur an den Anbieter selbst."""
        u, s = urlsplit(url), urlsplit(self._start)
        host = u.hostname or ""
        if (s.hostname or "").endswith(".icloud.com"):
            return u.scheme == "https" and host.endswith(".icloud.com")
        return u.scheme == s.scheme and u.netloc == s.netloc

    async def anfrage(self, art: str, url: str, tiefe: int = 0, inhalt: str = "", **kopf: str) -> tuple[int, str, str]:
        """Eine Anfrage; liefert Antwortcode, Inhalt und die endgültige Adresse."""
        typ = "text/calendar" if art == "PUT" else "application/xml"
        for _ in range(5):
            if not self._erlaubt(url):
                raise KalenderFehler(f"Unerwartete Adresse: {urlsplit(url).hostname}")
            try:
                async with self._s.request(art, url, data=inhalt.encode(), auth=self._auth, allow_redirects=False, timeout=aiohttp.ClientTimeout(total=60), headers={"Depth": str(tiefe), "Content-Type": f"{typ}; charset=utf-8", **{k.replace("_", "-"): v for k, v in kopf.items()}}) as r:
                    if r.status in (301, 302, 307, 308) and r.headers.get("Location"):
                        url = urljoin(url, r.headers["Location"])
                        continue
                    koerper = await r.text("utf-8", "replace")
                    code = r.status
            except (aiohttp.ClientError, TimeoutError) as e:
                raise KalenderFehler("Keine Verbindung zum Kalenderdienst.") from e
            if code in (401, 403):
                raise KalenderFehler("Die Anmeldung beim Kalenderdienst wurde abgelehnt.", zugang=True)
            return code, koerper, url
        raise KalenderFehler("Der Kalenderdienst leitet im Kreis.")

    async def _liste(self, art: str, url: str, tiefe: int, inhalt: str) -> tuple[list[ET.Element], str]:
        code, x, url = await self.anfrage(art, url, tiefe, inhalt)
        if code != 207:
            raise KalenderFehler(f"Unerwartete Antwort vom Kalenderdienst ({code}).")
        try:
            return ET.fromstring(x).findall(D + "response"), url
        except ET.ParseError as e:
            raise KalenderFehler("Unlesbare Antwort vom Kalenderdienst.") from e

    async def _ziel(self, url: str, feld: str) -> str:
        l, url = await self._liste("PROPFIND", url, 0, f'<?xml version="1.0" encoding="utf-8"?><d:propfind xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"><d:prop><{feld}/></d:prop></d:propfind>')
        name = (C if feld[0] == "c" else D) + feld[2:]
        for r in l:
            h = r.find(f".//{name}/{D}href")
            if h is not None and h.text:
                return urljoin(url, h.text.strip())
        raise KalenderFehler("Der Kalenderdienst nennt keinen Kalenderordner.")

    async def kalender(self) -> list[Kalender]:
        """Alle Kalender mit Terminen."""
        ordner = await self._ziel(await self._ziel(self._start, "d:current-user-principal"), "c:calendar-home-set")
        l, url = await self._liste("PROPFIND", ordner, 1, '<?xml version="1.0" encoding="utf-8"?><d:propfind xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"><d:prop><d:displayname/><d:resourcetype/><c:supported-calendar-component-set/></d:prop></d:propfind>')
        out = []
        for r in l:
            if r.find(f".//{D}resourcetype/{C}calendar") is None:
                continue
            arten = [x.get("name") for x in r.findall(f".//{C}supported-calendar-component-set/{C}comp")]
            if arten and "VEVENT" not in arten:
                continue
            out.append(Kalender(urljoin(url, (r.findtext(D + "href") or "").strip()), (r.findtext(f".//{D}displayname") or "").strip() or "Ohne Namen"))
        return out

    async def lese(self, k: Kalender) -> list[dict[str, str]]:
        """Einträge von einem Monat zurück bis gut ein Jahr voraus."""

        def st(n: int) -> str:
            return (datetime.now(UTC) + timedelta(days=n)).strftime("%Y%m%dT000000Z")

        l, _ = await self._liste("REPORT", k.url, 1, f'<?xml version="1.0" encoding="utf-8"?><c:calendar-query xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"><d:prop><d:getetag/><c:calendar-data/></d:prop><c:filter><c:comp-filter name="VCALENDAR"><c:comp-filter name="VEVENT"><c:time-range start="{st(-32)}" end="{st(401)}"/></c:comp-filter></c:comp-filter></c:filter></c:calendar-query>')
        out = []
        for r in l:
            d = r.find(f".//{C}calendar-data")
            if d is None or not d.text:
                raise KalenderFehler(f"Kalender {k.name}: Ein Eintrag kam ohne Inhalt, nichts übernommen.")
            m = EIGEN.search((r.findtext(D + "href") or "").strip())
            out.append({"id": m[1] if m else "", "etag": (r.findtext(f".//{D}getetag") or "").strip(), "ics": d.text})
        return out

    async def marke(self, url: str) -> str | None:
        """ETag einer Datei; None, wenn es sie nicht gibt."""
        code, x, _ = await self.anfrage("PROPFIND", url, 0, '<?xml version="1.0" encoding="utf-8"?><d:propfind xmlns:d="DAV:"><d:prop><d:getetag/></d:prop></d:propfind>')
        if code == 404:
            return None
        if code != 207:
            raise KalenderFehler(f"Unerwartete Antwort vom Kalenderdienst ({code}).")
        return (ET.fromstring(x).findtext(f".//{D}getetag") or "").strip()


async def abgleichen(hass: HomeAssistant, s: Speicher, cfg: dict[str, Any]) -> dict[str, Any]:
    """Ein vollständiger Abgleich."""
    dav = CalDAV(hass, cfg["benutzer"], cfg["passwort"], cfg.get("start") or START)
    namen, schreib = arr(cfg.get("lesen")), cfg.get("schreiben") or ""
    alle = await dav.kalender()
    erg: dict[str, Any] = {"neu": 0, "geaendert": 0, "geloescht": 0, "hinweise": [], "nicht_gefunden": [n for n in namen if not any(k.name == n for k in alle)]}
    sync: dict[str, dict[str, Any]] = dict(s.einstellung("apple_sync").get("t") or {})
    vorher = json.dumps(sync, sort_keys=True)

    def sichern() -> None:
        nonlocal vorher
        if (neu := json.dumps(sync, sort_keys=True)) != vorher:
            s.setze("settings", "apple_sync", {"t": dict(sync), "at": ms()})
            vorher = neu

    if schreib:
        z = [k for k in alle if k.name == schreib]
        if len(z) != 1:
            raise KalenderFehler(f"Der Kalender „{schreib}“ ist bei Apple nicht eindeutig vorhanden.")
        await _schreibe(dav, s, z[0], sync, erg, sichern)
    von, bis = plus(heute(), -31), plus(heute(), 400)
    for k in (k for k in alle if k.name in namen):
        # Eigene Termine zeigt die App schon selbst; in Apple geänderte kommen zusätzlich mit
        teile = [x["ics"] for x in await dav.lese(k) if not (x["id"] and x["id"] in sync and sync[x["id"]].get("e") == x["etag"])]
        l = await hass.async_add_executor_job(ics, "\n".join(teile), von, bis)
        kennung = "apple_" + kurz(urlsplit(k.url).path)
        a = s.hole("kalender", kennung) or {}
        s.setze("kalender", kennung, {"name": a.get("name") or k.name, "kind": "apple", "who": arr(a.get("who")), "hidden": bool(a.get("hidden")), "from": von, "to": bis, "at": ms(), "items": l["items"]})
    sichern()
    return erg


async def _schreibe(dav: CalDAV, s: Speicher, z: Kalender, sync: dict[str, dict[str, Any]], erg: dict[str, Any], sichern) -> None:
    da = {x["id"]: x["etag"] for x in await dav.lese(z) if x["id"]}
    zone = _mitteleuropa()
    termine = s.alle("termine")

    def url(i: str) -> str:
        return urljoin(z.url, f"familienbrain-{i}.ics")

    async def etag(i: str) -> str | None:
        return da[i] if i in da else await dav.marke(url(i))

    async def lege(i: str, t: dict[str, Any], **kopf: str) -> int:
        return (await dav.anfrage("PUT", url(i), 0, datei(i, t, zone), **kopf))[0]

    def hinweis(i: str, t: str, was: str) -> None:
        if sync[i].get("k") != was:
            erg["hinweise"].append(f"{t}: {was}")
            sync[i] = {**sync[i], "k": was}

    weg = [i for i in sync if not any(t["id"] == i for t in termine)]
    if len(weg) > 3 and len(weg) > len(sync) / 2:
        raise KalenderFehler(f"In der App fehlen auf einmal {len(weg)} Termine. Zur Sicherheit wurde bei Apple nichts gelöscht.")
    geaendert = "in Apple geändert, die App zeigt beide Fassungen"
    for t in termine:
        i = t["id"]
        if not re.fullmatch(r"[\w-]+", i, re.ASCII) or not t.get("title") or not ist_tag(t.get("date")):
            continue
        h, alt = kurz("\n".join(kern(i, t, zone))), sync.get(i)
        if alt is None:
            letzter = max(t["date"], t.get("until") or "")
            if t.get("repeat") not in WIEDERHOLT and letzter < heute():
                continue
            code = await lege(i, t, If_None_Match="*")
            if code == 412 and (e := await dav.marke(url(i))):
                code = await lege(i, t, If_Match=e)
            if code not in (200, 201, 204):
                raise KalenderFehler(f"Apple hat „{t['title']}“ nicht angenommen (Antwort {code}).")
            sync[i] = {"h": h, "e": await dav.marke(url(i)) or "", "n": t["title"]}
            erg["neu"] += 1
            sichern()
            continue
        e = await etag(i)
        if e is None:
            hinweis(i, t["title"], "in Apple gelöscht, in der App noch da")
        elif e != alt.get("e"):
            hinweis(i, t["title"], geaendert)
        elif h != alt.get("h"):
            code = await lege(i, t, If_Match=e)
            if code == 412:
                hinweis(i, t["title"], geaendert)
                continue
            if code not in (200, 201, 204):
                raise KalenderFehler(f"Apple hat die Änderung an „{t['title']}“ nicht angenommen (Antwort {code}).")
            sync[i] = {"h": h, "e": await dav.marke(url(i)) or "", "n": t["title"]}
            erg["geaendert"] += 1
            sichern()
    for i in weg:
        alt, e = sync[i], await etag(i)
        if e is not None:
            if e != alt.get("e"):
                erg["hinweise"].append(f"{alt.get('n') or i}: in der App gelöscht, in Apple geändert und deshalb dort geblieben")
            else:
                code = (await dav.anfrage("DELETE", url(i), 0, "", If_Match=e))[0]
                if code == 412:
                    erg["hinweise"].append(f"{alt.get('n') or i}: blieb in Apple, weil dort gerade geändert")
                    continue
                if code not in (200, 204, 404):
                    raise KalenderFehler(f"Apple hat das Löschen nicht angenommen (Antwort {code}).")
                erg["geloescht"] += 1
        del sync[i]
        sichern()
