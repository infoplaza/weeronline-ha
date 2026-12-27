"""Small async client for the Infoplaza Dataplatform API."""

from __future__ import annotations

import asyncio
import time
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

import aiohttp
from homeassistant.const import __version__ as HA_VERSION
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from .const import (
    API_BASE_URL,
    DOMAIN,
    RATE_LIMIT_EXHAUSTED_WAIT,
    RATE_LIMIT_MINUTE_WAIT,
    USER_AGENT_PRODUCT,
)


class WeeronlineError(Exception):
    """Base error for the Weeronline API."""


class WeeronlineConnectionError(WeeronlineError):
    """Raised when the API cannot be reached or returns an unexpected error."""


class WeeronlineAuthError(WeeronlineError):
    """Raised when the API key is missing, invalid or not allowed."""


class RateLimitReason(StrEnum):
    """Why the API answered 429."""

    MINUTE = "minute"  # requests per minute; clears by itself
    CALLS = "calls"  # requests per month
    CREDITS = "credits"  # credits per month
    UNKNOWN = "unknown"


class WeeronlineRateLimitError(WeeronlineError):
    """Raised when the rate limit, call limit or credit budget is exceeded."""

    def __init__(
        self,
        message: str,
        retry_after: float,
        reason: RateLimitReason = RateLimitReason.UNKNOWN,
    ) -> None:
        """Initialize with the seconds to wait before calling the API again."""
        super().__init__(message)
        self.retry_after = retry_after
        self.reason = reason


def _reached(usage: dict[str, Any], limits: dict[str, Any], key: str) -> bool:
    used, limit = usage.get(key), limits.get(key)
    return (
        isinstance(used, (int, float))
        and isinstance(limit, (int, float))
        and used >= limit
    )


def _rate_limit_reason(payload: Any) -> RateLimitReason:
    """Return which limit a 429 response reports.

    Responses carry the usage and limits of the organization in
    meta.usage and meta.limits; the "No credits left" response has none.
    """
    if not isinstance(payload, dict):
        return RateLimitReason.UNKNOWN
    meta = payload.get("meta") or {}
    usage = meta.get("usage") or {}
    limits = meta.get("limits") or {}
    if _reached(usage, limits, "calls"):
        return RateLimitReason.CALLS
    if _reached(usage, limits, "rate"):
        return RateLimitReason.MINUTE
    if not usage or _reached(usage, limits, "credits"):
        return RateLimitReason.CREDITS
    return RateLimitReason.UNKNOWN


async def async_user_agent(hass: HomeAssistant) -> str:
    """Return the User-Agent that identifies this integration to the API.

    For example "Weeronline-HomeAssistant/0.1.0 HomeAssistant/2026.12.1", so
    requests from Home Assistant can be told apart on the Dataplatform.
    """
    integration = await async_get_integration(hass, DOMAIN)
    return f"{USER_AGENT_PRODUCT}/{integration.version} HomeAssistant/{HA_VERSION}"


class WeeronlineApiClient:
    """Client for the Infoplaza Dataplatform (Weeronline) API."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        api_key: str,
        *,
        user_agent: str = USER_AGENT_PRODUCT,
        base_url: str = API_BASE_URL,
        timeout: float = 20,
    ) -> None:
        """Initialize the client."""
        self._session = session
        self._headers = {
            "X-API-Key": api_key,
            "Accept": "application/json",
            "User-Agent": user_agent,
        }
        self._base_url = base_url.rstrip("/")
        self._timeout = aiohttp.ClientTimeout(total=timeout)
        # After a 429 no calls are made until this time.monotonic() value.
        self._blocked_until = 0.0
        self._blocked_message = ""
        self._blocked_reason = RateLimitReason.UNKNOWN

    async def _get(self, path: str, params: dict[str, Any]) -> dict[str, Any]:
        """Perform a GET request and return the unwrapped JSON payload."""
        if (wait := self._blocked_until - time.monotonic()) > 0:
            raise WeeronlineRateLimitError(
                self._blocked_message, wait, self._blocked_reason
            )
        try:
            async with self._session.get(
                f"{self._base_url}{path}",
                params={k: v for k, v in params.items() if v is not None},
                headers=self._headers,
                timeout=self._timeout,
            ) as resp:
                if resp.status in (401, 403):
                    raise WeeronlineAuthError(f"Authentication failed ({resp.status})")
                if resp.status == 429:
                    try:
                        body = await resp.json(content_type=None)
                    except ValueError:
                        body = None
                    reason = _rate_limit_reason(body)
                    wait = (
                        RATE_LIMIT_MINUTE_WAIT
                        if reason is RateLimitReason.MINUTE
                        else RATE_LIMIT_EXHAUSTED_WAIT
                    ).total_seconds()
                    error = body.get("error") if isinstance(body, dict) else None
                    self._blocked_message = (error or {}).get(
                        "message", "Rate limit or credits exceeded"
                    )
                    self._blocked_reason = reason
                    self._blocked_until = time.monotonic() + wait
                    raise WeeronlineRateLimitError(self._blocked_message, wait, reason)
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
        since: datetime,
        max_distance: float | None = None,
        max_reports: int = 1,
    ) -> dict[str, Any]:
        """Return the reports since a time of the nearest station with data.

        Newest first, at most max_reports: each one costs a credit.
        """
        return await self._get(
            "/v1/observations/point",
            {
                "source": source,
                "lat": round(latitude, 4),
                "lng": round(longitude, 4),
                "mode": "latest" if max_reports == 1 else "series",
                "per_page": None if max_reports == 1 else max_reports,
                "datetime_start": since.astimezone(UTC).isoformat(
                    timespec="seconds"
                ),
                "max_distance": max_distance,
            },
        )
