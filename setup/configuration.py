"""
Config singleton backed by config.json.

On first run, if config.json does not exist but config.py does, the legacy
file is imported and its variables are migrated automatically.
"""

from __future__ import annotations

import contextlib
import copy
import importlib.util
import json
import math
import os
import shutil
import sys
from datetime import datetime, time
from pathlib import Path
from typing import Any

from setup import themes as _themes
from utilities.aircraft_types import ALL_BUCKETS as _AT_ALL_BUCKETS
from utilities.aircraft_types import canonicalise as _canonicalise

try:
    import platformdirs
except ModuleNotFoundError:
    from pip._vendor import platformdirs

ROOT_PATH = Path(__file__).parent.parent
APP_NAME = "FlightTracker"
APP_AUTHOR = "FlightTracker"
PLATFORM_DATA_DIR = Path(
    platformdirs.user_data_dir(APP_NAME, APP_AUTHOR, ensure_exists=True)
)
CONFIG_PATH = PLATFORM_DATA_DIR / "config.json"
LEGACY_PATH = ROOT_PATH / "config.py"

# Sensible defaults - single source of truth for each config key.
# These constants are used both to populate DEFAULTS below and as the
# fallback in every Config @property, so the two never drift apart.
DEFAULT_PASSWORD = b"flighttracker"

# Location / flight zone
DEFAULT_FLIGHT_LOCATION_MODE = "simple"  # "simple" or "advanced"
DEFAULT_FLIGHT_LAT = 55.87
DEFAULT_FLIGHT_LNG = -4.25
DEFAULT_FLIGHT_RADIUS = 20.0  # km
DEFAULT_FLIGHT_MIN_ALTITUDE = 100.0  # metres
DEFAULT_FLIGHT_MAX_ALTITUDE = 10000.0  # metres
# Body filter allowlist: canonical subset of "wnrtbghmu" + "u" (Unknown).
DEFAULT_FLIGHT_BODY_TYPES = _AT_ALL_BUCKETS
# Advanced mode: bounding-box corners (FR24/tar1090 search area)
DEFAULT_FLIGHT_ZONE_TL_Y = 55.87 + 0.18  # north
DEFAULT_FLIGHT_ZONE_TL_X = -4.25 - 0.32  # west
DEFAULT_FLIGHT_ZONE_BR_Y = 55.87 - 0.18  # south
DEFAULT_FLIGHT_ZONE_BR_X = -4.25 + 0.32  # east
# Advanced mode: observer position (weather + distance sorting)
DEFAULT_FLIGHT_OBSERVER_LAT = 55.87
DEFAULT_FLIGHT_OBSERVER_LNG = -4.25

# Airport display
DEFAULT_AIRPORT_DISPLAY_STYLE = 0  # 0=short code, 1=name, 2=name abbreviated, 3=municipality, 4=municipality+country
DEFAULT_AIRPORT_CODE_FORMAT = "iata"  # 'iata' = 3-letter codes, 'icao' = 4-letter codes
DEFAULT_HOME_AIRPORT_CODE = ""
DEFAULT_JOURNEY_BLANK_FILLER = "???"
DEFAULT_SHOW_AIRLINE_ICON = (
    True  # show 16x16 airline logo (from callsign prefix) at (0,0)
)
DEFAULT_AIRPORT_LOOKUP_FULL = (
    False  # airports-full.json (IATA + FAA local codes) instead of airports.json
)

# Plane info row
DEFAULT_DETAILS = 0  # 0 = plane make/model, 1 = telemetry, 2 = custom template
DEFAULT_DETAILS_CUSTOM_TEMPLATE = (
    "{plane} | {symbol:altitude} {altitude} {symbol:speed} {ground_speed} "
    "{symbol:heading} {heading}{symbol:degree}"
)
DEFAULT_SHOW_EMERGENCY_SQUAWK = (
    False  # pin a 7500/7600/7700 squawk to the left of the details scroller
)
DEFAULT_DETAILS_CORRECT_CASING = (
    False  # show the plane make/model in mixed case, corrected against the
    # bundled type table, rather than in all caps
)

# Weather
DEFAULT_WEATHERAPI_KEY = ""  # empty = weather disabled
DEFAULT_IMAGE_API_KEY = ""  # empty = image upload disabled
DEFAULT_WEATHER_MODE = 0  # 0 = off, 1 = temperature only, 2 = temperature + rainfall
DEFAULT_RAIN_SENSITIVITY = (
    1  # 0 = dry (Egypt/1mm), 1 = moderate (UK/3mm), 2 = wet (Singapore/9mm)
)
DEFAULT_TEMPERATURE_UNIT = "c"  # 'c' = Celsius, 'f' = Fahrenheit, 'k' = Kelvin
DEFAULT_SPEED_UNIT = "kmh"  # 'kmh' = km/h, 'mph' = miles/h, 'kts' = knots
DEFAULT_HEIGHT_UNIT = "m"  # 'm' = metres, 'ft' = feet
DEFAULT_WEATHER_REFRESH_MINUTES = 5  # how often (minutes) to re-fetch weather data

# Display
DEFAULT_COLOUR_THEME = _themes.DEFAULT_THEME_ID  # theme id string (see setup/themes.py)
# Custom colour themes subtree, stored under "custom_colour_themes":
# {"custom": {"title": "Custom", "colours": {"bg": "#000000", ...}}}.
# Built from the Default theme so the editor table starts from it, and new
# theme keys can never drift from setup/themes.py.
DEFAULT_CUSTOM_COLOUR_THEMES = _themes.default_custom_colour_themes()
DEFAULT_BRIGHTNESS_MODE = "simple"  # "simple" or "advanced"
DEFAULT_SCREEN_BRIGHTNESS = 3  # 1-5
DEFAULT_SCREEN_ROTATE = False
DEFAULT_DISPLAY_SPEED = "default"  # default / slower / faster
DEFAULT_DISPLAY_SCAN_RATE = 16  # 1:16 or 1:32 multiplexing

# Per-theme configuration (nested dict under "theme" in config.json)
DEFAULT_FORECAST_DURATION = "3hour"  # 3hour / 12hour / 3day
DEFAULT_THEME_FORECAST = {"duration": DEFAULT_FORECAST_DURATION}
# Wind arrow on the conditions scene: "from" points the arrow toward the
# bearing the wind blows from (weather-vane style, the original
# behaviour); "to" points it toward the direction the wind is travelling.
DEFAULT_WIND_ARROW_MODE = "from"  # from / to
DEFAULT_THEME_CONDITIONS = {
    "disable_description_scroll": False,
    "wind_arrow_mode": DEFAULT_WIND_ARROW_MODE,
}
DEFAULT_THEME = {
    "forecast": DEFAULT_THEME_FORECAST,
    "conditions": DEFAULT_THEME_CONDITIONS,
}

# Brightness schedule
DEFAULT_SCREEN_SCHEDULE_ENABLED = False
DEFAULT_SCREEN_SCHEDULE_AUTO = False
DEFAULT_SCREEN_SCHEDULE_START = "22:00"
DEFAULT_SCREEN_SCHEDULE_END = "07:00"
DEFAULT_SCREEN_SCHEDULE_BRIGHTNESS = 0
# Advanced mode: ordered list of {"time": "HH:MM", "brightness": 0-5} pairs.
# Each entry holds until the next; the last holds overnight until the first.
DEFAULT_SCREEN_SCHEDULE_ADVANCED: list[dict[str, Any]] = []

# Map a 0-5 brightness level to a panel brightness percent (0 = screen off).
BRIGHTNESS_LEVEL_PERCENT = {0: 0, 1: 20, 2: 40, 3: 60, 4: 80, 5: 100}

# Clock / date
DEFAULT_CLOCK_24HR = True
DEFAULT_DATE_FORMAT = 0  # 0 = YYYY-MM-DD, 1 = DD-MM-YYYY, 2 = MM-DD-YYYY

# Number formatting
DEFAULT_NUMBER_SEPARATOR = "none"  # 'none', 'comma', 'period'

# Idle screen theme
DEFAULT_IDLE_SCREEN_THEME = "classic"  # classic / forecast

# Web interface
DEFAULT_WEB_INTERFACE_ENABLED = True
DEFAULT_WEB_PORT = 8584  # TCP port for the Flask config server
DEFAULT_WEB_PASSWORD_HASH = ""  # SHA-256 hex; empty = default password "flighttracker"

# Hardware
DEFAULT_GPIO_SLOWDOWN = 1
DEFAULT_HAT_PWM_ENABLED = True
# Which HUB75 gpio mapping hzeller's rpi-rgb-led-matrix drives the panel
# with.  "regular" is the library's default pinout (e.g. the Seengreat RGB
# Matrix Adapter Board); the two adafruit-* values are the Adafruit
# HAT/Bonnet pinout in Quality mode ("adafruit-hat-pwm" - requires the
# GPIO4/GPIO18 solder bridge) and Convenience mode ("adafruit-hat").
DEFAULT_HARDWARE_MAPPING = "adafruit-hat-pwm"
DEFAULT_PANEL_COLOUR_ORDER = "RGB"  # panel LED wiring order: permutation of "RGB"
DEFAULT_LOADING_INDICATOR = "pixel"  # none / pixel / gpio
DEFAULT_LOADING_LED_GPIO_PIN = ""
# Gamma correction for raster images (see utilities/image_gamma.py)
DEFAULT_GAMMA_CORRECTION = True
DEFAULT_IMAGE_GAMMA = 2.6  # curve exponent; Adafruit's converter value

