# Weeronline for Home Assistant

Current weather and forecasts from the [Infoplaza Dataplatform](https://platform.infoplaza.com/) (the data behind Weeronline) in Home Assistant.

- **Observations first:** current conditions come from the nearest real weather station (KNMI, KMI, DMI, Météo-France, MeteoSwiss, GeoSphere, SYNOP worldwide, …). Anything the station doesn't measure falls back to the Weeronline model.
- **Forecasts:** hourly (48 h) and daily (5 days) forecasts on the weather entity, usable in the weather card and `weather.get_forecasts`.
- **Location from a Home Assistant zone or custom coordinates.**
- **Your own API key:** each installation uses its own Infoplaza Dataplatform API key, entered during setup.

## Installation

### HACS (recommended)

Until the integration is in the HACS default list:

1. In HACS, open the menu ⋮ → **Custom repositories**.
2. Add `https://github.com/infoplaza/weeronline-ha` with type **Integration**.
3. Search for **Weeronline**, download it and restart Home Assistant.

### Manual

Copy `custom_components/weeronline` into your Home Assistant `config/custom_components/` folder and restart.

## Configuration

**Settings → Devices & services → Add integration → Weeronline**

1. Enter your **API key** ([platform.infoplaza.com](https://platform.infoplaza.com/docs/get-started/authentication)) and optionally a **name**.
2. Choose the **location**:
   - **Home Assistant zone:** pick one of your zones (default `zone.home`). If you move the zone later, the weather follows.
   - **Custom coordinates:** pick a fixed point on the map.

Add the integration again for more locations.

**Options** (⚙ on the integration):

- **Observation source:** which station network to use. Default is automatic: the national 10-minute network where there is one (such as KNMI in the Netherlands), else all land stations (worldwide, fetched hourly). In the Netherlands only KNMI stations are used.
- **Maximum station distance:** stations further away are ignored (1 to 100 km, default 50).

## Entities

**Weather** `weather.<name>`: condition, temperature, apparent temperature, dew point, humidity, pressure, wind speed/gust/bearing, cloud coverage, visibility, UV index, plus hourly and daily forecasts.

**Sensors**: from the station, with the model's current value where the station has none (the `source` attribute says which):

| Sensor | Enabled by default |
|---|---|
| Temperature, dew point, humidity, pressure | ✓ |
| Wind speed, wind gust, wind direction | ✓ |
| Visibility, cloud cover | ✓ |
| Precipitation (last hour), precipitation intensity | ✓ |
| Present weather (one of 14 states such as `dry`, `rain` or `thunderstorm`; intensity and WMO code in attributes) | ✓ |
| Apparent temperature, precipitation probability, UV index (model) | ✓ |
| Observation station (name, distance), observation time | ✓ (diagnostic) |
| Pressure change (3 h), global radiation, sunshine (last hour), nearest lightning | ✗ |

A sensor is *unavailable* when neither the station nor the model has that value.

## Dashboard card

The integration includes a weather card with the Infoplaza weather icons. It is loaded automatically: no resource needs to be added. Pick **Weeronline weather** in the card picker, or:

```yaml
type: custom:weeronline-weather-card
entity: weather.home
# Optional:
title: Weather
show_current: true
show_hourly: true
hours: 8
show_daily: true
days: 5
icon_theme: auto  # auto (follows the theme), light or dark
```

The weather entity exposes the icon code in its `icon_code` attribute, and in each forecast item, for use in other cards. When the station decides the current condition, the icon follows Infoplaza's own mapping of the station's present weather code, or the station's cloud cover when it reports no weather.

## Data and API usage

| Call | Interval | Credits per call |
|---|---|---|
| `GET /v1/observations/point`, one station network | When the station's next report is expected: 10 to 60 min | 1 |
| `GET /v1/observations/point`, all land stations | 60 min | 1 per report, at most 4 |
| `GET /v1/weather/forecast` | 30 min | 1 |

Between 00:00 and 06:00 both are fetched at most hourly. One location uses at most about 156 credits per day, or 4,840 per month: within the 5,000 credits per month of the free plan. Every restart or reload adds a few credits, and each extra location uses the same amount again.

When the API returns *429*, fetching pauses: 1 minute for the per minute limit, 6 hours when the monthly call limit or the credits are used up. A repair issue explains the latter; reload the integration to retry at once.

The API key is sent in the `X-API-Key` header, never in the URL.

### How the condition is chosen

1. The station's present weather code (WMO tables 4680 and 4677), e.g. rain, snow, fog or thunderstorm.
2. If the station reports no significant weather, its cloud cover (sunny / partly cloudy / cloudy, clear night after dark).
3. Otherwise the model's current conditions (precipitation type and intensity, lightning distance, visibility, wind and cloud cover).

Forecast conditions are derived the same way from the forecast fields.

## Development

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements_test.txt
pytest
```

CI runs hassfest, the HACS validator and the tests on every push.

## Getting into the HACS default list

1. Publish this repository publicly on GitHub with a description and topics (`home-assistant`, `hacs`, `weather`).
2. Replace the placeholder brand images in `custom_components/weeronline/brand/` (icon, logo, dark variants, @2x sizes) with the real artwork. Home Assistant 2026.3 and newer show these directly; older versions need them in [home-assistant/brands](https://github.com/home-assistant/brands).
3. Create a GitHub release (e.g. `v0.1.0`).
4. Make sure the *Validate* workflow is green, then open a PR on [hacs/default](https://github.com/hacs/default) adding the repository to the `integration` list.

## Disclaimer

Weather data © Infoplaza. Use of the API is subject to the Infoplaza Dataplatform terms.
