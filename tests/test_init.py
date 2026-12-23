"""Setup, sensor and weather entity tests."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from homeassistant.components.weather import (
    DOMAIN as WEATHER_DOMAIN,
)
from homeassistant.components.weather import (
    SERVICE_GET_FORECASTS,
)
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.weeronline.api import (
    RateLimitReason,
    WeeronlineAuthError,
    WeeronlineConnectionError,
    WeeronlineRateLimitError,
)
from custom_components.weeronline.coordinator import _night_interval

from .conftest import load_fixture

WEATHER = "weather.utrecht"


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_setup_and_unload(
    hass: HomeAssistant, mock_client: AsyncMock, mock_config_entry: MockConfigEntry
) -> None:
    """The entry loads and unloads."""
    await _setup(hass, mock_config_entry)
    assert mock_config_entry.state is ConfigEntryState.LOADED
    await hass.config_entries.async_unload(mock_config_entry.entry_id)
    assert mock_config_entry.state is ConfigEntryState.NOT_LOADED


async def test_auth_failure_starts_reauth(
    hass: HomeAssistant, mock_client: AsyncMock, mock_config_entry: MockConfigEntry
) -> None:
    """A rejected key puts the entry in error and starts reauth."""
    mock_client.async_get_observation.side_effect = WeeronlineAuthError
    await _setup(hass, mock_config_entry)
    assert mock_config_entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert any(flow["context"]["source"] == "reauth" for flow in flows)


async def test_connection_failure_retries(
    hass: HomeAssistant, mock_client: AsyncMock, mock_config_entry: MockConfigEntry
) -> None:
    """A network error retries setup later."""
    mock_client.async_get_forecast.side_effect = WeeronlineConnectionError
    await _setup(hass, mock_config_entry)
    assert mock_config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_rate_limit_delays_next_fetch(
    hass: HomeAssistant, mock_client: AsyncMock, mock_config_entry: MockConfigEntry
) -> None:
    """After a 429 the next fetch waits and a repair issue explains why."""
    await _setup(hass, mock_config_entry)
    coordinator = mock_config_entry.runtime_data.observation
    issue_id = f"rate_limit_{mock_config_entry.entry_id}"
    message = "Call limit 10000 calls/month reached."
    mock_client.async_get_observation.side_effect = WeeronlineRateLimitError(
        message, 21600, RateLimitReason.CALLS
    )
    await coordinator.async_refresh()
    assert not coordinator.last_update_success
    assert coordinator.last_exception.retry_after == 21600

    issue = ir.async_get(hass).async_get_issue("weeronline", issue_id)
    assert issue is not None
    assert issue.translation_key == "call_limit_reached"
    assert issue.translation_placeholders == {"name": "Utrecht", "message": message}

    # The next successful fetch, of either kind, removes the issue.
    await mock_config_entry.runtime_data.forecast.async_refresh()
    assert ir.async_get(hass).async_get_issue("weeronline", issue_id) is None


async def test_minute_rate_limit_has_no_issue(
    hass: HomeAssistant, mock_client: AsyncMock, mock_config_entry: MockConfigEntry
) -> None:
    """The per minute limit clears by itself: no repair issue."""
    await _setup(hass, mock_config_entry)
    coordinator = mock_config_entry.runtime_data.observation
    mock_client.async_get_observation.side_effect = WeeronlineRateLimitError(
        "Rate limit 100 calls/minute reached.", 60, RateLimitReason.MINUTE
    )
    await coordinator.async_refresh()
    assert coordinator.last_exception.retry_after == 60
    issue_id = f"rate_limit_{mock_config_entry.entry_id}"
    assert ir.async_get(hass).async_get_issue("weeronline", issue_id) is None


async def test_remove_entry_removes_issue(
    hass: HomeAssistant, mock_client: AsyncMock, mock_config_entry: MockConfigEntry
) -> None:
    """Deleting the entry also deletes its repair issue."""
    mock_client.async_get_observation.side_effect = WeeronlineRateLimitError(
        "No credits left.", 21600, RateLimitReason.CREDITS
    )
    await _setup(hass, mock_config_entry)
    assert mock_config_entry.state is ConfigEntryState.SETUP_RETRY
    issue_id = f"rate_limit_{mock_config_entry.entry_id}"
    issue = ir.async_get(hass).async_get_issue("weeronline", issue_id)
    assert issue.translation_key == "no_credits_left"

    await hass.config_entries.async_remove(mock_config_entry.entry_id)
    assert ir.async_get(hass).async_get_issue("weeronline", issue_id) is None


async def test_weather_uses_station_values(
    hass: HomeAssistant, mock_client: AsyncMock, mock_config_entry: MockConfigEntry
) -> None:
    """Current conditions come from the KNMI station observation."""
    await _setup(hass, mock_config_entry)
    state = hass.states.get(WEATHER)
    assert state is not None
    # wawa 58: drizzle and rain, moderate or heavy
    assert state.state == "rainy"
    # The station decides, so the icon shows rain rather than the model's icon
    assert state.attributes["icon_code"] == "D002D"
    assert state.attributes["temperature"] == 10.2  # station, model says 10.3
    assert state.attributes["humidity"] == 93
    assert state.attributes["pressure"] == 1002.02
    assert state.attributes["wind_bearing"] == 284.4
    assert state.attributes["cloud_coverage"] == 100.0  # 8 okta
    assert state.attributes["visibility"] == 10.2
    assert state.attributes["apparent_temperature"] == 10.3  # model
    assert state.attributes["wind_speed_unit"] == "km/h"
    assert state.attributes["wind_speed"] == pytest.approx(18.68, abs=0.01)
    # Forecast fetched at 15:20, every 30 minutes outside the night
    assert state.attributes["forecast_update_interval"] == 30
    next_update = datetime(2026, 12, 10, 15, 50, tzinfo=UTC)
    assert state.attributes["forecast_next_update"] == next_update


@pytest.mark.parametrize("observation_fixture", ["observation_none.json"])
async def test_weather_falls_back_to_model(
    hass: HomeAssistant, mock_client: AsyncMock, mock_config_entry: MockConfigEntry
) -> None:
    """Without a station nearby the model's current conditions are used."""
    await _setup(hass, mock_config_entry)
    state = hass.states.get(WEATHER)
    # Cloud cover of the current hour (75%), not `currently` (okta / 100)
    assert state.state == "cloudy"
    assert state.attributes["temperature"] == 10.3
    assert state.attributes["humidity"] == 93.0
    assert state.attributes["cloud_coverage"] == 75.0
    assert state.attributes["uv_index"] == 0.05
    # The model decides, so its own icon code is used
    assert state.attributes["icon_code"] == "J003D"

    temperature = hass.states.get("sensor.utrecht_temperature")
    assert temperature.state == "10.3"
    assert temperature.attributes["source"] == "forecast"
    assert hass.states.get("sensor.utrecht_cloud_cover").state == "75.0"
    assert hass.states.get("sensor.utrecht_wind_direction").state == "282.5"
    # Station-only values stay unavailable
    assert (
        hass.states.get("sensor.utrecht_observation_station").state
        == STATE_UNAVAILABLE
    )
    assert (
        hass.states.get("sensor.utrecht_precipitation_last_hour").state
        == STATE_UNAVAILABLE
    )


