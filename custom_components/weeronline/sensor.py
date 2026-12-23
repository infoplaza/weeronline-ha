"""Observation sensors for Weeronline."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    DEGREE,
    PERCENTAGE,
    UV_INDEX,
    EntityCategory,
    UnitOfIrradiance,
    UnitOfLength,
    UnitOfPrecipitationDepth,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTemperature,
    UnitOfTime,
    UnitOfVolumetricFlux,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import ATTRIBUTION
from .coordinator import (
    WeeronlineConfigEntry,
    WeeronlineForecastCoordinator,
    WeeronlineObservationCoordinator,
)
from .entity import device_info
from .models import (
    Observation,
    model_current,
    nowcast,
    precipitation_start,
    radiation_remaining_today,
    today,
)
from .present_weather import PresentWeather, present_weather

type SensorValue = float | str | datetime | None


def _num(key: str) -> Callable[[dict[str, Any]], float | None]:
    """Read a number from the model's current conditions."""

    def get(current: dict[str, Any]) -> float | None:
        value = current.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return value
        return None

    return get


# 16 compass points of 22.5 degrees each, clockwise from north.
COMPASS_POINTS = (
    "n", "nne", "ne", "ene", "e", "ese", "se", "sse",
    "s", "ssw", "sw", "wsw", "w", "wnw", "nw", "nnw",
)  # fmt: skip
CALM = "calm"
# Beaufort 0: below 0.3 m/s the direction means nothing.
CALM_SPEED = 0.3


def compass(bearing: float | None, speed: float | None) -> str | None:
    """Return the compass point of a wind direction, or calm."""
    if speed is not None and speed < CALM_SPEED:
        return CALM
    if bearing is None:
        return None
    # Boundaries go to the next point clockwise: 11.25 is NNE.
    return COMPASS_POINTS[int(bearing % 360 / 22.5 + 0.5) % 16]


def _pct(key: str) -> Callable[[dict[str, Any]], float | None]:
    """Read a 0-1 fraction from the model's current conditions as percent."""
    get = _num(key)
    return lambda current: None if (v := get(current)) is None else round(v * 100, 1)


@dataclass(frozen=True, kw_only=True)
class WeeronlineSensorEntityDescription(SensorEntityDescription):
    """Describes a Weeronline sensor.

    value_fn reads the station observation, model_fn the model's current
    conditions. With both, the station wins and the model fills its gaps.
    The source attribute tells which one the value came from.
    """

    value_fn: Callable[[Observation], SensorValue] | None = None
    model_fn: Callable[[dict[str, Any]], SensorValue] | None = None
    attrs_fn: (
        Callable[[Observation | None, dict[str, Any]], dict[str, Any]] | None
    ) = None
    coordinator_attrs_fn: (
        Callable[[WeeronlineObservationCoordinator], dict[str, Any]] | None
    ) = None


