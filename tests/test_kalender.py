"""Abgleich mit einem nachgestellten CalDAV-Server."""

import re

from aiohttp import web
import pytest

from custom_components.familien_brain.caldav import KalenderFehler, abgleichen, kern
from custom_components.familien_brain.hilfen import heute, plus
from custom_components.familien_brain.kalender import ics, tage

ANT = '<?xml version="1.0"?><multistatus xmlns="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">{}</multistatus>'


class Server:
    """Zwei Kalender im Speicher."""

    def __init__(self) -> None:
        self.d: dict[str, list[str]] = {}
        self.n = 0
        self.log: list[tuple[str, str]] = []
        self.code = 0

    def leg(self, pfad: str, text: str) -> None:
        self.n += 1
        self.d[pfad] = [f'"{self.n}"', text]

    async def __call__(self, r: web.Request) -> web.Response:
        p, m, k = r.path, r.method, await r.text()
        self.log.append((m, p))
        if self.code or r.headers.get("Authorization") != "Basic " + "YTpi":
            return web.Response(status=self.code or 401)

        def ant(x: str) -> web.Response:
            return web.Response(status=207, text=ANT.format(x), content_type="application/xml")

        if m == "PROPFIND" and p == "/":
            return ant("<response><href>/</href><propstat><prop><current-user-principal><href>/p/</href></current-user-principal></prop></propstat></response>")
        if m == "PROPFIND" and p == "/p/":
            return ant("<response><href>/p/</href><propstat><prop><c:calendar-home-set><href>/h/</href></c:calendar-home-set></prop></propstat></response>")
        if m == "PROPFIND" and p == "/h/":
            return ant("".join(f'<response><href>/h/{i}/</href><propstat><prop><displayname>{n}</displayname><resourcetype><collection/>{t}</resourcetype><c:supported-calendar-component-set><c:comp name="{a}"/></c:supported-calendar-component-set></prop></propstat></response>' for i, n, t, a in (("", "Ordner", "", "VEVENT"), ("a", "Familie &amp; Co", "<c:calendar/>", "VEVENT"), ("b", "Arbeit", "<c:calendar/>", "VEVENT"), ("c", "Erinnerungen", "<c:calendar/>", "VTODO"))))
        if m == "REPORT":
            return ant("".join(f"<response><href>{q}</href><propstat><prop><getetag>{e.replace(chr(34), '&quot;')}</getetag><c:calendar-data><![CDATA[{t}]]></c:calendar-data></prop></propstat></response>" for q, (e, t) in self.d.items() if q.startswith(p)))
        if m == "PROPFIND":
            return ant(f"<response><href>{p}</href><propstat><prop><getetag>{self.d[p][0]}</getetag></prop></propstat></response>") if p in self.d else web.Response(status=404)
        da, wenn = self.d.get(p), r.headers.get("If-Match")
        if (r.headers.get("If-None-Match") == "*" and da) or (wenn and (not da or da[0] != wenn)):
            return web.Response(status=412)
        if m == "PUT":
            assert r.headers["Content-Type"].startswith("text/calendar")
            self.leg(p, k)
            return web.Response(status=201)
        self.d.pop(p, None)
        return web.Response(status=204)


@pytest.fixture
async def srv(aiohttp_server, socket_enabled):
    s = Server()
    app = web.Application()
    app.router.add_route("*", "/{x:.*}", s)
    s.server = await aiohttp_server(app)
    s.cfg = {"benutzer": "a", "passwort": "b", "start": str(s.server.make_url("/")), "lesen": ["Familie & Co"], "schreiben": "Familie & Co"}
    return s


def termin(**k):
    return {"title": "Arzt", "date": plus(heute(), 3), "time": "09:00", "end": "", "until": "", "who": [], "place": "", "repeat": "", "every": 1, "stop": "", "skip": [], **k}