# Data source (legacy single-source keys; migrated to provider lists on load)
DEFAULT_DATA_SOURCE = (
    "fr24"  # 'fr24' = FlightRadar24, 'tar1090' = local tar1090, 'osn' = OpenSky Network
)
DEFAULT_TAR1090_URL = ""  # only used when data_source == 'tar1090'
DEFAULT_MAX_FLIGHT_LOOKUP = 5  # how many nearby flights to track at once
# How long one aircraft may stay in the rotation before it's dropped
# (aircraft circling overhead would otherwise never leave the screen).
# 0 disables the timeout.  Measured from first sighting; a return visit
# after leaving the monitored zone restarts the clock.
DEFAULT_MAX_FLIGHT_TRACK_MINUTES = 0
# Lookup cache durations - how long route/aircraft lookups are reused
# before providers are asked again.  Routes churn fast (turnarounds, GA
# missions, number reuse) so they're measured in HOURS; aircraft identity
# is stable for long periods so it's measured in DAYS.
DEFAULT_CACHE_ROUTE_HOURS = 2
DEFAULT_CACHE_AIRCRAFT_DAYS = 7
DEFAULT_CALLSIGN_FORMAT = (
    "icao"  # 'icao' = callsign, 'iata' = flight number (FR24 only)
)
DEFAULT_INFO_BAR_MODE = "callsign"  # 'callsign' = show callsign, 'airline' = show airline name, 'callsign_airline' = show both
# Short space between a callsign's letters and its number, e.g. "BAW 123"
# - a display option for the info bar, off by default.
DEFAULT_CALLSIGN_SPACE = False
# Colloquial airline names in the info bar: drop a trailing
# "Airlines"/"Air Lines"/"Air" ("Sun Country Airlines" -> "Sun Country"),
# off by default.
DEFAULT_ABBREVIATE_AIRLINE_NAME = False
DEFAULT_OSN_CLIENT_ID = ""  # legacy OpenSky Network OAuth2 client ID
DEFAULT_OSN_CLIENT_SECRET = ""  # legacy OpenSky Network OAuth2 client secret
DEFAULT_AERODATABOX_API_KEY = (
    ""  # legacy AeroDataBox RapidAPI key (optional route lookup provider)
)

# Lookup providers
#
# Flight providers answer "which aircraft are overhead right now"; route
# providers resolve origin/destination/aircraft metadata.  Each list entry
# is {"provider": id, "enabled": bool}; the per-provider settings live in
# the nested "providers" subtree keyed by provider id.

# Route providers include the FR24 live-feed capability last: it fills
# whatever the dedicated route databases don't know, using the aircraft's
# live position.  AeroDataBox is enabled by default once its legacy
# api-key migrates in.
DEFAULT_ROUTE_PROVIDERS: list[dict[str, Any]] = [
    {"provider": "hexdb", "enabled": True},
    {"provider": "adsbdb", "enabled": True},
    {"provider": "adsbim", "enabled": True},
    {"provider": "fr24", "enabled": True},
    {"provider": "aerodatabox", "enabled": False},
    {"provider": "airlabs", "enabled": False},
    {"provider": "flightaware", "enabled": False},
    {"provider": "fr24api", "enabled": False},
    {"provider": "flyitalyadsb", "enabled": False},
]

# Satellite tracking
DEFAULT_SATELLITE_TRACKING_ENABLED = True
DEFAULT_SATELLITE_NORAD_IDS = [25544]  # ISS (ZARYA) = 25544; celestrak.org for others
DEFAULT_SATELLITE_MIN_ELEVATION = 20  # degrees - passes peaking below this are ignored
DEFAULT_SATELLITE_MAX_COUNT = 5  # max simultaneous satellites to plot
DEFAULT_SATELLITE_TIMEOUT_ENABLED = False  # cap how long the scene is shown per pass
DEFAULT_SATELLITE_TIMEOUT_SECONDS = (
    30  # seconds from AOS before the scene yields to lower-priority scenes
)

# Logging
DEFAULT_LOG_LEVEL = "INFO"  # DEBUG / INFO / WARNING / ERROR / CRITICAL
DEFAULT_LOG_BUFFER_SIZE = 200  # records the in-memory /logs ring buffer keeps
DEFAULT_PROVIDER_USAGE_LOGGING = True  # tally provider lookups into usage.sqlite3
DEFAULT_API_LIMIT_MODE = (
    "none"  # per-provider API call limiting: none / daily / monthly
)

# Boot
#
# When True the start-up connectivity tests (data source / TLE / routing
# checks rendered before the splash screen) are skipped.  Set by running
# with the ``--disable-tests`` flag - it is persisted here so the choice
# survives reboots and web-driven restarts.
DEFAULT_STARTUP_TESTS_DISABLED = False

DEFAULTS: dict[str, Any] = {
    # Location / flight zone
    "flight_location_mode": DEFAULT_FLIGHT_LOCATION_MODE,
    "flight_lat": DEFAULT_FLIGHT_LAT,
    "flight_lng": DEFAULT_FLIGHT_LNG,
    "flight_radius": DEFAULT_FLIGHT_RADIUS,
    "flight_min_altitude": DEFAULT_FLIGHT_MIN_ALTITUDE,
    "flight_max_altitude": DEFAULT_FLIGHT_MAX_ALTITUDE,
    "flight_body_types": DEFAULT_FLIGHT_BODY_TYPES,
    # Advanced mode: bounding-box corners
    "flight_zone_tl_y": DEFAULT_FLIGHT_ZONE_TL_Y,
    "flight_zone_tl_x": DEFAULT_FLIGHT_ZONE_TL_X,
    "flight_zone_br_y": DEFAULT_FLIGHT_ZONE_BR_Y,
    "flight_zone_br_x": DEFAULT_FLIGHT_ZONE_BR_X,
    # Advanced mode: observer position
    "flight_observer_lat": DEFAULT_FLIGHT_OBSERVER_LAT,
    "flight_observer_lng": DEFAULT_FLIGHT_OBSERVER_LNG,
    # Airport display
    "airport_display_style": DEFAULT_AIRPORT_DISPLAY_STYLE,
    "airport_code_format": DEFAULT_AIRPORT_CODE_FORMAT,
    "home_airport_code": DEFAULT_HOME_AIRPORT_CODE,
    "journey_blank_filler": DEFAULT_JOURNEY_BLANK_FILLER,
    "show_airline_icon": DEFAULT_SHOW_AIRLINE_ICON,
    "airport_lookup_full": DEFAULT_AIRPORT_LOOKUP_FULL,
    # Plane info row
    "details": DEFAULT_DETAILS,
    "details_custom_template": DEFAULT_DETAILS_CUSTOM_TEMPLATE,
    "details_correct_casing": DEFAULT_DETAILS_CORRECT_CASING,
    "show_emergency_squawk": DEFAULT_SHOW_EMERGENCY_SQUAWK,
    # Weather
    "weatherapi_key": DEFAULT_WEATHERAPI_KEY,
    "weather_mode": DEFAULT_WEATHER_MODE,
    "rain_sensitivity": DEFAULT_RAIN_SENSITIVITY,
    "temperature_unit": DEFAULT_TEMPERATURE_UNIT,
    "speed_unit": DEFAULT_SPEED_UNIT,
    "height_unit": DEFAULT_HEIGHT_UNIT,
    "weather_refresh_minutes": DEFAULT_WEATHER_REFRESH_MINUTES,
    # Image upload API (see utilities/image_inbox.py)
    "image_api_key": DEFAULT_IMAGE_API_KEY,
    # Display
    "colour_theme": DEFAULT_COLOUR_THEME,
    "custom_colour_themes": DEFAULT_CUSTOM_COLOUR_THEMES,
    # Per-theme configuration (nested dict)
    "theme": DEFAULT_THEME,
    "brightness_mode": DEFAULT_BRIGHTNESS_MODE,
    "screen_brightness": DEFAULT_SCREEN_BRIGHTNESS,
    "screen_rotate": DEFAULT_SCREEN_ROTATE,
    "display_speed": DEFAULT_DISPLAY_SPEED,
    "display_scan_rate": DEFAULT_DISPLAY_SCAN_RATE,
    # Brightness schedule
    "screen_schedule_enabled": DEFAULT_SCREEN_SCHEDULE_ENABLED,
    "screen_schedule_auto": DEFAULT_SCREEN_SCHEDULE_AUTO,
    "screen_schedule_start": DEFAULT_SCREEN_SCHEDULE_START,
    "screen_schedule_end": DEFAULT_SCREEN_SCHEDULE_END,
    "screen_schedule_brightness": DEFAULT_SCREEN_SCHEDULE_BRIGHTNESS,
    "screen_schedule_advanced": DEFAULT_SCREEN_SCHEDULE_ADVANCED,
    # Clock / date
    "clock_24hr": DEFAULT_CLOCK_24HR,
    "date_format": DEFAULT_DATE_FORMAT,
    # Number formatting
    "number_separator": DEFAULT_NUMBER_SEPARATOR,
    # Idle screen theme
    "idle_screen_theme": DEFAULT_IDLE_SCREEN_THEME,
    # Web interface
    "web_interface_enabled": DEFAULT_WEB_INTERFACE_ENABLED,
    "web_port": DEFAULT_WEB_PORT,
    "web_password_hash": DEFAULT_WEB_PASSWORD_HASH,
    # Hardware
    "gpio_slowdown": DEFAULT_GPIO_SLOWDOWN,
    "hat_pwm_enabled": DEFAULT_HAT_PWM_ENABLED,
    "hardware_mapping": DEFAULT_HARDWARE_MAPPING,
    "panel_colour_order": DEFAULT_PANEL_COLOUR_ORDER,
    "loading_indicator": DEFAULT_LOADING_INDICATOR,
    "loading_led_gpio_pin": DEFAULT_LOADING_LED_GPIO_PIN,
    "gamma_correction": DEFAULT_GAMMA_CORRECTION,
    "image_gamma": DEFAULT_IMAGE_GAMMA,
    # Lookup providers - priority lists + per-provider settings subtree
    "flight_providers": [
        {"provider": "tar1090", "enabled": False},
        {"provider": "opensky", "enabled": False},
        {"provider": "adsbfi", "enabled": True},
        {"provider": "adsblol", "enabled": True},
        {"provider": "airplaneslive", "enabled": True},
        {"provider": "fr24", "enabled": True},
        {"provider": "fr24api", "enabled": False},
        {"provider": "flyitalyadsb", "enabled": False},
    ],
    "route_providers": [
        {"provider": "aerodatabox", "enabled": False},
        {"provider": "hexdb", "enabled": True},
        {"provider": "adsbim", "enabled": True},
        {"provider": "adsbdb", "enabled": True},
        {"provider": "fr24", "enabled": True},
        {"provider": "fr24api", "enabled": False},
        {"provider": "flyitalyadsb", "enabled": False},
    ],
    "providers": {
        "fr24": {},
        "opensky": {"client_id": "", "client_secret": ""},
        "tar1090": {"url": ""},
        "adsbfi": {},
        "adsblol": {"api_key": ""},
        "airplaneslive": {},
        "adsbim": {},
        "hexdb": {},
        "adsbdb": {},
        "aerodatabox": {"api_key": ""},
        "airlabs": {"api_key": ""},
        "flightaware": {"api_key": ""},
        "fr24api": {"api_key": ""},
        "flyitalyadsb": {"api_key": ""},
    },
    # Lookup cache durations (route in hours, aircraft in days)
    "cache_route_hours": DEFAULT_CACHE_ROUTE_HOURS,
    "cache_aircraft_days": DEFAULT_CACHE_AIRCRAFT_DAYS,
    "max_flight_lookup": DEFAULT_MAX_FLIGHT_LOOKUP,
    "max_flight_track_minutes": DEFAULT_MAX_FLIGHT_TRACK_MINUTES,
    "callsign_format": DEFAULT_CALLSIGN_FORMAT,
    "info_bar_mode": DEFAULT_INFO_BAR_MODE,
    "callsign_space": DEFAULT_CALLSIGN_SPACE,
    "abbreviate_airline_name": DEFAULT_ABBREVIATE_AIRLINE_NAME,
    # Satellite tracking
    "satellite_tracking_enabled": DEFAULT_SATELLITE_TRACKING_ENABLED,
    "satellite_norad_ids": DEFAULT_SATELLITE_NORAD_IDS,
    "satellite_min_elevation": DEFAULT_SATELLITE_MIN_ELEVATION,
    "satellite_max_count": DEFAULT_SATELLITE_MAX_COUNT,
    "satellite_timeout_enabled": DEFAULT_SATELLITE_TIMEOUT_ENABLED,
    "satellite_timeout_seconds": DEFAULT_SATELLITE_TIMEOUT_SECONDS,
    # Logging
    "log_level": DEFAULT_LOG_LEVEL,
    "log_buffer_size": DEFAULT_LOG_BUFFER_SIZE,
    # Provider usage tally (see utilities/lookups/usage.py + /api)
    "provider_usage_logging": DEFAULT_PROVIDER_USAGE_LOGGING,
    # Boot: sticky state of the --disable-tests command-line flag
    "startup_tests_disabled": DEFAULT_STARTUP_TESTS_DISABLED,
    # Per-provider API call limiting (see utilities/lookups/ratelimit.py;
    # per-provider api_limiting_enabled / api_limit live in the provider
    # settings subtree via the shared rate_limit_fields() descriptors)
    "api_limit_mode": DEFAULT_API_LIMIT_MODE,
}