SENSORS: tuple[WeeronlineSensorEntityDescription, ...] = (
    WeeronlineSensorEntityDescription(
        key="temperature",
        translation_key="temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        value_fn=lambda o: o.temperature,
        model_fn=_num("temperature"),
    ),
    WeeronlineSensorEntityDescription(
        key="apparent_temperature",
        translation_key="apparent_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        model_fn=_num("apparentTemperature"),
    ),
    WeeronlineSensorEntityDescription(
        key="dew_point",
        translation_key="dew_point",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        value_fn=lambda o: o.dew_point,
        model_fn=_num("dewPoint"),
    ),
    WeeronlineSensorEntityDescription(
        key="humidity",
        translation_key="humidity",
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=0,
        value_fn=lambda o: o.humidity,
        model_fn=_pct("humidity"),
    ),
    WeeronlineSensorEntityDescription(
        key="pressure",
        translation_key="pressure",
        device_class=SensorDeviceClass.ATMOSPHERIC_PRESSURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPressure.HPA,
        suggested_display_precision=0,
        value_fn=lambda o: o.pressure,
        model_fn=_num("pressure"),
    ),
    WeeronlineSensorEntityDescription(
        key="pressure_change_3h",
        translation_key="pressure_change_3h",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPressure.HPA,
        entity_registry_enabled_default=False,
        value_fn=lambda o: o.pressure_change_3h,
    ),
    WeeronlineSensorEntityDescription(
        key="wind_speed",
        translation_key="wind_speed",
        device_class=SensorDeviceClass.WIND_SPEED,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfSpeed.METERS_PER_SECOND,
        suggested_display_precision=0,
        value_fn=lambda o: o.wind_speed,
        model_fn=_num("windSpeed"),
    ),
    WeeronlineSensorEntityDescription(
        key="wind_gust",
        translation_key="wind_gust",
        device_class=SensorDeviceClass.WIND_SPEED,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfSpeed.METERS_PER_SECOND,
        suggested_display_precision=0,
        value_fn=lambda o: o.wind_gust,
        model_fn=_num("windGust"),
    ),
    WeeronlineSensorEntityDescription(
        key="wind_bearing",
        translation_key="wind_bearing",
        device_class=SensorDeviceClass.WIND_DIRECTION,
        state_class=SensorStateClass.MEASUREMENT_ANGLE,
        native_unit_of_measurement=DEGREE,
        suggested_display_precision=0,
        value_fn=lambda o: o.wind_bearing,
        model_fn=_num("windBearing"),
    ),
    WeeronlineSensorEntityDescription(
        key="wind_compass",
        translation_key="wind_compass",
        device_class=SensorDeviceClass.ENUM,
        options=[*COMPASS_POINTS, CALM],
        value_fn=lambda o: compass(o.wind_bearing, o.wind_speed),
        model_fn=lambda c: compass(_num("windBearing")(c), _num("windSpeed")(c)),
    ),
    WeeronlineSensorEntityDescription(
        key="visibility",
        translation_key="visibility",
        device_class=SensorDeviceClass.DISTANCE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfLength.METERS,
        suggested_unit_of_measurement=UnitOfLength.KILOMETERS,
        suggested_display_precision=1,
        value_fn=lambda o: o.visibility,
        model_fn=_num("visibility"),
    ),
    WeeronlineSensorEntityDescription(
        key="cloud_cover",
        translation_key="cloud_cover",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=0,
        value_fn=lambda o: o.cloud_cover,
        model_fn=_pct("cloudCover"),
    ),
    WeeronlineSensorEntityDescription(
        key="precipitation_1h",
        translation_key="precipitation_1h",
        device_class=SensorDeviceClass.PRECIPITATION,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPrecipitationDepth.MILLIMETERS,
        suggested_display_precision=1,
        value_fn=lambda o: o.precipitation_1h,
    ),
    WeeronlineSensorEntityDescription(
        key="precipitation_intensity",
        translation_key="precipitation_intensity",
        device_class=SensorDeviceClass.PRECIPITATION_INTENSITY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfVolumetricFlux.MILLIMETERS_PER_HOUR,
        suggested_display_precision=1,
        value_fn=lambda o: o.precipitation_intensity,
        model_fn=_num("precipIntensity"),
    ),
    WeeronlineSensorEntityDescription(
        key="precipitation_probability",
        translation_key="precipitation_probability",
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=0,
        model_fn=_pct("precipProbability"),
    ),
    WeeronlineSensorEntityDescription(
        key="uv_index",
        translation_key="uv_index",
        native_unit_of_measurement=UV_INDEX,
        suggested_display_precision=0,
        model_fn=_num("uvIndex"),
    ),
    WeeronlineSensorEntityDescription(
        key="global_radiation",
        translation_key="global_radiation",
        device_class=SensorDeviceClass.IRRADIANCE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfIrradiance.WATTS_PER_SQUARE_METER,
        suggested_display_precision=0,
        value_fn=lambda o: o.global_radiation,
        model_fn=_num("globalRadiation"),
    ),
    WeeronlineSensorEntityDescription(
        key="sunshine_duration_1h",
        translation_key="sunshine_duration_1h",
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        entity_registry_enabled_default=False,
        value_fn=lambda o: o.sunshine_duration_1h,
    ),
    WeeronlineSensorEntityDescription(
        key="lightning_distance",
        translation_key="lightning_distance",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        suggested_display_precision=0,
        entity_registry_enabled_default=False,
        model_fn=_num("nearestStormDistance"),
        attrs_fn=lambda _, current: {
            "bearing": _num("nearestStormBearing")(current),
        },
    ),
    WeeronlineSensorEntityDescription(
        key="weather_description",
        translation_key="weather_description",
        device_class=SensorDeviceClass.ENUM,
        options=[state.value for state in PresentWeather],
        value_fn=lambda o: present_weather(o.weather_table, o.weather_code)[0],
        attrs_fn=lambda o, _: {
            "intensity": (
                present_weather(o.weather_table, o.weather_code)[1] if o else None
            ),
            "wmo_code_table": o.weather_table if o else None,
            "wmo_code": o.weather_code if o else None,
        },
    ),
    WeeronlineSensorEntityDescription(
        key="station",
        translation_key="station",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda o: o.station_name,
        attrs_fn=lambda o, _: {
            "station_id": o.station_id if o else None,
            "distance_km": o.station_distance if o else None,
            "latitude": o.station_latitude if o else None,
            "longitude": o.station_longitude if o else None,
        },
    ),
    WeeronlineSensorEntityDescription(
        key="observation_source",
        translation_key="observation_source",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda o: o.source,
    ),
    WeeronlineSensorEntityDescription(
        key="observation_time",
        translation_key="observation_time",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda o: o.observed_at,
        coordinator_attrs_fn=lambda c: {
            "update_interval": (
                round(c.update_interval.total_seconds() / 60)
                if c.update_interval
                else None
            ),
            "next_update": c.next_update,
        },
    ),
)