@pytest.mark.parametrize("observation_fixture", ["observation_synop.json"])
async def test_synop_no_weather_uses_model_condition(
    hass: HomeAssistant, mock_client: AsyncMock, mock_config_entry: MockConfigEntry
) -> None:
    """A SYNOP station without cloud cover reports ww=0: use the model."""
    await _setup(hass, mock_config_entry)
    state = hass.states.get(WEATHER)
    assert state.state == "cloudy"
    assert state.attributes["temperature"] == 11.9
    # Wind from the station, gust from maximumWindGust10m10min
    assert state.attributes["wind_gust_speed"] == pytest.approx(33.84, abs=0.01)


@pytest.mark.parametrize("observation_fixture", ["observation_bilt_hourly.json"])
async def test_wawa_offset(
    hass: HomeAssistant, mock_client: AsyncMock, mock_config_entry: MockConfigEntry
) -> None:
    """Infoplaza reports wawa + 100; 181 is a slight rain shower."""
    await _setup(hass, mock_config_entry)
    assert hass.states.get(WEATHER).state == "rainy"
    # Station without wind: wind from the model
    assert hass.states.get(WEATHER).attributes["wind_bearing"] == 282.5
    bearing = hass.states.get("sensor.utrecht_wind_direction")
    assert bearing.state == "282.5"
    assert bearing.attributes["source"] == "forecast"


