"""Present weather of a station: a short state, its intensity and its icon.

See docs/present-weather.md for the design and the reasons behind the
mappings. Codes are WMO table 4680 (automatic stations) and 4677 (manned
stations), as normalized by models._present_weather.
"""

from __future__ import annotations

from enum import StrEnum


class PresentWeather(StrEnum):
    """States of the present weather sensor."""

    DRY = "dry"
    HAZE = "haze"
    MIST = "mist"
    FOG = "fog"
    PRECIPITATION = "precipitation"
    DRIZZLE = "drizzle"
    RAIN = "rain"
    FREEZING_RAIN = "freezing_rain"
    SLEET = "sleet"
    SNOW = "snow"
    SHOWERS = "showers"
    SNOW_SHOWERS = "snow_showers"
    HAIL = "hail"
    THUNDERSTORM = "thunderstorm"


class Intensity(StrEnum):
    """Intensity of the present weather, where the code gives one.

    "Slight or moderate" codes count as moderate, "moderate or heavy" and
    "violent" codes as heavy.
    """

    LIGHT = "light"
    MODERATE = "moderate"
    HEAVY = "heavy"


def _ranges[T](*items: tuple[range, T]) -> dict[int, T]:
    return {code: value for rng, value in items for code in rng}


def _codes(**intensities: tuple[int, ...]) -> dict[int, Intensity]:
    return {code: Intensity(name) for name, codes in intensities.items() for code in codes}


S = PresentWeather

WAWA_STATES = _ranges(
    (range(0, 4), S.DRY),
    (range(4, 6), S.HAZE),
    (range(10, 11), S.MIST),
    (range(11, 12), S.DRY),  # diamond dust
    (range(12, 13), S.THUNDERSTORM),  # distant lightning
    (range(18, 19), S.DRY),  # squalls
    (range(20, 27), S.DRY),  # weather that ended in the past hour
    (range(27, 30), S.SNOW),  # blowing or drifting snow
    (range(30, 36), S.FOG),
    (range(40, 43), S.PRECIPITATION),
    (range(43, 45), S.RAIN),
    (range(45, 47), S.SNOW),
    (range(47, 49), S.FREEZING_RAIN),
    (range(50, 54), S.DRIZZLE),
    (range(54, 57), S.FREEZING_RAIN),  # freezing drizzle
    (range(57, 59), S.RAIN),  # drizzle and rain
    (range(60, 64), S.RAIN),
    (range(64, 67), S.FREEZING_RAIN),
    (range(67, 69), S.SLEET),
    (range(70, 74), S.SNOW),
    (range(74, 77), S.SLEET),  # ice pellets
    (range(77, 79), S.SNOW),  # snow grains, ice crystals
    (range(80, 85), S.SHOWERS),
    (range(85, 88), S.SNOW_SHOWERS),
    (range(89, 90), S.HAIL),
    (range(90, 97), S.THUNDERSTORM),
    (range(99, 100), S.THUNDERSTORM),  # tornado
)

WW_STATES = _ranges(
    (range(0, 4), S.DRY),
    (range(4, 10), S.HAZE),  # smoke, haze, dust
    (range(10, 11), S.MIST),
    (range(11, 13), S.FOG),  # shallow fog
    (range(13, 14), S.THUNDERSTORM),  # lightning, no thunder
    (range(14, 17), S.DRY),  # precipitation in sight
    (range(17, 18), S.THUNDERSTORM),
    (range(18, 20), S.DRY),  # squalls, funnel cloud
    (range(20, 30), S.DRY),  # weather that ended in the past hour
    (range(30, 36), S.HAZE),  # dust or sandstorm
    (range(36, 40), S.SNOW),  # drifting or blowing snow
    (range(40, 50), S.FOG),
    (range(50, 56), S.DRIZZLE),
    (range(56, 58), S.FREEZING_RAIN),  # freezing drizzle
    (range(58, 66), S.RAIN),
    (range(66, 68), S.FREEZING_RAIN),
    (range(68, 70), S.SLEET),
    (range(70, 79), S.SNOW),
    (range(79, 80), S.SLEET),  # ice pellets
    (range(80, 83), S.SHOWERS),
    (range(83, 85), S.SLEET),  # showers of rain and snow
    (range(85, 87), S.SNOW_SHOWERS),
    (range(87, 91), S.HAIL),  # snow pellets, small hail, hail
    (range(91, 93), S.RAIN),  # thunder in the past hour
    (range(93, 95), S.SLEET),  # thunder in the past hour
    (range(95, 100), S.THUNDERSTORM),
)

WAWA_INTENSITY = _codes(
    light=(51, 54, 57, 61, 64, 67, 71, 74, 81, 85),
    moderate=(41, 43, 45, 47, 52, 55, 62, 65, 72, 75, 82, 86, 91, 92, 93),
    heavy=(42, 44, 46, 48, 53, 56, 58, 63, 66, 68, 73, 76, 83, 84, 87, 94, 95, 96),
)

