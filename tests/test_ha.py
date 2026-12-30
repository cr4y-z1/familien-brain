"""Kalender und To-do-Listen, die Home Assistant schon kennt."""

from datetime import datetime, timedelta

import pytest

from custom_components.familien_brain.const import DOMAIN
from custom_components.familien_brain.eintraege import termin, todo
from custom_components.familien_brain.ha_kalender import eintrag
from custom_components.familien_brain.hilfen import heute, plus
from homeassistant.components.calendar import CalendarEvent
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed, async_mock_service

L, K = "todo.haus", "calendar.familie"


@pytest.fixture
async def ha(hass, tmp_path):
    """Eine lokale Liste und ein lokaler Kalender, beide schreiben eigene Dateien."""
    (tmp_path / ".storage").mkdir()
    hass.config.config_dir = str(tmp_path)
    await hass.config.async_set_time_zone("Europe/Berlin")
    for d, x in (("local_todo", {"todo_list_name": "Haus", "storage_key": "haus"}), ("local_calendar", {"calendar_name": "Familie", "storage_key": "familie", "import": "create_empty"})):
        e = MockConfigEntry(domain=d, title="x", data=x)
        e.add_to_hass(hass)
        assert await hass.config_entries.async_setup(e.entry_id)
    await hass.async_block_till_done()


async def start(hass, **o):
    e = MockConfigEntry(domain=DOMAIN, title="Familien Brain", options=o)
    e.add_to_hass(hass)
    assert await hass.config_entries.async_setup(e.entry_id)
    await weiter(hass)
    return hass.data[DOMAIN]


async def weiter(hass):
    """Sammelzeiten ablaufen lassen, bis Ruhe ist."""
    for i in range(1, 4):
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=20 * i))
        await hass.async_block_till_done(wait_background_tasks=True)


async def liste(hass):
    r = await hass.services.async_call("todo", "get_items", {}, target={"entity_id": L}, blocking=True, return_response=True)
    return {x["summary"]: x for x in r[L]["items"]}


async def ruf(hass, dienst, **d):
    await hass.services.async_call("todo", dienst, d, target={"entity_id": L}, blocking=True)


async def test_listen(hass, ha):
    """Anlegen, ändern, abhaken und löschen von beiden Seiten."""
    await ruf(hass, "add_item", item="Müll", due_date=plus(heute(), 1), description="gelb")
    await ruf(hass, "add_item", item="Alt")
    await ruf(hass, "update_item", item="Alt", status="completed")
    b = await start(hass, todo_listen={"listen": [L], "neu": L})
    s = b.speicher
    assert s.einstellung("todo_listen") == {"listen": [{"id": L, "name": "Haus", "neu": True}], "neu": L}
    (m,) = s.alle("todos")
    assert (m["title"], m["due"], m["notiz"], m["liste"], m["done"]) == ("Müll", plus(heute(), 1), "gelb", L, False)

    # App nach Home Assistant
    i = todo(s, "Reifen", plus(heute(), 3)).split("/")[1]
    s.aendere("todos", m["id"], {"title": "Gelbe Tonne", "due": "", "who": "Mia"})
    await weiter(hass)
    h = await liste(hass)
    assert set(h) == {"Gelbe Tonne", "Alt", "Reifen"} and h["Reifen"]["due"] == plus(heute(), 3)
    assert "due" not in h["Gelbe Tonne"] and h["Gelbe Tonne"]["description"] == "gelb"
    assert len(s.alle("todos")) == 2
    s.aendere("todos", i, {"done": True})
    await weiter(hass)
    assert (await liste(hass))["Reifen"]["status"] == "completed"

    # Home Assistant zur App; wer bleibt erhalten
    await ruf(hass, "update_item", item="Gelbe Tonne", rename="Tonne raus", status="completed")
    await weiter(hass)
    m = s.hole("todos", m["id"])
    assert (m["title"], m["done"], m["who"]) == ("Tonne raus", True, "Mia") and m["doneAt"]

    # Löschen in beide Richtungen, danach Rückgängig in der App
    d = s.hole("todos", i)
    s.loesche("todos", i)
    await ruf(hass, "remove_item", item="Tonne raus")
    await weiter(hass)
    assert set(await liste(hass)) == {"Alt"} and not s.alle("todos")
    s.setze("todos", i, d)
    await weiter(hass)
    assert (await liste(hass))["Reifen"]["status"] == "completed" and len(s.alle("todos")) == 1


