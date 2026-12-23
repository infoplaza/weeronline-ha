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

from .const import NOWCAST_STEP, PRECIPITATION_THRESHOLD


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

    # The observation source that was queried, e.g. "knmi-minutely".
    source: str | None = None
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


def today(
    forecast: dict[str, Any] | None, now: datetime | None = None
) -> dict[str, Any] | None:
    """Return the daily forecast item of the current day.

    Daily items start at the location's midnight: the last one that started.
    """
    timestamp = (now or dt_util.utcnow()).timestamp()
    current = None
    for item in (forecast or {}).get("daily") or []:
        start = item.get("time")
        if isinstance(start, (int, float)) and start <= timestamp:
            current = item
    return current


def radiation_remaining_today(
    forecast: dict[str, Any] | None, now: datetime | None = None
) -> float | None:
    """Return the global radiation still expected today, in Wh/m².

    The hourly W/m² from now until the next day starts, the current hour
    counted for the part that is left. Not the daily globalRadiationSum: its
    unit is not documented and it does not match the sum of the hours.
    """
    timestamp = (now or dt_util.utcnow()).timestamp()
    day_end = next(
        (
            start
            for item in (forecast or {}).get("daily") or []
            if isinstance(start := item.get("time"), (int, float))
            and start > timestamp
        ),
        None,
    )
    if day_end is None:
        return None
    total: float | None = None
    for item in (forecast or {}).get("hourly") or []:
        start, value = item.get("time"), item.get("globalRadiation")
        if not isinstance(start, (int, float)) or not isinstance(value, (int, float)):
            continue
        hours = (min(start + 3600, day_end) - max(start, timestamp)) / 3600
        if hours > 0:
            total = (total or 0) + value * hours
    return total


def nowcast(
    forecast: dict[str, Any] | None, now: datetime | None = None
) -> list[dict[str, Any]]:
    """Return the nowcast's 5-minute steps that have not ended yet."""
    timestamp = (now or dt_util.utcnow()).timestamp()
    step = NOWCAST_STEP.total_seconds()
    return [
        item
        for item in (forecast or {}).get("minutely") or []
        if isinstance(start := item.get("time"), (int, float))
        and start + step > timestamp
    ]


def is_wet(item: dict[str, Any]) -> bool:
    """Return whether a nowcast step has precipitation."""
    intensity = item.get("precipIntensity")
    return (
        isinstance(intensity, (int, float)) and intensity >= PRECIPITATION_THRESHOLD
    )


def precipitation_start(
    forecast: dict[str, Any] | None, now: datetime | None = None
) -> datetime | None:
    """Return when the first wet step of the nowcast starts, if any.

    In the past while it is already raining: the current step's start.
    """
    for item in nowcast(forecast, now):
        if is_wet(item):
            return dt_util.utc_from_timestamp(item["time"])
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


# Keys only full reports have. METARs, which the combined source mixes in
# at :25 and :55 for airports, have none of them.
FULL_REPORT_KEYS = (
    "relativeHumidity2m",
    "accumulatedPrecipitation1h",
    "wawa",
    "ww",
    "weatherTypeTable4680",
)
# Wind from a METAR newer than the full report is used: it is measured the
# same way. Its temperature (whole degrees), visibility (capped at 9999) and
# cloud cover are coarser than the full report's, so those are not.
NEWER_REPORT_KEYS = ("windSpeed10m", "windDirection10m", "windGust10m")
# Visibility 9999 is the METAR code for "10 km or more".
VISIBILITY_10KM_OR_MORE = 9999
# Sunshine of 10-minute reports is summed over the last hour.
SUNSHINE_REPORTS_PER_HOUR = 6


def _time(report: dict[str, Any]) -> float:
    value = report.get("time")
    return float(value) if isinstance(value, (int, float)) else 0.0


def _merged_values(reports: list[dict[str, Any]]) -> dict[str, Any]:
    """Return the values of the newest full report, with newer wind.

    Without a full report the newest report is used as it is.
    """
    newest = reports[0]
    full = next(
        (r for r in reports if any(k in (r.get("values") or {}) for k in FULL_REPORT_KEYS)),
        newest,
    )
    values = dict(full.get("values") or {})
    if full is not newest:
        newer = newest.get("values") or {}
        for key in NEWER_REPORT_KEYS:
            if key in newer:
                values[key] = newer[key]
    return values


def _sunshine_last_hour(reports: list[dict[str, Any]]) -> float | None:
    """Sum the 10-minute sunshine of the last hour, when all six are there."""
    start = _time(reports[0]) - 3600
    minutes = [
        value
        for report in reports
        if _time(report) > start
        and isinstance(value := (report.get("values") or {}).get("sunshineDuration"), (int, float))
    ]
    if len(minutes) != SUNSHINE_REPORTS_PER_HOUR:
        return None
    return float(sum(minutes))


def parse_observation(data: dict[str, Any]) -> Observation:
    """Parse a /v1/observations/point response of one or more reports.

    The observation time is that of the newest report, so fetches follow the
    station's reporting rhythm, also when values come from an older report.
    """
    station = data.get("station") or {}
    reports = sorted(data.get("observations") or [], key=_time, reverse=True)
    if not station or not reports:
        return Observation()

    latest = reports[0]
    values = _merged_values(reports)

    observed_at = None
    if isinstance(latest.get("time"), (int, float)):
        observed_at = datetime.fromtimestamp(latest["time"], tz=UTC)

    visibility = _first(values, "visibility", "meteorologicalOpticalRange")
    if visibility == VISIBILITY_10KM_OR_MORE:
        visibility = 10000.0

    sunshine = _first(values, "sunshineDuration1h")
    if sunshine is None:
        sunshine = _sunshine_last_hour(reports)

    table, code, description = _present_weather(values)

    return Observation(
        source=data.get("source"),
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
        visibility=visibility,
        cloud_cover=_cloud_cover_percent(values),
        precipitation_1h=_first(values, "accumulatedPrecipitation1h"),
        precipitation_intensity=_first(values, "precipitationIntensity10min"),
        global_radiation=_first(
            values, "globalRadiatonSurface", "globalRadiationSurface"
        ),
        sunshine_duration_1h=sunshine,
        snow_depth=_first(values, "snowDepthTotal"),
        weather_table=table,
        weather_code=code,
        weather_description=description,
        raw=values,
    )
