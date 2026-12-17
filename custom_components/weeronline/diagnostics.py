"""Diagnostics support for Weeronline."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_API_KEY, CONF_LATITUDE, CONF_LONGITUDE
from homeassistant.core import HomeAssistant

from .coordinator import WeeronlineConfigEntry

TO_REDACT = {
    CONF_API_KEY,
    CONF_LATITUDE,
    CONF_LONGITUDE,
    "latitude",
    "longitude",
    "location",
    "station_latitude",
    "station_longitude",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: WeeronlineConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    data = entry.runtime_data
    observation = data.observation.data
    return {
        "entry": async_redact_data(entry.as_dict(), TO_REDACT),
        "observation": (
            async_redact_data(asdict(observation), TO_REDACT) if observation else None
        ),
        "forecast": async_redact_data(data.forecast.data or {}, TO_REDACT),
    }
