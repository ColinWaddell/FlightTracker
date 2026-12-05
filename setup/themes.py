"""
Theme system - mirrors the DotboxClient C++ themes.

Usage:
    from setup.themes import theme_colour, theme_set, TC
    from setup.themes import (
        THEME_BG, THEME_PLANE, THEME_FLIGHT_NUMERIC, ...
    )

    colour = TC(THEME_PLANE)        # shorthand, matches the C++ TC() macro
    theme_set("monochrome")          # switch to Monochrome
    theme_set("custom", custom_colours)  # custom theme from config
"""

from display.rgbpanel import Colour
from setup import colours

# ---------------------------------------------------------------------------
# Semantic colour key constants
# ---------------------------------------------------------------------------

THEME_BG = "BG"
THEME_TEXT = "TEXT"

# Flight scene
THEME_PLANE = "PLANE"
THEME_FLIGHT_NUMERIC = "FLIGHT_NUMERIC"
THEME_FLIGHT_ALPHA = "FLIGHT_ALPHA"
THEME_AIRLINE = "AIRLINE"
THEME_DIVIDING_BAR = "DIVIDING_BAR"
THEME_DATA_INDEX = "DATA_INDEX"
THEME_ARROW = "ARROW"
THEME_PLANE_TLM = "PLANE_TLM"
THEME_PLANE_TLM_UNITS = "PLANE_TLM_UNITS"
THEME_SQUAWK_EMERGENCY = "SQUAWK_EMERGENCY"

# Clock / date scene
THEME_TIME = "TIME"
THEME_TIME_AMPM = "TIME_AMPM"
THEME_CURRENT_DAY = "CURRENT_DAY"
THEME_CURRENT_DATE = "CURRENT_DATE"

# Location widget
THEME_LOCATION_ORIGIN = "LOCATION_ORIGIN"
THEME_LOCATION_DESTINATION = "LOCATION_DESTINATION"
THEME_LOCATION_ORIGIN_FULL = "LOCATION_ORIGIN_FULL"
THEME_LOCATION_DESTINATION_FULL = "LOCATION_DESTINATION_FULL"
THEME_LOCATION_ORIGIN_ARROW = "LOCATION_ORIGIN_ARROW"
THEME_LOCATION_DESTINATION_ARROW = "LOCATION_DESTINATION_ARROW"

# Weather temperature gradient
THEME_WEATHER_00C = "WEATHER_00C"
THEME_WEATHER_01C = "WEATHER_01C"
THEME_WEATHER_10C = "WEATHER_10C"
THEME_WEATHER_15C = "WEATHER_15C"
THEME_WEATHER_20C = "WEATHER_20C"
THEME_WEATHER_25C = "WEATHER_25C"
THEME_WEATHER_35C = "WEATHER_35C"

# Forecast theme
THEME_FORECAST_TOP_TEXT = "FORECAST_TOP_TEXT"
THEME_FORECAST_TIME = "FORECAST_TIME"
THEME_FORECAST_TIME_AMPM = "FORECAST_TIME_AMPM"

# Conditions theme
THEME_CONDITIONS_TIME = "CONDITIONS_TIME"
THEME_CONDITIONS_DATE = "CONDITIONS_DATE"
THEME_CONDITIONS_DAY = "CONDITIONS_DAY"
THEME_CONDITIONS_HUMIDITY = "CONDITIONS_HUMIDITY"
THEME_CONDITIONS_WIND = "CONDITIONS_WIND"
THEME_CONDITIONS_SUNRISE = "CONDITIONS_SUNRISE"
THEME_CONDITIONS_SUNSET = "CONDITIONS_SUNSET"
THEME_CONDITIONS_DESCRIPTION = "CONDITIONS_DESCRIPTION"

# ---------------------------------------------------------------------------
# Theme definitions
# ---------------------------------------------------------------------------

