"""Abruf für Rudi und Willi aus einem nachgestellten GitHub."""

import hashlib
import json

from aiohttp import web
import pytest

from custom_components.familien_brain.const import DOMAIN
from custom_components.familien_brain.github import lies_repo
from custom_components.familien_brain.hilfen import AufgabeFehler, heute, plus
from homeassistant.helpers import issue_registry as ir

JPG = b"\xff\xd8\xff" + b"0" * 60
REPO = "/repos/familie/daten"


class Git:
    """Ein privates Repository mit einem Schlüssel."""

    def __init__(self):
        self.dateien, self.rufe, self.lage = {}, [], 0

    async def antwort(self, r):
        self.rufe.append(r.path)
        if self.lage:
            return web.Response(status=self.lage, headers={"X-RateLimit-Remaining": "0" if self.lage == 403 else "9"})
        if r.headers.get("Authorization") != "Bearer richtig":
            return web.Response(status=401 if r.headers.get("Authorization") else 404)
        p = r.path.removeprefix(REPO)
        if p == r.path:
            return web.Response(status=404)
        if p == "":
            return web.json_response({"full_name": "familie/daten"})
        if p == "/commits/HEAD":
            return web.Response(text="c0ffee") if self.dateien else web.Response(status=409)
        assert r.query["ref"] == "c0ffee"
        p = p.removeprefix("/contents/")
        if p in self.dateien:
            assert "raw" in r.headers["Accept"]
            return web.Response(body=self.dateien[p])
        l = [{"type": "file", "path": k, "sha": hashlib.sha1(v).hexdigest()} for k, v in self.dateien.items() if k.startswith(p + "/")]
        return web.json_response(l) if l else web.Response(status=404)

    def json(self, name, d):
        self.dateien[name] = json.dumps({"format": 1, "stand": heute() + "T04:10:00+01:00", **d}).encode()


@pytest.fixture
async def git(hass, brain, aiohttp_server, socket_enabled):
    """Familien Brain mit eingetragenem Repository; der erste Abruf läuft ins Leere."""
    g = Git()
    app = web.Application()
    app.router.add_get("/{x:.*}", g.antwort)
    g.server = await aiohttp_server(app)
    g.optionen = {"repo": "familie/daten", "schluessel": "richtig", "adresse": str(g.server.make_url("")).rstrip("/")}
    hass.config_entries.async_update_entry(brain.entry, options={"github": g.optionen})
    await hass.async_block_till_done(wait_background_tasks=True)
    g.b = hass.data[DOMAIN]
    return g


def angebote(**mehr):
    """Zwei Läden, drei Dokumente, dazu Unsinn."""
    w = {"von": heute(), "bis": plus(heute(), 5), "stand": heute(), "umfang": "ganz", "quelle": "https://www.example.org/", "hinweis": ""}
    return {
        "laeden": [{"id": "penny", "name": "Penny", "kette": "penny"}, {"id": "edeka_m", "name": "EDEKA Mitte", "kette": "edeka"}, {"id": "edeka", "name": "EDEKA Nord", "kette": "edeka"}, {"id": "Böse/..", "name": "x"}, 7],
        "angebote": {
            "penny": {**w, "items": [{"n": "Butter", "m": "250 g", "p": 1.99, "a": 1.79, "u": "https://www.example.org/b", "f": 0, "boese": 1}, {"n": "Ohne Preis"}, "x", {"n": "Link", "p": 1, "u": "javascript:alert(1)", "bis": "irgendwann"}], "bogen": {"datei": "bilder/penny.jpg", "sp": 15, "ze": 1}, "coupons": [{"n": "Windeln", "v": "20 %", "k": ["windeln"]}, {}]},
            "prospekt_edeka_m_2027-01-04": {**w, "items": [{"n": "Käse", "p": 2}], "bogen": {"datei": "../../geheim", "sp": 1, "ze": 1}},
            "foto_edeka": {**w, "items": [{"n": "Brot", "p": 2}]}, "fremd": w, "foto_fremd": w, "edeka": 3,
        },
        **mehr,
    }


