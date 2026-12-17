"""Resolve the location an entry follows."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from homeassistant.const import (
    ATTR_LATITUDE,
    ATTR_LONGITUDE,
    CONF_ENTITY_ID,
    CONF_LATITUDE,
    CONF_LONGITUDE,
)
from homeassistant.core import HomeAssistant


def entity_coordinates(
    hass: HomeAssistant, entity_id: str
) -> tuple[float, float] | None:
    """Return the coordinates of a zone, if known."""
    if (state := hass.states.get(entity_id)) is None:
        return None
    lat = state.attributes.get(ATTR_LATITUDE)
    lon = state.attributes.get(ATTR_LONGITUDE)
    if isinstance(lat, (int, float)) and isinstance(lon, (int, float)):
        return float(lat), float(lon)
    return None


def resolve_coordinates(
    hass: HomeAssistant, data: Mapping[str, Any]
) -> tuple[float, float] | None:
    """Return the coordinates for config entry data, if they can be resolved."""
    if entity_id := data.get(CONF_ENTITY_ID):
        return entity_coordinates(hass, entity_id)
    return float(data[CONF_LATITUDE]), float(data[CONF_LONGITUDE])