async def test_wiederholung_und_abwahl(hass, ha):
    """Wiederkehrendes rückt weiter; ohne Auswahl bleibt Home Assistant unberührt."""
    b = await start(hass, todo_listen={"listen": [L], "neu": ""})
    s = b.speicher
    i = todo(s, "Blumen", heute(), liste=L, repeat="woche").split("/")[1]
    todo(s, "Ohne Liste", liste="")
    await weiter(hass)
    assert set(await liste(hass)) == {"Blumen", "Ohne Liste"}
    await ruf(hass, "update_item", item="Blumen", status="completed")
    await weiter(hass)
    x, h = s.hole("todos", i), (await liste(hass))["Blumen"]
    assert not x["done"] and x["due"] == h["due"] == plus(heute(), 7) and h["status"] == "needs_action"

    hass.config_entries.async_update_entry(b.entry, options={"todo_listen": {"listen": [], "neu": ""}})
    await weiter(hass)
    s = hass.data[DOMAIN].speicher
    assert not s.alle("todos") and set(await liste(hass)) == {"Blumen", "Ohne Liste"}
    todo(s, "Wartet")
    hass.config_entries.async_update_entry(b.entry, options={})
    await weiter(hass)
    assert set(await liste(hass)) == {"Blumen", "Ohne Liste", "Wartet"}


async def test_liste_nicht_da(hass, ha):
    """Ist die Liste gerade nicht geladen, wird nichts gelöscht."""
    await ruf(hass, "add_item", item="Müll")
    b = await start(hass, todo_listen={"listen": [L], "neu": L})
    e = hass.config_entries.async_entries("local_todo")[0]
    assert await hass.config_entries.async_unload(e.entry_id)
    b.speicher.aendere("todos", b.speicher.alle("todos")[0]["id"], {"title": "Tonne"})
    await weiter(hass)
    assert len(b.speicher.alle("todos")) == 1
    assert await hass.config_entries.async_setup(e.entry_id)
    await weiter(hass)
    assert set(await liste(hass)) == {"Tonne"}


async def test_kalender(hass, ha):
    """Termine kommen an, Serien aufgelöst, abgewählte Kalender verschwinden."""
    async def neu(**d):
        await hass.services.async_call("calendar", "create_event", d, target={"entity_id": K}, blocking=True)

    t = plus(heute(), 2)
    await neu(summary="Zahnarzt", start_date_time=f"{t} 15:00:00", end_date_time=f"{t} 15:30:00", location="Praxis")
    await neu(summary="Urlaub", start_date=t, end_date=plus(t, 3))
    b = await start(hass, ha_kalender=[K])
    s = b.speicher
    c = s.hole("kalender", "ha_familie")
    assert (c["name"], c["kind"]) == ("Familie", "ha")
    assert [(x["t"], x["d"], x["s"], x["e"], x["x"], x["p"]) for x in c["items"]] == [("Urlaub", t, "", "", plus(t, 2), ""), ("Zahnarzt", t, "15:00", "15:30", "", "Praxis")]
    await neu(summary="Turnen", start_date=t, end_date=plus(t, 1))
    r = await hass.services.async_call(DOMAIN, "aufgabe_starten", {"aufgabe": "kalender"}, blocking=True, return_response=True)
    assert r["nicht_gefunden"] == [] and len(s.hole("kalender", "ha_familie")["items"]) == 3
    hass.config_entries.async_update_entry(b.entry, options={"ha_kalender": {"lesen": [], "neu": ""}})
    await weiter(hass)
    assert not hass.data[DOMAIN].speicher.alle("kalender")


