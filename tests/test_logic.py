"""Unit tests for parsing and condition mapping."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from custom_components.weeronline.conditions import (
    CONDITION_ICON_CODES,
    condition_from_forecast_item,
    condition_from_weather_code,
    icon_code,
    icon_code_for_condition,
)
from custom_components.weeronline.models import (
    model_current,
    parse_observation,
    radiation_remaining_today,
    today,
)
from custom_components.weeronline.sensor import compass

from .conftest import load_fixture


def test_parse_knmi() -> None:
    """KNMI 10-minute values are normalized."""
    obs = parse_observation(load_fixture("observation_knmi.json"))
    assert obs.station_name == "De Bilt"
    assert obs.wind_speed == 5.19
    assert obs.wind_gust == 9.42
    assert obs.visibility == 10200
    assert obs.cloud_cover == 100.0
    assert obs.global_radiation == 3
    assert (obs.weather_table, obs.weather_code) == ("4680", 58)


def test_parse_synop() -> None:
    """SYNOP values use table 4677 and alternative gust keys."""
    obs = parse_observation(load_fixture("observation_synop.json"))
    assert (obs.weather_table, obs.weather_code) == ("4677", 0)
    assert obs.wind_gust == 9.4
    assert obs.cloud_cover is None


def test_parse_no_station() -> None:
    """No station gives an empty observation."""
    obs = parse_observation(load_fixture("observation_none.json"))
    assert not obs.has_station
    assert obs.temperature is None


@pytest.mark.parametrize(
    ("table", "code", "expected"),
    [
        ("4680", 0, None),
        ("4680", 33, "fog"),
        ("4680", 63, "pouring"),
        ("4680", 68, "snowy-rainy"),
        ("4680", 71, "snowy"),
        ("4680", 89, "hail"),
        ("4680", 91, "lightning"),
        ("4680", 95, "lightning-rainy"),
        ("4677", 45, "fog"),
        ("4677", 61, "rainy"),
        ("4677", 65, "pouring"),
        ("4677", 95, "lightning-rainy"),
        (None, 61, None),
    ],
)
def test_weather_codes(table, code, expected) -> None:
    """WMO present weather codes map to HA conditions."""
    assert condition_from_weather_code(table, code) == expected


@pytest.mark.parametrize(
    ("item", "daytime", "expected"),
    [
        ({"cloudCover": 0.1}, True, "sunny"),
        ({"cloudCover": 0.1}, False, "clear-night"),
        ({"cloudCover": 0.5}, True, "partlycloudy"),
        ({"cloudCover": 0.9}, True, "cloudy"),
        ({"precipIntensity": 1, "precipProbability": 0.8}, True, "rainy"),
        ({"precipIntensity": 6, "precipProbability": 0.8}, True, "pouring"),
        (
            {"precipIntensity": 1, "precipProbability": 0.8, "precipType": "snow"},
            True,
            "snowy",
        ),
        (
            {"precipIntensity": 1, "precipProbability": 0.8, "nearestStormDistance": 3},
            True,
            "lightning-rainy",
        ),
        ({"visibility": 300, "cloudCover": 1}, True, "fog"),
        ({"windSpeed": 15, "cloudCover": 0.5}, True, "windy"),
    ],
)
def test_forecast_conditions(item, daytime, expected) -> None:
    """Forecast items map to HA conditions."""
    assert condition_from_forecast_item(item, daytime) == expected


def _at(hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, 10, hour, minute, tzinfo=UTC)


def test_model_current_cloud_cover() -> None:
    """Cloud cover comes from the current hour, never from `currently`."""
    forecast = load_fixture("forecast.json")
    # `currently` says 0.08 (8 okta / 100); hour 15:00 UTC says 0.75.
    assert forecast["currently"]["cloudCover"] == 0.08
    current = model_current(forecast, _at(15, 40))
    assert current["cloudCover"] == 0.75
    assert current["uvIndex"] == 0.05
    assert current["temperature"] == 10.3  # still from `currently`
    # Next hour (16:00 UTC)
    assert model_current(forecast, _at(16, 5))["cloudCover"] == 0.99


def test_model_current_no_matching_hour() -> None:
    """Without an hourly item for now there is no cloud cover at all."""
    forecast = load_fixture("forecast.json")
    current = model_current(forecast, _at(20))
    assert "cloudCover" not in current
    assert "uvIndex" not in current
    assert current["temperature"] == 10.3
    assert model_current(forecast, _at(14, 59)).get("cloudCover") is None


def test_icon_codes() -> None:
    """Icon codes are validated and every condition has one."""
    assert icon_code({"iconExtended": "A005D"}) == "A005D"
    assert icon_code({"iconExtended": "../x"}) is None
    assert icon_code({}) is None
    assert icon_code_for_condition("clear-night", False) == "A001N"
    assert icon_code_for_condition("pouring", True) == "D004D"
    assert icon_code_for_condition(None, True) is None


def test_condition_icons_exist() -> None:
    """Every mapped icon is shipped in both variants, day and night."""
    icons = Path(__file__).parents[1] / "custom_components/weeronline/frontend/icons"
    for code in CONDITION_ICON_CODES.values():
        for variant in ("light", "dark"):
            for suffix in ("D", "N"):
                assert (icons / variant / f"{code}{suffix}.svg").is_file()


@pytest.mark.parametrize(
    ("bearing", "speed", "expected"),
    [
        (0, 5, "n"),
        (11.2, 5, "n"),
        (11.25, 5, "nne"),
        (284.4, 5, "wnw"),
        (348.75, 5, "n"),
        (360, 5, "n"),
        (180, None, "s"),
        (180, 0.2, "calm"),
        (None, 0, "calm"),
        (None, 5, None),
    ],
)
def test_compass(
    bearing: float | None, speed: float | None, expected: str | None
) -> None:
    """Degrees map to 16 compass points, no wind to calm."""
    assert compass(bearing, speed) == expected


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        # The whole current hour (9 W/m²) and the next (0) are left
        ("2026-12-10T15:00:00+00:00", 9),
        ("2026-12-10T15:20:00+00:00", 6),
        # After the last daily item started there is no day end to sum to
        ("2026-12-10T23:30:00+00:00", None),
    ],
)
def test_radiation_remaining_today(now: str, expected: float | None) -> None:
    """Only the part of today that is left counts."""
    forecast = load_fixture("forecast.json")
    value = radiation_remaining_today(forecast, datetime.fromisoformat(now))
    assert value == (None if expected is None else pytest.approx(expected))


def test_today() -> None:
    """The daily item that started last is today's."""
    forecast = load_fixture("forecast.json")
    now = datetime(2026, 12, 10, 15, 20, tzinfo=UTC)
    assert today(forecast, now)["temperatureHigh"] == 12
    assert today(forecast, datetime(2026, 12, 9, 12, tzinfo=UTC)) is None
