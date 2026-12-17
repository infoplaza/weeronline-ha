"""Fixtures for Weeronline tests."""

from __future__ import annotations

import json
from collections.abc import Generator
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.const import CONF_API_KEY, CONF_LATITUDE, CONF_LONGITUDE
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.weeronline.const import DOMAIN

FIXTURES = Path(__file__).parent / "fixtures"


def load_fixture(name: str) -> dict[str, Any]:
    """Load a fixture and unwrap its data envelope like the client does."""
    return json.loads((FIXTURES / name).read_text())["data"]


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Enable custom integrations in all tests."""
    return


@pytest.fixture(autouse=True)
def frozen_time(freezer):
    """Run at the time of the fixtures: KNMI observation of 15:20 UTC."""
    freezer.move_to("2026-12-10T15:20:00+00:00")


@pytest.fixture
def mock_config_entry() -> MockConfigEntry:
    """Return a config entry."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="Utrecht",
        unique_id="52.0900_5.1200",
        data={CONF_API_KEY: "test-key", CONF_LATITUDE: 52.09, CONF_LONGITUDE: 5.12},
    )


@pytest.fixture
def observation_fixture() -> str:
    """Name of the observation fixture to serve."""
    return "observation_knmi.json"


@pytest.fixture
def mock_client(observation_fixture: str) -> Generator[AsyncMock]:
    """Patch the API client used by the integration and the config flow."""
    with (
        patch(
            "custom_components.weeronline.WeeronlineApiClient", autospec=True
        ) as client_cls,
        patch(
            "custom_components.weeronline.config_flow.WeeronlineApiClient",
            new=client_cls,
        ),
    ):
        client = client_cls.return_value
        client.async_get_forecast.return_value = load_fixture("forecast.json")
        client.async_get_observation.return_value = load_fixture(observation_fixture)
        yield client
