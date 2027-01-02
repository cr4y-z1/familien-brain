"""Einkaufszettel in eine Liste übertragen, die sich wie die der iCloud-Integration verhält."""

from itertools import count
from types import SimpleNamespace

import pytest

from homeassistant.components.todo import TodoItem, TodoItemStatus, TodoListEntity, TodoListEntityFeature as F
from homeassistant.components.todo.const import DATA_COMPONENT
from homeassistant.config_entries import ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.familien_brain import eintraege, ha_zettel, todo
from custom_components.familien_brain.const import DOMAIN
from custom_components.familien_brain.ha_wahl import auswahl

OFFEN, FERTIG = TodoItemStatus.NEEDS_ACTION, TodoItemStatus.COMPLETED


class ICloud(TodoListEntity):
    """Hängt nur an, zeigt Erledigtes nicht und meldet Neues erst nach einem Abruf."""

    _attr_supported_features = F.CREATE_TODO_ITEM | F.UPDATE_TODO_ITEM | F.DELETE_TODO_ITEM
    _attr_should_poll = False
    _attr_name = "Einkaufen"
    _attr_unique_id = "einkaufen"

    def __init__(self):
        self.apple, self.n, self.ruft, self.kaputt, self.fehlt = {}, count(1), 0, False, set()
        self.coordinator = SimpleNamespace(async_refresh=self.hole)
        self._attr_todo_items = []

    async def hole(self):
        self.ruft += 1
        self._attr_todo_items = [TodoItem(uid=u, summary=t, status=OFFEN) for u, (t, f) in self.apple.items() if not f and u not in self.fehlt]
        self.async_write_ha_state()

    def neu(self, t):
        self.apple[u := f"U{next(self.n)}"] = [t, False]
        return u

    async def async_create_todo_item(self, item):
        if self.kaputt:
            raise HomeAssistantError("gestört")
        self.neu(item.summary)

    async def async_update_todo_item(self, item):
        self.apple[item.uid] = [item.summary, item.status == FERTIG]

    async def async_delete_todo_items(self, uids):
        for u in uids:
            del self.apple[u]

    def offen(self):
        return [t for t, f in self.apple.values() if not f]

    def uid(self, t):
        return next(u for u, x in self.apple.items() if x[0] == t and not x[1])


@pytest.fixture
async def dort(hass, brain):
    x = ICloud()
    await hass.data[DATA_COMPONENT].async_add_entities([x])
    i = er.async_get(hass).async_get(x.entity_id).id
    hass.config_entries.async_update_entry(brain.entry, options={"einkauf": {"liste": i}})
    await hass.async_block_till_done()
    return x


@pytest.fixture
def uhr(monkeypatch):
    t = SimpleNamespace(v=ha_zettel.ms())
    monkeypatch.setattr(ha_zettel, "ms", lambda: t.v)
    return t


async def lauf(hass, n=3):
    for _ in range(n):
        await hass.data[DOMAIN].zettel.uebertragen()
        await hass.async_block_till_done()


async def test_uebertragen(hass, brain, dort):
    """Überschriften, Reihenfolge, Einschub; ohne Änderung gibt es keinen weiteren Abruf."""
    s = brain.speicher
    eintraege.zettel(s, "Joghurt")
    eintraege.zettel(s, "Apfel", "1 kg")
    await lauf(hass)
    assert dort.offen() == ["_____ Obst & Gemüse", "1 kg Apfel", "_____ Kühlregal", "Joghurt"]
    n, apfel = dort.ruft, dort.uid("1 kg Apfel")
    await lauf(hass)
    assert dort.ruft == n
    eintraege.zettel(s, "Butter")
    await lauf(hass)
    assert dort.offen() == ["_____ Obst & Gemüse", "1 kg Apfel", "_____ Kühlregal", "Butter", "Joghurt"]
    assert dort.uid("1 kg Apfel") == apfel
    assert len(s.alle("extras")) == 3
    assert not any(x.get("done") for x in s.alle("extras"))


async def test_haken(hass, brain, dort):
    """Verschwundenes gilt als abgehakt, in der App Abgehaktes wird drüben erledigt."""
    s = brain.speicher
    i, j = (eintraege.zettel(s, n).split("/")[1] for n in ("Joghurt", "Apfel"))
    await lauf(hass)
    dort.apple[dort.uid("Joghurt")][1] = True
    await dort.hole()
    await lauf(hass)
    assert s.hole("extras", i)["done"] and not s.hole("extras", j)["done"]
    assert dort.offen() == ["_____ Obst & Gemüse", "Apfel"]
    u = dort.uid("Apfel")
    s.aendere("extras", j, {"done": True})
    await lauf(hass)
    assert dort.apple == {**dort.apple, u: ["Apfel", True]} and dort.offen() == []
    s.aendere("extras", j, {"done": False})
    await lauf(hass)
    assert dort.offen() == ["_____ Obst & Gemüse", "Apfel"]


