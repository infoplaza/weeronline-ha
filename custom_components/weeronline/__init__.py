"""The Weeronline (Infoplaza Dataplatform) integration."""

from __future__ import annotations

from homeassistant.const import CONF_API_KEY, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import WeeronlineApiClient
from .const import DOMAIN
from .coordinator import (
    WeeronlineConfigEntry,
    WeeronlineData,
    WeeronlineForecastCoordinator,
    WeeronlineObservationCoordinator,
    rate_limit_issue_id,
)

PLATFORMS: list[Platform] = [Platform.SENSOR, Platform.WEATHER]


async def async_setup_entry(hass: HomeAssistant, entry: WeeronlineConfigEntry) -> bool:
    """Set up Weeronline from a config entry."""
    client = WeeronlineApiClient(
        async_get_clientsession(hass), entry.data[CONF_API_KEY]
    )
    observation = WeeronlineObservationCoordinator(hass, entry, client)
    forecast = WeeronlineForecastCoordinator(hass, entry, client)

    await observation.async_config_entry_first_refresh()
    await forecast.async_config_entry_first_refresh()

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