# ---------------------------------------------------------------------------
# Time / sunrise helpers - re-exported from utilities.sun_times
# so existing imports from setup.configuration still work.
# ---------------------------------------------------------------------------
from utilities.sun_times import (  # noqa: E402
    approx_sunrise_sunset,
    parse_time,
    time_in_window,
    time_to_mins,
)


def _next_backup_path(path: Path) -> Path:
    backup = path.with_suffix(path.suffix + ".bak")
    if not backup.exists():
        return backup

    for index in range(1, 100):
        candidate = path.with_name(f"{path.name}.bak.{index}")
        if not candidate.exists():
            return candidate

    raise FileExistsError(f"Unable to create backup for {path}")


def migrate_legacy_json(repo_path: Path, platform_path: Path) -> Path:
    platform_path.parent.mkdir(parents=True, exist_ok=True)
    repo_exists = repo_path.exists()
    platform_exists = platform_path.exists()

    if repo_exists and platform_exists:
        backup = _next_backup_path(repo_path)
        repo_path.rename(backup)
        return platform_path

    if repo_exists:
        shutil.copy2(repo_path, platform_path)
        backup = _next_backup_path(repo_path)
        repo_path.rename(backup)
        return platform_path

    return platform_path


# parse_time, time_in_window, and approx_sunrise_sunset are imported
# from utilities.sun_times at the top of this section.


def import_legacy(path: Path):
    """Import a config.py file as a module without it needing to be on sys.path."""
    spec = importlib.util.spec_from_file_location("legacy_config", str(path))
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
    except Exception as exc:
        print(
            f"[config] Warning: could not fully load legacy config.py: {exc}",
            file=sys.stderr,
        )
    return mod


def migrate_config(mod) -> dict[str, Any]:
    """Map legacy config.py variables onto the new JSON schema."""

    data: dict[str, Any] = copy.deepcopy(DEFAULTS)

    def get(name, default=None):
        return getattr(mod, name, default)

    # Location - prefer LOCATION_HOME [lat, lng, alt]; fall back to ZONE_HOME
    # bounding box centre if LOCATION_HOME is not present.
    location_home = get("LOCATION_HOME")
    if location_home and len(location_home) >= 2:
        data["flight_lat"] = float(location_home[0])
        data["flight_lng"] = float(location_home[1])
    else:
        zone = get("ZONE_HOME")
        if zone and all(k in zone for k in ("tl_y", "tl_x", "br_y", "br_x")):
            data["flight_lat"] = round(
                (float(zone["tl_y"]) + float(zone["br_y"])) / 2, 7
            )
            data["flight_lng"] = round(
                (float(zone["tl_x"]) + float(zone["br_x"])) / 2, 7
            )
            # Derive radius from the bounding box (km, using the larger half-width)
            lat_deg = abs(float(zone["tl_y"]) - float(zone["br_y"])) / 2
            lng_deg = abs(float(zone["tl_x"]) - float(zone["br_x"])) / 2
            lat_km = lat_deg * 111.0
            lng_km = lng_deg * 111.0 * math.cos(math.radians(data["flight_lat"]))
            data["flight_radius"] = round(max(lat_km, lng_km), 1)

    # Brightness: old scale 0-100 -> new scale 1-5
    brightness = get("BRIGHTNESS")
    if brightness is not None:
        data["screen_brightness"] = max(1, min(5, round(int(brightness) / 20)))

    # Min altitude: old value was in feet -> convert to metres
    min_alt = get("MIN_ALTITUDE")
    if min_alt is not None:
        data["flight_min_altitude"] = max(10.0, round(float(min_alt) * 0.3048, 1))

    # Units: old 'metric'/'imperial' -> per-unit settings.
    temp_units = get("TEMPERATURE_UNITS", "metric")
    is_imperial = str(temp_units).lower() == "imperial"
    data["temperature_unit"] = "f" if is_imperial else DEFAULT_TEMPERATURE_UNIT
    data["speed_unit"] = "mph" if is_imperial else DEFAULT_SPEED_UNIT
    data["height_unit"] = "ft" if is_imperial else DEFAULT_HEIGHT_UNIT

    # Migrate old RAINFALL_ENABLED -> weather_mode
    # (WEATHER_LOCATION / OPENWEATHER_API_KEY are dropped - weatherapi uses lat/lng)
    if get("RAINFALL_ENABLED"):
        data["weather_mode"] = 2
    elif get("WEATHER_LOCATION"):
        data["weather_mode"] = 1

    # Simple renames
    simple_map = {
        "GPIO_SLOWDOWN": "gpio_slowdown",
        "HAT_PWM_ENABLED": "hat_pwm_enabled",
        "JOURNEY_BLANK_FILLER": "journey_blank_filler",
        "TAR1090_URL": "tar1090_url",
    }
    for old, new in simple_map.items():
        val = get(old)
        if val is not None:
            data[new] = val

    # Derive the adapter gpio mapping from the legacy HAT_PWM_ENABLED
    # bool (newer configs store the hardware_mapping string directly,
    # the DEFAULTS default alone cannot represent Convenience here).
    data["hardware_mapping"] = (
        "adafruit-hat-pwm"
        if data.get("hat_pwm_enabled", DEFAULT_HAT_PWM_ENABLED)
        else "adafruit-hat"
    )

    # Loading indicator: migrate legacy LOADING_LED_ENABLED bool -> string mode
    if get("LOADING_LED_ENABLED"):
        data["loading_indicator"] = "gpio"
        pin = get("LOADING_LED_GPIO_PIN")
        if pin is not None:
            data["loading_led_gpio_pin"] = pin

    # If a tar1090 URL was configured, switch data_source to tar1090
    if get("TAR1090_URL"):
        data["data_source"] = "tar1090"

    # JOURNEY_CODE_SELECTED -> home_airport_code
    jcs = get("JOURNEY_CODE_SELECTED")
    if jcs:
        data["home_airport_code"] = str(jcs).strip().upper()[:6]

    print("[config] Migrated legacy config.py -> config.json", file=sys.stderr)
    return data