async def test_haken_vor_umbau(hass, brain, dort):
    """Ein Haken, den Home Assistant noch nicht kennt, überlebt das Neuanlegen."""
    s = brain.speicher
    i = eintraege.zettel(s, "Joghurt").split("/")[1]
    eintraege.zettel(s, "Butter")
    await lauf(hass)
    dort.apple[dort.uid("Joghurt")][1] = True
    eintraege.zettel(s, "Apfel")
    await lauf(hass)
    assert s.hole("extras", i)["done"]
    assert dort.offen() == ["_____ Obst & Gemüse", "Apfel", "_____ Kühlregal", "Butter"]


async def test_von_drueben(hass, brain, dort, uhr):
    """Ergänzen, umbenennen, wieder öffnen und Überschriften abhaken."""
    s = brain.speicher
    i = eintraege.zettel(s, "Joghurt", "2").split("/")[1]
    await lauf(hass)
    dort.neu("Apfel")
    dort.apple[dort.uid("2 Joghurt")][0] = "2 Skyr"
    await dort.hole()
    await lauf(hass)
    assert s.hole("extras", i)["name"] == "Skyr" and s.hole("extras", i)["qty"] == "2"
    assert dort.offen() == ["_____ Obst & Gemüse", "Apfel", "_____ Kühlregal", "2 Skyr"]
    assert len(s.alle("extras")) == 2
    u = dort.uid("2 Skyr")
    dort.apple[u][1] = True
    await dort.hole()
    await lauf(hass)
    assert s.hole("extras", i)["done"]
    uhr.v += 200_000
    dort.apple[u][1] = False
    await dort.hole()
    await lauf(hass)
    assert not s.hole("extras", i)["done"]
    assert dort.offen() == ["_____ Obst & Gemüse", "Apfel", "_____ Kühlregal", "2 Skyr"]
    dort.apple[dort.uid("_____ Obst & Gemüse")][1] = True
    await dort.hole()
    await lauf(hass)
    assert dort.offen() == ["Apfel", "_____ Kühlregal", "2 Skyr"]


async def test_stoerung(hass, brain, dort, uhr):
    """Abbruch beim Anlegen, verzögerte Abrufe und ein leerer Abruf haken nichts ab und legen nichts doppelt an."""
    s = brain.speicher
    for n in ("Joghurt", "Butter"):
        eintraege.zettel(s, n)
    await lauf(hass)
    dort.kaputt = True
    eintraege.zettel(s, "Apfel")
    await lauf(hass)
    dort.kaputt = False
    uhr.v += 130_000
    await lauf(hass)
    soll = ["_____ Obst & Gemüse", "Apfel", "_____ Kühlregal", "Butter", "Joghurt"]
    assert dort.offen() == soll
    # Neues taucht erst später auf
    eintraege.zettel(s, "Zucker")
    dort.fehlt = {f"U{i}" for i in range(20, 60)} | {f"U{max(int(u[1:]) for u in dort.apple) + k}" for k in (1, 2)}
    await lauf(hass)
    assert dort.offen() == [*soll, "_____ Gewürze, Öl & Backen", "Zucker"]
    dort.fehlt = set()
    await lauf(hass)
    assert dort.offen() == [*soll, "_____ Gewürze, Öl & Backen", "Zucker"]
    # Auf einmal ist alles weg
    dort.fehlt = set(dort.apple)
    await dort.hole()
    await lauf(hass)
    assert not any(x["done"] for x in s.alle("extras"))
    dort.fehlt = set()
    await dort.hole()
    await lauf(hass)
    assert dort.offen() == [*soll, "_____ Gewürze, Öl & Backen", "Zucker"]
    assert len(s.alle("extras")) == 4


async def test_neustart(hass, brain, dort):
    """Nach dem Neuladen wird nichts neu angelegt."""
    eintraege.zettel(brain.speicher, "Apfel")
    await lauf(hass)
    vorher = dict(dort.apple)
    assert await hass.config_entries.async_reload(brain.entry.entry_id)
    await hass.async_block_till_done()
    await lauf(hass)
    assert dort.apple == vorher