async def test_sensors(
    hass: HomeAssistant, mock_client: AsyncMock, mock_config_entry: MockConfigEntry
) -> None:
    """Observation sensors expose station values."""
    await _setup(hass, mock_config_entry)
    temperature = hass.states.get("sensor.utrecht_temperature")
    assert temperature.state == "10.2"
    assert temperature.attributes["source"] == "observation"
    # Model-only sensors
    assert hass.states.get("sensor.utrecht_apparent_temperature").state == "10.3"
    assert (
        hass.states.get("sensor.utrecht_precipitation_probability").state == "0.0"
    )
    assert hass.states.get("sensor.utrecht_uv_index").state == "0.05"
    assert hass.states.get("sensor.utrecht_humidity").state == "93.0"
    assert hass.states.get("sensor.utrecht_precipitation_last_hour").state == "0.79"
    assert hass.states.get("sensor.utrecht_cloud_cover").state == "100.0"
    # 284.4 degrees at 5.19 m/s
    assert hass.states.get("sensor.utrecht_wind_direction_compass").state == "wnw"
    present = hass.states.get("sensor.utrecht_present_weather")
    assert present.state == "Drizzle and rain, moderate or heavy"
    assert present.attributes["wmo_code"] == 58
    station = hass.states.get("sensor.utrecht_observation_station")
    assert station.state == "De Bilt"
    assert station.attributes["distance_km"] == 4.2
    assert (
        hass.states.get("sensor.utrecht_observation_time").state
        == "2026-12-10T15:20:00+00:00"
    )


async def test_forecasts(
    hass: HomeAssistant, mock_client: AsyncMock, mock_config_entry: MockConfigEntry
) -> None:
    """Hourly and daily forecasts are served through weather.get_forecasts."""
    await _setup(hass, mock_config_entry)

    hourly = await hass.services.async_call(
        WEATHER_DOMAIN,
        SERVICE_GET_FORECASTS,
        {"entity_id": WEATHER, "type": "hourly"},
        blocking=True,
        return_response=True,
    )
    items = hourly[WEATHER]["forecast"]
    assert len(items) == 2
    assert items[0]["datetime"] == "2026-12-10T15:00:00+00:00"
    assert items[0]["condition"] == "rainy"  # 0.52 mm/h at 65%
    assert items[0]["precipitation_probability"] == 65.0
    assert items[0]["is_daytime"] is True
    assert items[0]["icon_code"] == "D002D"
    assert items[1]["icon_code"] == "D001N"
    # 0.2 mm/h at 45%: dry, overcast
    assert items[1]["condition"] == "cloudy"
    assert items[1]["is_daytime"] is False

    daily = await hass.services.async_call(
        WEATHER_DOMAIN,
        SERVICE_GET_FORECASTS,
        {"entity_id": WEATHER, "type": "daily"},
        blocking=True,
        return_response=True,
    )
    items = daily[WEATHER]["forecast"]
    assert items[0]["temperature"] == 12
    assert items[0]["templow"] == 6
    assert items[0]["precipitation"] == 9.1
    assert items[0]["condition"] == "rainy"
    assert items[1]["condition"] == "partlycloudy"
    assert [item["icon_code"] for item in items] == ["D002D", "C001D"]


