"""Constants for the Weeronline integration."""

from __future__ import annotations

from datetime import time, timedelta
from typing import Final

DOMAIN: Final = "weeronline"
ATTRIBUTION: Final = "Weather data provided by Infoplaza (Weeronline)"
MANUFACTURER: Final = "Infoplaza"

API_BASE_URL: Final = "https://api.infoplaza.com"
# Product name in the User-Agent of every request.
USER_AGENT_PRODUCT: Final = "Weeronline-HomeAssistant"
SIGNUP_URL: Final = "https://platform.infoplaza.com/signup"
API_KEYS_URL: Final = "https://platform.infoplaza.com/account/api-keys"

CONF_OBSERVATION_SOURCE: Final = "observation_source"
CONF_MAX_DISTANCE: Final = "max_distance"

OBSERVATION_SOURCE_AUTO: Final = "auto"
DEFAULT_OBSERVATION_SOURCE: Final = OBSERVATION_SOURCE_AUTO
DEFAULT_MAX_DISTANCE: Final = 50  # km, API maximum is 100

# Land based observation sources that support point queries.
OBSERVATION_SOURCES: Final = [
    OBSERVATION_SOURCE_AUTO,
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

# Automatic source: the national 10-minute network of the forecast's
# country, else the worldwide combined source. The forecast names the
# country in Dutch ("Nederland", "België"), not as a code.
NATIONAL_SOURCES: Final = {
    "Nederland": "knmi-minutely",
    "België": "kmi-minutely",
    "Denemarken": "dmi-minutely",
    "Frankrijk": "meteofrance-minutely",
    "Zwitserland": "meteoswiss-minutely",
    "Oostenrijk": "geosphere-minutely",
}
FALLBACK_OBSERVATION_SOURCE: Final = "weather"

# Observations are read from the reports of this last period, not only the
# latest one: the combined source alternates full hourly SYNOP reports with
# half-hourly METARs that lack precipitation, humidity, radiation and
# present weather. 90 minutes always holds the last published SYNOP.
OBSERVATION_WINDOW: Final = timedelta(minutes=90)

# Observations are fetched when the station's next report is expected:
# report time + the station's reporting period + a publishing delay, within
# these bounds. The period is learned from consecutive reports; when a fetch
# returns the same report again, the wait doubles up to the maximum.
OBSERVATION_MIN_INTERVAL: Final = timedelta(minutes=10)
OBSERVATION_MAX_INTERVAL: Final = timedelta(minutes=60)
OBSERVATION_PUBLISH_DELAY: Final = timedelta(minutes=5)
FORECAST_UPDATE_INTERVAL: Final = timedelta(minutes=30)
# While the nowcast expects precipitation, the forecast is fetched this often
# to keep it current. Dry, the two hours it covers last until the next fetch.
FORECAST_PRECIPITATION_INTERVAL: Final = timedelta(minutes=10)

# At night (Home Assistant's local time) both are fetched at most this often,
# to save credits; the normal rhythm resumes when the night ends.
NIGHT_START: Final = time(0, 0)
NIGHT_END: Final = time(6, 0)
NIGHT_INTERVAL: Final = timedelta(hours=1)

# Waits after a 429. The per minute rate limit clears quickly; the monthly
# call limit and the credit budget only with a new month or a bigger plan.
# Reloading the integration retries at once.
RATE_LIMIT_MINUTE_WAIT: Final = timedelta(minutes=1)
RATE_LIMIT_EXHAUSTED_WAIT: Final = timedelta(hours=6)

FORECAST_MAX_HOURLY: Final = 48
FORECAST_MAX_DAILY: Final = 10
# The nowcast: 5-minute steps for the next two hours.
FORECAST_MAX_MINUTELY: Final = 120
NOWCAST_STEP: Final = timedelta(minutes=5)
# A step with less precipitation than this (mm/h) counts as dry.
PRECIPITATION_THRESHOLD: Final = 0.1

CONF_LOCATION_TYPE: Final = "location_type"
LOCATION_TYPE_ENTITY: Final = "zone"
LOCATION_TYPE_COORDINATES: Final = "coordinates"
# Only zones: they are fixed places, unlike persons or trackers.
LOCATION_ENTITY_DOMAINS: Final = ["zone"]