THEME_DEFAULT = {
    THEME_BG: colours.BLACK,
    THEME_TEXT: colours.WHITE,
    THEME_PLANE: colours.PURPLE,
    THEME_FLIGHT_NUMERIC: colours.BLUE_LIGHT,
    THEME_FLIGHT_ALPHA: colours.BLUE_CALM,
    THEME_AIRLINE: colours.WAX_YELLOW,
    THEME_DIVIDING_BAR: colours.GREEN,
    THEME_DATA_INDEX: colours.GREY,
    THEME_ARROW: colours.ORANGE,
    THEME_PLANE_TLM: colours.PURPLE,
    THEME_PLANE_TLM_UNITS: colours.PALE_PINK,
    THEME_SQUAWK_EMERGENCY: colours.ORANGE,
    THEME_TIME: colours.DARK_BLUE,
    THEME_TIME_AMPM: colours.DARKER_BLUE,
    THEME_CURRENT_DAY: colours.DARK_PINK,
    THEME_CURRENT_DATE: colours.DARKER_PINK,
    THEME_LOCATION_ORIGIN: colours.GOLD,
    THEME_LOCATION_DESTINATION: colours.YELLOW,
    THEME_LOCATION_ORIGIN_FULL: colours.MOSS,
    THEME_LOCATION_DESTINATION_FULL: colours.PEACH,
    THEME_LOCATION_ORIGIN_ARROW: colours.LIME_GREEN,
    THEME_LOCATION_DESTINATION_ARROW: colours.ORANGE_RED,
    THEME_WEATHER_00C: colours.LIGHT_CYAN,
    THEME_WEATHER_01C: colours.SAPPHIRE,
    THEME_WEATHER_10C: colours.LIGHT_METHYL_BLUE,
    THEME_WEATHER_15C: colours.WAX_YELLOW,
    THEME_WEATHER_20C: colours.PEACH_SOFT,
    THEME_WEATHER_25C: colours.PEACH_RED,
    THEME_WEATHER_35C: colours.SCARLET_RED,
    THEME_FORECAST_TOP_TEXT: colours.PALE_TURQUOISE,
    THEME_FORECAST_TIME: colours.BLUE_CALM,
    THEME_FORECAST_TIME_AMPM: colours.DARK_BLUE,
    THEME_CONDITIONS_TIME: colours.BLUE_CALM,
    THEME_CONDITIONS_DATE: colours.DARKER_PINK,
    THEME_CONDITIONS_DAY: colours.DARK_PINK,
    THEME_CONDITIONS_HUMIDITY: colours.LIGHT_CYAN,
    THEME_CONDITIONS_WIND: colours.PALE_TURQUOISE,
    THEME_CONDITIONS_SUNRISE: colours.PEACH,
    THEME_CONDITIONS_SUNSET: colours.ORANGE,
    THEME_CONDITIONS_DESCRIPTION: colours.WHITE_SMOKE,
}

