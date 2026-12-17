"""Data update coordinators for Weeronline."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    TimestampDataUpdateCoordinator,
    UpdateFailed,
)

from .api import WeeronlineApiClient, WeeronlineAuthError, WeeronlineError
from .const import (
    CONF_MAX_DISTANCE,
    CONF_OBSERVATION_SOURCE,
    DEFAULT_MAX_DISTANCE,
    DEFAULT_OBSERVATION_SOURCE,
    DOMAIN,
    FORECAST_MAX_DAILY,
    FORECAST_MAX_HOURLY,
    FORECAST_UPDATE_INTERVAL,
    OBSERVATION_UPDATE_INTERVAL,
)
from .location import resolve_coordinates
from .models import Observation, parse_observation

_LOGGER = logging.getLogger(__name__)


@dataclass
class WeeronlineData:
    """Runtime data stored on the config entry."""

    client: WeeronlineApiClient
    observation: WeeronlineObservationCoordinator
    forecast: WeeronlineForecastCoordinator


type WeeronlineConfigEntry = ConfigEntry[WeeronlineData]


class _LocationMixin:
    """Resolve the entry's location, keeping the last known one for zones."""

    hass: HomeAssistant
    config_entry: WeeronlineConfigEntry
    _last_coordinates: tuple[float, float] | None = None

    def _coordinates(self) -> tuple[float, float]:
        coordinates = resolve_coordinates(self.hass, self.config_entry.data)
        if coordinates is not None:
            self._last_coordinates = coordinates
        if self._last_coordinates is None:
            raise UpdateFailed(
                translation_domain=DOMAIN, translation_key="location_unknown"
            )
        return self._last_coordinates


class WeeronlineObservationCoordinator(
    _LocationMixin, DataUpdateCoordinator[Observation]
):
    """Fetch the latest station observation near the configured location."""

    config_entry: WeeronlineConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: WeeronlineConfigEntry,
        client: WeeronlineApiClient,
    ) -> None:
        """Initialize."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} observations",
            update_interval=OBSERVATION_UPDATE_INTERVAL,
        )
        self.client = client

    async def _async_update_data(self) -> Observation:
        entry = self.config_entry
        latitude, longitude = self._coordinates()
        try:
            data = await self.client.async_get_observation(
                latitude,
                longitude,
                source=entry.options.get(
                    CONF_OBSERVATION_SOURCE, DEFAULT_OBSERVATION_SOURCE
                ),
                max_distance=entry.options.get(CONF_MAX_DISTANCE, DEFAULT_MAX_DISTANCE),
            )
        except WeeronlineAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except WeeronlineError as err:
            raise UpdateFailed(str(err)) from err
        return parse_observation(data)


class WeeronlineForecastCoordinator(
    _LocationMixin, TimestampDataUpdateCoordinator[dict[str, Any]]
):
    """Fetch model based current conditions and hourly/daily forecasts."""

    config_entry: WeeronlineConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: WeeronlineConfigEntry,
        client: WeeronlineApiClient,
    ) -> None:
        """Initialize."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} forecast",
            update_interval=FORECAST_UPDATE_INTERVAL,
        )
        self.client = client

    async def _async_update_data(self) -> dict[str, Any]:
        latitude, longitude = self._coordinates()
        try:
            return await self.client.async_get_forecast(
                latitude,
                longitude,
                max_hourly=FORECAST_MAX_HOURLY,
                max_daily=FORECAST_MAX_DAILY,
            )
        except WeeronlineAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except WeeronlineError as err:
            raise UpdateFailed(str(err)) from err
