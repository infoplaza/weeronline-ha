"""Unit tests for parsing and condition mapping."""

from __future__ import annotations

import pytest

from custom_components.weeronline.conditions import (
    condition_from_forecast_item,
    condition_from_weather_code,
)
from custom_components.weeronline.models import parse_observation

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
