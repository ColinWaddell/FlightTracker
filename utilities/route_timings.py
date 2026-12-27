"""Flight-timing estimation for the calculated scroller fields.

Given the aircraft's current position, ground speed and route endpoint
coordinates, ``route_estimate`` produces the two calculated telemetry
values the custom scroller renders:

* ``{time_from_departure}`` - estimated minutes airborne on the leg;
* ``{time_till_arrival}``  - estimated minutes until arrival.

The algorithm is the calibrated v2 from the flight-timings validation
lab (FlightTracker-TimingsLab): a great-circle split of the route with
per-phase speed blends, frozen after fitting on 129k+ scored samples
and validated on 214k+ (MAE 5.0 min, bias +0.6, median remaining error
2.7 min).  Both fields suppress - returning unknown - whenever the
inputs cannot support a defensible estimate; the scroller omits an
unknown tag rather than rendering a placeholder.

## Method (per estimate)

1. Resolve nothing here - endpoints arrive as coordinates.
2. ``total``  - great-circle distance origin -> destination.
3. ``flown``  - great-circle distance origin -> aircraft.
4. ``to_go``  - great-circle distance aircraft -> destination.
5. Suppression gates (shared with the lab's corpus scoring, so the
   test fixtures replay identically):

   * known altitude below ``ALT_MIN_FT`` - on approach final or the
     ground, rollout/taxi ground speeds pass the speed window while
     the aircraft is not flying a route;
   * routes shorter than ``TOTAL_MIN_KM`` - indistinguishable from
     munged origin==destination route pairs;
   * ground speed outside the 40-600 kt window;
   * ``(flown + to_go) / total`` above ``RATIO_LIMIT`` - great-circle
     flying splits ~1.0-1.15; wrong route pairs, wrong legs and
     holding inflate the ratio well past it.

6. **Near-endpoint reversed-pair guard.** Route answers are a
   callsign's most-frequent rotation, so an aircraft near one endpoint
   with its nose pointing back at that endpoint is plausibly flying
   the *reverse* rotation - landing at the stored origin, or having
   just departed the stored destination.  Pricing the stored pair
   from such an observation once printed a "2,510 minutes remaining"
   against a three-minute arrival, so the fields suppress whenever the
   aircraft is within the endpoint bands (flown fraction under 15% or
   over 85%) and its track opposes the route direction by more than
   ~100 degrees.  An unknown track near an endpoint also suppresses -
   the two cases are indistinguishable without it.  Mid-route the
   ratio gate covers holding and detours.

7. Timing, per horizon, on a phase-weighted harmonic blend between the
   current ground speed and a nominal cruise ground speed of
   ``V_NOMINAL_KT``:

   * ``elapsed``  = flown  / blend(elapsed side);
   * ``remaining`` = to_go / blend(remaining side);

   with blend weights fitted on the corpus and frozen here.  The
   measured signatures this prices correctly: a slow climb speed must
   not price the whole remaining leg (the aircraft accelerates), a
   slow descent speed must not re-price the distance already flown,
   and already-flown distance belongs to last hour's speeds, not this
   minute's.  Unknown vertical rates read as the neutral cruise blend.

## Cost

Three haversines and a dozen flops per flight per poll - the same
order as the existing observer-distance fields; stateless, so nothing
is stored between polls.
"""

from __future__ import annotations

import math

# Parity: the same earth radius the observer-distance family uses, and
# the same constants the validation lab's fixtures pin.
EARTH_RADIUS_KM = 6371

RATIO_LIMIT = 1.35
TOTAL_MIN_KM = 15.0
GS_MIN_KT = 40.0
GS_MAX_KT = 600.0
ALT_MIN_FT = 400.0

V_NOMINAL_KT = 560.0
CLIMB_RATE_FPM = 150.0
DESCENT_RATE_FPM = -150.0

# Per-family effective speeds, fitted in the validation lab by
# replaying the journey corpus (219k+ scored samples, ~2,400 truth
# legs): the robust median of implied speed per airframe family.
# These price a leg the way the fleet flies it — an A220 does NOT
# cruise at the 560 kt a long-haul-heavy fleet average suggests (the
# AFR17AQ case: an A220, 845 km to-go on EDI-CDG, read 1h31 where the
# flight's real remaining time is ~2h3x).
AIRCRAFT_FAMILIES = {
    "narrowbody-jet": {
        "remaining": 354.8,
        "elapsed": 515.5,
        "types": {
            "A320",
            "A20N",
            "B738",
            "A21N",
            "A319",
            "BCS1",
            "BCS3",
            "E190",
            "E195",
            "B38M",
            "A223",
            "E75L",
            "E145",
            "CRJ9",
            "B739",
        },
    },
    "widebody-jet": {
        "remaining": 483.9,
        "elapsed": 667.3,
        "types": {
            "B77W",
            "B772",
            "B789",
            "A35K",
            "B78X",
            "A339",
            "B788",
            "A332",
            "A333",
            "A388",
            "B763",
            "B744",
            "B77L",
        },
    },
    "turboprop": {
        "remaining": 272.3,
        "elapsed": 311.1,
        "types": {"AT46", "AT75", "AT76", "AT72", "DH8D", "SB20", "DH8C", "AT43"},
    },
}

