# Weeronline for Home Assistant

Current weather and forecasts from the [Infoplaza Dataplatform](https://platform.infoplaza.com/) (the data behind Weeronline) in Home Assistant.

- **Observations first:** current conditions come from the nearest real weather station (KNMI, KMI, DMI, Météo-France, MeteoSwiss, GeoSphere, SYNOP worldwide, …). Anything the station doesn't measure falls back to the Weeronline model.
- **Forecasts:** hourly (48 h) and daily (10 days) forecasts on the weather entity, usable in the weather card and `weather.get_forecasts`.
- **Location from a Home Assistant zone or custom coordinates.**
- **Your own API key:** each installation uses its own Infoplaza Dataplatform API key, entered during setup.

## Installation

### HACS (recommended)

Until the integration is in the HACS default list:

1. In HACS, open the menu ⋮ → **Custom repositories**.
2. Add `https://github.com/maartenverheul/ha-weeronline` with type **Integration**.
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

- **Observation source:** which station network to use. Default is *all land stations* (worldwide, mostly hourly). In the Netherlands, *KNMI (10 min)* gives fresher data including wind, cloud cover and radiation.
- **Maximum station distance:** stations further away are ignored (1 to 100 km, default 50).

## Entities

**Weather** `weather.<name>`: condition, temperature, apparent temperature, dew point, humidity, pressure, wind speed/gust/bearing, cloud coverage, visibility, UV index, plus hourly and daily forecasts.

**Sensors** (from the station):

| Sensor | Enabled by default |
|---|---|
| Temperature, dew point, humidity, pressure | ✓ |
| Wind speed, wind gust, wind direction | ✓ |
| Visibility, cloud cover | ✓ |
| Precipitation (last hour), precipitation intensity | ✓ |
| Present weather (WMO description, code in attributes) | ✓ |
| Observation station (name, distance), observation time | ✓ (diagnostic) |
| Pressure change (3 h), global radiation, sunshine (last hour) | ✗ |

A sensor is *unavailable* when the selected station doesn't report that value.

## Data and API usage

| Call | Interval | Per day |
|---|---|---|
| `GET /v1/observations/point` | 10 min | 144 |
| `GET /v1/weather/forecast` | 30 min | 48 |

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
