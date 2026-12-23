"""Binary sensors for Weeronline."""

from __future__ import annotations

from datetime import timedelta

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import ATTRIBUTION
from .coordinator import WeeronlineConfigEntry, WeeronlineForecastCoordinator
from .entity import device_info
from .models import precipitation_start

NEXT_HOUR = timedelta(hours=1)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WeeronlineConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the binary sensors."""
    async_add_entities([WeeronlinePrecipitationNextHourSensor(entry)])


class WeeronlinePrecipitationNextHourSensor(
    CoordinatorEntity[WeeronlineForecastCoordinator], BinarySensorEntity
):
    """On when the nowcast expects precipitation within the next hour."""

    _attr_attribution = ATTRIBUTION
    _attr_has_entity_name = True
    _attr_translation_key = "precipitation_next_hour"

    def __init__(self, entry: WeeronlineConfigEntry) -> None:
        """Initialize."""
        super().__init__(entry.runtime_data.forecast)
        self._attr_unique_id = f"{entry.entry_id}_precipitation_next_hour"
        self._attr_device_info = device_info(entry)

    @property
    def is_on(self) -> bool:
        """Return whether precipitation starts within the hour (or has)."""
        start = precipitation_start(self.coordinator.data)
        return start is not None and start < dt_util.utcnow() + NEXT_HOUR
