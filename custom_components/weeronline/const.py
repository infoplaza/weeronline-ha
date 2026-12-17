"""Constants for the Weeronline integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "weeronline"
ATTRIBUTION: Final = "Weather data provided by Infoplaza (Weeronline)"
MANUFACTURER: Final = "Infoplaza"

API_BASE_URL: Final = "https://api.infoplaza.com"
SIGNUP_URL: Final = "https://platform.infoplaza.com/signup"
API_KEYS_URL: Final = "https://platform.infoplaza.com/account/api-keys"

CONF_OBSERVATION_SOURCE: Final = "observation_source"
CONF_MAX_DISTANCE: Final = "max_distance"

DEFAULT_OBSERVATION_SOURCE: Final = "weather"
DEFAULT_MAX_DISTANCE: Final = 50  # km, API maximum is 100

# Land based observation sources that support point queries.
OBSERVATION_SOURCES: Final = [
    "weather",
    "knmi-minutely",
    "kmi-minutely",
    "dmi-minutely",
    "meteofrance-minutely",
    "meteoswiss-minutely",
    "geosphere-minutely",
    "bufr-ground",
    "gms",
    "agroexact",
]

OBSERVATION_UPDATE_INTERVAL: Final = timedelta(minutes=10)
FORECAST_UPDATE_INTERVAL: Final = timedelta(minutes=30)

# Waits after a 429. The per minute rate limit clears quickly; the monthly
# call limit and the credit budget only with a new month or a bigger plan.
# Reloading the integration retries at once.
RATE_LIMIT_MINUTE_WAIT: Final = timedelta(minutes=1)
RATE_LIMIT_EXHAUSTED_WAIT: Final = timedelta(hours=6)

FORECAST_MAX_HOURLY: Final = 48
FORECAST_MAX_DAILY: Final = 10

CONF_LOCATION_TYPE: Final = "location_type"
LOCATION_TYPE_ENTITY: Final = "zone"
LOCATION_TYPE_COORDINATES: Final = "coordinates"
# Only zones: they are fixed places, unlike persons or trackers.
LOCATION_ENTITY_DOMAINS: Final = ["zone"]