THEME_MONOCHROME = {
    THEME_BG: colours.BLACK,
    THEME_TEXT: colours.WHITE,
    THEME_PLANE: colours.WHITE_SMOKE,
    THEME_FLIGHT_NUMERIC: colours.WHITE,
    THEME_FLIGHT_ALPHA: colours.GHOST_WHITE,
    THEME_AIRLINE: colours.WAX_YELLOW,
    THEME_DIVIDING_BAR: colours.ANTIQUE_WHITE,
    THEME_DATA_INDEX: colours.NAVAJO_WHITE,
    THEME_ARROW: colours.FLORAL_WHITE,
    THEME_PLANE_TLM: colours.WHITE_SMOKE,
    THEME_PLANE_TLM_UNITS: colours.NAVAJO_WHITE,
    THEME_SQUAWK_EMERGENCY: colours.WHITE,
    THEME_TIME: colours.WHITE,
    THEME_TIME_AMPM: colours.WHITE_SMOKE,
    THEME_CURRENT_DAY: colours.FLORAL_WHITE,
    THEME_CURRENT_DATE: colours.GHOST_WHITE,
    THEME_LOCATION_ORIGIN: colours.WHITE,
    THEME_LOCATION_DESTINATION: colours.WHITE,
    THEME_LOCATION_ORIGIN_FULL: colours.WHITE_SMOKE,
    THEME_LOCATION_DESTINATION_FULL: colours.WHITE_SMOKE,
    THEME_LOCATION_ORIGIN_ARROW: colours.NAVAJO_WHITE,
    THEME_LOCATION_DESTINATION_ARROW: colours.NAVAJO_WHITE,
    THEME_WEATHER_00C: colours.GHOST_WHITE,
    THEME_WEATHER_01C: colours.WHITE_SMOKE,
    THEME_WEATHER_10C: colours.FLORAL_WHITE,
    THEME_WEATHER_15C: colours.ANTIQUE_WHITE,
    THEME_WEATHER_20C: colours.NAVAJO_WHITE,
    THEME_WEATHER_25C: colours.WHITE,
    THEME_WEATHER_35C: colours.WHITE_SMOKE,
    THEME_FORECAST_TOP_TEXT: colours.WHITE,
    THEME_FORECAST_TIME: colours.WHITE_SMOKE,
    THEME_FORECAST_TIME_AMPM: colours.GHOST_WHITE,
    THEME_CONDITIONS_TIME: colours.WHITE_SMOKE,
    THEME_CONDITIONS_DATE: colours.GHOST_WHITE,
    THEME_CONDITIONS_DAY: colours.FLORAL_WHITE,
    THEME_CONDITIONS_HUMIDITY: colours.ALICE_BLUE,
    THEME_CONDITIONS_WIND: colours.WHITE,
    THEME_CONDITIONS_SUNRISE: colours.NAVAJO_WHITE,
    THEME_CONDITIONS_SUNSET: colours.ANTIQUE_WHITE,
    THEME_CONDITIONS_DESCRIPTION: colours.WHITE_SMOKE,
}

THEME_PASTEL = {
    THEME_BG: colours.BLACK,
    THEME_TEXT: colours.LAVENDER_BLUSH,
    THEME_PLANE: colours.HOT_PINK,
    THEME_FLIGHT_NUMERIC: colours.LIGHT_SKY_BLUE,
    THEME_FLIGHT_ALPHA: colours.THISTLE,
    THEME_AIRLINE: colours.WAX_YELLOW,
    THEME_DIVIDING_BAR: colours.PALE_TURQUOISE,
    THEME_DATA_INDEX: colours.MISTY_ROSE,
    THEME_ARROW: colours.LIGHT_SALMON,
    THEME_PLANE_TLM: colours.AQUAMARINE,
    THEME_PLANE_TLM_UNITS: colours.LEMON_CHIFFON,
    THEME_SQUAWK_EMERGENCY: colours.PEACH_RED,
    THEME_TIME: colours.PINK,
    THEME_TIME_AMPM: colours.THISTLE,
    THEME_CURRENT_DAY: colours.LIGHT_CYAN,
    THEME_CURRENT_DATE: colours.LEMON_CHIFFON,
    THEME_LOCATION_ORIGIN: colours.PEACH_PUFF,
    THEME_LOCATION_DESTINATION: colours.LIGHT_CYAN,
    THEME_LOCATION_ORIGIN_FULL: colours.HONEYDEW,
    THEME_LOCATION_DESTINATION_FULL: colours.LAVENDER,
    THEME_LOCATION_ORIGIN_ARROW: colours.LIGHT_GREEN,
    THEME_LOCATION_DESTINATION_ARROW: colours.LIGHT_SALMON,
    THEME_WEATHER_00C: colours.ALICE_BLUE,
    THEME_WEATHER_01C: colours.POWDER_BLUE,
    THEME_WEATHER_10C: colours.LIGHT_SKY_BLUE,
    THEME_WEATHER_15C: colours.LEMON_CHIFFON,
    THEME_WEATHER_20C: colours.PEACH_SOFT,
    THEME_WEATHER_25C: colours.PEACH_PUFF,
    THEME_WEATHER_35C: colours.HOT_PINK,
    THEME_FORECAST_TOP_TEXT: colours.PALE_TURQUOISE,
    THEME_FORECAST_TIME: colours.BLUE_CALM,
    THEME_FORECAST_TIME_AMPM: colours.DARK_BLUE,
    THEME_CONDITIONS_TIME: colours.BLUE_CALM,
    THEME_CONDITIONS_DATE: colours.LEMON_CHIFFON,
    THEME_CONDITIONS_DAY: colours.LIGHT_CYAN,
    THEME_CONDITIONS_HUMIDITY: colours.LIGHT_SKY_BLUE,
    THEME_CONDITIONS_WIND: colours.PALE_TURQUOISE,
    THEME_CONDITIONS_SUNRISE: colours.PEACH_PUFF,
    THEME_CONDITIONS_SUNSET: colours.LIGHT_SALMON,
    THEME_CONDITIONS_DESCRIPTION: colours.LEMON_CHIFFON,
}