# Fitted per-family divisors (calibrate 2026-12-21 on the remaining
# side, per airframe family): the harmonic-blend nominal + phase
# weights.  Narrowbody keeps the fitted climb-at-nominal shape but
# trusts the current speed a little more in cruise and descent.
FAMILY_BLEND = {
    "narrowbody-jet": {
        "nominal": 560.0,
        "remaining": {"climb": 0.0, "cruise": 0.3, "descent": 0.7},
    },
    "widebody-jet": {
        "nominal": 600.0,
        "remaining": {"climb": 0.0, "cruise": 0.1, "descent": 0.5},
    },
    "turboprop": {
        "nominal": 400.0,
        "remaining": {"climb": 0.1, "cruise": 0.4, "descent": 0.5},
    },
}

REMAINING_CLIMB_WEIGHT = 0.0
REMAINING_CRUISE_WEIGHT = 0.4
REMAINING_DESCENT_WEIGHT = 0.7
ELAPSED_CLIMB_WEIGHT = 0.1
ELAPSED_CRUISE_WEIGHT = 0.0
ELAPSED_DESCENT_WEIGHT = 0.0

# Endpoint bands for the reversed-pair guard, as fractions of the
# route; the track-opposition angle beyond which the aircraft is
# moving backward along the route.
NEAR_ENDPOINT_FRACTION = 0.15
TRACK_OPPOSITION_DEG = 100.0


def haversine_km(lat1, lon1, lat2, lon2):
    """Great-circle surface distance in km, or ``None`` on bad input."""
    values = (lat1, lon1, lat2, lon2)
    if not all(
        isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
        for v in values
    ):
        return None
    lat1r, lat2r = math.radians(lat1), math.radians(lat2)
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1r) * math.cos(lat2r) * math.sin(dlon / 2) ** 2
    )
    a = min(1.0, max(0.0, a))
    return 2 * EARTH_RADIUS_KM * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def initial_bearing(lat1, lon1, lat2, lon2):
    """Initial great-circle bearing lat1/lon1 -> lat2/lon2, degrees true.

    None on bad input.
    """
    values = (lat1, lon1, lat2, lon2)
    if not all(
        isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
        for v in values
    ):
        return None
    lat1r, lat2r = math.radians(lat1), math.radians(lat2)
    dlon = math.radians(lon2 - lon1)
    y = math.sin(dlon) * math.cos(lat2r)
    x = math.cos(lat1r) * math.sin(lat2r) - math.sin(lat1r) * math.cos(
        lat2r
    ) * math.cos(dlon)
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


def _angle_between(track: float, bearing: float) -> float:
    """Absolute angle between two true bearings, 0-180 degrees."""
    diff = abs(track - bearing) % 360.0
    return 360.0 - diff if diff > 180.0 else diff


def classify_phase(baro_rate: float | None) -> str:
    """Climb / cruise / descent, from the vertical rate alone."""
    if baro_rate is None:
        return "cruise"
    try:
        rate = float(baro_rate)
    except (TypeError, ValueError):
        return "cruise"
    if rate >= CLIMB_RATE_FPM:
        return "climb"
    if rate <= DESCENT_RATE_FPM:
        return "descent"
    return "cruise"


def _phase_weight(kind: str, phase: str) -> float:
    if kind == "elapsed":
        if phase == "climb":
            return ELAPSED_CLIMB_WEIGHT
        if phase == "descent":
            return ELAPSED_DESCENT_WEIGHT
        return ELAPSED_CRUISE_WEIGHT
    if phase == "climb":
        return REMAINING_CLIMB_WEIGHT
    if phase == "descent":
        return REMAINING_DESCENT_WEIGHT
    return REMAINING_CRUISE_WEIGHT


def blend_speed(gs_kt: float, weight: float) -> float:
    """Harmonic blend of the current speed with the nominal cruise speed."""
    weight = min(max(weight, 0.0), 1.0)
    if weight >= 1.0:
        return gs_kt
    if weight <= 0.0 or not gs_kt or gs_kt <= 0:
        return V_NOMINAL_KT
    inverse = (weight / gs_kt) + ((1.0 - weight) / V_NOMINAL_KT)
    return 1.0 / inverse


