"""Tests for the API client."""

from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
)

from custom_components.weeronline.api import (
    RateLimitReason,
    WeeronlineApiClient,
    WeeronlineAuthError,
    WeeronlineConnectionError,
    WeeronlineRateLimitError,
    async_user_agent,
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


async def test_user_agent(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Requests identify the integration and Home Assistant."""
    user_agent = await async_user_agent(hass)
    assert user_agent.startswith("Weeronline-HomeAssistant/0.1.0 HomeAssistant/")
    aioclient_mock.get(f"{BASE}/v1/weather/forecast", json={"data": {}})
    client = WeeronlineApiClient(
        async_get_clientsession(hass), "secret", user_agent=user_agent
    )
    await client.async_get_forecast(52.09, 5.12)
    _, _, _, headers = aioclient_mock.mock_calls[0]
    assert headers["User-Agent"] == user_agent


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


def _limit_body(rate: int, calls: int, message: str) -> dict:
    return {
        "success": False,
        "meta": {
            "usage": {"rate": rate, "calls": calls, "credits": 4210},
            "limits": {"rate": 100, "calls": 10000, "credits": 5000},
            "credits": 0,
        },
        "error": {"message": message},
    }


@pytest.mark.parametrize(
    ("body", "retry_after", "reason"),
    [
        # Per minute rate limit: clears by itself.
        (
            _limit_body(100, 4210, "Rate limit 100 calls/minute reached."),
            60,
            RateLimitReason.MINUTE,
        ),
        # Monthly call limit: wait long.
        (
            _limit_body(12, 10000, "Call limit 10000 calls/month reached."),
            21600,
            RateLimitReason.CALLS,
        ),
        # No credits left: the body has no usage.
        (
            {
                "success": False,
                "meta": {"credits": 0},
                "error": {"message": "No credits left."},
            },
            21600,
            RateLimitReason.CREDITS,
        ),
        # Unreadable body: assume the worst.
        (None, 21600, RateLimitReason.UNKNOWN),
    ],
)
async def test_rate_limit_backoff(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    body: dict | None,
    retry_after: int,
    reason: RateLimitReason,
) -> None:
    """A 429 blocks further calls for a while, depending on the limit hit."""
    if body is None:
        aioclient_mock.get(f"{BASE}/v1/weather/forecast", status=429, text="nope")
    else:
        aioclient_mock.get(f"{BASE}/v1/weather/forecast", status=429, json=body)
    client = WeeronlineApiClient(async_get_clientsession(hass), "secret")
    with pytest.raises(WeeronlineRateLimitError) as err:
        await client.async_get_forecast(52.09, 5.12)
    assert err.value.retry_after == retry_after
    assert err.value.reason is reason
    if body is not None:
        assert str(err.value) == body["error"]["message"]

    # Blocked: the next call (any endpoint) does not reach the API.
    with pytest.raises(WeeronlineRateLimitError) as err:
        await client.async_get_observation(52.09, 5.12, source="knmi-minutely")
    assert 0 < err.value.retry_after <= retry_after
    assert err.value.reason is reason
    assert aioclient_mock.call_count == 1
