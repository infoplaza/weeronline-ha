"""Base entity helpers for Weeronline."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo

from .const import DOMAIN, MANUFACTURER
from .coordinator import WeeronlineConfigEntry


def device_info(entry: WeeronlineConfigEntry) -> DeviceInfo:
    """Return the device info shared by all entities of one location."""
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name=entry.title,
        manufacturer=MANUFACTURER,
        model="Dataplatform API",
        entry_type=DeviceEntryType.SERVICE,
        configuration_url="https://platform.infoplaza.com/",
    )
