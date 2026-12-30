"""Einrichtung und Einstellungen über die Oberfläche."""

from datetime import datetime, timedelta
import socketserver
import threading
import time

import pytest

from custom_components.familien_brain import post
from custom_components.familien_brain.const import DOMAIN

from .test_kalender import srv  # noqa: F401
from .test_ki import dienst  # noqa: F401

MAIL = b"From: Kita <k@example.org>\r\nSubject: =?utf-8?q?Gr=C3=BC=C3=9Fe?=\r\nMessage-ID: <1@x>\r\nContent-Type: text/plain; charset=utf-8\r\n\r\nHallo\r\n"


class Imap(socketserver.StreamRequestHandler):
    """Das Nötigste eines Mailservers."""

    log: list[str] = []

    def handle(self):
        w = self.wfile.write
        w(b"* OK da\r\n")
        while z := self.rfile.readline():
            t, b = z.decode().strip().split(" ", 1)
            self.log.append(b)
            o = b.upper()
            if o.startswith("CAPABILITY"):
                w(b"* CAPABILITY IMAP4rev1\r\n")
            elif o.startswith("LOGIN") and "falsch" in b:
                w(f"{t} NO [AUTHENTICATIONFAILED] nein\r\n".encode())
                continue
            elif o.startswith("EXAMINE"):
                if "Fehlt" in b:
                    w(f"{t} NO gibt es nicht\r\n".encode())
                    continue
                w(b"* 2 EXISTS\r\n* OK [READ-ONLY]\r\n")
            elif o.startswith("UID SEARCH"):
                w(b"* SEARCH 4 5\r\n")
            elif "INTERNALDATE" in o:
                d = datetime.now() - timedelta(hours=1 if "FETCH 5" in o else 30)
                w(f'* 1 FETCH (UID 5 INTERNALDATE "{d.day:02d}-{d.strftime("%b-%Y %H:%M:%S")} {time.strftime("%z")}")\r\n'.encode())
            elif "BODY.PEEK" in o:
                w(b"* 1 FETCH (UID 5 BODY[]<0> {%d}\r\n%s)\r\n" % (len(MAIL), MAIL))
            w(f"{t} OK gut\r\n".encode())
            if o.startswith("LOGOUT"):
                return


@pytest.fixture
def imap(socket_enabled):
    s = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Imap)
    s.daemon_threads = True
    s.block_on_close = False
    t = threading.Thread(target=s.serve_forever)
    t.start()
    Imap.log.clear()
    yield {"server": "127.0.0.1", "port": s.server_address[1], "benutzer": "a", "passwort": "b", "ssl": False}
    s.shutdown()
    s.server_close()
    t.join()


def test_imap(imap):
    """Nur neue Mails, nur lesend."""
    l = post.hole(imap, int((time.time() - 7200) * 1000))
    assert len(l) == 1 and l[0]["subject"] == "Grüße" and l[0]["from"] == "Kita <k@example.org>" and l[0]["body"] == "Hallo"
    assert not [x for x in Imap.log if x.upper().split()[0] in ("SELECT", "STORE", "EXPUNGE") or "BODY[" in x.upper()]
    with pytest.raises(post.PostFehler) as e:
        post.pruefe({**imap, "passwort": "falsch"})
    assert e.value.zugang
    with pytest.raises(post.PostFehler, match="Fehlt"):
        post.pruefe({**imap, "ordner": "Fehlt"})


async def test_einrichten(hass, dienst):  # noqa: F811
    """Mit und ohne KI."""
    flow = hass.config_entries.flow
    r = await flow.async_init(DOMAIN, context={"source": "user"})
    r = await flow.async_configure(r["flow_id"], {"anbieter": "claude"})
    assert r["errors"] == {"base": "schluessel_fehlt"}
    r = await flow.async_configure(r["flow_id"], {"anbieter": "ohne"})
    assert r["type"] == "create_entry" and r["options"] == {}
    await hass.async_block_till_done()
    assert (await flow.async_init(DOMAIN, context={"source": "user"}))["type"] == "abort"


@pytest.mark.parametrize("brain", [{"ki": {"anbieter": "claude", "schluessel": "alt", "modell": "claude-x", "aufwand": "low"}}], indirect=True)
async def test_einstellungen(hass, brain, dienst, srv, imap):  # noqa: F811
    """KI, Kalender und Postfach ändern; gespeicherte Passwörter erscheinen nie im Formular."""
    fl, e = hass.config_entries.options, brain.entry

    async def seite(*weg):
        r = await fl.async_init(e.entry_id)
        for w in weg:
            r = await fl.async_configure(r["flow_id"], {"next_step_id": w})
        return r

    hass.config_entries.async_update_entry(e, options={"ki": {**e.options["ki"], "adresse": dienst.url}, "post": {**imap}, "kalender": {**srv.cfg}})
    await hass.async_block_till_done()
    dienst.modelle = {"data": [{"id": "claude-x", "type": "model", "display_name": "Claude X", "created_at": "2026-01-01T00:00:00Z"}], "has_more": False, "first_id": "a", "last_id": "a"}
    r = await seite("ki")
    assert "alt" not in [str(k.default() if callable(k.default) else "") for k in r["data_schema"].schema]
    r = await fl.async_configure(r["flow_id"], {"anbieter": "claude"})
    assert r["step_id"] == "modell"
    r = await fl.async_configure(r["flow_id"], {"modell": "claude-x", "aufwand": "high"})
    assert r["data"]["ki"]["aufwand"] == "high" and r["data"]["ki"]["schluessel"] == "alt"
    await hass.async_block_till_done()
    r = await seite("kalender")
    r = await fl.async_configure(r["flow_id"], {"benutzer": "a", "start": srv.cfg["start"]})
    assert r["step_id"] == "kalender_wahl", r["errors"]
    r = await fl.async_configure(r["flow_id"], {"lesen": ["Arbeit"], "schreiben": "ohne"})
    assert r["data"]["kalender"]["lesen"] == ["Arbeit"] and r["data"]["kalender"]["schreiben"] == ""
    await hass.async_block_till_done()
    assert hass.data[DOMAIN].speicher.einstellung("kalender") == {"schreib": "", "apple": True, "ha": [], "neu": ""}
    r = await seite("post")
    r = await fl.async_configure(r["flow_id"], {"server": imap["server"], "port": imap["port"], "benutzer": "a", "passwort": "falsch"})
    assert r["errors"] == {"base": "invalid_auth"}
    r = await fl.async_configure(r["flow_id"], {"server": imap["server"], "port": imap["port"], "benutzer": "a", "ordner": "Fehlt"})
    assert r["errors"] == {"base": "ordner_fehlt"}
    r = await fl.async_configure(r["flow_id"], {"server": imap["server"], "port": imap["port"], "benutzer": "a", "ordner": "INBOX"})
    assert r["type"] == "create_entry"
    await hass.async_block_till_done()
    r = await seite("post")
    r = await fl.async_configure(r["flow_id"], {"port": 993, "trennen": True})
    assert "post" not in r["data"]
    await hass.async_block_till_done()
    r = await seite("zeiten")
    r = await fl.async_configure(r["flow_id"], {"bericht": "25:00"})
    assert r["errors"] == {"bericht": "zeit"}
    r = await seite("laeden", "laden_neu")
    r = await fl.async_configure(r["flow_id"], {"kette": "kaufland", "filiale": "DE1"})
    assert [x for x in r["data"]["laeden"] if x["id"] == "kaufland"][0]["filiale"] == "DE1"
    await hass.async_block_till_done()