THEME_CLASSIC = {
    THEME_BG: colours.BLACK,
    THEME_TEXT: colours.WHITE,
    THEME_PLANE: colours.PURPLE,
    THEME_FLIGHT_NUMERIC: colours.BLUE_LIGHT,
    THEME_FLIGHT_ALPHA: colours.BLUE,
    THEME_AIRLINE: colours.WAX_YELLOW,
    THEME_DIVIDING_BAR: colours.GREEN,
    THEME_DATA_INDEX: colours.GREY,
    THEME_ARROW: colours.ORANGE,
    THEME_PLANE_TLM: colours.PINK,
    THEME_PLANE_TLM_UNITS: colours.PINK,
    THEME_SQUAWK_EMERGENCY: colours.ORANGE_RED,
    THEME_TIME: colours.BLUE_DARK,
    THEME_TIME_AMPM: colours.BLUE_DARK,
    THEME_CURRENT_DAY: colours.PINK_DARK,
    THEME_CURRENT_DATE: colours.PINK_DARKER,
    THEME_LOCATION_ORIGIN: colours.YELLOW,
    THEME_LOCATION_DESTINATION: colours.YELLOW,
    THEME_LOCATION_ORIGIN_FULL: colours.YELLOW,
    THEME_LOCATION_DESTINATION_FULL: colours.YELLOW,
    THEME_LOCATION_ORIGIN_ARROW: colours.ORANGE,
    THEME_LOCATION_DESTINATION_ARROW: colours.ORANGE,
    THEME_WEATHER_00C: colours.WHITE,
    THEME_WEATHER_01C: colours.BLUE_LIGHT,
    THEME_WEATHER_10C: colours.PINK_DARK,
    THEME_WEATHER_15C: colours.YELLOW,
    THEME_WEATHER_20C: colours.YELLOW,
    THEME_WEATHER_25C: colours.ORANGE,
    THEME_WEATHER_35C: colours.RED,
    THEME_FORECAST_TOP_TEXT: colours.PALE_TURQUOISE,
    THEME_FORECAST_TIME: colours.BLUE_CALM,
    THEME_FORECAST_TIME_AMPM: colours.DARK_BLUE,
    THEME_CONDITIONS_TIME: colours.BLUE_CALM,
    THEME_CONDITIONS_DATE: colours.PINK_DARKER,
    THEME_CONDITIONS_DAY: colours.PINK_DARK,
    THEME_CONDITIONS_HUMIDITY: colours.BLUE_LIGHT,
    THEME_CONDITIONS_WIND: colours.PALE_TURQUOISE,
    THEME_CONDITIONS_SUNRISE: colours.PEACH,
    THEME_CONDITIONS_SUNSET: colours.ORANGE,
    THEME_CONDITIONS_DESCRIPTION: colours.WHITE_SMOKE,
}

