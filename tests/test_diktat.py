"""Diktieren über die Spracheingabe der Home-Assistant-App."""

import time

import pytest

from homeassistant.components import conversation
from homeassistant.core import Context
from homeassistant.setup import async_setup_component


@pytest.fixture(autouse=True)
async def assistent(hass):
    """Sprachassistent von Home Assistant, vor der Integration geladen."""
    assert await async_setup_component(hass, "homeassistant", {})
    assert await async_setup_component(hass, "assist_pipeline", {})


async def sprich(hass, brain, user, text):
    r = await conversation.async_converse(hass, text, None, Context(user_id=user), language="de", agent_id=brain.info()["diktat"])
    return r.response.speech["plain"]["speech"]


async def test_text_kommt_an(hass, brain, hass_ws_client, hass_admin_user):
    """Text geht nur an die Person, die getippt hat, und nach einem Abbruch noch einmal mit Nummer."""
    assert brain.info()["diktat"] == brain.entry.entry_id
    assert "zuerst" in await sprich(hass, brain, hass_admin_user.id, "Milch")
    c = await hass_ws_client(hass)
    await c.send_json_auto_id({"type": "familien_brain/diktat", "kennung": "abcdefgh1"})
    assert (await c.receive_json())["success"]
    assert "Steht" in await sprich(hass, brain, hass_admin_user.id, " Milch und Butter ")
    assert (await c.receive_json())["event"] == {"nr": 0, "text": "Milch und Butter"}
    assert "zuerst" in await sprich(hass, brain, "andere", "Brot")
    await c.close()
    await hass.async_block_till_done()
    await sprich(hass, brain, hass_admin_user.id, "Eier")
    gesehen = []
    brain.diktat.warte(hass_admin_user.id, "abcdefgh1", gesehen.append)
    assert [x["nr"] for x in gesehen] == [0, 1]
    brain.diktat.warte(hass_admin_user.id, "abcdefgh2", gesehen.append)
    assert len(gesehen) == 2


async def test_laeuft_ab(hass, brain, monkeypatch):
    """Nach fünf Minuten landet nichts mehr im Feld."""
    brain.diktat.warte("u", "abcdefgh1", lambda x: pytest.fail("zu spät"))
    t = time.monotonic()
    monkeypatch.setattr("custom_components.familien_brain.diktat.time.monotonic", lambda: t + 301)
    assert "zuerst" in await sprich(hass, brain, "u", "Milch")