async def test_abgleich(hass, brain, srv):
    """Anlegen, ändern, löschen; Apple gewinnt; Fremdes bleibt unberührt."""
    s = brain.speicher
    fremd = "BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nUID:f\r\nSUMMARY:Fremd\\, mit Komma\r\nDTSTART;TZID=Europe/Berlin:" + plus(heute(), 2).replace("-", "") + "T101500\r\nDURATION:PT45M\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"
    srv.leg("/h/a/fremd.ics", fremd)
    s.setze("termine", "eins", termin())
    s.setze("termine", "zwei", termin(title="Geburtstag; lang " + "ü" * 60, date=plus(heute(), 5), time="", repeat="jahr"))
    s.setze("termine", "alt", termin(date=plus(heute(), -9)))
    r = await abgleichen(hass, s, srv.cfg)
    assert (r["neu"], r["geaendert"], r["geloescht"]) == (2, 0, 0), r
    assert "/h/a/familienbrain-alt.ics" not in srv.d
    t = srv.d["/h/a/familienbrain-zwei.ics"][1]
    assert "RRULE:FREQ=YEARLY" in t and all(len(z.encode()) <= 75 for z in t.split("\r\n")) and "Geburtstag\\;" in t
    k = s.alle("kalender")
    assert len(k) == 1 and [x["t"] for x in k[0]["items"]] == ["Fremd, mit Komma"] and k[0]["items"][0]["e"] == "11:00"
    # Ohne Änderung schreibt ein zweiter Lauf nichts
    srv.log.clear()
    r = await abgleichen(hass, s, srv.cfg)
    assert (r["neu"], r["geaendert"]) == (0, 0) and not [x for x in srv.log if x[0] in ("PUT", "DELETE")]
    # Änderung in der App
    s.aendere("termine", "eins", {"time": "10:00"})
    assert (await abgleichen(hass, s, srv.cfg))["geaendert"] == 1 and "T100000" in srv.d["/h/a/familienbrain-eins.ics"][1]
    # In Apple verschoben: Apple gewinnt, beide Fassungen sind zu sehen, der Hinweis kommt nur einmal
    srv.leg("/h/a/familienbrain-eins.ics", srv.d["/h/a/familienbrain-eins.ics"][1].replace("T100000", "T120000"))
    s.aendere("termine", "eins", {"place": "Neu"})
    r = await abgleichen(hass, s, srv.cfg)
    assert r["geaendert"] == 0 and len(r["hinweise"]) == 1 and "T120000" in srv.d["/h/a/familienbrain-eins.ics"][1]
    assert any(x["t"] == "Arzt" for x in s.alle("kalender")[0]["items"])
    assert not (await abgleichen(hass, s, srv.cfg))["hinweise"]
    # In der App gelöscht
    s.loesche("termine", "zwei")
    assert (await abgleichen(hass, s, srv.cfg))["geloescht"] == 1 and "/h/a/familienbrain-zwei.ics" not in srv.d
    assert "/h/a/fremd.ics" in srv.d
    # Name, Person und Ausblenden bleiben erhalten
    i = s.alle("kalender")[0]["id"]
    s.aendere("kalender", i, {"name": "Unserer", "who": ["X"], "hidden": True})
    await abgleichen(hass, s, srv.cfg)
    x = s.hole("kalender", i)
    assert (x["name"], x["who"], x["hidden"]) == ("Unserer", ["X"], True)


async def test_schutz(hass, brain, srv):
    """Kein Massenlöschen, abgelehnte Anmeldung, verlorener Stand."""
    s = brain.speicher
    for n in range(6):
        s.setze("termine", f"t{n}", termin(title=f"T{n}"))
    await abgleichen(hass, s, srv.cfg)
    stand = s.einstellung("apple_sync")
    s.loesche("settings", "apple_sync")
    # Stand verloren: vorhandene eigene Dateien werden übernommen statt verdoppelt
    assert (await abgleichen(hass, s, srv.cfg))["neu"] == 6 and len(srv.d) == 6 and len(s.einstellung("apple_sync")["t"]) == len(stand["t"])
    s.ersetze("termine", {}, True)
    with pytest.raises(KalenderFehler, match="Sicherheit"):
        await abgleichen(hass, s, srv.cfg)
    assert len(srv.d) == 6
    with pytest.raises(KalenderFehler) as e:
        await abgleichen(hass, s, {**srv.cfg, "passwort": "falsch"})
    assert e.value.zugang


async def test_serien(hass, brain):
    """Was geschrieben wird, liest die App mit denselben Tagen wieder."""
    s = brain.speicher
    for n, t in enumerate((termin(date="2026-01-31", repeat="monat"), termin(date="2028-02-29", repeat="jahr", time=""), termin(date="2026-03-02", repeat="woche", every=2, stop="2026-06-01", skip=["2026-03-16"]), termin(date="2026-05-01", time="22:30", end="24:00"), termin(date="2026-07-01", until="2026-07-04", time=""))):
        text = "BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\n" + "\r\n".join(kern("x", t, "Europe/Berlin")) + "\r\nEND:VEVENT\r\nEND:VCALENDAR"
        s.ersetze("termine", {"x": t}, True)
        von, bis = "2026-01-01", "2026-12-31"
        if n == 1:
            von, bis = "2028-01-01", "2030-12-31"
        eigen = sorted({(e["first"], e["title"]) for l in tage(s, von, bis).values() for e in l})
        gelesen = ics(text, von, bis)
        if "BYSETPOS" in text:
            assert gelesen["teil"] == 1  # Apple rechnet das, die eigene Datei wird nie zurückgelesen
            assert re.search(r"BYMONTHDAY=28,.*BYSETPOS=-1", text)
            assert ("2026-02-28" if n == 0 else "2029-02-28") in [e[0] for e in eigen]
        else:
            assert eigen == [(x["d"], x["t"]) for x in gelesen["items"]], text