async def lauf(hass):
    """Kalender abgleichen und warten."""
    return await hass.services.async_call(DOMAIN, "aufgabe_starten", {"aufgabe": "kalender"}, blocking=True, return_response=True)


async def test_eintragen(hass, ha):
    """Neues landet im Kalender von Home Assistant, nichts doppelt, nichts bleibt in der App."""
    b = await start(hass)
    s, h = b.speicher, heute()
    assert b.kalender == [K] and b.ziel("calendar") == K and b.ziel("todo") == L

    def drin():
        return sorted((x["t"], x["d"], x["s"], x["e"], x["x"], tuple(x.get("w", []))) for x in s.hole("kalender", "ha_familie")["items"])

    await hass.services.async_call("calendar", "create_event", {"summary": "Schon da", "start_date": plus(h, 3), "end_date": plus(h, 4)}, target={"entity_id": K}, blocking=True)
    termin(s, "Zahnarzt", plus(h, 1), "15:00", who=["Mia", "Ben"])
    await lauf(hass)
    # Kurz lässt sich ein Eintrag noch zurücknehmen
    assert len(s.alle("termine")) == 1 and [x[0] for x in drin()] == ["Schon da"]
    termin(s, "schon da", plus(h, 3))
    termin(s, "Lager", plus(h, 5), until=plus(h, 7))
    termin(s, "Turnen", plus(h, -14), "17:00", "18:00", repeat="woche", stop=plus(h, 28), skip=[plus(h, 7), plus(h, 14)])
    for t in s.alle("termine"):
        s.aendere("termine", t["id"], {"at": t["at"] - 12000})
    s.setze("termine", "alt", {"title": "Vorbei", "date": plus(h, -40), "at": 1})
    await lauf(hass)
    assert [x["id"] for x in s.alle("termine")] == ["alt"]
    ist = drin()
    assert [x[1] for x in ist if x[0] == "Turnen"] == [plus(h, i) for i in (-14, -7, 0, 21, 28)]
    assert [x for x in ist if x[0] != "Turnen"] == [("Lager", plus(h, 5), "", "", plus(h, 7), ()), ("Schon da", plus(h, 3), "", "", "", ()), ("Zahnarzt", plus(h, 1), "15:00", "16:00", "", ("Mia", "Ben"))]
    await lauf(hass)
    assert drin() == ist


async def test_ziel_fehlt(hass, ha):
    """Bei mehreren Kalendern wartet Neues, bis jemand einen wählt."""
    e = MockConfigEntry(domain="local_calendar", data={"calendar_name": "Arbeit", "storage_key": "arbeit", "import": "create_empty"})
    e.add_to_hass(hass)
    assert await hass.config_entries.async_setup(e.entry_id)
    b = await start(hass)
    s = b.speicher
    assert b.ziel("calendar") == "" and len(s.einstellung("kalender")["ha"]) == 2
    i = termin(s, "Fest", plus(heute(), 1)).split("/")[1]
    s.aendere("termine", i, {"at": 1})
    await lauf(hass)
    assert s.hole("termine", i)
    s.aendere("termine", i, {"ziel": "calendar.arbeit"})
    await lauf(hass)
    assert not s.hole("termine", i) and [x["t"] for x in s.hole("kalender", "ha_arbeit")["items"]] == ["Fest"]


async def test_mitternacht(hass):
    """Ende um Mitternacht zählt zum Vortag."""
    await hass.config.async_set_time_zone("Europe/Berlin")
    a = datetime.fromisoformat("2026-07-01T20:00:00+02:00")
    x = eintrag(CalendarEvent(start=a, end=a + timedelta(hours=4), summary="Fest"))
    assert x and (x["d"], x["s"], x["e"], x["x"]) == ("2026-07-01", "20:00", "24:00", "")