async def test_einrichten(hass, brain):
    """Nur eine leere Liste ist erlaubt, und sie zählt nicht zu den To-dos."""
    x = ICloud()
    await hass.data[DATA_COMPONENT].async_add_entities([x])
    x.neu("Privates")
    await x.hole()

    async def waehle(d):
        f = await hass.config_entries.options.async_init(brain.entry.entry_id)
        f = await hass.config_entries.options.async_configure(f["flow_id"], {"next_step_id": "einkauf"})
        return await hass.config_entries.options.async_configure(f["flow_id"], d)

    assert (await waehle({"liste": x.entity_id}))["errors"] == {"liste": "nicht_leer"}
    x.apple.clear()
    await x.hole()
    r = await waehle({"liste": x.entity_id})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert hass.data[DOMAIN].zettel.ziel == er.async_get(hass).async_get(x.entity_id).id
    eintraege.zettel(brain.speicher, "Apfel")
    await lauf(hass)
    assert x.offen() == ["_____ Obst & Gemüse", "Apfel"]
    assert (await waehle({"liste": x.entity_id}))["type"] is FlowResultType.CREATE_ENTRY
    assert (await waehle({}))["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert "einkauf" not in brain.entry.options and brain.entry.state is ConfigEntryState.LOADED


async def test_kalender_doppelt(hass):
    """Kalender der iCloud-Integration zählen nur, wenn es keine anderen gibt oder jemand sie wählt."""
    r, e = er.async_get(hass), MockConfigEntry(domain=DOMAIN)
    a = r.async_get_or_create("calendar", "icloud", "a").entity_id
    assert auswahl(hass, e, "calendar") == [a]
    b = r.async_get_or_create("calendar", "caldav", "b").entity_id
    assert auswahl(hass, e, "calendar") == [b]
    assert auswahl(hass, MockConfigEntry(domain=DOMAIN, options={"ha_kalender": {"lesen": [a, b]}}), "calendar") == [a, b]


async def test_von_selbst(hass, brain, dort, freezer):
    """Änderungen gehen nach kurzem Sammeln von selbst hinüber, danach ist Ruhe."""

    async def warte(n, s):
        for _ in range(n):
            freezer.tick(s)
            async_fire_time_changed(hass)
            await hass.async_block_till_done(wait_background_tasks=True)

    await warte(3, 20)
    eintraege.zettel(brain.speicher, "Apfel")
    await warte(3, 20)
    assert dort.offen() == ["_____ Obst & Gemüse", "Apfel"]
    n = dort.ruft
    await warte(10, 60)
    assert dort.ruft == n


async def test_alte_ueberschriften(hass, brain, dort, monkeypatch):
    """Überschriften mit ### werden umbenannt, Reste verschwinden, nichts davon wird ein Artikel."""
    monkeypatch.setattr(todo, "KOPF", "###")
    eintraege.zettel(brain.speicher, "Apfel")
    await lauf(hass)
    vorher = list(dort.apple)
    assert dort.offen() == ["### Obst & Gemüse", "Apfel"]
    monkeypatch.undo()
    assert await hass.config_entries.async_reload(brain.entry.entry_id)
    await hass.async_block_till_done()
    dort.neu("### Kühlregal")
    await dort.hole()
    await lauf(hass)
    assert dort.offen() == ["_____ Obst & Gemüse", "Apfel"]
    assert list(dort.apple) == vorher
    assert len(brain.speicher.alle("extras")) == 1


async def test_ohne_zwischenliste(hass, brain):
    """Mit Ziel verschwindet die Liste „Einkauf“, ohne Ziel kommt sie wieder; drüben Vorhandenes bleibt stehen."""
    r = er.async_get(hass)

    def eigene():
        return r.async_get_entity_id("todo", DOMAIN, f"{DOMAIN}_einkauf")

    # Stand wie in 1.10.1: beide Listen da, alles schon übertragen
    eintraege.zettel(brain.speicher, "Apfel")
    quelle = [(x.uid[9:], x.summary) for x in hass.data[DATA_COMPONENT].get_entity(eigene()).todo_items]
    x = ICloud()
    await hass.data[DATA_COMPONENT].async_add_entities([x])
    i = r.async_get(x.entity_id).id
    stand = [{"k": k, "u": x.neu(t), "t": t, "at": 0} for k, t in quelle]
    await x.hole()
    brain.speicher.setze("settings", "einkauf_ziel", {"r": i, "l": stand, "weg": {}})
    vorher = dict(x.apple)
    hass.config_entries.async_update_entry(brain.entry, options={"einkauf": {"liste": i}})
    await hass.async_block_till_done()
    assert eigene() is None
    await lauf(hass)
    assert x.apple == vorher
    hass.config_entries.async_update_entry(brain.entry, options={})
    await hass.async_block_till_done()
    assert eigene()
    assert [(e.uid[9:], e.summary) for e in hass.data[DATA_COMPONENT].get_entity(eigene()).todo_items] == quelle
    hass.config_entries.async_update_entry(brain.entry, options={"einkauf": {"liste": i}})
    await hass.async_block_till_done()
    await lauf(hass)
    assert x.apple == vorher and len(brain.speicher.alle("extras")) == 1
    # Die Zielliste gibt es nicht mehr
    r.async_remove(x.entity_id)
    await hass.async_block_till_done()
    assert eigene()
