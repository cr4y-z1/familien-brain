"""Einrichtung, Daten, Entitäten, Sicherung."""

from datetime import timedelta
import io
import json
from unittest.mock import patch
import zipfile

from homeassistant.util import dt as dt_util

from custom_components.familien_brain import daten
from custom_components.familien_brain.const import DOMAIN
from custom_components.familien_brain.hilfen import heute, montag, plus

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 40


async def test_ws(hass, brain, hass_ws_client):
    """Lesen, schreiben und beobachten über die Verbindung der Seite."""
    c = await hass_ws_client(hass)
    await c.send_json_auto_id({"type": "familien_brain/info"})
    r = await c.receive_json()
    assert r["success"], r
    assert r["result"]["laeden"] and r["result"]["ki"] is None
    await c.send_json_auto_id({"type": "familien_brain/subscribe", "sammlung": "todos"})
    a, b = await c.receive_json(), await c.receive_json()
    assert {a["type"], b["type"]} == {"event", "result"}
    await c.send_json_auto_id({"type": "familien_brain/add", "sammlung": "todos", "daten": {"title": "Test"}})
    l = [await c.receive_json(), await c.receive_json()]
    ev = next(x for x in l if x["type"] == "event")["event"]
    i = next(x for x in l if x["type"] == "result")["result"]["id"]
    assert ev == {"neu": {i: {"title": "Test"}}}
    await c.send_json_auto_id({"type": "familien_brain/update", "sammlung": "todos", "kennung": "fehlt", "daten": {"a": 1}})
    assert (await c.receive_json())["error"]["code"] == "not_found"
    await c.send_json_auto_id({"type": "familien_brain/set", "sammlung": "quatsch", "kennung": "x", "daten": {}})
    assert not (await c.receive_json())["success"]
    await c.send_json_auto_id({"type": "familien_brain/aufgabe", "name": "post"})
    r = await c.receive_json()
    assert r["error"]["code"] == "claude_unavailable" and "Postfach" in r["error"]["message"]
    # Nach geänderten Einstellungen bleibt die offene Seite verbunden
    await hass.config_entries.async_reload(brain.entry.entry_id)
    await hass.async_block_till_done()
    hass.data[DOMAIN].speicher.loesche("todos", i)
    assert (await c.receive_json())["event"] == {"weg": [i]}


async def test_bilder(hass, brain, hass_client, hass_client_no_auth):
    """Fotos hoch und nur mit Schlüssel wieder herunter."""
    c, frei = await hass_client(), await hass_client_no_auth()
    assert (await frei.post("/api/familien_brain/bild", data=PNG)).status == 401
    assert (await c.post("/api/familien_brain/bild", data=b"<svg>")).status == 400
    i = (await (await c.post("/api/familien_brain/bild", data=PNG)).json())["id"]
    assert (await frei.get(f"/api/familien_brain/bild/{i}")).status == 403
    r = await frei.get(f"/api/familien_brain/bild/{i}?t={brain.schluessel}")
    assert r.status == 200 and await r.read() == PNG
    assert (await frei.get(f"/api/familien_brain/bild/..%2F..%2Fsecrets.yaml?t={brain.schluessel}")).status in (400, 404)
    assert (await frei.get("/api/familien_brain/sicherung")).status == 401
    r = await c.get("/api/familien_brain/sicherung")
    z = zipfile.ZipFile(io.BytesIO(await r.read()))
    assert f"bilder/{i}" in z.namelist() and json.loads(z.read("daten.json"))["format"] == 1