async def test_angebote(hass, brain, git):
    """Die Datei ersetzt den Stand, der Fotobogen kommt nur einmal, ein kaputter Abruf ändert nichts."""
    b, s = git.b, git.b.speicher
    assert b.speicher.einstellung("angebote_import")["fehler"]
    s.setze("angebote", "aldi", {"items": []})
    s.setze("settings", "angebote", {"haupt": "edeka_m"})
    git.json("angebote.json", angebote())
    git.dateien["bilder/penny.jpg"] = JPG
    r = await b.aufgaben.starte("angebote")
    assert r["angebote"] == 4 and "aus 3 Läden" in r["text"]
    assert set(s.daten["angebote"]) == {"penny", "prospekt_edeka_m_2027-01-04", "foto_edeka"}
    p = s.hole("angebote", "penny")
    assert p["items"] == [{"n": "Butter", "m": "250 g", "p": 1.99, "a": 1.79, "u": "https://www.example.org/b", "f": 0}, {"n": "Link", "m": "", "p": 1, "a": None}]
    assert [c["n"] for c in p["coupons"]] == ["Windeln"] and await s.bild_lesen(p["bogen"]["id"]) == JPG
    assert "bogen" not in s.hole("angebote", "prospekt_edeka_m_2027-01-04")
    l = b.info()["laeden"]
    assert [(x["id"], x["kurz"], x["app"]) for x in l] == [("penny", "Penny", "Penny-App"), ("edeka_m", "EDEKA Mitte", "EDEKA-App"), ("edeka", "EDEKA Nord", "EDEKA-App")]
    assert s.einstellung("angebote") == {"haupt": "edeka_m"} and s.einstellung("angebote_import")["fehler"] == ""
    # Zweiter Abruf: nichts neu, also kein Bild und keine Änderung
    git.rufe.clear()
    await b.aufgaben.starte("angebote")
    assert s.hole("angebote", "penny") == p and not [u for u in git.rufe if u.endswith(".jpg")]
    for kaputt in (b"{", b"[]", b'{"format":2}', b'{"format":1,"laeden":[],"angebote":{}}', b'{"format":1,"laeden":{"a":1},"angebote":[1]}'):
        git.dateien["angebote.json"] = kaputt
        with pytest.raises(AufgabeFehler):
            await b.aufgaben.starte("angebote")
        assert len(s.daten["angebote"]) == 3 and s.einstellung("angebote_import")["fehler"] and len(b.laeden()) == 3
    # Fehlt nur der Bogen, kommen die Angebote ohne Fotos
    git.json("angebote.json", angebote())
    del git.dateien["bilder/penny.jpg"]
    await b.aufgaben.starte("angebote")
    assert "bogen" not in s.hole("angebote", "penny") and len(s.hole("angebote", "penny")["items"]) == 2


async def test_zu_gross(hass, brain, git):
    """Ein übergroßer Laden wird gekürzt, nicht verworfen."""
    d = angebote()
    d["angebote"]["penny"]["items"] = [{"n": "ä" * 140, "p": 1, "u": "https://e.org/" + "x" * 380} for _ in range(1600)]
    git.json("angebote.json", d)
    await git.b.aufgaben.starte("angebote")
    p = git.b.speicher.hole("angebote", "penny")
    assert 900 < len(p["items"]) < 1500 and p["umfang"] == "teil"


async def test_ausfluege(hass, brain, git):
    """Neues kommt dazu, Eingetragenes bleibt, Unberührtes verschwindet mit der Datei."""
    b, s = git.b, git.b.speicher

    def x(i, t, **m):
        return {"id": i, "title": t, "url": "https://example.org/" + i, "pic": "tiere", "fahrt": 20, **m}

    s.setze("outings", "zufall", {"title": "Alter Fund", "by": "willi", "stand": "gemerkt", "plan": "", "log": [], "fahrt": 5})
    s.setze("outings", "eigen", {"title": "Oma besuchen", "by": "familie", "stand": "gemerkt"})
    git.json("ausfluege.json", {"ideen": [x("zoo", "Zoo"), x("w_bad", "Bad"), x("alt", "Alter Fund"), x("oma", "Oma besuchen"), x("vorbei", "Fest", ende=plus(heute(), -1)), {"id": "ohne", "title": "Ohne Quelle"}, {"id": "../x", "title": "Böse", "url": "https://example.org"}, 5]})
    r = await b.aufgaben.starte("ausfluege")
    assert r["neu"] == ["Zoo", "Bad"] and set(s.daten["outings"]) == {"zufall", "eigen", "w_zoo", "w_bad"}
    assert s.hole("outings", "zufall")["fahrt"] == 20 and s.hole("outings", "zufall")["stand"] == "gemerkt" and s.hole("outings", "eigen") == {"title": "Oma besuchen", "by": "familie", "stand": "gemerkt", "id": "eigen"}
    s.aendere("outings", "w_zoo", {"stand": "weg", "log": [{"date": heute(), "r": "nie"}]})
    git.json("ausfluege.json", {"ideen": [x("zoo", "Zoo am See", stand="", plan=heute())]})
    r = await b.aufgaben.starte("ausfluege")
    z = s.hole("outings", "w_zoo")
    assert r["neu"] == [] and z["title"] == "Zoo am See" and z["stand"] == "weg" and z["log"] and z["plan"] == ""
    assert set(s.daten["outings"]) == {"zufall", "eigen", "w_zoo"}
    git.json("ausfluege.json", {"ideen": []})
    with pytest.raises(AufgabeFehler):
        await b.aufgaben.starte("ausfluege")
    assert len(s.daten["outings"]) == 3


