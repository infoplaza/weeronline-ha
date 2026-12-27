"""Data update coordinators for Weeronline."""

from __future__ import annotations

import logging
from collections.abc import Awaitable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    TimestampDataUpdateCoordinator,
    UpdateFailed,
)
from homeassistant.util import dt as dt_util

from .api import (
    RateLimitReason,
    WeeronlineApiClient,
    WeeronlineAuthError,
    WeeronlineError,
    WeeronlineRateLimitError,
)
from .const import (
    COMBINED_MAX_REPORTS,
    CONF_MAX_DISTANCE,
    CONF_OBSERVATION_SOURCE,
    DEFAULT_MAX_DISTANCE,
    DEFAULT_OBSERVATION_SOURCE,
    DOMAIN,
    FALLBACK_OBSERVATION_SOURCE,
    FORECAST_MAX_DAILY,
    FORECAST_MAX_HOURLY,
    FORECAST_MAX_MINUTELY,
    FORECAST_UPDATE_INTERVAL,
    NIGHT_END,
    NIGHT_INTERVAL,
    NATIONAL_SOURCES,
    NIGHT_START,
    NO_FALLBACK_SOURCES,
    OBSERVATION_MAX_INTERVAL,
    OBSERVATION_MIN_INTERVAL,
    OBSERVATION_PUBLISH_DELAY,
    OBSERVATION_SOURCE_AUTO,
    OBSERVATION_WINDOW,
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

# Repair issue per limit that does not clear by itself.
RATE_LIMIT_ISSUES = {
    RateLimitReason.CALLS: "call_limit_reached",
    RateLimitReason.CREDITS: "no_credits_left",
    RateLimitReason.UNKNOWN: "rate_limited",
}


def rate_limit_issue_id(entry: ConfigEntry) -> str:
    """Return the repair issue id for an entry's rate limit."""
    return f"rate_limit_{entry.entry_id}"


def _night_interval(interval: timedelta) -> timedelta:
    """Stretch an interval to at most hourly at night, but not past its end."""
    now = dt_util.now()
    if not NIGHT_START <= now.time() < NIGHT_END:
        return interval
    night_end = datetime.combine(now.date(), NIGHT_END, now.tzinfo)
    # In UTC, so a DST change during the night is accounted for.
    until_end = dt_util.as_utc(night_end) - dt_util.as_utc(now)
    return max(interval, min(NIGHT_INTERVAL, until_end))


def _clamp(interval: timedelta) -> timedelta:
    """Keep an observation interval within the allowed bounds."""
    return min(max(interval, OBSERVATION_MIN_INTERVAL), OBSERVATION_MAX_INTERVAL)


class _LocationMixin:
    """Resolve the entry's location and call the API for it."""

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

    async def _fetch[T](self, request: Awaitable[T]) -> T:
        """Await an API call, mapping errors and keeping the repair issue."""
        entry = self.config_entry
        issue_id = rate_limit_issue_id(entry)
        try:
            result = await request
        except WeeronlineAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except WeeronlineRateLimitError as err:
            if (translation_key := RATE_LIMIT_ISSUES.get(err.reason)) is not None:
                ir.async_create_issue(
                    self.hass,
                    DOMAIN,
                    issue_id,
                    is_fixable=False,
                    severity=ir.IssueSeverity.ERROR,
                    translation_key=translation_key,
                    translation_placeholders={
                        "name": entry.title,
                        "message": str(err),
                    },
                    learn_more_url="https://platform.infoplaza.com/",
                )
            raise UpdateFailed(str(err), retry_after=err.retry_after) from err
        except WeeronlineError as err:
            raise UpdateFailed(str(err)) from err
        ir.async_delete_issue(self.hass, DOMAIN, issue_id)
        return result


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
        forecast: WeeronlineForecastCoordinator,
    ) -> None:
        """Initialize."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} observations",
            update_interval=OBSERVATION_MIN_INTERVAL,
        )
        self.client = client
        self._forecast = forecast
        # (station id, report time) of the last report, and the wait planned
        # after it before the night adjustment.
        self._last_report: tuple[Any, datetime | None] | None = None
        self._wait = OBSERVATION_MIN_INTERVAL
        # When the next fetch is planned, shown on the observation time sensor.
        self.next_update: datetime | None = None
        # (coordinates, source) of a national source that had no station
        # within reach: the fallback is used there without asking again.
        self._no_national_station: tuple[tuple[float, float], str] | None = None
        # Reports fetched one by one, by time, of one (source, station id).
        self._history: dict[float, dict[str, Any]] = {}
        self._history_key: tuple[str, Any] | None = None

    def _national_source(self, coordinates: tuple[float, float]) -> str | None:
        """Return the automatic choice's national source, if it should be tried."""
        country = (self._forecast.data or {}).get("country")
        national = NATIONAL_SOURCES.get(country)
        if national is None or self._no_national_station == (coordinates, national):
            return None
        return national

    async def _async_get(
        self, coordinates: tuple[float, float], source: str
    ) -> dict[str, Any]:
        since = dt_util.utcnow() - OBSERVATION_WINDOW
        combined = source == FALLBACK_OBSERVATION_SOURCE
        data = await self._fetch(
            self.client.async_get_observation(
                *coordinates,
                source=source,
                since=since,
                max_distance=self.config_entry.options.get(
                    CONF_MAX_DISTANCE, DEFAULT_MAX_DISTANCE
                ),
                max_reports=COMBINED_MAX_REPORTS if combined else 1,
            )
        )
        return data if combined else self._with_history(data, source, since)

    def _with_history(
        self, data: dict[str, Any], source: str, since: datetime
    ) -> dict[str, Any]:
        """Add the station's earlier reports, for the sunshine of the last hour."""
        key = (source, (data.get("station") or {}).get("id"))
        if key != self._history_key:
            self._history = {}
            self._history_key = key
        for report in data.get("observations") or []:
            if isinstance(report.get("time"), (int, float)):
                self._history[report["time"]] = report
        self._history = {
            time: report
            for time, report in self._history.items()
            if time >= since.timestamp()
        }
        if not self._history:
            return data
        return {**data, "observations": list(self._history.values())}

    async def _async_get_auto(self, coordinates: tuple[float, float]) -> dict[str, Any]:
        """Query the national source, else the worldwide combined source."""
        if (national := self._national_source(coordinates)) is not None:
            data = await self._async_get(coordinates, national)
            if data.get("station") or national in NO_FALLBACK_SOURCES:
                return data
            # Near a border or a gap in the national network.
            self._no_national_station = (coordinates, national)
        return await self._async_get(coordinates, FALLBACK_OBSERVATION_SOURCE)

    async def _async_update_data(self) -> Observation:
        coordinates = self._coordinates()
        source = self.config_entry.options.get(
            CONF_OBSERVATION_SOURCE, DEFAULT_OBSERVATION_SOURCE
        )
        if source == OBSERVATION_SOURCE_AUTO:
            data = await self._async_get_auto(coordinates)
        else:
            data = await self._async_get(coordinates, source)
        observation = parse_observation(data)
        self._wait = self._next_wait(observation)
        self.update_interval = _night_interval(self._wait)
        self.next_update = dt_util.utcnow() + self.update_interval
        return observation

    def _next_wait(self, observation: Observation) -> timedelta:
        """Return the wait until the station's next report is expected."""
        report = (observation.station_id, observation.observed_at)
        previous = self._last_report
        self._last_report = report

        if observation.observed_at is None:
            # No station nearby: the model fills in, nothing to wait for.
            return OBSERVATION_MAX_INTERVAL
        if observation.source == FALLBACK_OBSERVATION_SOURCE:
            # Several reports, so several credits, per call.
            return OBSERVATION_MAX_INTERVAL
        if observation.source in NATIONAL_SOURCES.values():
            # The period is known. Learning it would mistake a night's hourly
            # fetches for it, and backing off would skip reports.
            expected = (
                observation.observed_at
                + OBSERVATION_MIN_INTERVAL
                + OBSERVATION_PUBLISH_DELAY
            )
            return _clamp(expected - dt_util.utcnow())
        if report == previous:
            # Same report again: it was too early, or the station is late.
            return _clamp(self._wait * 2)
        # Learn the reporting period from two reports of the same station.
        period = (
            _clamp(observation.observed_at - previous[1])
            if previous is not None
            and previous[0] == observation.station_id
            and previous[1] is not None
            else OBSERVATION_MIN_INTERVAL
        )
        expected = observation.observed_at + period + OBSERVATION_PUBLISH_DELAY
        return _clamp(expected - dt_util.utcnow())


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
        # When the next fetch is planned, shown on the weather entity.
        self.next_update: datetime | None = None

    async def _async_update_data(self) -> dict[str, Any]:
        latitude, longitude = self._coordinates()
        data = await self._fetch(
            self.client.async_get_forecast(
                latitude,
                longitude,
                max_hourly=FORECAST_MAX_HOURLY,
                max_daily=FORECAST_MAX_DAILY,
                max_minutely=FORECAST_MAX_MINUTELY,
            )
        )
        self.update_interval = _night_interval(FORECAST_UPDATE_INTERVAL)
        self.next_update = dt_util.utcnow() + self.update_interval
        return data
