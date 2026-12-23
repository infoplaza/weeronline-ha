"""Map Infoplaza data to Home Assistant weather conditions."""

from __future__ import annotations

import re
from typing import Any

from homeassistant.components.weather import (
    ATTR_CONDITION_CLEAR_NIGHT,
    ATTR_CONDITION_CLOUDY,
    ATTR_CONDITION_EXCEPTIONAL,
    ATTR_CONDITION_FOG,
    ATTR_CONDITION_HAIL,
    ATTR_CONDITION_LIGHTNING,
    ATTR_CONDITION_LIGHTNING_RAINY,
    ATTR_CONDITION_PARTLYCLOUDY,
    ATTR_CONDITION_POURING,
    ATTR_CONDITION_RAINY,
    ATTR_CONDITION_SNOWY,
    ATTR_CONDITION_SNOWY_RAINY,
    ATTR_CONDITION_SUNNY,
    ATTR_CONDITION_WINDY,
)

# Wind speed (m/s) from which a dry, otherwise calm condition is "windy" (7 Bft).
WINDY_THRESHOLD = 13.9
# Storm (lightning) distance in km considered "here".
LIGHTNING_DISTANCE_KM = 10
# Hourly precipitation thresholds (mm/h).
PRECIP_MIN = 0.1
PRECIP_POURING = 4.0
# Daily precipitation thresholds (mm/day).
DAILY_PRECIP_MIN = 1.0
DAILY_PRECIP_POURING = 20.0


def _ranges(*items: tuple[range, str]) -> dict[int, str]:
    mapping: dict[int, str] = {}
    for rng, condition in items:
        for code in rng:
            mapping[code] = condition
    return mapping


# WMO code table 4680, present weather reported by automatic stations.
WAWA_CONDITIONS = _ranges(
    (range(30, 36), ATTR_CONDITION_FOG),
    (range(40, 45), ATTR_CONDITION_RAINY),
    (range(45, 47), ATTR_CONDITION_SNOWY),
    (range(47, 49), ATTR_CONDITION_RAINY),
    (range(50, 63), ATTR_CONDITION_RAINY),
    (range(63, 64), ATTR_CONDITION_POURING),
    (range(64, 67), ATTR_CONDITION_RAINY),
    (range(67, 69), ATTR_CONDITION_SNOWY_RAINY),
    (range(70, 79), ATTR_CONDITION_SNOWY),
    (range(80, 83), ATTR_CONDITION_RAINY),
    (range(83, 85), ATTR_CONDITION_POURING),
    (range(85, 88), ATTR_CONDITION_SNOWY),
    (range(89, 90), ATTR_CONDITION_HAIL),
    (range(90, 91), ATTR_CONDITION_LIGHTNING_RAINY),
    (range(91, 92), ATTR_CONDITION_LIGHTNING),
    (range(92, 97), ATTR_CONDITION_LIGHTNING_RAINY),
    (range(99, 100), ATTR_CONDITION_EXCEPTIONAL),
)

# WMO code table 4677, present weather reported by manned / SYNOP stations.
WW_CONDITIONS = _ranges(
    (range(11, 13), ATTR_CONDITION_FOG),
    (range(13, 14), ATTR_CONDITION_LIGHTNING),
    (range(17, 18), ATTR_CONDITION_LIGHTNING),
    (range(18, 19), ATTR_CONDITION_WINDY),
    (range(19, 20), ATTR_CONDITION_EXCEPTIONAL),
    (range(30, 36), ATTR_CONDITION_EXCEPTIONAL),
    (range(36, 40), ATTR_CONDITION_SNOWY),
    (range(40, 50), ATTR_CONDITION_FOG),
    (range(50, 64), ATTR_CONDITION_RAINY),
    (range(64, 66), ATTR_CONDITION_POURING),
    (range(66, 68), ATTR_CONDITION_RAINY),
    (range(68, 70), ATTR_CONDITION_SNOWY_RAINY),
    (range(70, 80), ATTR_CONDITION_SNOWY),
    (range(80, 81), ATTR_CONDITION_RAINY),
    (range(81, 83), ATTR_CONDITION_POURING),
    (range(83, 85), ATTR_CONDITION_SNOWY_RAINY),
    (range(85, 87), ATTR_CONDITION_SNOWY),
    (range(87, 91), ATTR_CONDITION_HAIL),
    (range(91, 95), ATTR_CONDITION_RAINY),
    (range(95, 100), ATTR_CONDITION_LIGHTNING_RAINY),
)

PRECIP_TYPE_CONDITIONS = {
    "rain": ATTR_CONDITION_RAINY,
    "snow": ATTR_CONDITION_SNOWY,
    "sleet": ATTR_CONDITION_SNOWY_RAINY,
    "hail": ATTR_CONDITION_HAIL,
}