async def test_abruf(hass, brain, git):
    """Fehlt eine Datei, kommt die andere trotzdem; ein abgelehnter Schlüssel wird gemeldet und wieder zurückgenommen."""
    b = git.b
    git.json("angebote.json", angebote())
    r = await b.aufgaben.starte("abruf")
    assert "Rudi hat 4" in r["text"] and "ausfluege.json" in r["text"]
    for lage, wort in ((401, "Zugangsschlüssel"), (403, "Stunde"), (500, "500")):
        git.lage = lage
        with pytest.raises(AufgabeFehler, match=wort):
            await b.aufgaben.starte("abruf")
        assert bool(ir.async_get(hass).async_get_issue(DOMAIN, "zugang_github")) is True
    git.lage = 0
    await b.aufgaben.starte("abruf")
    assert not ir.async_get(hass).async_get_issue(DOMAIN, "zugang_github")
    # Ein Auftrag an Rudi läuft denselben Weg, auch wenn er scheitert, kommen die anderen dran
    s = b.speicher
    s.setze("requests", "p", {"to": "angebote", "kind": "pruefen", "text": "Prüfen", "status": "offen", "at": 1})
    s.setze("requests", "w", {"to": "ausfluege", "kind": "auftrag", "text": "Such neue Ideen", "status": "offen", "at": 2})
    from custom_components.familien_brain import runde

    await runde.auftraege(b)
    assert s.hole("requests", "p")["status"] == "erledigt" and s.hole("requests", "w")["status"] == "fehler"


async def test_einstellungen(hass, brain, git):
    """Repository und Schlüssel werden geprüft, der Schlüssel nie gezeigt."""
    fl = hass.config_entries.options

    async def seite(x):
        r = await fl.async_init(brain.entry.entry_id)
        r = await fl.async_configure(r["flow_id"], {"next_step_id": "github"})
        assert "richtig" not in str([(k, k.default, k.description) for k in r["data_schema"].schema])
        return await fl.async_configure(r["flow_id"], x)

    assert (await seite({"repo": "quatsch"}))["errors"] == {"repo": "repo"}
    assert (await seite({"repo": "familie/daten", "schluessel": "falsch"}))["errors"] == {"base": "invalid_auth"}
    assert (await seite({"repo": "familie/anderes"}))["errors"] == {"base": "repo_fehlt"}
    r = await seite({"repo": "https://github.com/familie/daten.git"})
    assert r["type"] == "create_entry" and r["data"]["github"] == git.optionen
    await hass.async_block_till_done(wait_background_tasks=True)
    from custom_components.familien_brain.diagnostics import async_get_config_entry_diagnostics

    assert "richtig" not in str(await async_get_config_entry_diagnostics(hass, brain.entry))
    r = await seite({"trennen": True})
    assert "github" not in r["data"]
    await hass.async_block_till_done()
    with pytest.raises(AufgabeFehler, match="Repository"):
        hass.data[DOMAIN].aufgaben.starte("abruf")


def test_repo():
    """Schreibweisen für das Repository."""
    for a, b in {"a/b": "a/b", " https://github.com/a/b.c/ ": "a/b.c", "github.com/a/b.git": "a/b", "a": "", "a/b/c": "", "a/..": "", "https://example.org/a/b": "", None: ""}.items():
        assert lies_repo(a) == b, a
