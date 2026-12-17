"""Tests for the API client."""

from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
)

from custom_components.weeronline.api import (
    WeeronlineApiClient,
    WeeronlineAuthError,
    WeeronlineConnectionError,
    WeeronlineRateLimitError,
)

BASE = "https://api.infoplaza.com"


async def test_forecast_request(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """The key goes in a header and the envelope is unwrapped."""
    aioclient_mock.get(
        f"{BASE}/v1/weather/forecast", json={"data": {"location": "Utrecht"}}
    )
    client = WeeronlineApiClient(async_get_clientsession(hass), "secret")
    data = await client.async_get_forecast(52.09, 5.12)
    assert data == {"location": "Utrecht"}
    _, url, _, headers = aioclient_mock.mock_calls[0]
    assert headers["X-API-Key"] == "secret"
    assert "secret" not in str(url)
    assert url.query["lat"] == "52.09"
    assert url.query["lon"] == "5.12"


async def test_observation_request(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Observation point uses lng and the chosen source."""
    aioclient_mock.get(f"{BASE}/v1/observations/point", json={"data": {}})
    client = WeeronlineApiClient(async_get_clientsession(hass), "secret")
    await client.async_get_observation(52.09, 5.12, source="knmi-minutely")
    _, url, _, _ = aioclient_mock.mock_calls[0]
    assert url.query["lng"] == "5.12"
    assert url.query["source"] == "knmi-minutely"
    assert "max_distance" not in url.query


@pytest.mark.parametrize(
    ("status", "body", "error"),
    [
        (
            401,
            {"success": False, "error": {"message": "Invalid API key."}},
            WeeronlineAuthError,
        ),
        (403, {}, WeeronlineAuthError),
        (429, {}, WeeronlineRateLimitError),
        (500, {}, WeeronlineConnectionError),
        (
            200,
            {"success": False, "error": {"message": "nope"}},
            WeeronlineConnectionError,
        ),
    ],
)
async def test_errors(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    status: int,
    body: dict,
    error: type,
) -> None:
    """HTTP errors map to client exceptions."""
    aioclient_mock.get(f"{BASE}/v1/weather/forecast", status=status, json=body)
    client = WeeronlineApiClient(async_get_clientsession(hass), "secret")
    with pytest.raises(error):
        await client.async_get_forecast(52.09, 5.12)