def condition_from_weather_code(table: str | None, code: int | None) -> str | None:
    """Return the condition for a WMO present weather code, if it is significant."""
    if code is None:
        return None
    if table == "4680":
        return WAWA_CONDITIONS.get(code)
    if table == "4677":
        return WW_CONDITIONS.get(code)
    return None


def condition_from_cloud_cover(
    cloud_cover: float | None, is_daytime: bool
) -> str | None:
    """Return the dry condition for a cloud cover fraction (0-1)."""
    if cloud_cover is None:
        return None
    if cloud_cover < 0.2:
        return ATTR_CONDITION_SUNNY if is_daytime else ATTR_CONDITION_CLEAR_NIGHT
    if cloud_cover < 0.7:
        return ATTR_CONDITION_PARTLYCLOUDY
    return ATTR_CONDITION_CLOUDY


def is_daytime_from_icon(item: dict[str, Any]) -> bool | None:
    """Return day/night from the extended icon code suffix (D or N), if present."""
    icon = item.get("iconExtended")
    if isinstance(icon, str) and icon[-1:] in ("D", "N"):
        return icon[-1] == "D"
    return None


def condition_from_forecast_item(
    item: dict[str, Any], is_daytime: bool, *, daily: bool = False
) -> str | None:
    """Derive a condition from a forecast item (currently, hourly or daily)."""
    storm_distance = item.get("nearestStormDistance")
    intensity = item.get("precipIntensity") or 0
    probability = item.get("precipProbability")
    precip_type = item.get("precipType") or "rain"

    minimum = DAILY_PRECIP_MIN if daily else PRECIP_MIN
    pouring = DAILY_PRECIP_POURING if daily else PRECIP_POURING
    wet = intensity >= minimum and (probability is None or probability >= 0.5)

    if (
        not daily
        and isinstance(storm_distance, (int, float))
        and storm_distance <= LIGHTNING_DISTANCE_KM
    ):
        return ATTR_CONDITION_LIGHTNING_RAINY if wet else ATTR_CONDITION_LIGHTNING

    if wet:
        condition = PRECIP_TYPE_CONDITIONS.get(precip_type, ATTR_CONDITION_RAINY)
        if condition == ATTR_CONDITION_RAINY and intensity >= pouring:
            return ATTR_CONDITION_POURING
        return condition

    visibility = item.get("visibility")
    if not daily and isinstance(visibility, (int, float)) and visibility < 1000:
        return ATTR_CONDITION_FOG

    wind = item.get("windSpeed")
    if isinstance(wind, (int, float)) and wind >= WINDY_THRESHOLD:
        return ATTR_CONDITION_WINDY

    if daily:
        is_daytime = True
    return condition_from_cloud_cover(item.get("cloudCover"), is_daytime)


# Infoplaza extended icon codes (see the icon set's icons.json): a letter for
# the weather type, a variant number and D or N for day or night.
ICON_CODE = re.compile(r"[A-Z]\d{3}[DN]")

# A representative icon for each Home Assistant condition, used when the
# condition comes from a station rather than from an icon code.
CONDITION_ICON_CODES = {
    ATTR_CONDITION_SUNNY: "A001",
    ATTR_CONDITION_CLEAR_NIGHT: "A001",
    ATTR_CONDITION_PARTLYCLOUDY: "A003",
    ATTR_CONDITION_CLOUDY: "A005",
    ATTR_CONDITION_FOG: "B003",
    ATTR_CONDITION_WINDY: "B004",
    ATTR_CONDITION_EXCEPTIONAL: "B004",
    ATTR_CONDITION_RAINY: "D002",
    ATTR_CONDITION_POURING: "D004",
    ATTR_CONDITION_SNOWY_RAINY: "F002",
    ATTR_CONDITION_SNOWY: "H002",
    ATTR_CONDITION_HAIL: "I002",
    ATTR_CONDITION_LIGHTNING: "K001",
    ATTR_CONDITION_LIGHTNING_RAINY: "K003",
}


def icon_code(item: dict[str, Any]) -> str | None:
    """Return the extended icon code of a forecast item, if valid."""
    code = item.get("iconExtended")
    if isinstance(code, str) and ICON_CODE.fullmatch(code):
        return code
    return None


def icon_code_for_condition(condition: str | None, is_daytime: bool) -> str | None:
    """Return an icon code that shows a Home Assistant condition."""
    if (code := CONDITION_ICON_CODES.get(condition or "")) is None:
        return None
    return code + ("D" if is_daytime else "N")