@dataclass(frozen=True, kw_only=True)
class WeeronlineForecastSensorEntityDescription(SensorEntityDescription):
    """Describes a sensor of the model's forecast for today."""

    value_fn: Callable[[dict[str, Any]], SensorValue]


def _today(
    get: Callable[[dict[str, Any]], SensorValue],
) -> Callable[[dict[str, Any]], SensorValue]:
    """Read a value from today's daily forecast item."""
    return lambda forecast: None if (day := today(forecast)) is None else get(day)


TODAY_SENSORS: tuple[WeeronlineForecastSensorEntityDescription, ...] = (
    WeeronlineForecastSensorEntityDescription(
        key="temperature_high_today",
        translation_key="temperature_high_today",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        value_fn=_today(_num("temperatureHigh")),
    ),
    WeeronlineForecastSensorEntityDescription(
        key="temperature_low_today",
        translation_key="temperature_low_today",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        value_fn=_today(_num("temperatureLow")),
    ),
    WeeronlineForecastSensorEntityDescription(
        key="precipitation_today",
        translation_key="precipitation_today",
        device_class=SensorDeviceClass.PRECIPITATION,
        native_unit_of_measurement=UnitOfPrecipitationDepth.MILLIMETERS,
        suggested_display_precision=1,
        value_fn=_today(_num("precipIntensity")),
    ),
    WeeronlineForecastSensorEntityDescription(
        key="precipitation_probability_today",
        translation_key="precipitation_probability_today",
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=0,
        value_fn=_today(_pct("precipProbability")),
    ),
    WeeronlineForecastSensorEntityDescription(
        key="radiation_remaining_today",
        translation_key="radiation_remaining_today",
        native_unit_of_measurement="Wh/m²",
        suggested_display_precision=0,
        value_fn=radiation_remaining_today,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WeeronlineConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors."""
    async_add_entities(
        [
            *(WeeronlineSensor(entry, description) for description in SENSORS),
            *(
                WeeronlineForecastSensor(entry, description)
                for description in TODAY_SENSORS
            ),
            WeeronlinePrecipitationStartSensor(entry),
        ]
    )


class WeeronlineSensor(
    CoordinatorEntity[WeeronlineObservationCoordinator], SensorEntity
):
    """A value from the nearest station, or from the model where it has none."""

    _attr_attribution = ATTRIBUTION
    _attr_has_entity_name = True
    # Only the current fetch planning is useful, not its history.
    _unrecorded_attributes = frozenset({"update_interval", "next_update"})
    entity_description: WeeronlineSensorEntityDescription

    def __init__(
        self,
        entry: WeeronlineConfigEntry,
        description: WeeronlineSensorEntityDescription,
    ) -> None:
        """Initialize."""
        super().__init__(entry.runtime_data.observation)
        self._forecast_coordinator = entry.runtime_data.forecast
        self.entity_description = description
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = device_info(entry)

    async def async_added_to_hass(self) -> None:
        """Also update when the model's current conditions change."""
        await super().async_added_to_hass()
        if self.entity_description.model_fn is not None:
            self.async_on_remove(
                self._forecast_coordinator.async_add_listener(
                    self._handle_coordinator_update
                )
            )

    @property
    def _obs(self) -> Observation | None:
        if not self.coordinator.last_update_success:
            return None
        return self.coordinator.data

    @property
    def _current(self) -> dict[str, Any]:
        if not self._forecast_coordinator.last_update_success:
            return {}
        return model_current(self._forecast_coordinator.data)

    def _value(self) -> tuple[SensorValue, str | None]:
        """Return the value and where it came from (observation or forecast)."""
        description = self.entity_description
        if description.value_fn is not None and (obs := self._obs) is not None:
            if (value := description.value_fn(obs)) is not None:
                return value, "observation"
        if description.model_fn is not None:
            if (value := description.model_fn(self._current)) is not None:
                return value, "forecast"
        return None, None

    @property
    def available(self) -> bool:
        """Unavailable when neither the station nor the model has a value."""
        return self._value()[0] is not None

    @property
    def native_value(self) -> SensorValue:
        """Return the value."""
        return self._value()[0]

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return extra attributes."""
        description = self.entity_description
        attrs: dict[str, Any] = {}
        if description.entity_category is None:
            attrs["source"] = self._value()[1]
        if description.attrs_fn is not None:
            attrs.update(description.attrs_fn(self._obs, self._current))
        if description.coordinator_attrs_fn is not None:
            attrs.update(description.coordinator_attrs_fn(self.coordinator))
        return attrs or None


class WeeronlinePrecipitationStartSensor(
    CoordinatorEntity[WeeronlineForecastCoordinator], SensorEntity
):
    """When the nowcast expects precipitation, within the next two hours."""

    _attr_attribution = ATTRIBUTION
    _attr_has_entity_name = True
    _attr_translation_key = "precipitation_start"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    # The series is only useful as it is now, not as history.
    _unrecorded_attributes = frozenset({"forecast"})

    def __init__(self, entry: WeeronlineConfigEntry) -> None:
        """Initialize."""
        super().__init__(entry.runtime_data.forecast)
        self._attr_unique_id = f"{entry.entry_id}_precipitation_start"
        self._attr_device_info = device_info(entry)

    @property
    def native_value(self) -> datetime | None:
        """Return the start of the first wet step, unknown when dry."""
        return precipitation_start(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the nowcast's 5-minute steps."""
        return {
            "forecast": [
                {
                    "datetime": dt_util.utc_from_timestamp(item["time"]).isoformat(),
                    "precipitation": item.get("precipIntensity"),
                    "precipitation_probability": _pct("precipProbability")(item),
                    "precipitation_type": item.get("precipType"),
                }
                for item in nowcast(self.coordinator.data)
            ]
        }


class WeeronlineForecastSensor(
    CoordinatorEntity[WeeronlineForecastCoordinator], SensorEntity
):
    """A value from the model's forecast for today."""

    _attr_attribution = ATTRIBUTION
    _attr_has_entity_name = True
    entity_description: WeeronlineForecastSensorEntityDescription

    def __init__(
        self,
        entry: WeeronlineConfigEntry,
        description: WeeronlineForecastSensorEntityDescription,
    ) -> None:
        """Initialize."""
        super().__init__(entry.runtime_data.forecast)
        self.entity_description = description
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = device_info(entry)

    @property
    def native_value(self) -> SensorValue:
        """Return the value."""
        return self.entity_description.value_fn(self.coordinator.data or {})