def _normalise_longitude(lng: float) -> float:
    """Wrap any longitude to the range [-180, 180).

    Fixes values > 180 or < -180 that could have been stored due to
    the Leaflet map allowing clicks on repeated world copies.
    """
    wrapped = ((lng + 180) % 360 + 360) % 360 - 180
    # Round to 10 decimal places to avoid floating-point noise causing
    # spurious "changed" detections on values that were already in range.
    return round(wrapped, 10)


def _normalise_longitudes(data: dict[str, Any]) -> bool:
    """Normalise all longitude fields in the config dict in-place.

    Returns True if any values were changed.
    """
    lng_keys = [
        "flight_lng",
        "flight_observer_lng",
        "flight_zone_tl_x",
        "flight_zone_br_x",
    ]
    changed = False
    for key in lng_keys:
        if key not in data:
            continue
        try:
            original = float(data[key])
            wrapped = _normalise_longitude(original)
            if original != wrapped:
                data[key] = wrapped
                changed = True
        except (TypeError, ValueError):
            pass
    return changed

    changed = False
    for key in lng_keys:
        if key not in data:
            continue
        try:
            original = float(data[key])
            wrapped = _normalise_longitude(original)
            if original != wrapped:
                data[key] = wrapped
                changed = True
        except (TypeError, ValueError):
            pass
    return changed


def _parse_schedule_time(value: Any) -> time | None:
    """Parse an ``HH:MM`` string, returning None when it is not valid.

    Unlike :func:`utilities.sun_times.parse_time` this never raises and
    never falls back to a default - an invalid time means "drop the
    entry", not "use midnight".
    """
    try:
        return datetime.strptime(str(value).strip(), "%H:%M").time()
    except (ValueError, AttributeError, TypeError):
        return None


def _normalise_advanced_schedule(data: dict[str, Any]) -> bool:
    """Validate and normalise the advanced brightness schedule in-place.

    ``screen_schedule_advanced`` is an ordered list of
    ``{"time": "HH:MM", "brightness": 0-5}`` pairs.  Entries with an
    invalid time or out-of-range brightness are dropped, duplicate times
    keep the last occurrence, and the list is sorted ascending by time.

    Returns True if the stored list was changed.
    """
    raw = data.get("screen_schedule_advanced")
    if not isinstance(raw, list):
        if raw is None:
            return False
        data["screen_schedule_advanced"] = []
        return True

    cleaned: dict[int, dict[str, Any]] = {}
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        t = _parse_schedule_time(entry.get("time"))
        if t is None:
            continue
        try:
            brightness = max(0, min(5, int(entry.get("brightness", 0))))
        except (TypeError, ValueError):
            continue
        cleaned[time_to_mins(t)] = {
            "time": t.strftime("%H:%M"),
            "brightness": brightness,
        }

    ordered = [cleaned[m] for m in sorted(cleaned)]
    if ordered != raw:
        data["screen_schedule_advanced"] = ordered
        return True
    return False


# ---------------------------------------------------------------------------
# Provider-list migration + validation
# ---------------------------------------------------------------------------


def _complete_provider_lists(data: dict[str, Any]) -> None:
    """Add catalogue providers missing from the priority lists.

    Providers added by an upgrade don't exist in a saved priority list,
    which would hide them from the Lookup Priority UI forever.  Missing
    entries are appended disabled - the user enables what they want -
    while existing ordering and choices are untouched.  Fresh installs
    already seed complete lists via DEFAULTS.
    """
    from utilities.lookups.registry import PROVIDERS

    # The route list gates both the routes and aircraft chains, so
    # aircraft-capable providers belong in it too.
    for capability, key in (
        ("flights", "flight_providers"),
        ("routes", "route_providers"),
    ):
        entries = data.get(key)
        if not isinstance(entries, list):
            continue
        listed = {e.get("provider") for e in entries if isinstance(e, dict)}
        for spec in PROVIDERS.values():
            if spec.id not in listed and capability in spec.capabilities:
                entries.append({"provider": spec.id, "enabled": False})


def _migrate_provider_lists(data: dict[str, Any], loaded: dict[str, Any]) -> None:
    """Migrate legacy provider keys and validate the provider config.

    Runs on every load and is idempotent:

    1. One-time migration of the legacy single-source keys onto the new
       provider schema (only when ``flight_providers`` is absent from the
       loaded config) - see :func:`_migrate_legacy_source`.
    2. Normalisation of the persisted provider priority lists (unknown
       ids dropped, ``enabled`` coerced, duplicates removed).
    3. Per-provider settings validated against the provider descriptors
       (invalid values revert to defaults with a warning; schema defaults
       fill gaps).

    Modifies *data* in-place.
    """
    from utilities.lookups.registry import PROVIDERS

    if "flight_providers" not in loaded:
        _migrate_legacy_source(data, loaded)

    _validate_provider_lists(data)
    _complete_provider_lists(data)

    subtree = data.get("providers")
    if not isinstance(subtree, dict):
        subtree = {}
    for pid, spec in PROVIDERS.items():
        raw = subtree.get(pid)
        subtree[pid] = _validated_provider_settings(
            spec, raw if isinstance(raw, dict) else {}
        )
    data["providers"] = subtree


def _migrate_legacy_source(data: dict[str, Any], loaded: dict[str, Any]) -> None:
    """Map the legacy ``data_source`` config onto the provider schema.

    - ``data_source`` decides which flight providers start enabled: a
      configured tar1090 URL and OpenSky credentials are kept, and FR24
      (which needs no credentials) is always available.
    - ``tar1090_url``, ``osn_client_id``/``osn_client_secret`` and
      ``aerodatabox_api_key`` move into the per-provider settings subtree.

    The legacy keys are dropped once migrated.
    """
    data_source = str(loaded.get("data_source", DEFAULT_DATA_SOURCE)).lower()
    if data_source not in ("fr24", "tar1090", "osn"):
        data_source = DEFAULT_DATA_SOURCE

    tar1090_url = str(loaded.get("tar1090_url", "") or "").strip()
    osn_id = str(loaded.get("osn_client_id", "") or "").strip()
    osn_secret = str(loaded.get("osn_client_secret", "") or "").strip()
    aerodatabox_key = str(loaded.get("aerodatabox_api_key", "") or "").strip()

    flight_providers: list[dict[str, Any]] = []
    if tar1090_url:
        flight_providers.append({"provider": "tar1090", "enabled": True})
    if osn_id and osn_secret:
        flight_providers.append({"provider": "opensky", "enabled": True})
    # FR24 is always available (no credentials needed).
    flight_providers.append({"provider": "fr24", "enabled": True})

    route_providers = [dict(entry) for entry in DEFAULT_ROUTE_PROVIDERS]
    for entry in route_providers:
        if entry.get("provider") == "aerodatabox" and aerodatabox_key:
            entry["enabled"] = True

    data["flight_providers"] = flight_providers
    data["route_providers"] = route_providers

    providers_subtree = data.get("providers")
    if not isinstance(providers_subtree, dict):
        providers_subtree = {}
    if tar1090_url and not providers_subtree.get("tar1090", {}).get("url"):
        providers_subtree.setdefault("tar1090", {})["url"] = tar1090_url
    if (osn_id or osn_secret) and not providers_subtree.get("opensky", {}).get(
        "client_id"
    ):
        subtree = providers_subtree.setdefault("opensky", {})
        subtree["client_id"] = osn_id
        subtree["client_secret"] = osn_secret
    if aerodatabox_key and not providers_subtree.get("aerodatabox", {}).get("api_key"):
        providers_subtree.setdefault("aerodatabox", {})["api_key"] = aerodatabox_key
    data["providers"] = providers_subtree

    # Drop the obsolete legacy keys.
    for legacy_key in (
        "data_source",
        "tar1090_url",
        "osn_client_id",
        "osn_client_secret",
        "aerodatabox_api_key",
    ):
        data.pop(legacy_key, None)

    print(
        f"[config] Migrated legacy data_source={data_source} to provider "
        f"lists ({', '.join(e['provider'] for e in flight_providers)})",
        file=sys.stderr,
    )


def _validate_provider_lists(data: dict[str, Any]) -> None:
    """Normalise the persisted provider priority lists in-place."""
    from utilities.lookups.registry import normalise_provider_list

    for capability in ("flights", "routes"):
        key = f"{capability}_providers"
        clean, warnings = normalise_provider_list(data.get(key), capability)
        if clean != data.get(key) or warnings:
            data[key] = clean
            for warning in warnings:
                print(f"[config] {warning}", file=sys.stderr)


def _validated_provider_settings(spec, raw: dict[str, Any]) -> dict[str, Any]:
    """Validate one provider's settings against its descriptor."""
    from utilities.lookups.config import validate_provider_settings

    clean, warnings = validate_provider_settings(spec.config, raw)
    for warning in warnings:
        print(f"[config] {warning}", file=sys.stderr)
    return clean