WW_INTENSITY = _codes(
    light=(50, 51, 56, 58, 60, 61, 66, 68, 70, 71, 80, 83, 85, 87, 89, 91, 93),
    moderate=(52, 53, 62, 63, 72, 73, 95, 96),
    heavy=(54, 55, 57, 59, 64, 65, 67, 69, 74, 75, 81, 82, 84, 86, 88, 90, 92, 94, 97, 99),
)

# Infoplaza's own station code to icon mappings (tbl_WeatherTranslation,
# sources WAWA and WWWW, related source WXCO_EXTENDED), exported 2026-12-23.
# Left out: the no-weather codes 0-3 and the "ended in the past hour" codes,
# which get a sky icon from the station's cloud cover instead. Entries marked
# "was ..." deviate from Infoplaza's table.
WAWA_ICONS = {
    4: "B002", 5: "B002", 10: "B001",  # 10 is not in Infoplaza's table
    11: "H001", 12: "K001",  # was B002 (fog patches)
    18: "K001", 30: "B003", 32: "B002", 33: "B003", 34: "B003", 35: "B003",
    40: "D002", 41: "D002", 42: "D003", 43: "D002", 44: "D003", 45: "H002",
    46: "H003", 47: "F006", 48: "F006", 50: "D001", 51: "D001", 52: "D001",
    53: "D001", 54: "F006", 55: "F006", 56: "F006", 57: "D001", 58: "D002",
    60: "D002", 61: "D001", 62: "D002", 63: "D003", 64: "F006", 65: "F006",
    66: "F006", 67: "F001", 68: "F002", 70: "H002", 71: "H001", 72: "H002",
    73: "H003", 74: "J003", 75: "J003", 76: "J004", 77: "H001", 78: "H001",
    80: "C002", 81: "C001", 82: "C002", 83: "C003", 84: "C004", 85: "G001",
    86: "G002", 87: "G003", 89: "I001", 90: "L001", 91: "L001",
    92: "K002",  # was K005 (wintry thunderstorm)
    93: "L003", 94: "L001",
    95: "L002",  # was K006 (wintry thunderstorm)
    96: "L004",
}

WW_ICONS = {
    4: "B002", 5: "B001", 6: "A007", 7: "A007", 8: "A007", 9: "B004",
    10: "B001", 11: "B002", 12: "B002", 13: "L001", 14: "A005", 15: "D001",
    16: "D001", 17: "L001",
    18: "B004",  # was L002 (thunderstorms) for squalls
    19: "C005", 30: "B002", 31: "B002", 32: "B002", 33: "B004", 34: "B004",
    35: "B004", 36: "H002", 37: "H003", 38: "H002", 39: "H003", 40: "A005",
    41: "B002", 42: "B002", 43: "B003", 44: "B002", 45: "B003", 46: "B002",
    47: "B003", 48: "B003", 49: "B003", 50: "D001", 51: "D001", 52: "D001",
    53: "D001", 54: "D001", 55: "D001", 56: "F006", 57: "F006", 58: "D001",
    59: "D002", 60: "D001", 61: "D001", 62: "D002", 63: "D002", 64: "D003",
    65: "D003", 66: "F006", 67: "F006", 68: "F001", 69: "F002", 70: "H001",
    71: "H001", 72: "H002", 73: "H002", 74: "H003", 75: "H003", 76: "H001",
    77: "H001", 78: "H001", 79: "J003", 80: "C001", 81: "C002", 82: "C004",
    83: "F001", 84: "F002", 85: "H001", 86: "H002", 87: "J001", 88: "J002",
    89: "J002", 90: "J002", 91: "D001", 92: "D002", 93: "J001", 94: "J002",
    95: "K002",  # was K003 (with hail)
    96: "L003",
    97: "L002",  # was K004 (with hail)
    98: "K004", 99: "L004",
}


def present_weather(
    table: str | None, code: int | None
) -> tuple[PresentWeather | None, Intensity | None]:
    """Return the state and intensity for a WMO present weather code."""
    if code is None:
        return None, None
    if table == "4680":
        return WAWA_STATES.get(code), WAWA_INTENSITY.get(code)
    if table == "4677":
        return WW_STATES.get(code), WW_INTENSITY.get(code)
    return None, None


def station_icon_code(
    table: str | None, code: int | None, is_daytime: bool
) -> str | None:
    """Return Infoplaza's icon code for a significant present weather code."""
    if code is None:
        return None
    icons = WAWA_ICONS if table == "4680" else WW_ICONS if table == "4677" else {}
    if (icon := icons.get(code)) is None:
        return None
    return icon + ("D" if is_daytime else "N")


def sky_icon_code(cloud_cover: float | None, is_daytime: bool) -> str | None:
    """Return the icon code for a station's cloud cover in percent."""
    if cloud_cover is None:
        return None
    okta = round(cloud_cover / 12.5)
    if okta <= 2:
        icon = "A001"
    elif okta == 3:
        icon = "A002"
    elif okta <= 5:
        icon = "A003"
    elif okta <= 7:
        icon = "A004"
    else:
        icon = "A005"
    return icon + ("D" if is_daytime else "N")
