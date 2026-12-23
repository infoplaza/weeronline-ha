"""The Weeronline (Infoplaza Dataplatform) integration."""

from __future__ import annotations

import hashlib
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import CONF_API_KEY, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import WeeronlineApiClient, async_user_agent
from .const import DOMAIN
from .coordinator import (
    WeeronlineConfigEntry,
    WeeronlineData,
    WeeronlineForecastCoordinator,
    WeeronlineObservationCoordinator,
    rate_limit_issue_id,
)

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.SENSOR,
    Platform.WEATHER,
]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

# The dashboard card and the Infoplaza weather icons it shows.
FRONTEND_DIR = Path(__file__).parent / "frontend"
FRONTEND_URL = "/weeronline"
CARD_FILE = "weeronline-weather-card.js"


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the dashboard card and load it in the frontend."""
    await hass.http.async_register_static_paths(
        [StaticPathConfig(FRONTEND_URL, str(FRONTEND_DIR), cache_headers=True)]
    )
    # The file's hash in the URL makes browsers load a changed card.
    card = await hass.async_add_executor_job((FRONTEND_DIR / CARD_FILE).read_bytes)
    version = hashlib.sha256(card).hexdigest()[:8]
    add_extra_js_url(hass, f"{FRONTEND_URL}/{CARD_FILE}?v={version}")
    return True


async def async_setup_entry(hass: HomeAssistant, entry: WeeronlineConfigEntry) -> bool:
    """Set up Weeronline from a config entry."""
    client = WeeronlineApiClient(
        async_get_clientsession(hass),
        entry.data[CONF_API_KEY],
        user_agent=await async_user_agent(hass),
    )
    forecast = WeeronlineForecastCoordinator(hass, entry, client)
    observation = WeeronlineObservationCoordinator(hass, entry, client, forecast)

    # The forecast first: its country picks the automatic observation source.
    await forecast.async_config_entry_first_refresh()
    await observation.async_config_entry_first_refresh()

    entry.runtime_data = WeeronlineData(
        client=client, observation=observation, forecast=forecast
    )
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _async_update_listener(
    hass: HomeAssistant, entry: WeeronlineConfigEntry
) -> None:
    """Reload when the options change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: WeeronlineConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: WeeronlineConfigEntry) -> None:
    """Remove the entry's repair issue along with it."""
    ir.async_delete_issue(hass, DOMAIN, rate_limit_issue_id(entry))