async def test_follows_zone(hass: HomeAssistant, mock_client: AsyncMock) -> None:
    """An entry for a zone uses the zone's current position."""
    hass.states.async_set("zone.work", "0", {"latitude": 52.09, "longitude": 5.12})
    entry = MockConfigEntry(
        domain="weeronline",
        title="Work",
        unique_id="zone.work",
        data={"api_key": "test-key", "entity_id": "zone.work"},
    )
    await _setup(hass, entry)
    mock_client.async_get_forecast.assert_called_with(
        52.09, 5.12, max_hourly=48, max_daily=10, max_minutely=120
    )

    # Zone moved to Amsterdam: next refresh uses the new position.
    hass.states.async_set("zone.work", "0", {"latitude": 52.37, "longitude": 4.9})
    await entry.runtime_data.forecast.async_refresh()
    await entry.runtime_data.observation.async_refresh()
    mock_client.async_get_forecast.assert_called_with(
        52.37, 4.9, max_hourly=48, max_daily=10, max_minutely=120
    )

    # Position lost: keep using the last known one.
    hass.states.async_set("zone.work", "unknown", {})
    await entry.runtime_data.observation.async_refresh()
    assert entry.runtime_data.observation.last_update_success
    mock_client.async_get_observation.assert_called_with(
        52.37, 4.9, source="weather", max_distance=50
    )


async def test_followed_entity_missing_at_start(
    hass: HomeAssistant, mock_client: AsyncMock
) -> None:
    """Without any known position setup is retried later."""
    entry = MockConfigEntry(
        domain="weeronline",
        unique_id="zone.gone",
        data={"api_key": "test-key", "entity_id": "zone.gone"},
    )
    await _setup(hass, entry)
    assert entry.state is ConfigEntryState.SETUP_RETRY


def _knmi_report(minutes_after_1520: int) -> dict:
    """The KNMI fixture with its report moved in time."""
    data = load_fixture("observation_knmi.json")
    data["observations"][0]["time"] += minutes_after_1520 * 60
    return data


async def test_observations_follow_station_reports(
    hass: HomeAssistant,
    mock_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
    freezer,
) -> None:
    """The next fetch is planned for the station's next report."""
    await _setup(hass, mock_config_entry)
    coordinator = mock_config_entry.runtime_data.observation
    # Report of 15:20 at 15:20; period unknown, assume 10 min: 15:20 + 10 + 5.
    assert coordinator.update_interval == timedelta(minutes=15)
    state = hass.states.get("sensor.utrecht_observation_time")
    assert state.attributes["update_interval"] == 15
    next_update = datetime(2026, 12, 10, 15, 35, tzinfo=UTC)
    assert state.attributes["next_update"] == next_update

    # Same report again: wait twice as long, at most an hour.
    freezer.move_to("2026-12-10T15:35:00+00:00")
    await coordinator.async_refresh()
    assert coordinator.update_interval == timedelta(minutes=30)
    await coordinator.async_refresh()
    assert coordinator.update_interval == timedelta(minutes=60)
    await coordinator.async_refresh()
    assert coordinator.update_interval == timedelta(minutes=60)

    # A new report 20 minutes after the previous one: period 20 minutes,
    # next report expected 16:00, fetched at 16:05.
    freezer.move_to("2026-12-10T15:42:00+00:00")
    mock_client.async_get_observation.return_value = _knmi_report(20)
    await coordinator.async_refresh()
    assert coordinator.update_interval == timedelta(minutes=23)

    # Back to every 10 minutes: never sooner than the minimum.
    freezer.move_to("2026-12-10T15:52:00+00:00")
    mock_client.async_get_observation.return_value = _knmi_report(30)
    await coordinator.async_refresh()
    assert coordinator.update_interval == timedelta(minutes=13)


@pytest.mark.parametrize(
    ("observation_fixture", "interval"),
    [
        # Hourly report of 15:00 at 15:20: next one is overdue, minimum wait.
        ("observation_synop.json", 10),
        # No station: nothing to wait for, the model fills in.
        ("observation_none.json", 60),
    ],
)
async def test_observation_interval_bounds(
    hass: HomeAssistant,
    mock_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
    interval: int,
) -> None:
    """Intervals stay between 10 and 60 minutes."""
    await _setup(hass, mock_config_entry)
    coordinator = mock_config_entry.runtime_data.observation
    assert coordinator.update_interval == timedelta(minutes=interval)