THEMES = [THEME_DEFAULT, THEME_MONOCHROME, THEME_PASTEL, THEME_CLASSIC]
THEME_NAMES = ["Default", "Monochrome", "Pastel", "Classic (v1)"]

# ---------------------------------------------------------------------------
# Theme ids
#
# The colour_theme config item stores a stable id string rather than the
# list index, so themes survive reorderings and additions of built-ins,
# and custom themes can be referenced alongside them.
# ---------------------------------------------------------------------------

THEME_IDS = ["default", "monochrome", "pastel", "classic"]
DEFAULT_THEME_ID = "default"
CUSTOM_THEME_ID = "custom"
# Every id accepted by the colour_theme setting (built-ins + custom).
COLOUR_THEME_IDS = THEME_IDS + [CUSTOM_THEME_ID]

# ---------------------------------------------------------------------------
# Editor metadata
#
# One entry per user-editable theme colour, in source order: the key
# (uppercase, 1:1 with the THEME_* constant values) and a short description
# of where the colour is used.  Consumed by the web UI's custom-theme
# editor; config keys and editor rows use the lowercase form.  The panel
# background (THEME_BG) is deliberately absent: it is not user-editable,
# build_custom_theme pins it to black.
# ---------------------------------------------------------------------------

THEME_COLOUR_INFO: list[dict] = [
    {"key": THEME_TEXT, "desc": "Generic text colour"},
    {"key": THEME_PLANE, "desc": "Plane identity text in the details scroller"},
    {"key": THEME_FLIGHT_NUMERIC, "desc": "Digits in the callsign bar"},
    {"key": THEME_FLIGHT_ALPHA, "desc": "Letters in the callsign bar"},
    {"key": THEME_AIRLINE, "desc": "Airline name in the callsign bar"},
    {"key": THEME_DIVIDING_BAR, "desc": "Dividing bars between callsign bar sections"},
    {"key": THEME_DATA_INDEX, "desc": "Row numbers in the callsign bar"},
    {"key": THEME_ARROW, "desc": "Arrows pointing along the journey label"},
    {"key": THEME_PLANE_TLM, "desc": "Telemetry values in the details scroller"},
    {"key": THEME_PLANE_TLM_UNITS, "desc": "Telemetry unit letters (m, ft, km/h, ...)"},
    {
        "key": THEME_SQUAWK_EMERGENCY,
        "desc": "Emergency squawk (7500/7600/7700) indicator",
    },
    {"key": THEME_TIME, "desc": "Clock digits on the classic idle screen"},
    {"key": THEME_TIME_AMPM, "desc": "AM/PM marker on the classic idle screen"},
    {"key": THEME_CURRENT_DAY, "desc": "Weekday name on the classic idle screen"},
    {"key": THEME_CURRENT_DATE, "desc": "Date on the classic idle screen"},
    {"key": THEME_LOCATION_ORIGIN, "desc": "Origin code on the journey label"},
    {
        "key": THEME_LOCATION_DESTINATION,
        "desc": "Destination code on the journey label",
    },
    {"key": THEME_LOCATION_ORIGIN_FULL, "desc": "Full origin airport name"},
    {"key": THEME_LOCATION_DESTINATION_FULL, "desc": "Full destination airport name"},
    {"key": THEME_LOCATION_ORIGIN_ARROW, "desc": "Origin arrow on the journey label"},
    {
        "key": THEME_LOCATION_DESTINATION_ARROW,
        "desc": "Destination arrow on the journey label",
    },
    {
        "key": THEME_WEATHER_00C,
        "desc": "Temperature graph: {temp_c} °C{suffix} and colder",
        "temp_c": 0,
    },
    {
        "key": THEME_WEATHER_01C,
        "desc": "Temperature graph: {temp_c} °C{suffix}",
        "temp_c": 1,
    },
    {
        "key": THEME_WEATHER_10C,
        "desc": "Temperature graph: {temp_c} °C{suffix}",
        "temp_c": 10,
    },
    {
        "key": THEME_WEATHER_15C,
        "desc": "Temperature graph: {temp_c} °C{suffix}",
        "temp_c": 15,
    },
    {
        "key": THEME_WEATHER_20C,
        "desc": "Temperature graph: {temp_c} °C{suffix}",
        "temp_c": 20,
    },
    {
        "key": THEME_WEATHER_25C,
        "desc": "Temperature graph: {temp_c} °C{suffix}",
        "temp_c": 25,
    },
    {
        "key": THEME_WEATHER_35C,
        "desc": "Temperature graph: {temp_c} °C{suffix} and warmer",
        "temp_c": 35,
    },
    {"key": THEME_FORECAST_TOP_TEXT, "desc": "Title text on the forecast idle screen"},
    {"key": THEME_FORECAST_TIME, "desc": "Clock digits on the forecast idle screen"},
    {
        "key": THEME_FORECAST_TIME_AMPM,
        "desc": "AM/PM marker on the forecast idle screen",
    },
    {
        "key": THEME_CONDITIONS_TIME,
        "desc": "Clock digits on the conditions idle screen",
    },
    {"key": THEME_CONDITIONS_DATE, "desc": "Date on the conditions idle screen"},
    {"key": THEME_CONDITIONS_DAY, "desc": "Weekday name on the conditions idle screen"},
    {
        "key": THEME_CONDITIONS_HUMIDITY,
        "desc": "Humidity reading on the conditions idle screen",
    },
    {
        "key": THEME_CONDITIONS_WIND,
        "desc": "Wind reading on the conditions idle screen",
    },
    {
        "key": THEME_CONDITIONS_SUNRISE,
        "desc": "Sunrise time on the conditions idle screen",
    },
    {
        "key": THEME_CONDITIONS_SUNSET,
        "desc": "Sunset time on the conditions idle screen",
    },
    {
        "key": THEME_CONDITIONS_DESCRIPTION,
        "desc": "Weather description text on the conditions idle screen",
    },
]


