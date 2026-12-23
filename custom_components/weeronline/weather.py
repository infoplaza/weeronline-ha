"""Weather entity for Weeronline."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from homeassistant.components.weather import (
    CoordinatorWeatherEntity,
    Forecast,
    WeatherEntityFeature,
)
from homeassistant.const import (
    UnitOfLength,
    UnitOfPrecipitationDepth,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.sun import is_up
from homeassistant.helpers.update_coordinator import TimestampDataUpdateCoordinator

from .conditions import (
    condition_from_cloud_cover,
    condition_from_forecast_item,
    condition_from_weather_code,
    icon_code,
    icon_code_for_condition,
    is_daytime_from_icon,
)
from .const import ATTRIBUTION
from .coordinator import (
    WeeronlineConfigEntry,
    WeeronlineForecastCoordinator,
    WeeronlineObservationCoordinator,
)
from .entity import device_info
from .models import model_current
from .present_weather import sky_icon_code, station_icon_code


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WeeronlineConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the weather entity."""
    async_add_entities([WeeronlineWeather(entry)])


def _pct(value: Any) -> float | None:
    """Convert a 0-1 fraction to percent."""
    if isinstance(value, (int, float)):
        return round(value * 100, 1)
    return None


def _iso(timestamp: Any) -> str | None:
    if isinstance(timestamp, (int, float)):
        return datetime.fromtimestamp(timestamp, tz=UTC).isoformat()
    return None


