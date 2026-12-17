"""Config flow tests."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import (
    CONF_API_KEY,
    CONF_ENTITY_ID,
    CONF_LATITUDE,
    CONF_LOCATION,
    CONF_LONGITUDE,
)
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.weeronline.api import (
    WeeronlineAuthError,
    WeeronlineConnectionError,
    WeeronlineRateLimitError,
)
from custom_components.weeronline.const import (
    CONF_LOCATION_TYPE,
    CONF_MAX_DISTANCE,
    CONF_OBSERVATION_SOURCE,
    DOMAIN,
)

USER_INPUT = {CONF_API_KEY: "test-key", CONF_LOCATION_TYPE: "coordinates"}
COORDS_INPUT = {CONF_LOCATION: {CONF_LATITUDE: 52.09, CONF_LONGITUDE: 5.12}}


async def _start(hass: HomeAssistant, user_input: dict | None = None):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input or USER_INPUT
    )


async def test_user_flow(hass: HomeAssistant, mock_client: AsyncMock) -> None:
    """A valid key creates an entry titled after the API's place name."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )
    assert result["step_id"] == "coordinates"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], COORDS_INPUT
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Utrecht"
    assert result["data"] == {
        CONF_API_KEY: "test-key",
        CONF_LATITUDE: 52.09,
        CONF_LONGITUDE: 5.12,
    }
    assert result["result"].unique_id == "52.0900_5.1200"


@pytest.mark.parametrize(
    ("side_effect", "error"),
    [
        (WeeronlineAuthError, "invalid_auth"),
        (WeeronlineConnectionError, "cannot_connect"),
        (WeeronlineRateLimitError("Call limit reached", 21600), "rate_limited"),
        (ValueError, "unknown"),
    ],
)
async def test_user_flow_errors(
    hass: HomeAssistant,
    mock_client: AsyncMock,
    side_effect: type | Exception,
    error: str,
) -> None:
    """Errors are shown and the user can recover."""
    mock_client.async_get_forecast.side_effect = side_effect
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], COORDS_INPUT
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {"base": error}

    mock_client.async_get_forecast.side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], COORDS_INPUT
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_already_configured(
    hass: HomeAssistant, mock_client: AsyncMock, mock_config_entry: MockConfigEntry
) -> None:
    """The same location cannot be added twice."""
    mock_config_entry.add_to_hass(hass)
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], COORDS_INPUT
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reauth(
    hass: HomeAssistant, mock_client: AsyncMock, mock_config_entry: MockConfigEntry
) -> None:
    """A new key can be entered after the old one is rejected."""
    mock_config_entry.add_to_hass(hass)
    result = await mock_config_entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"

    mock_client.async_get_forecast.side_effect = WeeronlineAuthError
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: "still-bad"}
    )
    assert result["errors"] == {"base": "invalid_auth"}

    mock_client.async_get_forecast.side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: "new-key"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert mock_config_entry.data[CONF_API_KEY] == "new-key"


async def test_options_flow(
    hass: HomeAssistant, mock_client: AsyncMock, mock_config_entry: MockConfigEntry
) -> None:
    """Options change the observation source and reload the entry."""
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(mock_config_entry.entry_id)
    assert result["step_id"] == "init"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {CONF_OBSERVATION_SOURCE: "knmi-minutely", CONF_MAX_DISTANCE: 25},
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert mock_config_entry.options[CONF_OBSERVATION_SOURCE] == "knmi-minutely"
    mock_client.async_get_observation.assert_called_with(
        52.09, 5.12, source="knmi-minutely", max_distance=25
    )


async def test_entity_flow_zone(hass: HomeAssistant, mock_client: AsyncMock) -> None:
    """Following a zone stores the entity and uses its name as title."""
    hass.states.async_set(
        "zone.home",
        "0",
        {"latitude": 52.09, "longitude": 5.12, "friendly_name": "Home"},
    )
    result = await _start(hass, {CONF_API_KEY: "test-key", CONF_LOCATION_TYPE: "zone"})
    assert result["step_id"] == "zone"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_ENTITY_ID: "zone.home"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Home"
    assert result["data"] == {CONF_API_KEY: "test-key", CONF_ENTITY_ID: "zone.home"}
    assert result["result"].unique_id == "zone.home"
    mock_client.async_get_forecast.assert_any_call(
        52.09, 5.12, max_hourly=0, max_daily=0
    )


async def test_entity_flow_without_position(
    hass: HomeAssistant, mock_client: AsyncMock
) -> None:
    """A zone without a known position shows an error."""
    hass.states.async_set("zone.broken", "0", {})
    result = await _start(hass, {CONF_API_KEY: "test-key", CONF_LOCATION_TYPE: "zone"})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_ENTITY_ID: "zone.broken"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_ENTITY_ID: "no_location"}
