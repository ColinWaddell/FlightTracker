"""Tests for the display poll's route prefetch wiring.

The flight fetch loop gives batch-capable route providers (adsb.im
routeset) one call covering the whole poll before per-aircraft
enrichment runs; these tests pin the grab_data_impl wiring shape.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from utilities.overhead import Overhead


def _observation(callsign="LOG8TR", lat=None, lng=None, icao="400f5a"):
    from utilities.lookups.results import FlightObservation

    return FlightObservation(icao=icao, callsign=callsign, latitude=lat, longitude=lng)


@pytest.fixture
def wired(monkeypatch):
    """stub config + fetch, with the route prefetch service spied."""
    config = SimpleNamespace(
        zone_home={"tl_y": 56.0, "tl_x": -5.0, "br_y": 55.0, "br_x": -3.0},
        location_home=[55.5, -4.0, 100],
        flight_min_altitude=100.0,
        flight_max_altitude=15000.0,
        max_flight_lookup=5,
        max_flight_track_minutes=0,
        flight_body_types="",
        callsign_format="icao",
        flight_location_mode="simple",
        flight_radius=20.0,
    )
    import setup.configuration as configuration
    from utilities.lookups.results import RouteInfo

    monkeypatch.setattr(
        configuration.Config,
        "instance",
        classmethod(lambda cls: config),
        raising=True,
    )

    from utilities.lookups.flights import FlightFetchOutcome

    outcome = FlightFetchOutcome(
        ok=True,
        observations=[_observation("LOG8TR"), _observation("BAW117", 55.4, -4.2)],
        provider_id="tar1090",
        source_name="tar1090",
    )
    monkeypatch.setattr(
        "utilities.lookups.flights.fetch_flights", lambda query: outcome
    )

    prefetch = MagicMock()
    monkeypatch.setattr("utilities.lookups.routes.prefetch_routes", prefetch)
    enrich = MagicMock(return_value=RouteInfo())
    monkeypatch.setattr("utilities.lookups.enrichment.enrich", enrich)
    return config, prefetch, enrich


class TestPollRoutePrefetch:
    def test_prefetch_runs_once_with_every_poll_context(self, wired):
        _config, prefetch, _enrich = wired

        Overhead().grab_data_impl()

        prefetch.assert_called_once()
        ctxs = prefetch.call_args.args[0]
        assert prefetch.call_args.kwargs.get("cfg") is _config
        assert [c.callsign for c in ctxs] == ["LOG8TR", "BAW117"]
        # The live position rides along for the position-weighed
        # providers (the context is the same one enrichment builds).
        assert ctxs[1].lat == 55.4
        assert ctxs[0].mode_s == "400f5a"
        # Enrichment still ran for both observations.
        _enrich.assert_called()

    def test_empty_sky_still_wires_no_contexts(self, wired, monkeypatch):
        from utilities.lookups.flights import FlightFetchOutcome

        _config, prefetch, _enrich = wired
        outcome = FlightFetchOutcome(
            ok=True, observations=[], provider_id="tar1090", source_name="tar1090"
        )
        monkeypatch.setattr(
            "utilities.lookups.flights.fetch_flights", lambda query: outcome
        )

        Overhead().grab_data_impl()

        prefetch.assert_called_once_with([], cfg=_config)

    def test_failed_fetch_never_prefetches(self, wired, monkeypatch):
        from utilities.lookups.flights import FlightFetchOutcome

        _config, prefetch, _enrich = wired
        outcome = FlightFetchOutcome(
            ok=False,
            observations=[],
            provider_id="tar1090",
            source_name="tar1090",
            errors=["down"],
        )
        monkeypatch.setattr(
            "utilities.lookups.flights.fetch_flights", lambda query: outcome
        )

        Overhead().grab_data_impl()

        prefetch.assert_not_called()