@pytest.mark.parametrize(
    ("local_time", "interval", "expected"),
    [
        # Day: unchanged.
        ("2026-12-11T12:00:00+01:00", 10, 10),
        # Night: at most hourly, longer waits are kept.
        ("2026-12-11T01:30:00+01:00", 10, 60),
        ("2026-12-11T00:00:00+01:00", 30, 60),
        # Shortly before 06:00: wait until the night ends, never below normal.
        ("2026-12-11T05:40:00+01:00", 10, 20),
        ("2026-12-11T05:40:00+01:00", 30, 30),
        ("2026-12-11T05:55:00+01:00", 10, 10),
        ("2026-12-11T06:00:00+01:00", 10, 10),
    ],
)
async def test_night_interval(
    hass: HomeAssistant, freezer, local_time: str, interval: int, expected: int
) -> None:
    """Between 00:00 and 06:00 local time fetches are at most hourly."""
    await hass.config.async_set_time_zone("Europe/Amsterdam")
    freezer.move_to(local_time)
    assert _night_interval(timedelta(minutes=interval)) == timedelta(
        minutes=expected
    )


async def test_forecast_slower_at_night(
    hass: HomeAssistant,
    mock_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
    freezer,
) -> None:
    """The forecast is fetched hourly at night and every 30 minutes by day."""
    await hass.config.async_set_time_zone("Europe/Amsterdam")
    await _setup(hass, mock_config_entry)
    coordinator = mock_config_entry.runtime_data.forecast
    freezer.move_to("2026-12-11T01:30:00+01:00")
    await coordinator.async_refresh()
    assert coordinator.update_interval == timedelta(minutes=60)
    freezer.move_to("2026-12-11T08:00:00+01:00")
    await coordinator.async_refresh()
    assert coordinator.update_interval == timedelta(minutes=30)


def _forecast_with_nowcast(wet_from: int | None) -> dict:
    """The forecast with a dry nowcast from 15:20, wet from minute wet_from."""
    data = load_fixture("forecast.json")
    start = int(datetime(2026, 12, 10, 15, 20, tzinfo=UTC).timestamp())
    data["minutely"] = []
    for minute in range(0, 120, 5):
        wet = wet_from is not None and minute >= wet_from
        data["minutely"].append(
            {
                "time": start + minute * 60,
                "precipIntensity": 0.6 if wet else 0,
                "precipProbability": 0.8 if wet else 0,
                "precipType": "rain",
            }
        )
    return data


@pytest.mark.parametrize(
    ("wet_from", "start", "next_hour", "interval"),
    [
        (None, "unknown", "off", 30),
        (75, "2026-12-10T16:35:00+00:00", "off", 10),
        (30, "2026-12-10T15:50:00+00:00", "on", 10),
        (0, "2026-12-10T15:20:00+00:00", "on", 10),
    ],
)
async def test_nowcast(
    hass: HomeAssistant,
    mock_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
    wet_from: int | None,
    start: str,
    next_hour: str,
    interval: int,
) -> None:
    """The nowcast tells when precipitation starts; wet, it is fetched sooner."""
    mock_client.async_get_forecast.return_value = _forecast_with_nowcast(wet_from)
    await _setup(hass, mock_config_entry)
    state = hass.states.get("sensor.utrecht_precipitation_expected")
    assert state.state == start
    assert len(state.attributes["forecast"]) == 24
    binary = hass.states.get("binary_sensor.utrecht_precipitation_next_hour")
    assert binary.state == next_hour
    assert mock_config_entry.runtime_data.forecast.update_interval == timedelta(
        minutes=interval
    )


async def test_today_sensors(
    hass: HomeAssistant, mock_client: AsyncMock, mock_config_entry: MockConfigEntry
) -> None:
    """Today's values come from the daily forecast item that has started."""
    await _setup(hass, mock_config_entry)
    assert hass.states.get("sensor.utrecht_max_temperature_today").state == "12"
    assert hass.states.get("sensor.utrecht_min_temperature_today").state == "6"
    assert hass.states.get("sensor.utrecht_precipitation_today").state == "9.1"
    assert (
        hass.states.get("sensor.utrecht_precipitation_probability_today").state
        == "95.0"
    )
    # 40 minutes left of 9 W/m², then 0
    radiation = hass.states.get("sensor.utrecht_radiation_remaining_today")
    assert float(radiation.state) == pytest.approx(6)
