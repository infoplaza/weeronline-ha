"""Config flow for the Weeronline integration."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import (
    CONF_API_KEY,
    CONF_ENTITY_ID,
    CONF_LATITUDE,
    CONF_LOCATION,
    CONF_LONGITUDE,
    CONF_NAME,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
    LocationSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import (
    WeeronlineApiClient,
    async_user_agent,
    WeeronlineAuthError,
    WeeronlineError,
    WeeronlineRateLimitError,
)
from .const import (
    CONF_LOCATION_TYPE,
    CONF_MAX_DISTANCE,
    API_KEYS_URL,
    CONF_OBSERVATION_SOURCE,
    DEFAULT_MAX_DISTANCE,
    DEFAULT_OBSERVATION_SOURCE,
    DOMAIN,
    LOCATION_ENTITY_DOMAINS,
    LOCATION_TYPE_COORDINATES,
    LOCATION_TYPE_ENTITY,
    OBSERVATION_SOURCES,
    SIGNUP_URL,
)
from .location import entity_coordinates, resolve_coordinates

_LOGGER = logging.getLogger(__name__)

API_KEY_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
USER_PLACEHOLDERS = {"signup_url": SIGNUP_URL, "api_keys_url": API_KEYS_URL}


async def _async_validate(
    hass: HomeAssistant, api_key: str, latitude: float, longitude: float
) -> tuple[dict[str, Any] | None, dict[str, str]]:
    """Validate the key with a minimal forecast call. Returns (data, errors)."""
    client = WeeronlineApiClient(
        async_get_clientsession(hass),
        api_key,
        user_agent=await async_user_agent(hass),
    )
    try:
        data = await client.async_get_forecast(
            latitude, longitude, max_hourly=0, max_daily=0
        )
    except WeeronlineAuthError:
        return None, {"base": "invalid_auth"}
    except WeeronlineRateLimitError:
        return None, {"base": "rate_limited"}
    except WeeronlineError:
        return None, {"base": "cannot_connect"}
    except Exception:
        _LOGGER.exception("Unexpected error validating the API key")
        return None, {"base": "unknown"}
    return data, {}


class WeeronlineConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Weeronline."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize."""
        self._user_input: dict[str, Any] = {}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the API key and how to pick the location."""
        if user_input is not None:
            self._user_input = user_input
            if user_input[CONF_LOCATION_TYPE] == LOCATION_TYPE_ENTITY:
                return await self.async_step_zone()
            return await self.async_step_coordinates()

        return self.async_show_form(
            step_id="user",
            data_schema=self._user_schema(),
            description_placeholders=USER_PLACEHOLDERS,
        )

    async def async_step_zone(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Use the position of a Home Assistant zone."""
        errors: dict[str, str] = {}
        if user_input is not None:
            entity_id = user_input[CONF_ENTITY_ID]
            await self.async_set_unique_id(entity_id)
            self._abort_if_unique_id_configured()
            if (coordinates := entity_coordinates(self.hass, entity_id)) is None:
                errors[CONF_ENTITY_ID] = "no_location"
            else:
                state = self.hass.states.get(entity_id)
                assert state is not None
                return await self._async_validate_and_create(
                    {CONF_ENTITY_ID: entity_id},
                    coordinates,
                    default_title=state.name,
                    step_id="zone",
                )

        schema = vol.Schema(
            {
                vol.Required(CONF_ENTITY_ID, default="zone.home"): EntitySelector(
                    EntitySelectorConfig(domain=LOCATION_ENTITY_DOMAINS)
                ),
            }
        )
        return self.async_show_form(step_id="zone", data_schema=schema, errors=errors)

    async def async_step_coordinates(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Use a fixed point picked on the map."""
        if user_input is not None:
            latitude = float(user_input[CONF_LOCATION][CONF_LATITUDE])
            longitude = float(user_input[CONF_LOCATION][CONF_LONGITUDE])
            await self.async_set_unique_id(f"{latitude:.4f}_{longitude:.4f}")
            self._abort_if_unique_id_configured()
            return await self._async_validate_and_create(
                {CONF_LATITUDE: latitude, CONF_LONGITUDE: longitude},
                (latitude, longitude),
                default_title=None,
                step_id="coordinates",
            )

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_LOCATION,
                    default={
                        CONF_LATITUDE: self.hass.config.latitude,
                        CONF_LONGITUDE: self.hass.config.longitude,
                    },
                ): LocationSelector(),
            }
        )
        return self.async_show_form(step_id="coordinates", data_schema=schema)

    async def _async_validate_and_create(
        self,
        location_data: dict[str, Any],
        coordinates: tuple[float, float],
        *,
        default_title: str | None,
        step_id: str,
    ) -> ConfigFlowResult:
        """Check the API key at the location and create the entry."""
        api_key = self._user_input[CONF_API_KEY]
        data, errors = await _async_validate(self.hass, api_key, *coordinates)
        if errors:
            # Bad key: go back to the first step so it can be corrected.
            return self.async_show_form(
                step_id="user",
                data_schema=self._user_schema(),
                errors=errors,
                description_placeholders=USER_PLACEHOLDERS,
            )
        assert data is not None
        title = (
            self._user_input.get(CONF_NAME)
            or default_title
            or data.get("location")
            or self.hass.config.location_name
        )
        return self.async_create_entry(
            title=title, data={CONF_API_KEY: api_key, **location_data}
        )

    def _user_schema(self) -> vol.Schema:
        defaults = self._user_input
        return vol.Schema(
            {
                vol.Required(
                    CONF_API_KEY, default=defaults.get(CONF_API_KEY, vol.UNDEFINED)
                ): API_KEY_SELECTOR,
                vol.Optional(
                    CONF_NAME, default=defaults.get(CONF_NAME, vol.UNDEFINED)
                ): str,
                vol.Required(
                    CONF_LOCATION_TYPE,
                    default=defaults.get(CONF_LOCATION_TYPE, LOCATION_TYPE_ENTITY),
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=[LOCATION_TYPE_ENTITY, LOCATION_TYPE_COORDINATES],
                        mode=SelectSelectorMode.LIST,
                        translation_key=CONF_LOCATION_TYPE,
                    )
                ),
            }
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Start reauthentication when the API key is rejected."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for a new API key."""
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            coordinates = resolve_coordinates(self.hass, entry.data) or (
                self.hass.config.latitude,
                self.hass.config.longitude,
            )
            _, errors = await _async_validate(
                self.hass, user_input[CONF_API_KEY], *coordinates
            )
            if not errors:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_API_KEY: user_input[CONF_API_KEY]}
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_API_KEY): API_KEY_SELECTOR}),
            errors=errors,
            description_placeholders={"name": entry.title},
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow."""
        return WeeronlineOptionsFlow()


class WeeronlineOptionsFlow(OptionsFlow):
    """Options: observation source and maximum station distance."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the options."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)

        options = self.config_entry.options
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_OBSERVATION_SOURCE,
                    default=options.get(
                        CONF_OBSERVATION_SOURCE, DEFAULT_OBSERVATION_SOURCE
                    ),
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=OBSERVATION_SOURCES,
                        mode=SelectSelectorMode.DROPDOWN,
                        translation_key=CONF_OBSERVATION_SOURCE,
                    )
                ),
                vol.Required(
                    CONF_MAX_DISTANCE,
                    default=options.get(CONF_MAX_DISTANCE, DEFAULT_MAX_DISTANCE),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=1,
                        max=100,
                        step=1,
                        unit_of_measurement="km",
                        mode=NumberSelectorMode.BOX,
                    )
                ),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
