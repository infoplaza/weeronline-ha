# Present weather sensor: short preset states

Status: built (2026-12-23), in `custom_components/weeronline/present_weather.py`.

The "Actueel weer" / "Present weather" sensor (`weather_description`) now shows the API's
`weatherTypeDescription` text. That text is long, English even in the Dutch interface, and when
there is no weather it describes the sky instead ("State of sky on the whole unchanged during
the past hour").

The plan is to replace it with an enum sensor: a fixed list of 14 short states, with NL and EN
labels in the translation files. Automations use the state key, the interface shows the label.

## Rules for labels

1. Use the official Infoplaza text (`translation_20` from `tbl_Icon_Translations`) where one
   fits. Otherwise use an own label.
2. No chance wording ("mogelijk", "kans", "Risk", "possible"). Such a text describes a forecast,
   not the current weather.
3. No slashes and no commas.
4. No sun or clearing in a label. The label is the same by day and by night.
5. No intensity in a label. Intensity goes in an attribute.
6. Both languages of a state mean the same. If one language needs an own label, the state gets
   own labels in both languages.

## States

| State | NL | EN | Source |
|---|---|---|---|
| `dry` | Droog | Dry | own |
| `haze` | Heiig | Haze | own |
| `mist` | Nevel | Mist | own |
| `fog` | Mist | Fog | own |
| `precipitation` | Neerslag | Precipitation | own |
| `drizzle` | Bewolkt en motregen | Cloudy and drizzle | official, icon D001 |
| `rain` | Grijs en regen | Cloudy and rain | official, icon D003 |
| `freezing_rain` | IJzel | Freezing rain | own |
| `sleet` | Natte sneeuw | Sleet | own |
| `snow` | Grijs en sneeuwval | Cloudy and snowfall | official, icon H003 |
| `showers` | Buien | Showers | own |
| `snow_showers` | Sneeuwbuien | Snow showers | official, icon G003 (night text) |
| `hail` | Hagel | Hail | own |
| `thunderstorm` | Onweer | Thunderstorm | own |

Why some official texts are not used:

- `fog`: "Mistig, slecht zicht" has a comma. Its English "Poor visibility" is fine on its own,
  but would mean something else than the Dutch label (rule 6).
- `sleet`: "Grijs / natte sneeuw" has a slash. Other sleet texts are showers, add wind or
  intensity ("Beetje natte sneeuw").
- `hail`: "Natte sneeuw / hagel" has a slash and adds sleet. In summer hail comes with
  thunderstorms.
- `thunderstorm`: English "Risk thunderstorm(s)" is chance wording. Every other thunder icon
  adds hail, winter or wind.
- `freezing_rain`: Dutch "Mogelijk ijzel" is chance wording.
- `mist`: the Dutch texts mention sun or clearing ("Nevel met zon", "Nevel, opklaringen").
- `showers`: every rain-shower text mentions sun or chance ("Zon en een bui", "Zware bui mogelijk").
- `dry`, `haze`, `precipitation`: no official text exists.

## Mapping station codes to states

### WMO 4680 (automatic stations; `weatherTypeTable4680`, or `wawa` minus 100)

| Codes | State | Intensity |
|---|---|---|
| 0–3 | `dry` | |
| 4–5 | `haze` | |
| 10 | `mist` | |
| 11 | `dry` (diamond dust) | |
| 12 | `thunderstorm` (distant lightning) | |
| 18 | `dry` (squalls) | |
| 20–26 | `dry` (weather that ended in the past hour) | |
| 27–29 | `snow` (blowing or drifting snow) | |
| 30–35 | `fog` | |
| 40–42 | `precipitation` | 41 light/moderate, 42 heavy |
| 43–44 | `rain` | 43 light/moderate, 44 heavy |
| 45–46 | `snow` | 45 light/moderate, 46 heavy |
| 47–48 | `freezing_rain` | 47 light/moderate, 48 heavy |
| 50–53 | `drizzle` | 51 light, 52 moderate, 53 heavy |
| 54–56 | `freezing_rain` (freezing drizzle) | 54 light, 55 moderate, 56 heavy |
| 57–58 | `rain` (drizzle and rain) | 57 light, 58 moderate/heavy |
| 60–63 | `rain` | 61 light, 62 moderate, 63 heavy |
| 64–66 | `freezing_rain` | 64 light, 65 moderate, 66 heavy |
| 67–68 | `sleet` | 67 light, 68 moderate/heavy |
| 70–73 | `snow` | 71 light, 72 moderate, 73 heavy |
| 74–76 | `sleet` (ice pellets) | 74 light, 75 moderate, 76 heavy |
| 77–78 | `snow` (snow grains, ice crystals) | |
| 80–84 | `showers` | 81 light, 82 moderate, 83 heavy, 84 violent |
| 85–87 | `snow_showers` | 85 light, 86 moderate, 87 heavy |
| 89 | `hail` | |
| 90–96 | `thunderstorm` | 91–93 light/moderate, 94–96 heavy |
| 99 | `thunderstorm` (tornado) | |

### WMO 4677 (manned stations; `ww`)

| Codes | State |
|---|---|
| 0–3 | `dry` |
| 4–9 | `haze` (smoke, haze, dust) |
| 10 | `mist` |
| 11–12 | `fog` (shallow fog) |
| 13 | `thunderstorm` (lightning, no thunder) |
| 14–16, 18–19 | `dry` (precipitation in sight, squalls, funnel cloud) |
| 17 | `thunderstorm` |
| 20–29 | `dry` (weather that ended in the past hour) |
| 30–35 | `haze` (dust or sandstorm) |
| 36–39 | `snow` (drifting or blowing snow) |
| 40–49 | `fog` |
| 50–55 | `drizzle` |
| 56–57 | `freezing_rain` (freezing drizzle) |
| 58–65 | `rain` |
| 66–67 | `freezing_rain` |
| 68–69 | `sleet` |
| 70–78 | `snow` |
| 79 | `sleet` (ice pellets) |
| 80–82 | `showers` |
| 83–84 | `sleet` (showers of rain and snow) |
| 85–86 | `snow_showers` |
| 87–90 | `hail` (snow pellets, small hail, hail) |
| 91–92 | `rain` (thunder in the past hour) |
| 93–94 | `sleet` (thunder in the past hour) |
| 95–99 | `thunderstorm` |

Intensity for 4677 follows the WMO pairs (for example 60/61 slight, 62/63 moderate, 64/65 heavy).

## Attributes

- `intensity`: `light`, `moderate` or `heavy`, where the code gives one. "Slight or moderate"
  codes count as moderate, "moderate or heavy" and "violent" codes as heavy.
- `wmo_code_table` and `wmo_code`: as now.

## Icon

The weather entity's `icon_code` keeps coming from the model, unless the station decides the
condition. The icon follows the same path as the condition: when the station's code means
weather, Infoplaza's own station mapping from `tbl_WeatherTranslation` (sources `WAWA` and
`WWWW`, related source `WXCO_EXTENDED`), bundled in the integration; when it reports no weather,
a sky icon from the station's cloud cover. Deviations from Infoplaza's mapping:

1. No-weather codes 0–3 use the station's cloud cover instead of the cloud development code:
   0–2 okta A001, 3 A002, 4–5 A003, 6–7 A004, 8 A005. Infoplaza maps WAWA 2 ("unchanged") to
   A001 "Volop zon", also under full cloud.
2. Weather that ended (WAWA 20–26, WW 20–29) uses the sky icon too. Infoplaza shows it as
   current weather.
3. WAWA 12 (distant lightning) → K001, not B002 (fog patches).
4. Thunderstorms without hail don't get hail or winter icons: WAWA 92 → K002 and 95 → L002
   (not K005/K006 "Winters onweer"), WW 95 → K002 and 97 → L002 (not K003/K004 "Regen, onweer,
   hagel").
5. WW 18 (squalls) → B004 "Onstuimige wind", not L002 (thunderstorms).
6. WAWA 10 (mist), not in Infoplaza's table → B001.

The condition table for WMO 4680 now also covers codes 43–48 (rain, snow and freezing
precipitation of a known type), which it missed.

Some entries only apply once the condition treats their code as weather. Codes such as haze,
mist and distant lightning are not significant for the condition, so the sky icon is shown.

## Source data

Exported on 2026-12-23 from the MySQL database `STAGING` (cloudshare.weerplaza.nl), which
meteoplaza-weather-api reads:

- `tbl_Icon_Translations`: texts per icon (78 icons, day and night), in DE, EN, ES, FR, IT, NL.
- `tbl_WeatherTranslation`: station code (`WAWA`, `WWWW`) to icon mapping.
- `tbl_WeatherIconTranslation`: model weather bitmask to icon. Not needed here.

The CSV exports are not kept in the repository: only the station mappings (in
`present_weather.py`) and the few official labels above went into the integration.

## Open points

- Other languages (DE, FR, ES, IT): the export has broken accents (French "Temp�te"). A new
  export in UTF-8 is needed before using them.
- The English official texts are inconsistent ("Risk of a showers", "Downpoor possible"). Worth
  reporting to whoever manages `tbl_Icon_Translations`.
