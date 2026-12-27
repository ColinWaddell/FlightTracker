"""Calculated flight-timing fields: unit and parity tests.

The parity fixtures (``tests/data/route_timings_fixtures.json``) are
exported by the FlightTracker-TimingsLab validation rig from recorded
journeys: aircraft observations plus the estimates its calibrated
estimator produced.  FlightTracker must reproduce those numbers
exactly - this is the pin that keeps the integrated algorithm and the
lab's calibration loop aligned.  When the fixtures file is absent
(the lab has never been run on this checkout), the parity test skips;
the unit tests always run.
"""

from __future__ import annotations

import json
import pathlib

import pytest

from utilities import route_timings

GLA = (55.8719, -4.4331)
EGLL = (51.4707, -0.4599)
MID = ((GLA[0] + EGLL[0]) / 2, (GLA[1] + EGLL[1]) / 2)

FIXTURE_PATH = pathlib.Path(__file__).parent / "data" / "route_timings_fixtures.json"


def test_estimates_mid_route():
    """Mid-route at cruise scale: both horizons present and consistent."""
    elapsed, remaining = route_timings.route_estimate(MID[0], MID[1], 300.0, GLA, EGLL)
    assert elapsed is not None and remaining is not None
    total = route_timings.haversine_km(GLA[0], GLA[1], EGLL[0], EGLL[1])
    assert elapsed + remaining <= 60.0 * total / 300.0 * 1.02


def test_suppression_gates():
    # Below the altitude floor: ground/rollout rows estimate nothing.
    mid = (MID[0], MID[1])
    assert route_timings.route_estimate(mid[0], mid[1], 300.0, GLA, EGLL, 0.0) == (
        None,
        None,
    )
    assert route_timings.route_estimate(mid[0], mid[1], 300.0, GLA, EGLL, 300.0) == (
        None,
        None,
    )
    # Ground speed gates: both bounds inclusive.
    assert route_timings.route_estimate(mid[0], mid[1], 39.0, GLA, EGLL) == (
        None,
        None,
    )
    assert route_timings.route_estimate(mid[0], mid[1], 601.0, GLA, EGLL) == (
        None,
        None,
    )
    # Munged origin==destination pair (the #161 shape).
    assert route_timings.route_estimate(mid[0], mid[1], 300.0, GLA, GLA) == (
        None,
        None,
    )
    # Malformed position.
    assert route_timings.route_estimate(None, None, 300.0, GLA, EGLL) == (
        None,
        None,
    )


def test_off_route_suppression():
    # An aircraft ~330 km sideways of the direct line: flown plus to-go
    # blows past the ratio limit - a wrong pair would print fiction.
    lat = (GLA[0] + EGLL[0]) / 2
    lon = (GLA[1] + EGLL[1]) / 2 + 5.0
    assert route_timings.route_estimate(lat, lon, 300.0, GLA, EGLL) == (None, None)


def test_near_endpoint_guard_suppresses_reverse_rotations():
    """The corpus's OMA101 class: near-endpoint, nose back at that endpoint.

    A 787 shortly after departing LHR (the pair's stored origin) on a
    5,833 km LHR-MCT pairing - and simultaneously a plausible
    three-minute arrival at a London airport - printed "2,510 minutes
    remaining" in the corpus.  The guard suppresses the stored pair
    priced from near-endpoint backward motion.
    """
    # Just after an LHR departure, still low, track pointing back at
    # LHR (westward, while the route runs east): the track opposes the
    # route direction by ~170 degrees - suppressed.
    near_lhr = (51.60, -0.60)
    assert route_timings.route_estimate(
        near_lhr[0], near_lhr[1], 250.0, EGLL, (51.1035, 16.8845), 1200.0, 2000.0, 260.0
    ) == (None, None)
    # Track unknown near an endpoint: also suppressed - departure and
    # arrival are indistinguishable without it.
    assert route_timings.route_estimate(
        near_lhr[0], near_lhr[1], 250.0, EGLL, (51.1035, 16.8845), 1200.0, 2000.0, None
    ) == (None, None)
    # Mid-route the ratio gate owns reversals: the same backward track
    # far from either endpoint keeps its estimate.
    elapsed, remaining = route_timings.route_estimate(
        53.5, 6.0, 500.0, EGLL, (51.1035, 16.8845), 34000.0, 0.0, 260.0
    )
    assert elapsed is not None and remaining is not None