class Config:
    """Singleton configuration object backed by config.json."""

    instance_cache: Config | None = None

    @classmethod
    def instance(cls) -> Config:
        if cls.instance_cache is None:
            cls.instance_cache = cls()
        return cls.instance_cache

    @classmethod
    def reload(cls) -> Config:
        """Discard the cached instance and reload from disk."""
        cls.instance_cache = None
        return cls.instance()

    def __init__(self):
        self.data_store: dict[str, Any] = {}
        # Cache for approx_sunrise_sunset, keyed by (date, lat, lng) so the
        # trig math only runs once per day or when the location changes.
        self._sun_cache: dict[tuple, tuple[time, time]] = {}
        self.load()

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def load(self):
        migrate_legacy_json(ROOT_PATH / "config.json", CONFIG_PATH)

        if CONFIG_PATH.exists():
            try:
                with open(CONFIG_PATH) as fh:
                    loaded = json.load(fh)
                # Merge over defaults so new keys always have a value.
                # Deep-copied: nested subtrees (providers, theme, the
                # provider lists) must never be shared with the
                # module-level DEFAULTS - the validation pass below
                # writes into them in place, which would otherwise
                # pollute DEFAULTS for the rest of the process.
                self.data_store = {**copy.deepcopy(DEFAULTS), **loaded}

                # Migrate legacy single-source data-source keys onto the
                # provider lists/schema, then validate provider settings.
                _migrate_provider_lists(self.data_store, loaded)

                # Migrate legacy flat "theme" (int 0-3 display colour) to
                # "colour_theme", and reset "theme" to the new nested dict.
                if isinstance(self.data_store.get("theme"), int):
                    self.data_store["colour_theme"] = self.data_store.pop("theme")
                    self.data_store["theme"] = dict(DEFAULT_THEME)
                    self.save()

                # Migrate the legacy integer colour_theme (list index) to
                # the stable theme-id string; out-of-range falls back to
                # the default theme.
                if isinstance(self.data_store.get("colour_theme"), int):
                    self.data_store["colour_theme"] = _themes.theme_id_for_index(
                        self.data_store.get("colour_theme", 0)
                    )
                    self.save()

                # Migrate the legacy single "units" ("m"/"i") setting into
                # the per-unit settings when the new keys are absent.
                if (
                    "temperature_unit" not in loaded
                    or "speed_unit" not in loaded
                    or "height_unit" not in loaded
                ):
                    legacy = str(loaded.get("units", "m")).lower()
                    if legacy == "i":
                        self.data_store.setdefault("temperature_unit", "f")
                        self.data_store.setdefault("speed_unit", "mph")
                        self.data_store.setdefault("height_unit", "ft")
                    else:
                        self.data_store.setdefault(
                            "temperature_unit", DEFAULT_TEMPERATURE_UNIT
                        )
                        self.data_store.setdefault("speed_unit", DEFAULT_SPEED_UNIT)
                        self.data_store.setdefault("height_unit", DEFAULT_HEIGHT_UNIT)
                    self.save()

                # Migrate the legacy hat_pwm_enabled bool to the explicit
                # hardware_mapping string so upgraded installs keep the
                # adapter they were configured with.  Derive directly from
                # the stored bool - the DEFAULTS merge above always
                # supplies a hardware_mapping default, so the property
                # alone can't tell "absent" from "never configured".
                if "hardware_mapping" not in loaded:
                    legacy = self.data_store.get(
                        "hat_pwm_enabled", DEFAULT_HAT_PWM_ENABLED
                    )
                    self.data_store["hardware_mapping"] = (
                        "adafruit-hat-pwm" if legacy else "adafruit-hat"
                    )
                    self.save()

                # Drop the obsolete legacy "units" key if present.
                if "units" in self.data_store:
                    del self.data_store["units"]
                    self.save()

                # Normalise any longitudes outside [-180, 180) that were
                # stored due to the Leaflet multi-Earth click bug.
                if _normalise_longitudes(self.data_store):
                    self.save()

                # Validate/normalise the advanced brightness schedule.
                if _normalise_advanced_schedule(self.data_store):
                    self.save()

                return
            except Exception as exc:
                print(f"[config] Failed to read config.json: {exc}", file=sys.stderr)

        if LEGACY_PATH.exists():
            mod = import_legacy(LEGACY_PATH)
            self.data_store = migrate_config(mod)
            _normalise_longitudes(self.data_store)
            _normalise_advanced_schedule(self.data_store)
            _migrate_provider_lists(self.data_store, self.data_store)
            self.save()
            return

        # Fresh install - write defaults
        self.data_store = copy.deepcopy(DEFAULTS)
        _migrate_provider_lists(self.data_store, {})
        self.save()

    def save(self):
        try:
            tmp_path = CONFIG_PATH.with_suffix(CONFIG_PATH.suffix + ".tmp")
            with open(tmp_path, "w") as fh:
                json.dump(self.data_store, fh, indent=2)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_path, CONFIG_PATH)
        except Exception as exc:
            print(f"[config] Failed to write config.json: {exc}", file=sys.stderr)

    @property
    def is_configured(self) -> bool:
        """False when the device has never been set up (no config.json existed)."""
        return CONFIG_PATH.exists()

    # ------------------------------------------------------------------
    # Raw access
    # ------------------------------------------------------------------

    def get(self, key: str, default=None):
        return self.data_store.get(key, default)

    def set(self, key: str, value):
        self.data_store[key] = value

    def update(self, data: dict):
        self.data_store.update(data)

    def as_dict(self) -> dict:
        return dict(self.data_store)

    # ------------------------------------------------------------------
    # Typed properties
    # ------------------------------------------------------------------

    @property
    def flight_location_mode(self) -> str:
        val = str(
            self.data_store.get("flight_location_mode", DEFAULT_FLIGHT_LOCATION_MODE)
        ).lower()
        return val if val in ("simple", "advanced") else DEFAULT_FLIGHT_LOCATION_MODE

    @property
    def flight_lat(self) -> float:
        return float(self.data_store.get("flight_lat", DEFAULT_FLIGHT_LAT))

    @property
    def flight_lng(self) -> float:
        return float(self.data_store.get("flight_lng", DEFAULT_FLIGHT_LNG))

    @property
    def flight_radius(self) -> float:
        return float(self.data_store.get("flight_radius", DEFAULT_FLIGHT_RADIUS))

    @property
    def flight_min_altitude(self) -> float:
        return float(
            self.data_store.get("flight_min_altitude", DEFAULT_FLIGHT_MIN_ALTITUDE)
        )

    @property
    def flight_max_altitude(self) -> float:
        return float(
            self.data_store.get("flight_max_altitude", DEFAULT_FLIGHT_MAX_ALTITUDE)
        )

    @property
    def flight_body_types(self) -> str:
        """Allowed aircraft body classes - canonical subset of "wnrtbghmu".

        Sanitised through utilities.aircraft_types.canonicalise so corrupt or
        hand-edited values cannot smuggle in unknown tokens.  An empty string
        is a deliberate "show nothing"; only a missing key (and non-empty
        garbage) resolves to the all-on default.
        """
        return _canonicalise(
            str(self.data_store.get("flight_body_types", DEFAULT_FLIGHT_BODY_TYPES)),
        )

    # -- Advanced mode: bounding-box corners -----------------------------

    @property
    def flight_zone_tl_y(self) -> float:
        return float(self.data_store.get("flight_zone_tl_y", DEFAULT_FLIGHT_ZONE_TL_Y))

    @property
    def flight_zone_tl_x(self) -> float:
        return float(self.data_store.get("flight_zone_tl_x", DEFAULT_FLIGHT_ZONE_TL_X))

    @property
    def flight_zone_br_y(self) -> float:
        return float(self.data_store.get("flight_zone_br_y", DEFAULT_FLIGHT_ZONE_BR_Y))

    @property
    def flight_zone_br_x(self) -> float:
        return float(self.data_store.get("flight_zone_br_x", DEFAULT_FLIGHT_ZONE_BR_X))

    # -- Advanced mode: observer position -------------------------------

    @property
    def flight_observer_lat(self) -> float:
        return float(
            self.data_store.get("flight_observer_lat", DEFAULT_FLIGHT_OBSERVER_LAT)
        )

    @property
    def flight_observer_lng(self) -> float:
        return float(
            self.data_store.get("flight_observer_lng", DEFAULT_FLIGHT_OBSERVER_LNG)
        )

    @property
    def airport_display_style(self) -> int:
        try:
            return max(
                0,
                min(
                    4,
                    int(
                        self.data_store.get(
                            "airport_display_style", DEFAULT_AIRPORT_DISPLAY_STYLE
                        )
                    ),
                ),
            )
        except (TypeError, ValueError):
            return DEFAULT_AIRPORT_DISPLAY_STYLE

    @property
    def airport_code_format(self) -> str:
        """Which code family the journey labels render: 'iata' or 'icao'."""
        val = (
            str(self.data_store.get("airport_code_format", DEFAULT_AIRPORT_CODE_FORMAT))
            .strip()
            .lower()
        )
        return val if val in ("icao", "iata") else DEFAULT_AIRPORT_CODE_FORMAT

    @property
    def home_airport_code(self) -> str:
        return str(
            self.data_store.get("home_airport_code", DEFAULT_HOME_AIRPORT_CODE)
        ).upper()

    @property
    def journey_blank_filler(self) -> str:
        return str(
            self.data_store.get("journey_blank_filler", DEFAULT_JOURNEY_BLANK_FILLER)
        )

    @property
    def show_airline_icon(self) -> bool:
        return bool(self.data_store.get("show_airline_icon", DEFAULT_SHOW_AIRLINE_ICON))

    @property
    def airport_lookup_full(self) -> bool:
        """Use airports-full.json (IATA + FAA local codes) when True."""
        return bool(
            self.data_store.get("airport_lookup_full", DEFAULT_AIRPORT_LOOKUP_FULL)
        )

    @property
    def details(self) -> int:
        """0 = plane make/model, 1 = telemetry, 2 = custom template."""
        return int(self.data_store.get("details", DEFAULT_DETAILS))

    @property
    def details_custom_template(self) -> str:
        return str(
            self.data_store.get(
                "details_custom_template", DEFAULT_DETAILS_CUSTOM_TEMPLATE
            )
        )

    @property
    def details_correct_casing(self) -> bool:
        """Show the plane make/model in mixed case, from the type table."""
        return bool(
            self.data_store.get(
                "details_correct_casing", DEFAULT_DETAILS_CORRECT_CASING
            )
        )

    @property
    def show_emergency_squawk(self) -> bool:
        """Pin a 7500/7600/7700 squawk to the left of the details scroller."""
        return bool(
            self.data_store.get("show_emergency_squawk", DEFAULT_SHOW_EMERGENCY_SQUAWK)
        )

    @property
    def weatherapi_key(self) -> str:
        return str(self.data_store.get("weatherapi_key", DEFAULT_WEATHERAPI_KEY))

    @property
    def image_api_key(self) -> str:
        """Plaintext image upload API key ('' = image upload disabled)."""
        return str(self.data_store.get("image_api_key", DEFAULT_IMAGE_API_KEY))

    @property
    def weather_mode(self) -> int:
        """0 = off, 1 = temperature only, 2 = temperature + rainfall graph."""
        return max(
            0, min(2, int(self.data_store.get("weather_mode", DEFAULT_WEATHER_MODE)))
        )

    @property
    def rain_sensitivity(self) -> int:
        """Graph full-scale mm/hr: 0 = 1mm (dry), 1 = 3mm (moderate), 2 = 9mm (wet)."""
        return max(
            0,
            min(
                2,
                int(self.data_store.get("rain_sensitivity", DEFAULT_RAIN_SENSITIVITY)),
            ),
        )

    @property
    def temperature_unit(self) -> str:
        """'c' = Celsius, 'f' = Fahrenheit, 'k' = Kelvin."""
        val = str(
            self.data_store.get("temperature_unit", DEFAULT_TEMPERATURE_UNIT)
        ).lower()
        return val if val in ("c", "f", "k") else DEFAULT_TEMPERATURE_UNIT

    @property
    def speed_unit(self) -> str:
        """'kmh' = km/h, 'mph' = miles/h, 'kts' = knots."""
        val = str(self.data_store.get("speed_unit", DEFAULT_SPEED_UNIT)).lower()
        return val if val in ("kmh", "mph", "kts") else DEFAULT_SPEED_UNIT

    @property
    def height_unit(self) -> str:
        """'m' = metres, 'ft' = feet."""
        val = str(self.data_store.get("height_unit", DEFAULT_HEIGHT_UNIT)).lower()
        return val if val in ("m", "ft") else DEFAULT_HEIGHT_UNIT

    @property
    def weather_refresh_minutes(self) -> int:
        """How often (minutes) to re-fetch weather data. Clamped 1-120."""
        try:
            return max(
                1,
                min(
                    120,
                    int(
                        self.data_store.get(
                            "weather_refresh_minutes",
                            DEFAULT_WEATHER_REFRESH_MINUTES,
                        )
                    ),
                ),
            )
        except (TypeError, ValueError):
            return DEFAULT_WEATHER_REFRESH_MINUTES

    @property
    def weather_refresh_seconds(self) -> int:
        """Convenience accessor: refresh interval in seconds for the thread loop."""
        return self.weather_refresh_minutes * 60

    @property
    def colour_theme(self) -> str:
        """Theme id: 'default', 'monochrome', 'pastel', 'classic' or 'custom'."""
        val = self.data_store.get("colour_theme", DEFAULT_COLOUR_THEME)
        return val if val in _themes.COLOUR_THEME_IDS else DEFAULT_COLOUR_THEME

    @property
    def custom_colour_themes(self) -> dict:
        """Custom colour themes subtree, merged over the defaults so the
        shipped "custom" theme always has a full colour map.  Additional
        theme ids and unknown colour keys are preserved for forward
        compatibility; only shape is enforced here."""
        stored = self.data_store.get("custom_colour_themes", {})
        if not isinstance(stored, dict):
            stored = {}
        merged = copy.deepcopy(DEFAULT_CUSTOM_COLOUR_THEMES)
        for theme_id, entry in stored.items():
            if not isinstance(theme_id, str) or not isinstance(entry, dict):
                continue
            theme_entry = merged.setdefault(
                theme_id, {"title": str(theme_id).title(), "colours": {}}
            )
            title = entry.get("title")
            if isinstance(title, str) and title:
                theme_entry["title"] = title
            colours = entry.get("colours")
            if isinstance(colours, dict):
                # Unknown colour keys are kept too (future theme keys);
                # rendering validates values (setup/themes.build_custom_theme).
                theme_entry["colours"].update(
                    {
                        key: value
                        for key, value in colours.items()
                        if isinstance(key, str) and isinstance(value, str)
                    }
                )
        return merged

    @property
    def theme_forecast(self) -> dict:
        """Forecast theme settings, merged over defaults so new sub-keys always have a value."""
        val = self.data_store.get("theme", {})
        if not isinstance(val, dict):
            val = {}
        forecast = val.get("forecast", {})
        if not isinstance(forecast, dict):
            forecast = {}
        merged = {**DEFAULT_THEME_FORECAST, **forecast}
        if merged.get("duration") not in ("3hour", "12hour", "3day"):
            merged["duration"] = DEFAULT_FORECAST_DURATION
        return merged

    @property
    def theme_conditions(self) -> dict:
        """Conditions theme settings, merged over defaults so new sub-keys always have a value."""
        val = self.data_store.get("theme", {})
        if not isinstance(val, dict):
            val = {}
        conditions = val.get("conditions", {})
        if not isinstance(conditions, dict):
            conditions = {}
        merged = {**DEFAULT_THEME_CONDITIONS, **conditions}
        merged["disable_description_scroll"] = bool(
            merged.get("disable_description_scroll", False)
        )
        if merged.get("wind_arrow_mode") not in ("from", "to"):
            merged["wind_arrow_mode"] = DEFAULT_WIND_ARROW_MODE
        return merged

    @property
    def brightness_mode(self) -> str:
        val = str(
            self.data_store.get("brightness_mode", DEFAULT_BRIGHTNESS_MODE)
        ).lower()
        return val if val in ("simple", "advanced") else DEFAULT_BRIGHTNESS_MODE

    @property
    def screen_brightness(self) -> int:
        return max(
            1,
            min(
                5,
                int(
                    self.data_store.get("screen_brightness", DEFAULT_SCREEN_BRIGHTNESS)
                ),
            ),
        )

    @property
    def brightness_percent(self) -> int:
        """Map 1-5 brightness setting to 0-100 percent for rgbmatrix."""
        return BRIGHTNESS_LEVEL_PERCENT.get(self.screen_brightness, 60)

    @property
    def panel_colour_order(self) -> str:
        """Panel LED wiring order - a permutation of "RGB".

        Any invalid stored value falls back to the default rather than
        raising, so a corrupted config can never stop the panel starting.
        """
        order = str(
            self.data_store.get("panel_colour_order", DEFAULT_PANEL_COLOUR_ORDER)
        ).upper()
        if sorted(order) != ["B", "G", "R"]:
            return DEFAULT_PANEL_COLOUR_ORDER
        return order

    @property
    def gamma_correction(self) -> bool:
        """Gamma-correct raster images for the matrix (see image_gamma)."""
        return bool(self.data_store.get("gamma_correction", DEFAULT_GAMMA_CORRECTION))

    @property
    def image_gamma(self) -> float:
        """Gamma exponent applied to loaded images, clamped to 0.1-3.0."""
        gamma = float(self.data_store.get("image_gamma", DEFAULT_IMAGE_GAMMA))
        return max(0.1, min(3.0, gamma))

    @property
    def screen_rotate(self) -> bool:
        return bool(self.data_store.get("screen_rotate", DEFAULT_SCREEN_ROTATE))

    @property
    def display_speed(self) -> str:
        val = str(self.data_store.get("display_speed", DEFAULT_DISPLAY_SPEED)).lower()
        return val if val in ("default", "slower", "faster") else DEFAULT_DISPLAY_SPEED

    @property
    def display_scan_rate(self) -> int:
        val = int(self.data_store.get("display_scan_rate", DEFAULT_DISPLAY_SCAN_RATE))
        return val if val in (16, 32) else DEFAULT_DISPLAY_SCAN_RATE

    @property
    def display_speed_factor(self) -> float:
        return {"default": 1.0, "slower": 2.0, "faster": 0.75}.get(
            self.display_speed, 1.0
        )

    @property
    def screen_schedule_enabled(self) -> bool:
        return bool(
            self.data_store.get(
                "screen_schedule_enabled", DEFAULT_SCREEN_SCHEDULE_ENABLED
            )
        )

    @property
    def screen_schedule_auto(self) -> bool:
        return bool(
            self.data_store.get("screen_schedule_auto", DEFAULT_SCREEN_SCHEDULE_AUTO)
        )

    @property
    def screen_schedule_start(self) -> time:
        return parse_time(
            self.data_store.get("screen_schedule_start", DEFAULT_SCREEN_SCHEDULE_START)
        )

    @property
    def screen_schedule_end(self) -> time:
        return parse_time(
            self.data_store.get("screen_schedule_end", DEFAULT_SCREEN_SCHEDULE_END)
        )

    @property
    def screen_schedule_brightness(self) -> int:
        return max(
            0,
            min(
                5,
                int(
                    self.data_store.get(
                        "screen_schedule_brightness", DEFAULT_SCREEN_SCHEDULE_BRIGHTNESS
                    )
                ),
            ),
        )

    @property
    def screen_schedule_advanced(self) -> list[dict[str, Any]]:
        """Advanced brightness schedule: ordered {"time", "brightness"} pairs.

        Each entry holds until the next; the last holds overnight until
        the first.  Invalid entries are dropped, duplicate times keep the
        last occurrence, and the list is sorted ascending by time.
        """
        raw = self.data_store.get(
            "screen_schedule_advanced", DEFAULT_SCREEN_SCHEDULE_ADVANCED
        )
        if not isinstance(raw, list):
            return []

        cleaned: dict[int, dict[str, Any]] = {}
        for entry in raw:
            if not isinstance(entry, dict):
                continue
            t = _parse_schedule_time(entry.get("time"))
            if t is None:
                continue
            try:
                brightness = max(0, min(5, int(entry.get("brightness", 0))))
            except (TypeError, ValueError):
                continue
            cleaned[time_to_mins(t)] = {
                "time": t.strftime("%H:%M"),
                "brightness": brightness,
            }
        return [cleaned[m] for m in sorted(cleaned)]

    @property
    def schedule_brightness_percent(self) -> int:
        """Map 0-5 schedule brightness to 0-100 percent (0 = screen off)."""
        return BRIGHTNESS_LEVEL_PERCENT.get(self.screen_schedule_brightness, 60)

    def advanced_brightness_percent_at(self, now: time | None = None) -> int | None:
        """Panel percent for the advanced schedule entry active at *now*.

        An entry applies from its time until the next entry's time
        (start-inclusive, end-exclusive); the last entry holds overnight
        until the first.  Returns None when the schedule has no entries.
        """
        entries = self.screen_schedule_advanced
        if not entries:
            return None
        if now is None:
            now = datetime.now().time()
        now_mins = time_to_mins(now)
        active = entries[-1]
        for entry in entries:
            if time_to_mins(_parse_schedule_time(entry["time"])) <= now_mins:
                active = entry
            else:
                break
        return BRIGHTNESS_LEVEL_PERCENT.get(active["brightness"], 60)

    def active_advanced_entry(self, now: time | None = None) -> dict[str, Any] | None:
        """The advanced schedule entry active at *now*, or None.

        Same lookup as :meth:`advanced_brightness_percent_at` but returns
        the raw entry (for display in the web UI).
        """
        entries = self.screen_schedule_advanced
        if not entries:
            return None
        if now is None:
            now = datetime.now().time()
        now_mins = time_to_mins(now)
        active = entries[-1]
        for entry in entries:
            if time_to_mins(_parse_schedule_time(entry["time"])) <= now_mins:
                active = entry
            else:
                break
        return dict(active)

    def is_in_brightness_schedule(self) -> bool:
        """True if the current time falls within the configured brightness schedule."""
        start, end = self.brightness_schedule_window
        return self.screen_schedule_enabled and time_in_window(start, end)

    def is_in_device_standby(self) -> bool:
        if self.brightness_mode == "advanced":
            # Advanced schedule: standby when the active entry is 0.  An
            # empty schedule means "no schedule" rather than standby.
            return self.advanced_brightness_percent_at() == 0

        if not self.screen_schedule_enabled:
            return False

        in_brightness_schedule = self.is_in_brightness_schedule()
        scheduled_0_brightness = self.schedule_brightness_percent == 0
        return in_brightness_schedule and scheduled_0_brightness

    @property
    def brightness_schedule_window(self) -> tuple[time, time]:
        """Return the (start, end) times for the active brightness schedule.

        The schedule dims the screen at night, so the window runs from the
        dim-start time to the brighten time.  In auto mode that is
        (sunset, sunrise); in manual mode it is the user-configured times.
        """
        if self.screen_schedule_auto:
            lat = round(self.observer_lat, 4)
            lng = round(self.observer_lng, 4)
            today = datetime.now().date()
            key = (today, lat, lng)
            cached = self._sun_cache.get(key)
            if cached is None:
                sunrise, sunset = approx_sunrise_sunset(lat, lng)
                cached = (sunset, sunrise)
                self._sun_cache[key] = cached
            return cached
        return self.screen_schedule_start, self.screen_schedule_end

    @property
    def clock_24hr(self) -> bool:
        return bool(self.data_store.get("clock_24hr", DEFAULT_CLOCK_24HR))

    @property
    def date_format(self) -> int:
        return int(self.data_store.get("date_format", DEFAULT_DATE_FORMAT))

    @property
    def number_separator(self) -> str:
        """'none' = no separator, 'comma' = thousands comma, 'period' = thousands period."""
        val = str(
            self.data_store.get("number_separator", DEFAULT_NUMBER_SEPARATOR)
        ).lower()
        return val if val in ("none", "comma", "period") else DEFAULT_NUMBER_SEPARATOR

    @property
    def idle_screen_theme(self) -> str:
        """Idle screen theme name: 'classic', 'forecast', 'conditions'."""
        val = str(
            self.data_store.get("idle_screen_theme", DEFAULT_IDLE_SCREEN_THEME)
        ).lower()
        return (
            val
            if val in ("classic", "forecast", "conditions")
            else DEFAULT_IDLE_SCREEN_THEME
        )

    @property
    def web_interface_enabled(self) -> bool:
        return bool(
            self.data_store.get("web_interface_enabled", DEFAULT_WEB_INTERFACE_ENABLED)
        )

    @property
    def web_port(self) -> int:
        try:
            return max(
                1024,
                min(65535, int(self.data_store.get("web_port", DEFAULT_WEB_PORT))),
            )
        except (TypeError, ValueError):
            return DEFAULT_WEB_PORT

    @property
    def web_password_hash(self) -> str:
        """SHA-256 hex digest of the web UI password.
        If not set, returns the hash of the default password 'flighttracker'."""
        import hashlib

        stored = str(
            self.data_store.get("web_password_hash", DEFAULT_WEB_PASSWORD_HASH)
        )
        if stored:
            return stored
        return hashlib.sha256(DEFAULT_PASSWORD).hexdigest()

    @property
    def gpio_slowdown(self) -> int:
        return int(self.data_store.get("gpio_slowdown", DEFAULT_GPIO_SLOWDOWN))

    @property
    def hat_pwm_enabled(self) -> bool:
        """Legacy Adafruit PWM setting, kept so old config values survive.

        Ignored at runtime once ``hardware_mapping`` is present; the web
        interface still accepts the legacy form field so pre-upgrade
        clients keep working.
        """
        return bool(self.data_store.get("hat_pwm_enabled", DEFAULT_HAT_PWM_ENABLED))

    @property
    def hardware_mapping(self) -> str:
        """HUB75 gpio mapping hzeller's rgbmatrix drives the panel with.

        One of "adafruit-hat-pwm" (Adafruit Quality), "adafruit-hat"
        (Adafruit Convenience) or "regular" (library default pinout, e.g.
        the Seengreat adapter).  When the key is absent - pre-upgrade
        installs and legacy config.py migrations - it is derived from the
        former hat_pwm_enabled bool so nobody's adapter changes.  Any
        invalid stored value falls back to the default rather than
        raising, so a corrupted config can never stop the panel starting.
        """
        val = str(self.data_store.get("hardware_mapping", "")).lower()
        if not val:
            legacy = self.data_store.get("hat_pwm_enabled", DEFAULT_HAT_PWM_ENABLED)
            return "adafruit-hat-pwm" if legacy else "adafruit-hat"
        if val in ("adafruit-hat-pwm", "adafruit-hat", "regular"):
            return val
        return DEFAULT_HARDWARE_MAPPING

    @property
    def loading_indicator(self) -> str:
        """Loading indicator mode: 'none', 'pixel', or 'gpio'."""
        val = str(
            self.data_store.get("loading_indicator", DEFAULT_LOADING_INDICATOR)
        ).lower()
        return val if val in ("none", "pixel", "gpio") else DEFAULT_LOADING_INDICATOR

    @property
    def loading_led_gpio_pin(self) -> int:
        return int(
            self.data_store.get("loading_led_gpio_pin", DEFAULT_LOADING_LED_GPIO_PIN)
        )

    # ------------------------------------------------------------------
    # Lookup providers
    # ------------------------------------------------------------------

    @property
    def flight_providers(self) -> list[dict[str, Any]]:
        """Enabled-first-ordered flight provider priority list.

        Entries are ``{"provider": id, "enabled": bool}`` in user-chosen
        priority order.  Already normalised at load time.
        """
        return list(self.data_store.get("flight_providers", []))

    @property
    def route_providers(self) -> list[dict[str, Any]]:
        """Route/aircraft provider priority list (same shape as flight_providers)."""
        return list(self.data_store.get("route_providers", []))

    @property
    def providers_subtree(self) -> dict[str, dict[str, Any]]:
        return dict(self.data_store.get("providers", {}))

    def provider_settings(self, provider_id: str) -> dict[str, Any]:
        """Validated settings for *provider_id* (already merged with defaults)."""
        return dict(self.providers_subtree.get(provider_id, {}))

    def set_provider_settings(self, provider_id: str, settings: dict[str, Any]) -> None:
        """Persist *settings* for *provider_id* after descriptor validation."""
        from utilities.lookups.config import validate_provider_settings
        from utilities.lookups.registry import provider_spec

        spec = provider_spec(provider_id)
        if spec is None:
            raise KeyError(f"unknown provider {provider_id!r}")
        clean, warnings = validate_provider_settings(spec.config, settings)
        for w in warnings:
            print(f"[config] {w}", file=sys.stderr)
        subtree = self.providers_subtree
        subtree[provider_id] = clean
        self.data_store["providers"] = subtree

    def set_provider_order(self, capability: str, order: list[dict[str, Any]]) -> None:
        """Persist a new priority list for *capability* ("flights" or "routes")."""
        from utilities.lookups.registry import normalise_provider_list

        key = f"{capability}_providers"
        clean, warnings = normalise_provider_list(order, capability)
        if warnings:
            for w in warnings:
                print(f"[config] {w}", file=sys.stderr)
        self.data_store[key] = clean

    def provider_settings_view(self) -> dict[str, Any]:
        """Masked view of all provider settings (safe for the browser)."""
        from utilities.lookups.config import provider_settings_view
        from utilities.lookups.registry import PROVIDERS

        masked: dict[str, dict[str, Any]] = {}
        for pid, spec in PROVIDERS.items():
            settings = self.provider_settings(pid)
            masked[pid] = provider_settings_view(spec.config, settings)
        return masked

    @property
    def max_flight_lookup(self) -> int:
        try:
            return max(
                1,
                int(
                    self.data_store.get("max_flight_lookup", DEFAULT_MAX_FLIGHT_LOOKUP)
                ),
            )
        except (TypeError, ValueError):
            return DEFAULT_MAX_FLIGHT_LOOKUP

    @property
    def max_flight_track_minutes(self) -> float:
        """Max minutes to keep a sighted flight in the rotation, 0-1440.

        0 (default) tracks flights for as long as they remain in range.
        Decimal values are allowed (0.5 = 30 seconds); seconds granularity
        is 0.01 minutes of rounding.
        """
        return self._clamped_float(
            "max_flight_track_minutes",
            DEFAULT_MAX_FLIGHT_TRACK_MINUTES,
            0,
            1440,
        )

    def _clamped_int(self, key: str, default: int, lo: int, hi: int) -> int:
        try:
            return max(lo, min(hi, int(self.data_store.get(key, default))))
        except (TypeError, ValueError):
            return default

    def _clamped_float(self, key: str, default: float, lo: float, hi: float) -> float:
        try:
            return round(max(lo, min(hi, float(self.data_store.get(key, default)))), 2)
        except (TypeError, ValueError):
            return default

    @property
    def cache_route_hours(self) -> int:
        """Route lookup cache duration - HOURS, 1-48 (default 2)."""
        return self._clamped_int("cache_route_hours", DEFAULT_CACHE_ROUTE_HOURS, 1, 48)

    @property
    def cache_aircraft_days(self) -> int:
        """Aircraft lookup cache duration - DAYS, 1-30 (default 7)."""
        return self._clamped_int(
            "cache_aircraft_days", DEFAULT_CACHE_AIRCRAFT_DAYS, 1, 30
        )

    @property
    def callsign_format(self) -> str:
        val = str(
            self.data_store.get("callsign_format", DEFAULT_CALLSIGN_FORMAT)
        ).lower()
        return val if val in ("icao", "iata") else DEFAULT_CALLSIGN_FORMAT

    @property
    def info_bar_mode(self) -> str:
        val = str(self.data_store.get("info_bar_mode", DEFAULT_INFO_BAR_MODE)).lower()
        return (
            val
            if val in ("callsign", "airline", "callsign_airline")
            else DEFAULT_INFO_BAR_MODE
        )

    @property
    def callsign_space(self) -> bool:
        """Short space between a callsign's letters and its number."""
        return bool(self.data_store.get("callsign_space", DEFAULT_CALLSIGN_SPACE))

    @property
    def abbreviate_airline_name(self) -> bool:
        """Info bar shows the colloquial airline name (trailing suffix dropped)."""
        return bool(
            self.data_store.get(
                "abbreviate_airline_name", DEFAULT_ABBREVIATE_AIRLINE_NAME
            )
        )

    @property
    def satellite_tracking_enabled(self) -> bool:
        return bool(
            self.data_store.get(
                "satellite_tracking_enabled", DEFAULT_SATELLITE_TRACKING_ENABLED
            )
        )

    @property
    def satellite_norad_ids(self) -> list[int]:
        val = self.data_store.get("satellite_norad_ids", DEFAULT_SATELLITE_NORAD_IDS)
        if isinstance(val, list):
            ids = []
            for n in val:
                with contextlib.suppress(TypeError, ValueError):
                    ids.append(int(n))
            return ids
        return list(DEFAULT_SATELLITE_NORAD_IDS)

    @property
    def satellite_min_elevation(self) -> int:
        try:
            return max(
                0,
                min(
                    90,
                    int(
                        self.data_store.get(
                            "satellite_min_elevation", DEFAULT_SATELLITE_MIN_ELEVATION
                        )
                    ),
                ),
            )
        except (TypeError, ValueError):
            return DEFAULT_SATELLITE_MIN_ELEVATION

    @property
    def satellite_max_count(self) -> int:
        try:
            return max(
                1,
                min(
                    10,
                    int(
                        self.data_store.get(
                            "satellite_max_count", DEFAULT_SATELLITE_MAX_COUNT
                        )
                    ),
                ),
            )
        except (TypeError, ValueError):
            return DEFAULT_SATELLITE_MAX_COUNT

    @property
    def satellite_timeout_enabled(self) -> bool:
        return bool(
            self.data_store.get(
                "satellite_timeout_enabled", DEFAULT_SATELLITE_TIMEOUT_ENABLED
            )
        )

    @property
    def satellite_timeout_seconds(self) -> int:
        try:
            return max(
                5,
                min(
                    3600,
                    int(
                        self.data_store.get(
                            "satellite_timeout_seconds",
                            DEFAULT_SATELLITE_TIMEOUT_SECONDS,
                        )
                    ),
                ),
            )
        except (TypeError, ValueError):
            return DEFAULT_SATELLITE_TIMEOUT_SECONDS

    @property
    def log_level(self) -> str:
        """Configured logging level name (DEBUG / INFO / WARNING / ERROR / CRITICAL).

        Stored as an uppercase string in config.json; coerced to one of the
        five valid names, falling back to the default on anything unknown.
        """
        import logging

        val = str(self.data_store.get("log_level", DEFAULT_LOG_LEVEL)).upper()
        valid = {
            logging.getLevelName(logging.DEBUG),
            logging.getLevelName(logging.INFO),
            logging.getLevelName(logging.WARNING),
            logging.getLevelName(logging.ERROR),
            logging.getLevelName(logging.CRITICAL),
        }
        return val if val in valid else DEFAULT_LOG_LEVEL

    @property
    def log_buffer_size(self) -> int:
        """Number of records the in-memory /logs ring buffer keeps.

        Clamped to a sane memory range; anything unreadable falls back to
        the default.  Read once at startup by ``setup_logging`` - the
        settings page restarts the service anyway.
        """
        try:
            return max(
                10,
                min(
                    5000,
                    int(
                        self.data_store.get("log_buffer_size", DEFAULT_LOG_BUFFER_SIZE)
                    ),
                ),
            )
        except (TypeError, ValueError):
            return DEFAULT_LOG_BUFFER_SIZE

    @property
    def api_limit_mode(self) -> str:
        """Per-provider API call limiting mode ("none" / "daily" / "monthly").

        The per-provider opt-in and limits are descriptor fields
        (``api_limiting_enabled`` / ``api_limit``, see
        :func:`utilities.lookups.config.rate_limit_fields`); enforcement
        lives in :mod:`utilities.lookups.ratelimit`.
        """
        val = str(self.data_store.get("api_limit_mode", DEFAULT_API_LIMIT_MODE)).lower()
        return val if val in ("none", "daily", "monthly") else DEFAULT_API_LIMIT_MODE

    @property
    def provider_usage_logging(self) -> bool:
        """Whether provider lookup tallies are being recorded (see /api)."""
        return bool(
            self.data_store.get(
                "provider_usage_logging", DEFAULT_PROVIDER_USAGE_LOGGING
            )
        )

    @property
    def startup_tests_disabled(self) -> bool:
        """Sticky state of the ``--disable-tests`` boot flag.

        True skips the start-up connectivity tests on every boot, machine
        reboot included.  Persisted by :mod:`flight-tracker` when the flag
        is passed on the command line.
        """
        return bool(
            self.data_store.get(
                "startup_tests_disabled", DEFAULT_STARTUP_TESTS_DISABLED
            )
        )

    # Derived: zone bounding box (same algorithm as DotboxServer)
    @property
    def zone_home(self) -> dict:
        """
        Bounding box for flight data queries.

        In *simple* mode the box is derived from lat/lng + radius.
        In *advanced* mode the box corners are stored directly.
        """
        if self.flight_location_mode == "advanced":
            return {
                "tl_y": self.flight_zone_tl_y,
                "tl_x": self.flight_zone_tl_x,
                "br_y": self.flight_zone_br_y,
                "br_x": self.flight_zone_br_x,
            }

        import math

        lat, lng, r = self.flight_lat, self.flight_lng, self.flight_radius
        lat_deg = r / 111.0
        lng_deg = r / (111.0 * math.cos(math.radians(lat)))
        return {
            "tl_y": lat + lat_deg,
            "tl_x": lng - lng_deg,
            "br_y": lat - lat_deg,
            "br_x": lng + lng_deg,
        }

    @property
    def location_home(self) -> list:
        """[lat, lng, altitude_km] compatible with the old LOCATION_HOME format.

        Uses the observer position in advanced mode, the centre point in simple mode.
        """
        if self.flight_location_mode == "advanced":
            return [self.flight_observer_lat, self.flight_observer_lng, 6371.0]
        return [self.flight_lat, self.flight_lng, 6371.0]

    @property
    def observer_lat(self) -> float:
        """Observer latitude - used for weather, sunrise/sunset, and satellite passes."""
        if self.flight_location_mode == "advanced":
            return self.flight_observer_lat
        return self.flight_lat

    @property
    def observer_lng(self) -> float:
        """Observer longitude - used for weather, sunrise/sunset, and satellite passes."""
        if self.flight_location_mode == "advanced":
            return self.flight_observer_lng
        return self.flight_lng
