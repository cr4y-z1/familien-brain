"""Einkaufszettel als Liste mit Überschriften, samt Abgleich wie in der App von Home Assistant."""

from datetime import timedelta

import pytest

from homeassistant.components.todo import TodoItem, TodoItemStatus
from homeassistant.components.todo.const import DATA_COMPONENT
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.familien_brain import eintraege
from custom_components.familien_brain.const import DOMAIN


@pytest.fixture
def liste(hass, brain):
    return er.async_get(hass).async_get_entity_id("todo", DOMAIN, f"{DOMAIN}_einkauf")


class Apple:
    """Erinnerungen: kennt nur Anhängen. Abgleich beidseitig, angelegt wird nach uid sortiert (RemindersSyncPlanner.swift)."""

    def __init__(self, hass, e):
        self.hass, self.e, self.l = hass, e, []  # [uid, titel, fertig]

    def dort(self):
        return {x.uid: (x.summary, x.status == "completed") for x in self.hass.data[DATA_COMPONENT].get_entity(self.e).todo_items}

    def abgleich(self):
        d = self.dort()
        self.l = [[u, *d[u]] for u, *_ in self.l if u in d]
        da = {x[0] for x in self.l}
        self.l += [[u, *d[u]] for u in sorted(d) if u not in da and not d[u][1]]

    def offen(self):
        return [t for _, t, f in self.l if not f]


async def ruf(hass, e, dienst, **d):
    await hass.services.async_call("todo", dienst, d, target={"entity_id": e}, blocking=True)


async def test_reihenfolge(hass, brain, liste):
    """Überschriften nach Markt, auch wenn später etwas dazwischenkommt."""
    s, a = brain.speicher, Apple(hass, liste)
    s.setze("settings", "household", {"order": ["Getränke", "Obst & Gemüse"]})
    eintraege.zettel(s, "Joghurt")
    eintraege.zettel(s, "Äpfel", "1 kg")
    a.abgleich()
    assert a.offen() == ["_____ Obst & Gemüse", "1 kg Äpfel", "_____ Kühlregal", "Joghurt"]
    vorher = set(a.dort())
    eintraege.zettel(s, "Zucker")
    a.abgleich()
    assert vorher < set(a.dort())  # Hinten angehängt, also bleibt alles Bisherige stehen
    eintraege.zettel(s, "Wasser")
    eintraege.zettel(s, "Butter")
    a.abgleich()
    soll = ["_____ Getränke", "Wasser", "_____ Obst & Gemüse", "1 kg Äpfel", "_____ Kühlregal", "Butter", "Joghurt", "_____ Gewürze, Öl & Backen", "Zucker"]
    assert a.offen() == soll == [t for t, _ in a.dort().values()]
    s.setze("settings", "household", {"order": ["Obst & Gemüse", "Getränke"]})
    a.abgleich()
    assert a.offen()[:3] == ["_____ Obst & Gemüse", "1 kg Äpfel", "_____ Getränke"]
    assert a.offen() == [t for t, _ in a.dort().values()]


async def test_abhaken(hass, brain, liste):
    """Haken kommen auch mit überholter uid an, leere Abteilungen verschwinden, in der App gibt es keine Überschriften."""
    s, a = brain.speicher, Apple(hass, liste)
    i = eintraege.zettel(s, "Joghurt").split("/")[1]
    _, joghurt = a.dort()
    eintraege.zettel(s, "Apfel")
    assert joghurt not in a.dort()
    await hass.data[DATA_COMPONENT].get_entity(liste).async_update_todo_item(TodoItem(uid=joghurt, summary="Joghurt", status=TodoItemStatus.COMPLETED))
    assert s.hole("extras", i)["done"]
    assert list(a.dort().values()) == [("_____ Obst & Gemüse", False), ("Apfel", False), ("Joghurt", True)]
    assert all("#" not in x["name"] for x in s.alle("extras"))


async def test_ueberschrift(hass, brain, liste):
    """Überschriften lassen sich abhaken und löschen, kommen nie als Artikel zurück und gehen wieder auf, wenn sie neu einsortiert werden."""
    s, a = brain.speicher, Apple(hass, liste)
    eintraege.zettel(s, "Joghurt")
    await ruf(hass, liste, "update_item", item="_____ Kühlregal", status="completed")
    assert list(a.dort().values()) == [("_____ Kühlregal", True), ("Joghurt", False)]
    eintraege.zettel(s, "Zucker")
    assert list(a.dort().values())[0] == ("_____ Kühlregal", True)
    eintraege.zettel(s, "Apfel")
    assert ("_____ Kühlregal", False) in a.dort().values()
    await ruf(hass, liste, "remove_item", item=["_____ Kühlregal"])
    assert "_____ Kühlregal" not in [t for t, _ in a.dort().values()]
    await ruf(hass, liste, "add_item", item="_____ Kühlregal")
    assert len(s.alle("extras")) == 3


async def test_von_apple(hass, brain, liste):
    """In Erinnerungen ergänzt: der Artikel rückt hinter seine neue Überschrift."""
    a = Apple(hass, liste)
    eintraege.zettel(brain.speicher, "Apfel")
    a.abgleich()
    await ruf(hass, liste, "add_item", item="Joghurt")
    a.l.append([next(u for u, x in a.dort().items() if x[0] == "Joghurt"), "Joghurt", False])
    a.abgleich()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=61))
    await hass.async_block_till_done()
    a.abgleich()
    assert a.offen() == ["_____ Obst & Gemüse", "Apfel", "_____ Kühlregal", "Joghurt"]


async def test_neustart(hass, brain, liste):
    """Nach dem Neuladen bleiben alle Kennungen gleich."""
    for n in ("Joghurt", "Apfel", "Wasser"):
        eintraege.zettel(brain.speicher, n)
    a = Apple(hass, liste)
    vorher = a.dort()
    assert await hass.config_entries.async_reload(brain.entry.entry_id)
    await hass.async_block_till_done()
    assert a.dort() == vorher