async def test_mitteilung(hass):
    """Antippen öffnet die Seite nur auf Wunsch."""
    l = async_mock_service(hass, "notify", "mobile_app_x")
    b = await start(hass, bericht={"ziele": ["mobile_app_x"]})
    assert await b.mitteilen("T", "x") == 1 and "data" not in l[0].data
    hass.config_entries.async_update_entry(b.entry, options={"bericht": {"ziele": ["mobile_app_x"], "oeffnen": True}})
    await weiter(hass)
    await hass.data[DOMAIN].mitteilen("T", "x")
    assert l[1].data["data"]["url"] == "/familien-brain"


async def test_einstellungen(hass, ha):
    """Auswahl über die Oberfläche."""
    b = await start(hass)
    o = hass.config_entries.options
    async def seite(n):
        f = await o.async_init(b.entry.entry_id)
        return await o.async_configure(f["flow_id"], {"next_step_id": n})

    f = await seite("todo_listen")
    f = await o.async_configure(f["flow_id"], {"listen": [L], "neu": "todo.andere"})
    assert f["errors"] == {"neu": "nicht_gewaehlt"}
    f = await o.async_configure(f["flow_id"], {"listen": [L], "neu": L})
    f = await seite("ha_kalender")
    f = await o.async_configure(f["flow_id"], {"lesen": [K], "neu": K})
    assert b.entry.options == {"todo_listen": {"listen": [L], "neu": L}, "ha_kalender": {"lesen": [K], "neu": K}}
    await weiter(hass)


async def test_bearbeiten(hass, ha, hass_ws_client):
    """Bestehende Termine ändern und löschen, einzeln und als Serie."""
    b = await start(hass)
    s, h = b.speicher, heute()
    for d in ({"title": "Zahnarzt", "date": plus(h, 1), "time": "15:00", "who": ["Mia"]}, {"title": "Turnen", "date": plus(h, 2), "time": "17:00", "repeat": "woche", "stop": plus(h, 30), "who": []}):
        s.neu("termine", {"at": 1, **d})
    await lauf(hass)
    c = await hass_ws_client(hass)

    def drin():
        return [(x["t"], x["d"], x["s"]) for x in s.hole("kalender", "ha_familie")["items"]]

    async def tu(t, n=0, umfang="nur", **neu):
        x = [x for x in s.hole("kalender", "ha_familie")["items"] if x["t"] == t][n]
        felder = {"title": x["t"], "date": x["d"], "time": x["s"], "end": x["e"], "until": x["x"], "who": x.get("w", []), "place": x["p"], **neu}
        await c.send_json_auto_id({"type": "familien_brain/termin", "kalender": K, "uid": x["u"], "rid": x.get("r", ""), "umfang": umfang, "tag": x["d"], **({"felder": felder} if neu else {})})
        return await c.receive_json()

    assert (await tu("Zahnarzt", title="Kieferorthopäde", date=plus(h, 3), place="Praxis"))["success"]
    x = next(x for x in s.hole("kalender", "ha_familie")["items"] if x["t"] == "Kieferorthopäde")
    assert (x["d"], x["s"], x["p"], x["w"]) == (plus(h, 3), "15:00", "Praxis", ["Mia"])
    r = await tu("Kieferorthopäde", title="")
    assert not r["success"] and r["error"]["code"] == "termin"
    assert (await tu("Kieferorthopäde"))["success"]
    assert drin() == [("Turnen", plus(h, i), "17:00") for i in (2, 9, 16, 23, 30)]
    assert (await tu("Turnen", 1, title="Turnfest"))["success"]
    assert (await tu("Turnen", 2, "ab", time="18:00", end="19:00"))["success"]
    assert drin() == [("Turnen", plus(h, 2), "17:00"), ("Turnfest", plus(h, 9), "17:00"), ("Turnen", plus(h, 16), "17:00"), ("Turnen", plus(h, 23), "18:00"), ("Turnen", plus(h, 30), "18:00")]
    assert (await tu("Turnen", 0))["success"]
    assert (await tu("Turnen", 1, "ab"))["success"]
    assert drin() == [("Turnfest", plus(h, 9), "17:00"), ("Turnen", plus(h, 16), "17:00")]