# ---------------------------------------------------------------------------
# Hex colour helpers (custom themes)
#
# Custom themes are stored in config as {"theme_id": {"title", "colours"}}
# where colours are lowercase "#rrggbb" strings keyed by the lowercase
# theme keys (e.g. "bg", "flight_numeric").  These helpers convert between
# that storage form and the Colour objects the render code uses.
# ---------------------------------------------------------------------------


def hex_from_colour(colour: Colour) -> str:
    """Lowercase '#rrggbb' form of a Colour."""
    return f"#{colour.red:02x}{colour.green:02x}{colour.blue:02x}"


def parse_colour_hex(value):
    """Return a Colour for a '#rrggbb'/'#RRGGBB' string, else None."""
    if not isinstance(value, str):
        return None
    text = value.strip().lower()
    if not text:
        return None
    if not text.startswith("#"):
        text = "#" + text
    if len(text) != 7:
        return None
    try:
        return Colour(int(text[1:3], 16), int(text[3:5], 16), int(text[5:7], 16))
    except ValueError:
        return None


def build_custom_theme(colour_map) -> dict:
    """Resolve a stored custom colour map into a full theme dict.

    Keys are matched case-insensitively against the THEME_* keys; unknown,
    missing or malformed entries fall back to the Default theme's colour,
    so a partial custom theme can never break rendering.  The panel
    background is not user-editable: BG stays black whatever a stored
    colour map claims.
    """
    resolved = dict(THEME_DEFAULT)
    for key, value in (colour_map or {}).items():
        if not isinstance(key, str):
            continue
        theme_key = key.strip().upper()
        if theme_key == THEME_BG or theme_key not in THEME_DEFAULT:
            continue
        colour = parse_colour_hex(value)
        if colour is not None:
            resolved[theme_key] = colour
    resolved[THEME_BG] = colours.BLACK
    return resolved


