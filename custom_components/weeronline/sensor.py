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

from .const import ATTRIBUTION
from .coordinator import WeeronlineConfigEntry, WeeronlineObservationCoordinator
from .entity import device_info
from .models import Observation


@dataclass(frozen=True, kw_only=True)
class WeeronlineSensorEntityDescription(SensorEntityDescription):
    """Describes a Weeronline observation sensor."""

    value_fn: Callable[[Observation], float | str | datetime | None]
    attrs_fn: Callable[[Observation], dict[str, Any]] | None = None


SENSORS: tuple[WeeronlineSensorEntityDescription, ...] = (
    WeeronlineSensorEntityDescription(
        key="temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        value_fn=lambda o: o.temperature,
    ),
    WeeronlineSensorEntityDescription(
        key="dew_point",
        translation_key="dew_point",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        value_fn=lambda o: o.dew_point,
    ),
    WeeronlineSensorEntityDescription(
        key="humidity",
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        value_fn=lambda o: o.humidity,
    ),
    WeeronlineSensorEntityDescription(
        key="pressure",
        device_class=SensorDeviceClass.ATMOSPHERIC_PRESSURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPressure.HPA,
        value_fn=lambda o: o.pressure,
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
        device_class=SensorDeviceClass.WIND_SPEED,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfSpeed.METERS_PER_SECOND,
        value_fn=lambda o: o.wind_speed,
    ),
    WeeronlineSensorEntityDescription(
        key="wind_gust",
        translation_key="wind_gust",
        device_class=SensorDeviceClass.WIND_SPEED,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfSpeed.METERS_PER_SECOND,
        value_fn=lambda o: o.wind_gust,
    ),
    WeeronlineSensorEntityDescription(
        key="wind_bearing",
        translation_key="wind_bearing",
        device_class=SensorDeviceClass.WIND_DIRECTION,
        state_class=SensorStateClass.MEASUREMENT_ANGLE,
        native_unit_of_measurement=DEGREE,
        value_fn=lambda o: o.wind_bearing,
    ),
    WeeronlineSensorEntityDescription(
        key="visibility",
        translation_key="visibility",
        device_class=SensorDeviceClass.DISTANCE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfLength.METERS,
        suggested_unit_of_measurement=UnitOfLength.KILOMETERS,
        value_fn=lambda o: o.visibility,
    ),
    WeeronlineSensorEntityDescription(
        key="cloud_cover",
        translation_key="cloud_cover",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        value_fn=lambda o: o.cloud_cover,
    ),
    WeeronlineSensorEntityDescription(
        key="precipitation_1h",
        translation_key="precipitation_1h",
        device_class=SensorDeviceClass.PRECIPITATION,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPrecipitationDepth.MILLIMETERS,
        value_fn=lambda o: o.precipitation_1h,
    ),
    WeeronlineSensorEntityDescription(
        key="precipitation_intensity",
        device_class=SensorDeviceClass.PRECIPITATION_INTENSITY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfVolumetricFlux.MILLIMETERS_PER_HOUR,
        value_fn=lambda o: o.precipitation_intensity,
    ),
    WeeronlineSensorEntityDescription(
        key="global_radiation",
        translation_key="global_radiation",
        device_class=SensorDeviceClass.IRRADIANCE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfIrradiance.WATTS_PER_SQUARE_METER,
        entity_registry_enabled_default=False,
        value_fn=lambda o: o.global_radiation,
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
        key="weather_description",
        translation_key="weather_description",
        value_fn=lambda o: o.weather_description,
        attrs_fn=lambda o: {
            "wmo_code_table": o.weather_table,
            "wmo_code": o.weather_code,
        },
    ),
    WeeronlineSensorEntityDescription(
        key="station",
        translation_key="station",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda o: o.station_name,
        attrs_fn=lambda o: {
            "station_id": o.station_id,
            "distance_km": o.station_distance,
            "latitude": o.station_latitude,
            "longitude": o.station_longitude,
        },
    ),
    WeeronlineSensorEntityDescription(
        key="observation_time",
        translation_key="observation_time",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda o: o.observed_at,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WeeronlineConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up observation sensors."""
    coordinator = entry.runtime_data.observation
    async_add_entities(
        WeeronlineObservationSensor(coordinator, entry, description)
        for description in SENSORS
    )


class WeeronlineObservationSensor(
    CoordinatorEntity[WeeronlineObservationCoordinator], SensorEntity
):
    """A value measured by the nearest observation station."""

    _attr_attribution = ATTRIBUTION
    _attr_has_entity_name = True
    entity_description: WeeronlineSensorEntityDescription

    def __init__(
        self,
        coordinator: WeeronlineObservationCoordinator,
        entry: WeeronlineConfigEntry,
        description: WeeronlineSensorEntityDescription,
    ) -> None:
        """Initialize."""
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = device_info(entry)

    @property
    def available(self) -> bool:
        """Unavailable when the station does not report this value."""
        return (
            super().available
            and self.coordinator.data is not None
            and self.entity_description.value_fn(self.coordinator.data) is not None
        )

    @property
    def native_value(self) -> float | str | datetime | None:
        """Return the observed value."""
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return extra attributes."""
        if self.entity_description.attrs_fn is None or self.coordinator.data is None:
            return None
        return self.entity_description.attrs_fn(self.coordinator.data)
