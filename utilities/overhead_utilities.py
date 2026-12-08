"""
Shared helpers for the overhead data-source libraries (fr24, tar1090, osn).

Consolidates:
  - Constants (EARTH_RADIUS_KM, BLANK_FIELDS)
  - Unit conversions (metres->feet, m/s->knots, m/s->fpm)
  - Geometry (in_zone, in_radius, ground_distance_from_home,
    distance_from_home)
  - Field cleaning (clean_field)
  - Airport info lookup (bundled airports.json)
"""

import json
import logging
import math

from utilities.lookup_data import LOOKUPS_DIR

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

EARTH_RADIUS_KM = 6371
EARTH_RADIUS_M = EARTH_RADIUS_KM * 1000.0
BLANK_FIELDS = {"", "N/A", "NONE"}

# ---------------------------------------------------------------------------
# Unit conversion helpers
# ---------------------------------------------------------------------------


def metres_to_feet(m) -> float:
    """Convert metres to feet, returning 0.0 on invalid input."""
    try:
        return float(m) * 3.28084
    except (TypeError, ValueError):
        return 0.0


def ms_to_knots(ms) -> int:
    """Convert metres/second to knots, returning 0 on invalid input."""
    try:
        return int(float(ms) * 1.94384)
    except (TypeError, ValueError):
        return 0


def ms_to_fpm(ms) -> int:
    """Convert metres/second to feet/minute, returning 0 on invalid input."""
    try:
        return int(float(ms) * 196.85)
    except (TypeError, ValueError):
        return 0


# ---------------------------------------------------------------------------
# Geometry helpers
# ---------------------------------------------------------------------------


def in_zone(lat, lon, zone) -> bool:
    """Return True if (lat, lon) falls inside the bounding box *zone*.

    *zone* is a dict with keys ``tl_y``, ``tl_x`` (top-left) and
    ``br_y``, ``br_x`` (bottom-right).
    """
    return zone["br_y"] <= lat <= zone["tl_y"] and zone["tl_x"] <= lon <= zone["br_x"]


def in_radius(lat, lon, home, max_distance_km) -> bool:
    """Return True if (lat, lon) sits within *max_distance_km* of home.

    Surface (map) distance, the same metric the display shows for
    ``{distance_to_home}``, so an aircraft included by this check can
    never render farther away than the radius the user configured
    (issue #167).  ``max_distance_km=None`` means the query carries no
    range cap (advanced box mode) and always passes.
    """
    if max_distance_km is None:
        return True
    return ground_distance_from_home(lat, lon, home) <= max_distance_km


# Returned for invalid input so distance-based sorting still works: bad
# entries sort last instead of the sort raising or the order going random.
# Public: display-side callers (Overhead._to_flight) use it to recognise
# "unknown" results rather than rendering a million-kilometre aircraft.
DISTANCE_SENTINEL_KM = 1e6

# Bearing counterpart: 0 degrees (due north) is a real bearing, so the
# invalid-input marker sits outside the valid [0, 360) range instead.
# Public: display-side callers (Overhead._to_flight) use it to recognise
# "unknown" results rather than rendering a bogus due north.
BEARING_SENTINEL_DEG = -1.0


