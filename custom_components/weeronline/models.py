"""Normalize Infoplaza observation payloads.

Observation sources use different keys and units for the same quantity
(e.g. cloud cover in okta or percent, wind in windSpeed10m or
averageWindSpeed10m). This module maps them to one stable shape.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from homeassistant.util import dt as dt_util


def _first(values: dict[str, Any], *keys: str) -> float | None:
    """Return the first numeric value found for one of the keys."""
    for key in keys:
        value = values.get(key)
        if isinstance(value, bool):
            continue
        if isinstance(value, (int, float)):
            return float(value)
    return None


def _first_str(values: dict[str, Any], *keys: str) -> str | None:
    for key in keys:
        value = values.get(key)
        if isinstance(value, str) and value:
            return value
    return None


@dataclass(slots=True)
class Observation:
    """Normalized latest observation of one station."""

    station_id: int | str | None = None
    station_name: str | None = None
    station_distance: float | None = None
    station_latitude: float | None = None
    station_longitude: float | None = None
    observed_at: datetime | None = None
    temperature: float | None = None
    dew_point: float | None = None
    humidity: float | None = None
    pressure: float | None = None
    pressure_change_3h: float | None = None
    wind_speed: float | None = None
    wind_gust: float | None = None
    wind_bearing: float | None = None
    visibility: float | None = None
    cloud_cover: float | None = None
    precipitation_1h: float | None = None
    precipitation_intensity: float | None = None
    global_radiation: float | None = None
    sunshine_duration_1h: float | None = None
    snow_depth: float | None = None
    # Present weather, table and code (e.g. ("4680", 58) or ("4677", 61)).
    weather_table: str | None = None
    weather_code: int | None = None
    weather_description: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def has_station(self) -> bool:
        """Return True when a station with data was found."""
        return self.station_name is not None or self.station_id is not None


def _cloud_cover_percent(values: dict[str, Any]) -> float | None:
    value = _first(values, "cloudCoverTotal")
    if value is None:
        return None
    unit = values.get("cloudCoverTotalUnit") or values.get("cloudCoverUnit")
    if unit == "okta":
        # 9 okta means "sky obscured" (e.g. fog): treat as overcast.
        return round(min(value, 8) / 8 * 100, 1)
    return value


def _present_weather(
    values: dict[str, Any],
) -> tuple[str | None, int | None, str | None]:
    """Return (table, code, description) of the present weather."""
    # WMO table 4680 (automatic stations). Infoplaza reports wawa + 100.
    if (code := _first(values, "weatherTypeTable4680")) is not None:
        return (
            "4680",
            int(code),
            _first_str(values, "weatherTypeTable4680Description"),
        )
    if (wawa := _first(values, "wawa")) is not None:
        code = int(wawa)
        if code >= 100:
            code -= 100
        desc = _first_str(values, "weatherTypeDescription")
        return "4680", code, desc
    # WMO table 4677 (manned / SYNOP stations).
    if (ww := _first(values, "ww")) is not None:
        code = int(ww)
        if code >= 100:
            code -= 100
        return "4677", code, _first_str(values, "weatherTypeDescription")
    return None, None, _first_str(values, "weatherTypeDescription")


def current_hour(
    forecast: dict[str, Any], now: datetime | None = None
) -> dict[str, Any] | None:
    """Return the hourly forecast item covering now, if there is one.

    The first item is not always the current hour: for some locations the
    list starts hours earlier (at local midnight), and the forecast is only
    refreshed every 30 minutes.
    """
    timestamp = (now or dt_util.utcnow()).timestamp()
    for item in forecast.get("hourly") or []:
        start = item.get("time")
        if isinstance(start, (int, float)) and start <= timestamp < start + 3600:
            return item
    return None


def model_current(
    forecast: dict[str, Any] | None, now: datetime | None = None
) -> dict[str, Any]:
    """Return the model's current conditions from a forecast response.

    `currently` has no UV index or radiation, and its cloud cover is not
    usable: sometimes missing, sometimes a station's okta divided by 100
    (8 okta comes out as 0.08). Those come from the current hour instead.
    """
    if not forecast:
        return {}
    current = dict(forecast.get("currently") or {})
    current.pop("cloudCover", None)
    if (hour := current_hour(forecast, now)) is not None:
        for key in ("cloudCover", "uvIndex", "globalRadiation"):
            if key in hour:
                current[key] = hour[key]
    return current


def parse_observation(data: dict[str, Any]) -> Observation:
    """Parse a /v1/observations/point response."""
    station = data.get("station") or {}
    observations = data.get("observations") or []
    if not station or not observations:
        return Observation()

    latest = observations[0]
    values: dict[str, Any] = latest.get("values") or {}

    observed_at = None
    if isinstance(latest.get("time"), (int, float)):
        observed_at = datetime.fromtimestamp(latest["time"], tz=UTC)

    table, code, description = _present_weather(values)

    return Observation(
        station_id=station.get("id"),
        station_name=station.get("name"),
        station_distance=station.get("distance"),
        station_latitude=station.get("lat"),
        station_longitude=station.get("lng"),
        observed_at=observed_at,
        temperature=_first(values, "airTemperature2m"),
        dew_point=_first(values, "dewPointTemperature2m"),
        humidity=_first(values, "relativeHumidity2m"),
        pressure=_first(values, "meanSeaLevelPressure", "pressureSurface"),
        pressure_change_3h=_first(values, "pressureChange3h"),
        wind_speed=_first(values, "windSpeed10m", "averageWindSpeed10m"),
        wind_gust=_first(
            values,
            "windGust10m",
            "maximumWindGust10m10min",
            "maximumWindGust10m",
            "maximumWindGust10m60min",
        ),
        wind_bearing=_first(values, "windDirection10m"),
        visibility=_first(values, "visibility", "meteorologicalOpticalRange"),
        cloud_cover=_cloud_cover_percent(values),
        precipitation_1h=_first(values, "accumulatedPrecipitation1h"),
        precipitation_intensity=_first(values, "precipitationIntensity10min"),
        global_radiation=_first(
            values, "globalRadiatonSurface", "globalRadiationSurface"
        ),
        sunshine_duration_1h=_first(values, "sunshineDuration1h"),
        snow_depth=_first(values, "snowDepthTotal"),
        weather_table=table,
        weather_code=code,
        weather_description=description,
        raw=values,
    )
