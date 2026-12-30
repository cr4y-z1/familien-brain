"""Gemeinsame Hilfen der Tests."""

import pytest

from custom_components.familien_brain.const import DOMAIN
from pytest_homeassistant_custom_component.common import MockConfigEntry


@pytest.fixture(autouse=True)
def eigene_integration(enable_custom_integrations):
    """Integration aus diesem Ordner laden."""


@pytest.fixture
async def brain(hass, request):
    """Eingerichtetes Familien Brain; Einstellungen über indirect."""
    await hass.config.async_set_time_zone("Europe/Berlin")
    e = MockConfigEntry(domain=DOMAIN, title="Familien Brain", options=getattr(request, "param", {}))
    e.add_to_hass(hass)
    assert await hass.config_entries.async_setup(e.entry_id)
    await hass.async_block_till_done()
    yield hass.data[DOMAIN]
    if DOMAIN in hass.data:
        await hass.config_entries.async_unload(e.entry_id)
        await hass.async_block_till_done()