def test_near_endpoint_normal_departure_keeps_estimates():
    """Track AWAY from the near endpoint: a legitimate departure."""
    near_lhr = (51.60, -0.60)
    # Bearing EGLL towards WRO is roughly east-south-east; a track of
    # 100 degrees is departure direction, not a return.
    elapsed, remaining = route_timings.route_estimate(
        near_lhr[0], near_lhr[1], 250.0, EGLL, (51.1035, 16.8845), 1200.0, 2000.0, 100.0
    )
    assert elapsed is not None and remaining is not None


def test_phase_blends_price_climb():
    """The corpus's measured signature: climb must not price remaining.

    At the route middle climbing at 334 kt, the current-speed divisor
    prices the remaining half of a ~555 km leg at ~50 minutes; the
    fitted climb weight (0.0) prices it at the 560 kt nominal (~30
    minutes), with the unknown-rate neutral (cruise) blend between.
    """
    to_go = route_timings.haversine_km(MID[0], MID[1], EGLL[0], EGLL[1])
    climb = route_timings.route_estimate(
        MID[0], MID[1], 334.0, GLA, EGLL, 14000.0, 1200.0
    )
    unknown_rate = route_timings.route_estimate(MID[0], MID[1], 334.0, GLA, EGLL)
    assert climb[1] is not None and unknown_rate[1] is not None
    current_speed_pricing = 60.0 * to_go / 334.0
    assert climb[1] < current_speed_pricing
    assert climb[1] < unknown_rate[1] < current_speed_pricing


def test_constants_parity_with_v1_distance_family():
    """The earth radius matches the observer-distance family exactly."""
    assert route_timings.EARTH_RADIUS_KM == 6371


@pytest.mark.skipif(not FIXTURE_PATH.exists(), reason="lab fixtures not exported here")
def test_parity_with_lab_estimates():
    """Replay the lab's recorded journeys through the integrated module."""
    fixtures = json.loads(FIXTURE_PATH.read_text())
    constants = fixtures["constants"]
    # The pin extends to the constants: a lab refit that changes any of
    # them must be re-exported together with the fixtures, or the parity
    # test fails loudly here.
    assert constants["RATIO_LIMIT"] == route_timings.RATIO_LIMIT
    assert constants["TOTAL_MIN_KM"] == route_timings.TOTAL_MIN_KM
    assert constants["GS_MIN_KT"] == route_timings.GS_MIN_KT
    assert constants["GS_MAX_KT"] == route_timings.GS_MAX_KT
    assert constants["V_NOMINAL_KT"] == route_timings.V_NOMINAL_KT
    assert constants["EARTH_RADIUS_KM"] == route_timings.EARTH_RADIUS_KM
    for key, weight in constants["BLEND_WEIGHT"].items():
        kind, phase = key.split(":")
        assert weight == route_timings._phase_weight(kind, phase)

    checked = 0
    for flight in fixtures["flights"]:
        origin = tuple(flight["origin"])
        destination = tuple(flight["destination"])
        for row, expected in zip(flight["observations"], flight["expected"]):
            got = route_timings.route_estimate(
                row["lat"],
                row["lon"],
                row["gs_kt"],
                origin,
                destination,
                row["alt_ft"],
                row["baro_rate_fpm"],
                row["track_deg"],
                row["icao_type"],
            )
            assert got == (
                expected["elapsed_min"],
                expected["remaining_min"],
            ), f"drift on {flight['hex']} ts={row['ts']}"
            checked += 1
    assert checked > 0