class WeeronlineWeather(
    CoordinatorWeatherEntity[
        WeeronlineObservationCoordinator,
        WeeronlineForecastCoordinator,
        WeeronlineForecastCoordinator,
        TimestampDataUpdateCoordinator[None],
    ]
):
    """Current conditions from the nearest station, forecasts from the model.

    Values the station does not measure (for example wind on some SYNOP
    stations, or apparent temperature) fall back to the model's current
    conditions from the forecast endpoint.
    """

    _attr_attribution = ATTRIBUTION
    _attr_has_entity_name = True
    _attr_name = None
    _attr_translation_key = "weeronline"
    # Only the current fetch planning is useful, not its history.
    _unrecorded_attributes = frozenset(
        {"forecast_update_interval", "forecast_next_update"}
    )
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_native_pressure_unit = UnitOfPressure.HPA
    _attr_native_wind_speed_unit = UnitOfSpeed.METERS_PER_SECOND
    _attr_native_visibility_unit = UnitOfLength.KILOMETERS
    _attr_native_precipitation_unit = UnitOfPrecipitationDepth.MILLIMETERS
    _attr_supported_features = (
        WeatherEntityFeature.FORECAST_DAILY | WeatherEntityFeature.FORECAST_HOURLY
    )

    def __init__(self, entry: WeeronlineConfigEntry) -> None:
        """Initialize."""
        data = entry.runtime_data
        super().__init__(
            data.observation,
            daily_coordinator=data.forecast,
            hourly_coordinator=data.forecast,
        )
        self._forecast_coordinator = data.forecast
        self._attr_unique_id = entry.entry_id
        self._attr_device_info = device_info(entry)

    async def async_added_to_hass(self) -> None:
        """Also refresh state when the model's current conditions change."""
        await super().async_added_to_hass()
        self.async_on_remove(
            self._forecast_coordinator.async_add_listener(self.async_write_ha_state)
        )

    @property
    def available(self) -> bool:
        """Available while either data source is working."""
        return (
            self.coordinator.last_update_success
            or self._forecast_coordinator.last_update_success
        )

    # -- helpers -----------------------------------------------------------
    @property
    def _obs(self):
        return self.coordinator.data if self.coordinator.last_update_success else None

    @property
    def _current(self) -> dict[str, Any]:
        return model_current(self._forecast_coordinator.data)

    def _pick(self, obs_attr: str, model_key: str) -> float | None:
        if (obs := self._obs) is not None:
            value = getattr(obs, obs_attr)
            if value is not None:
                return value
        value = self._current.get(model_key)
        return value if isinstance(value, (int, float)) else None

    def _is_daytime(self) -> bool:
        if (daytime := is_daytime_from_icon(self._current)) is not None:
            return daytime
        return is_up(self.hass)

    def _condition(self, daytime: bool) -> tuple[str | None, bool]:
        """Return the current condition and whether the station decided it."""
        obs = self._obs
        if obs is not None:
            if condition := condition_from_weather_code(
                obs.weather_table, obs.weather_code
            ):
                return condition, True
            # Station reports no significant weather: use its cloud cover.
            if obs.weather_code is not None and obs.cloud_cover is not None:
                return (
                    condition_from_cloud_cover(obs.cloud_cover / 100, daytime),
                    True,
                )
        if self._current:
            return condition_from_forecast_item(self._current, daytime), False
        if obs is not None and obs.cloud_cover is not None:
            return condition_from_cloud_cover(obs.cloud_cover / 100, daytime), True
        return None, False

    # -- current conditions ------------------------------------------------
    @property
    def condition(self) -> str | None:
        """Return the current condition."""
        return self._condition(self._is_daytime())[0]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the Infoplaza icon code and the forecast fetch planning.

        The icon is the model's own when the model decides the condition; when
        the station does, Infoplaza's icon for the station's present weather
        code, or for its cloud cover when the code reports no weather.
        """
        daytime = self._is_daytime()
        condition, from_station = self._condition(daytime)
        code = (
            self._station_icon_code(daytime)
            if from_station
            else icon_code(self._current)
        )
        interval = self._forecast_coordinator.update_interval
        return {
            "icon_code": code or icon_code_for_condition(condition, daytime),
            "forecast_update_interval": (
                round(interval.total_seconds() / 60) if interval else None
            ),
            "forecast_next_update": self._forecast_coordinator.next_update,
        }

    def _station_icon_code(self, daytime: bool) -> str | None:
        """Return Infoplaza's icon for the station's weather, or for its sky."""
        if (obs := self._obs) is None:
            return None
        if condition_from_weather_code(obs.weather_table, obs.weather_code):
            return station_icon_code(obs.weather_table, obs.weather_code, daytime)
        return sky_icon_code(obs.cloud_cover, daytime)

    @property
    def native_temperature(self) -> float | None:
        """Return the temperature."""
        return self._pick("temperature", "temperature")

    @property
    def native_apparent_temperature(self) -> float | None:
        """Return the apparent temperature (model)."""
        return self._current.get("apparentTemperature")

    @property
    def native_dew_point(self) -> float | None:
        """Return the dew point."""
        return self._pick("dew_point", "dewPoint")

    @property
    def humidity(self) -> float | None:
        """Return the relative humidity in percent."""
        if (obs := self._obs) is not None and obs.humidity is not None:
            return obs.humidity
        return _pct(self._current.get("humidity"))

    @property
    def native_pressure(self) -> float | None:
        """Return the sea level pressure."""
        return self._pick("pressure", "pressure")

    @property
    def native_wind_speed(self) -> float | None:
        """Return the wind speed."""
        return self._pick("wind_speed", "windSpeed")

    @property
    def native_wind_gust_speed(self) -> float | None:
        """Return the wind gust speed."""
        return self._pick("wind_gust", "windGust")

    @property
    def wind_bearing(self) -> float | None:
        """Return the wind bearing."""
        return self._pick("wind_bearing", "windBearing")

    @property
    def cloud_coverage(self) -> float | None:
        """Return the cloud coverage in percent."""
        if (obs := self._obs) is not None and obs.cloud_cover is not None:
            return obs.cloud_cover
        return _pct(self._current.get("cloudCover"))

    @property
    def native_visibility(self) -> float | None:
        """Return the visibility in km."""
        value = self._pick("visibility", "visibility")
        return round(value / 1000, 1) if value is not None else None

    @property
    def uv_index(self) -> float | None:
        """Return the UV index of the current hour (model)."""
        return self._current.get("uvIndex")

    # -- forecasts ---------------------------------------------------------
    @callback
    def _async_forecast_hourly(self) -> list[Forecast] | None:
        data = self._forecast_coordinator.data or {}
        forecasts: list[Forecast] = []
        for item in data.get("hourly") or []:
            if (time := _iso(item.get("time"))) is None:
                continue
            daytime = is_daytime_from_icon(item)
            condition = condition_from_forecast_item(
                item, True if daytime is None else daytime
            )
            forecasts.append(
                Forecast(
                    datetime=time,
                    condition=condition,
                    is_daytime=daytime,
                    native_temperature=item.get("temperature"),
                    native_apparent_temperature=item.get("apparentTemperature"),
                    native_dew_point=item.get("dewPoint"),
                    humidity=_pct(item.get("humidity")),
                    native_pressure=item.get("pressure"),
                    native_wind_speed=item.get("windSpeed"),
                    native_wind_gust_speed=item.get("windGust"),
                    wind_bearing=item.get("windBearing"),
                    cloud_coverage=_pct(item.get("cloudCover")),
                    uv_index=item.get("uvIndex"),
                    precipitation_probability=_pct(item.get("precipProbability")),
                    native_precipitation=item.get("precipIntensity"),
                    icon_code=icon_code(item)  # type: ignore[typeddict-unknown-key]
                    or icon_code_for_condition(condition, daytime is not False),
                )
            )
        return forecasts

    @callback
    def _async_forecast_daily(self) -> list[Forecast] | None:
        data = self._forecast_coordinator.data or {}
        forecasts: list[Forecast] = []
        for item in data.get("daily") or []:
            if (time := _iso(item.get("time"))) is None:
                continue
            condition = condition_from_forecast_item(item, True, daily=True)
            forecasts.append(
                Forecast(
                    datetime=time,
                    condition=condition,
                    native_temperature=item.get("temperatureHigh"),
                    native_templow=item.get("temperatureLow"),
                    native_apparent_temperature=item.get("apparentTemperature"),
                    native_dew_point=item.get("dewPoint"),
                    humidity=_pct(item.get("humidity")),
                    native_pressure=item.get("pressure"),
                    native_wind_speed=item.get("windSpeed"),
                    wind_bearing=item.get("windBearing"),
                    cloud_coverage=_pct(item.get("cloudCover")),
                    uv_index=item.get("uvIndex"),
                    precipitation_probability=_pct(item.get("precipProbability")),
                    # Daily precipIntensity is the expected total for the day (mm).
                    native_precipitation=item.get("precipIntensity"),
                    icon_code=icon_code(item)  # type: ignore[typeddict-unknown-key]
                    or icon_code_for_condition(condition, True),
                )
            )
        return forecasts
