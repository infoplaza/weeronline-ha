"""Small async client for the Infoplaza Dataplatform API."""

from __future__ import annotations

import asyncio
from typing import Any

import aiohttp

from .const import API_BASE_URL


class WeeronlineError(Exception):
    """Base error for the Weeronline API."""


class WeeronlineConnectionError(WeeronlineError):
    """Raised when the API cannot be reached or returns an unexpected error."""


class WeeronlineAuthError(WeeronlineError):
    """Raised when the API key is missing, invalid or not allowed."""


class WeeronlineRateLimitError(WeeronlineError):
    """Raised when the rate limit or credit budget is exceeded."""


class WeeronlineApiClient:
    """Client for the Infoplaza Dataplatform (Weeronline) API."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        api_key: str,
        base_url: str = API_BASE_URL,
        timeout: float = 20,
    ) -> None:
        """Initialize the client."""
        self._session = session
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._timeout = aiohttp.ClientTimeout(total=timeout)

    async def _get(self, path: str, params: dict[str, Any]) -> dict[str, Any]:
        """Perform a GET request and return the unwrapped JSON payload."""
        try:
            async with self._session.get(
                f"{self._base_url}{path}",
                params={k: v for k, v in params.items() if v is not None},
                headers={"X-API-Key": self._api_key, "Accept": "application/json"},
                timeout=self._timeout,
            ) as resp:
                if resp.status in (401, 403):
                    raise WeeronlineAuthError(f"Authentication failed ({resp.status})")
                if resp.status == 429:
                    raise WeeronlineRateLimitError("Rate limit or credits exceeded")
                if resp.status >= 400:
                    text = await resp.text()
                    raise WeeronlineConnectionError(
                        f"Unexpected status {resp.status}: {text[:200]}"
                    )
                payload = await resp.json(content_type=None)
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise WeeronlineConnectionError(f"Error talking to the API: {err}") from err

        if not isinstance(payload, dict):
            raise WeeronlineConnectionError("Unexpected response format")
        if payload.get("success") is False:
            message = (payload.get("error") or {}).get("message", "Unknown error")
            raise WeeronlineConnectionError(message)
        # Responses are wrapped in {"data": {...}}; accept unwrapped too.
        data = payload.get("data", payload)
        if not isinstance(data, dict):
            raise WeeronlineConnectionError("Unexpected response format")
        return data

    async def async_get_forecast(
        self,
        latitude: float,
        longitude: float,
        *,
        max_hourly: int = 48,
        max_daily: int = 10,
        max_minutely: int = 0,
        max_daypartly: int = 0,
    ) -> dict[str, Any]:
        """Return current conditions and forecasts for a point."""
        return await self._get(
            "/v1/weather/forecast",
            {
                "lat": round(latitude, 4),
                "lon": round(longitude, 4),
                "max_hourly": max_hourly,
                "max_daily": max_daily,
                "max_minutely": max_minutely,
                "max_daypartly": max_daypartly,
            },
        )

    async def async_get_observation(
        self,
        latitude: float,
        longitude: float,
        *,
        source: str,
        max_distance: float | None = None,
    ) -> dict[str, Any]:
        """Return the latest observation of the nearest station with data."""
        return await self._get(
            "/v1/observations/point",
            {
                "source": source,
                "lat": round(latitude, 4),
                "lng": round(longitude, 4),
                "mode": "latest",
                "max_distance": max_distance,
            },
        )