def default_custom_colour_themes() -> dict:
    """Default value of config's custom_colour_themes subtree: one custom
    theme titled "Custom", initialised with the Default theme's colours."""
    return {
        CUSTOM_THEME_ID: {
            "title": "Custom",
            "colours": {
                key.lower(): hex_from_colour(colour)
                for key, colour in THEME_DEFAULT.items()
            },
        }
    }


# Unit equivalents for the temperature graph's °C anchors, shown in the
# editor rows in brackets when the user's temperature unit isn't Celsius.
_TEMPERATURE_UNIT_EQUIVALENTS = {
    "f": ("°F", lambda temp_c: temp_c * 9 / 5 + 32),
    "k": ("K", lambda temp_c: temp_c + 273.15),
}


def _temperature_suffix(temperature_unit: str, temp_c: float) -> str:
    """' (274 K)' style equivalent of a °C anchor for the user's preferred
    temperature unit; empty for Celsius (the anchor's own unit)."""
    equivalent = _TEMPERATURE_UNIT_EQUIVALENTS.get(temperature_unit)
    if equivalent is None:
        return ""
    label, convert = equivalent
    return f" ({round(convert(temp_c))} {label})"


def theme_colour_info_for_web(temperature_unit: str = "c") -> list[dict]:
    """Editor-table rows for the web UI: lowercase config key, description
    and the Default theme's colour as each row's starting point.  °C
    anchors gain their equivalent in the user's temperature unit (e.g.
    "1 °C (274 K)"); with Celsius selected the descriptions stand as is."""
    rows = []
    for info in THEME_COLOUR_INFO:
        rows.append(
            {
                "key": info["key"].lower(),
                "desc": _description_with_equivalents(info, temperature_unit),
                "default": hex_from_colour(THEME_DEFAULT[info["key"]]),
            }
        )
    return rows


def _description_with_equivalents(info: dict, temperature_unit: str) -> str:
    """Expand a row's description; temperature rows fill their °C anchor
    and the bracketed equivalent for the user's unit."""
    temp_c = info.get("temp_c")
    if temp_c is None:
        return info["desc"]
    return info["desc"].format(
        temp_c=temp_c,
        suffix=_temperature_suffix(temperature_unit, temp_c),
    )


def theme_id_for_index(index: int) -> str:
    """Legacy integer colour_theme (list index) → theme id; out-of-range
    falls back to the default theme."""
    if isinstance(index, int) and 0 <= index < len(THEME_IDS):
        return THEME_IDS[index]
    return DEFAULT_THEME_ID


# ---------------------------------------------------------------------------
# Active theme state
# ---------------------------------------------------------------------------

current_theme: dict = THEME_DEFAULT
current_theme_id: str = DEFAULT_THEME_ID


def theme_set(theme_id: str, custom_colours: dict | None = None):
    """Switch the active theme.

    *theme_id* is one of COLOUR_THEME_IDS ("default", "monochrome",
    "pastel", "classic" or "custom").  For "custom", *custom_colours* is
    the stored lowercase-keyed hex map (config custom_colour_themes);
    missing or malformed entries fall back to the Default theme's colour.
    Unknown ids fall back to the default theme.
    """
    global current_theme, current_theme_id
    if theme_id == CUSTOM_THEME_ID:
        current_theme = build_custom_theme(custom_colours)
        current_theme_id = CUSTOM_THEME_ID
        return
    if theme_id not in THEME_IDS:
        theme_id = DEFAULT_THEME_ID
    current_theme = THEMES[THEME_IDS.index(theme_id)]
    current_theme_id = theme_id


def theme_get() -> str:
    """Id of the active theme."""
    return current_theme_id


def theme_colour(key: str):
    """Return the active theme's colour for the given key.
    Falls back to WHITE if the key is not found."""
    return current_theme.get(key, colours.WHITE)


def theme_count() -> int:
    return len(THEMES)


# Convenience shorthand - matches the TC() macro in C++
TC = theme_colour