async def test_feste_zeiten(hass, ha, monkeypatch):
    """Für Kalender aus Home Assistant gibt es keine festen Zeiten, auch keine gespeicherten; für Apple direkt schon."""
    from custom_components.familien_brain import aufgaben

    alt = {"zeiten": {"kalender": "05:06", "post": ""}, "kalender": {"benutzer": "x", "passwort": "y", "lesen": []}}
    zeiten = []
    monkeypatch.setattr(aufgaben.Aufgaben, "_zur_zeit", lambda self, name, tage: zeiten.append(name) or (lambda _: None))
    b = await start(hass, **alt)
    o = hass.config_entries.options

    async def felder():
        f = await o.async_init(b.entry.entry_id)
        f = await o.async_configure(f["flow_id"], {"next_step_id": "zeiten"})
        return f, [str(k) for k in f["data_schema"].schema]

    f, l = await felder()
    assert "kalender" not in zeiten and "kalender" not in l and "post" in l
    await o.async_configure(f["flow_id"], {"post": "06:00"})
    await weiter(hass)
    assert b.entry.options["zeiten"]["kalender"] == "05:06" and b.entry.options["zeiten"]["post"] == "06:00"
    zeiten.clear()
    hass.config_entries.async_update_entry(b.entry, options={**alt, "ha_kalender": {"lesen": [], "neu": ""}})
    await weiter(hass)
    assert "kalender" in zeiten and "kalender" in (await felder())[1]


async def test_uhrzeit(hass, ha):
    """Fällige Uhrzeiten gehen in beide Richtungen; Listen ohne Uhrzeit überschreiben sie nicht."""
    m = plus(heute(), 1)
    await ruf(hass, "add_item", item="Anruf", due_datetime=f"{m} 14:30:00")
    b = await start(hass)
    s = b.speicher
    (a,) = s.alle("todos")
    assert (a["due"], a["time"], a["day"]) == (m, "14:30", int(m[8:]))
    i = todo(s, "Reifen", m, time="17:00").split("/")[1]
    s.aendere("todos", a["id"], {"time": ""})
    await weiter(hass)
    h = await liste(hass)
    assert h["Anruf"]["due"] == m and dt_util.parse_datetime(h["Reifen"]["due"]) == datetime.fromisoformat(m + "T17:00").replace(tzinfo=dt_util.get_default_time_zone())
    await ruf(hass, "update_item", item="Reifen", due_datetime=f"{m} 18:15:00")
    await weiter(hass)
    assert s.hole("todos", i)["time"] == "18:15"
    s.aendere("todos", i, {"due": "", "time": ""})
    await weiter(hass)
    assert "due" not in (await liste(hass))["Reifen"]

    # Wiederkehrendes behält die Uhrzeit
    s.aendere("todos", i, {"due": heute(), "time": "08:00", "repeat": "tag"})
    await weiter(hass)
    await ruf(hass, "update_item", item="Reifen", status="completed")
    await weiter(hass)
    d = s.hole("todos", i)
    assert (d["due"], d["time"], d["done"]) == (m, "08:00", False)

    # Eine Liste, die nur Tage kennt
    from homeassistant.components.todo import TodoListEntityFeature
    from homeassistant.components.todo.const import DATA_COMPONENT

    hass.data[DATA_COMPONENT].get_entity(L)._attr_supported_features &= ~TodoListEntityFeature.SET_DUE_DATETIME_ON_ITEM
    s.aendere("todos", i, {"due": plus(m, 1), "time": "09:00", "repeat": ""})
    n = todo(s, "Neu", m, time="10:00").split("/")[1]
    await weiter(hass)
    h = await liste(hass)
    assert (h["Reifen"]["due"], h["Neu"]["due"]) == (plus(m, 1), m)
    assert (s.hole("todos", i)["time"], s.hole("todos", n)["time"]) == ("09:00", "10:00")