async def test_entitaeten(hass, brain):
    """Listen, Kalender und Sensoren."""
    s, t = brain.speicher, heute()
    s.setze("todos", "a", {"title": "Müll", "who": "", "due": t, "day": 31, "repeat": "monat", "every": 1, "done": False, "at": 1})
    s.setze("extras", "b", {"name": "Milch", "qty": "2", "section": "Kühlregal", "done": False, "woche": montag(), "at": 1})
    s.setze("recipes", "r", {"title": "Nudeln", "minutes": 20})
    s.setze("plan", t, {"recipeId": "r"})
    s.setze("termine", "t", {"title": "Fest", "date": plus(t, 1), "until": plus(t, 3), "time": "10:00", "end": "12:00", "who": ["Test"], "repeat": ""})
    await hass.async_block_till_done()
    ids = {e.unique_id.removeprefix(DOMAIN + "_"): e.entity_id for e in __import__("homeassistant.helpers.entity_registry", fromlist=["x"]).async_get(hass).entities.values()}
    assert len(hass.states.async_entity_ids()) >= 12
    essen = next(x for x in hass.states.async_all("sensor") if x.state == "Nudeln")
    assert essen.attributes["minuten"] == 20
    todos = next(x.entity_id for x in hass.states.async_all("todo") if "to_dos" in x.entity_id)
    await hass.services.async_call("todo", "update_item", {"item": "Müll", "status": "completed"}, target={"entity_id": todos}, blocking=True)
    x = s.hole("todos", "a")
    assert not x["done"] and x["due"] > t and x["lastDone"] == t
    kal = hass.states.async_entity_ids("calendar")[0]
    n = dt_util.now()
    r = await hass.services.async_call("calendar", "get_events", {"start_date_time": n, "end_date_time": n + timedelta(days=9)}, target={"entity_id": kal}, blocking=True, return_response=True)
    ev = [e for e in r[kal]["events"] if e["summary"] == "Fest"]
    assert len(ev) == 1 and ev[0]["start"][:10] == plus(t, 1) and ev[0]["end"][:16] == plus(t, 3) + "T12:00"
    await hass.services.async_call("calendar", "create_event", {"summary": "Neu", "start_date": plus(t, 5), "end_date": plus(t, 6)}, target={"entity_id": kal}, blocking=True)
    assert any(x["title"] == "Neu" and x["date"] == plus(t, 5) and not x["until"] for x in s.alle("termine"))
    assert ids


async def test_sicherung(hass, brain, tmp_path):
    """Sicherung einlesen über die Einstellungen."""
    p = tmp_path / "a.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("daten.json", json.dumps({"format": 1, "sammlungen": {"todos": {"x": {"title": "Alt"}}, "boese": {"a": {}}}, "laeden": [{"id": "edeka_l", "name": "EDEKA Test", "kette": "edeka"}]}))
        z.writestr("bilder/abcdefgh", PNG)
        z.writestr("bilder/../../weg", PNG)
    f = await hass.config_entries.options.async_init(brain.entry.entry_id)
    for s in ("daten", "einlesen"):
        f = await hass.config_entries.options.async_configure(f["flow_id"], {"next_step_id": s})
    with patch("custom_components.familien_brain.config_flow.process_uploaded_file") as m:
        m.return_value.__enter__.return_value = p
        f = await hass.config_entries.options.async_configure(f["flow_id"], {"datei": "0" * 32, "leeren": True})
    assert f["step_id"] == "eingelesen", f
    assert f["description_placeholders"]["fotos"] == "1"
    f = await hass.config_entries.options.async_configure(f["flow_id"], {})
    await hass.async_block_till_done()
    b = hass.data[DOMAIN]
    assert b.speicher.hole("todos", "x")["title"] == "Alt" and b.info()["laeden"][0]["id"] == "edeka_l"
    assert await b.speicher.bild_lesen("abcdefgh") == PNG
    leer = tmp_path / "b.zip"
    leer.write_bytes(b"nix")
    try:
        daten.lies(leer)
    except daten.DatenFehler:
        pass
    else:
        raise AssertionError


async def test_menue(hass, brain):
    """Jede Seite der Einstellungen öffnet sich, Zeiten werden geprüft."""
    for wege in (["ki"], ["kalender"], ["post"], ["bericht"], ["zeiten"], ["laeden", "laden_neu"], ["laeden", "laden_weg"], ["daten", "sichern"]):
        f = await hass.config_entries.options.async_init(brain.entry.entry_id)
        for w in wege:
            f = await hass.config_entries.options.async_configure(f["flow_id"], {"next_step_id": w})
        assert f["type"] == "form" and f["step_id"] == wege[-1], f
        if wege == ["zeiten"]:
            f = await hass.config_entries.options.async_configure(f["flow_id"], {"post": "25:00"})
            assert f["errors"] == {"post": "zeit"}
            f = await hass.config_entries.options.async_configure(f["flow_id"], {"post": "6:00", "angebote_tage": ["6"]})
            assert f["type"] == "create_entry"
            await hass.async_block_till_done()
            assert brain.entry.options["zeiten"]["bericht"] == ""
        elif wege[-1] == "laden_neu":
            f = await hass.config_entries.options.async_configure(f["flow_id"], {"kette": "kaufland", "filiale": "12"})
            assert f["errors"] == {"filiale": "filiale"}
            f = await hass.config_entries.options.async_configure(f["flow_id"], {"kette": "kaufland", "filiale": "DE1234"})
            await hass.async_block_till_done()
            assert [l.get("filiale") for l in brain.entry.options["laeden"] if l["kette"] == "kaufland"] == ["DE1234"]