def family_for(icao_type: str):
    """The fitted family for an ICAO type, or None when unlisted."""
    candidate = (icao_type or "").strip().upper()
    for family, spec in AIRCRAFT_FAMILIES.items():
        if candidate in spec["types"]:
            return family
    return None


def family_speeds(icao_type: str):
    """(remaining-speed, elapsed-speed) for a fitted family.

    ``(None, None)`` when the type is unlisted; the caller falls back
    to the phase-blended current-gs divisor.
    """
    family = family_for(icao_type)
    if family is None:
        return None, None
    spec = AIRCRAFT_FAMILIES[family]
    return spec["remaining"], spec["elapsed"]


def _reversed_pair(trip: tuple, flown_fraction: float, track_deg: float | None) -> bool:
    """True when the aircraft is moving backward along the stored route.

    Only near an endpoint - mid-route the ratio gate owns holding and
    detours - and only when the aircraft's track opposes the direction
    of the stored pair.  An unknown track near an endpoint is also
    treated as reversed: departure and arrival are indistinguishable
    without it, and only one of them is the stored leg.
    """
    if flown_fraction > NEAR_ENDPOINT_FRACTION and flown_fraction < (
        1.0 - NEAR_ENDPOINT_FRACTION
    ):
        return False
    lat, lon, origin, destination = trip
    if track_deg is None:
        return True
    bearing = initial_bearing(lat, lon, destination[0], destination[1])
    if bearing is None:
        return True
    return _angle_between(track_deg, bearing) > TRACK_OPPOSITION_DEG


def route_estimate(
    lat: float,
    lon: float,
    gs_kt: float | None,
    origin: tuple[float, float],
    destination: tuple[float, float],
    altitude_ft: float | None = None,
    baro_rate: float | None = None,
    track_deg: float | None = None,
    icao_type: str | None = None,
):
    """Estimate ``(time_from_departure_min, time_till_arrival_min)``.

    Both unknown (``(None, None)``) whenever the inputs cannot support
    a defensible estimate; see the module docstring for the gates and
    the near-endpoint guard.
    """
    if altitude_ft is not None and not isinstance(altitude_ft, bool):
        try:
            if float(altitude_ft) < ALT_MIN_FT:
                return None, None
        except (TypeError, ValueError):
            pass
    total_km = haversine_km(origin[0], origin[1], destination[0], destination[1])
    flown_km = haversine_km(origin[0], origin[1], lat, lon)
    to_go_km = haversine_km(lat, lon, destination[0], destination[1])
    if total_km is None or flown_km is None or to_go_km is None:
        return None, None
    if total_km < TOTAL_MIN_KM:
        return None, None
    if not gs_kt or gs_kt < GS_MIN_KT or gs_kt > GS_MAX_KT:
        return None, None
    if (flown_km + to_go_km) / total_km > RATIO_LIMIT:
        return None, None
    # The fraction uses the aircraft's own path length (flown plus
    # to-go), not the great-circle total - consistent with the ratio
    # gate on dog-legged routes, and the definition the parity
    # fixtures were priced with.
    flown_fraction = flown_km / (flown_km + to_go_km)
    if _reversed_pair((lat, lon, origin, destination), flown_fraction, track_deg):
        return None, None

    # Fitted per-family divisor first; the whole-fleet blend covers
    # types the fits do not name.
    family = family_for(icao_type)
    if family is not None and family in FAMILY_BLEND:
        fit = FAMILY_BLEND[family]
        phase = classify_phase(baro_rate)
        weight = fit["remaining"][phase]
        nominal = fit["nominal"]
        if weight >= 1.0:
            remaining_price = gs_kt
        elif weight <= 0.0:
            remaining_price = nominal
        else:
            inverse = (weight / gs_kt) + ((1.0 - weight) / nominal)
            remaining_price = 1.0 / inverse
        remaining = 60.0 * to_go_km / remaining_price
        # Elapsed side: family elapsed speeds remain the fitted medians.
        remaining_speed, elapsed_speed = family_speeds(icao_type)
        elapsed = 60.0 * flown_km / elapsed_speed
        return elapsed, remaining

    remaining_speed, elapsed_speed = family_speeds(icao_type)
    if remaining_speed is None:
        phase = classify_phase(baro_rate)
        elapsed_speed = blend_speed(gs_kt, _phase_weight("elapsed", phase))
        remaining_speed = blend_speed(gs_kt, _phase_weight("remaining", phase))
    return (
        60.0 * flown_km / elapsed_speed,
        60.0 * to_go_km / remaining_speed,
    )