def _is_finite_number(value) -> bool:
    """True for real ints/floats - bools, NaN/inf and overflow excluded."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _surface_leg_m(lat, lon, home):
    """Validated haversine surface leg in metres, or ``None`` on bad input.

    Shared core for the surface and slant distance helpers: identical
    validation and sentinel behaviour for both, so the two metrics can
    never disagree about what counts as "unknown".  ``home`` is
    ``[lat, lon, radius_from_earth_centre_km]``; the Earth-centre radius
    only validates, the surface leg itself never uses it.
    """
    try:
        home_lat, home_lon, home_radius_km = home
    except (TypeError, ValueError):
        logger.warning("distance from home: malformed home %r", home)
        return None

    values = (lat, lon, home_lat, home_lon, home_radius_km)
    if not all(_is_finite_number(v) for v in values):
        logger.warning(
            "distance from home: non-numeric position (lat=%r, lon=%r, home=%r)",
            lat,
            lon,
            home,
        )
        return None

    lat1 = math.radians(lat)
    lat2 = math.radians(home_lat)
    dlat = lat2 - lat1
    dlon = math.radians(home_lon - lon)

    # Haversine central angle.  h is clamped to [0, 1] - floating-point
    # rounding can nudge it just past 1 for near-antipodal points, which
    # would turn sqrt(1 - h) into a domain error.
    sin_dlat = math.sin(dlat / 2) ** 2
    sin_dlon = math.sin(dlon / 2) ** 2
    h = sin_dlat + math.cos(lat1) * math.cos(lat2) * sin_dlon
    h = min(1.0, max(0.0, h))
    horizontal_m = 2.0 * EARTH_RADIUS_M * math.atan2(math.sqrt(h), math.sqrt(1.0 - h))
    return horizontal_m, home_radius_km


def ground_distance_from_home(lat, lon, home) -> float:
    """Distance from an aircraft to the observer along the surface, in km.

    The map distance: the aircraft's lat/lon projected to the ground,
    with both the observer's and the aircraft's altitude ignored (the
    aircraft's height is the ``{altitude}`` field's job).  This is the
    metric behind ``{distance_to_home}`` and the search-radius filter, so
    what the scroller shows can never exceed the radius the user set
    (issue #167).

    Returns
    -------
    float
        Distance in km, or ``DISTANCE_SENTINEL_KM`` on the same invalid
        inputs as :func:`distance_from_home` so sorting and "unknown"
        display behave identically for both metrics.
    """
    leg = _surface_leg_m(lat, lon, home)
    if leg is None:
        return DISTANCE_SENTINEL_KM
    return leg[0] / 1000.0


def distance_from_home(lat, lon, alt_ft, home) -> float:
    """Distance from an aircraft to the observer, in km.

    Haversine ground track plus the altitude difference as the vertical
    leg - the slant-range approximation used by ADS-B tooling.  It is the
    straight-line "how far do I look" distance, exposed to templates as
    ``{distance_to_home_slant}``; the filter and ``{distance_to_home}``
    use the surface metric from :func:`ground_distance_from_home`.

    Parameters
    ----------
    lat, lon : float
        Position of the aircraft in decimal degrees.
    alt_ft : float
        Aircraft altitude in feet.
    home : sequence of [lat, lon, radius_km]
        Observer location.  ``radius_km`` is the observer's distance from
        the Earth's centre, so the legacy ``EARTH_RADIUS_KM`` value means
        the observer sits at sea level.

    Returns
    -------
    float
        Distance in km.  Invalid input (malformed *home*, non-numeric or
        non-finite coordinates) is logged and returns
        ``DISTANCE_SENTINEL_KM`` so sorting always works and bad entries
        sort last rather than failing silently.
    """
    leg = _surface_leg_m(lat, lon, home)
    if leg is None:
        return DISTANCE_SENTINEL_KM
    horizontal_m, home_radius_km = leg

    if not _is_finite_number(alt_ft):
        logger.warning(
            "distance_from_home: non-numeric altitude (lat=%r, lon=%r, "
            "alt_ft=%r, home=%r)",
            lat,
            lon,
            alt_ft,
            home,
        )
        return DISTANCE_SENTINEL_KM

    # home carries the distance from the Earth's centre, so sea level is
    # EARTH_RADIUS_KM and the observer's altitude is the difference.
    observer_alt_m = (home_radius_km - EARTH_RADIUS_KM) * 1000.0
    aircraft_alt_m = alt_ft * 0.3048

    vertical_m = aircraft_alt_m - observer_alt_m
    # hypot is the overflow-safe form of sqrt(horizontal**2 + vertical**2).
    return math.hypot(horizontal_m, vertical_m) / 1000.0


def bearing_from_home(lat, lon, home) -> float:
    """Initial great-circle bearing from the observer to an aircraft.

    Degrees clockwise from true north: 0 = north, 90 = east, 180 = south,
    270 = west.  This is the direction to look from the observer's position
    toward the aircraft - the complement of
    ``ground_distance_from_home`` for spotting the aircraft outside.

    Parameters
    ----------
    lat, lon : float
        Position of the aircraft in decimal degrees.
    home : sequence of [lat, lon, radius_km]
        Observer location.  ``radius_km`` takes no part in the bearing but
        is part of the shared ``home`` shape and is validated like the
        distance helpers.

    Returns
    -------
    float
        Bearing in degrees in ``[0, 360)``.  Invalid input (malformed
        *home*, non-numeric or non-finite coordinates) is logged and
        returns ``BEARING_SENTINEL_DEG`` so callers can tell "unknown"
        from a genuine 0-degree (due north) fix.
    """
    try:
        home_lat, home_lon, home_radius_km = home
    except (TypeError, ValueError):
        logger.warning("bearing_from_home: malformed home %r", home)
        return BEARING_SENTINEL_DEG

    values = (lat, lon, home_lat, home_lon, home_radius_km)
    if not all(_is_finite_number(v) for v in values):
        logger.warning(
            "bearing_from_home: non-numeric position (lat=%r, lon=%r, home=%r)",
            lat,
            lon,
            home,
        )
        return BEARING_SENTINEL_DEG

    # Initial bearing of the great circle from the observer (phi1, lambda1)
    # to the aircraft (phi2, lambda2) - the standard navigation formula.
    phi1 = math.radians(home_lat)
    phi2 = math.radians(lat)
    dlon = math.radians(lon - home_lon)

    y = math.sin(dlon) * math.cos(phi2)
    x = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(
        dlon
    )

    # Wrap to [0, 360): atan2 answers negatives for westerly bearings and
    # 359.7 degrees must stay 359.7, not -0.3.
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


# ---------------------------------------------------------------------------
# Field cleaning
# ---------------------------------------------------------------------------


def clean_field(value) -> str:
    """Strip whitespace and return '' for blank/None/sentinel values."""
    if value is None:
        return ""
    try:
        value = value.strip()
    except AttributeError:
        value = str(value).strip()
    return "" if value.upper() in BLANK_FIELDS else value


# ---------------------------------------------------------------------------
# Airport info lookup (bundled airports.json)
# ---------------------------------------------------------------------------

_airports_cache: dict[str, dict] = {}
_airports_loaded = False


def _selected_airports_filename() -> str:
    """Pick the lookup table file from config.

    Lazily imported: setup.configuration resolves its data paths at
    import time and this module must stay import-light.
    """
    from setup.configuration import Config

    full = bool(Config.instance().airport_lookup_full)
    return "airports-full.json" if full else "airports.json"


def _load_airports():
    global _airports_cache, _airports_loaded
    if _airports_loaded:
        return
    _airports_loaded = True
    path = LOOKUPS_DIR / _selected_airports_filename()
    try:
        with open(path, encoding="utf-8") as file:
            _airports_cache = json.load(file)
    except Exception as e:
        logger.warning("Failed to load %s: %s", path, e)
        _airports_cache = {}


def reset_airports_cache() -> None:
    """Reset the airports.json cache (used by tests)."""
    global _airports_cache, _airports_loaded
    _airports_cache = {}
    _airports_loaded = False


def airport_info(iata: str) -> dict:
    """Return the full airport dict {name, municipality, country_name} or {}."""
    _load_airports()
    return _airports_cache.get(iata.upper(), {})


def airport_name(iata: str) -> str:
    """Return the airport name for *iata*, or '' if unknown."""
    return airport_info(iata).get("name", "")
