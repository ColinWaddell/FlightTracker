"""Per-field data-source provenance for cached lookup records (issue #174).

Covers the ``sources`` sidecar on ``RouteInfo`` / ``AircraftInfo``: who
supplied each value (provider id, in fill order), how the credit moves
with the value through merges and the cache, and how it is summarised for
the Cache page.
"""

from __future__ import annotations

import time
from unittest.mock import MagicMock

import pytest

from utilities.lookups.results import (
    AircraftInfo,
    FlightObservation,
    LookupContext,
    LookupResult,
    RouteInfo,
)


@pytest.fixture(autouse=True)
def isolated_caches(monkeypatch, tmp_path):
    """Isolate the persistent cache, usage tallies and quarantine per test."""
    import utilities.lookups.cache as rc
    import utilities.lookups.ratelimit as rr
    import utilities.lookups.usage as ru

    monkeypatch.setattr(rc, "DB_PATH", tmp_path / "cache.sqlite3")
    monkeypatch.setattr(rc, "LEGACY_JSON_PATH", tmp_path / "routes_cache.json")
    monkeypatch.setattr(rc, "_conn", None)
    monkeypatch.setattr(ru, "DB_PATH", tmp_path / "usage.sqlite3")
    monkeypatch.setattr(ru, "_conn", None)
    monkeypatch.setattr(ru, "_providers_dirty", {})
    monkeypatch.setattr(ru, "_cache_dirty", {})
    monkeypatch.setattr(ru, "_last_flush", 0.0)
    # Rate limiting defaults to off; a pipeline test that needs a limiter
    # can re-patch _config.
    monkeypatch.setattr(rr, "DB_PATH", tmp_path / "ratelimit.sqlite3")
    monkeypatch.setattr(rr, "_conn", None)
    monkeypatch.setattr(rr, "_warned", set())
    monkeypatch.setattr(
        rr, "_config", lambda: type("Off", (), {"api_limit_mode": "none"})()
    )
    yield rc
    if rc._conn is not None:
        rc._conn.close()
        rc._conn = None
    if ru._conn is not None:
        ru._conn.close()
        ru._conn = None
    if rr._conn is not None:
        rr._conn.close()
        rr._conn = None


@pytest.fixture(autouse=True)
def reset_quarantine():
    from utilities.lookups.quarantine import QUARANTINE

    QUARANTINE.reset()
    yield
    QUARANTINE.reset()


# ---------------------------------------------------------------------------
# Sidecar serialisation
# ---------------------------------------------------------------------------


class TestSourcesSerialisation:
    def test_blank_record_has_no_credits(self):
        assert RouteInfo().sources == {}
        assert AircraftInfo().sources == {}

    def test_round_trip_when_present(self):
        route = RouteInfo(plane="A320", origin="LHR")
        route.sources = {"plane": "tar1090", "origin": "hexdb"}

        data = route.to_dict()

        assert data["sources"] == {"plane": "tar1090", "origin": "hexdb"}
        assert RouteInfo.from_dict(data).sources == dict(route.sources)

    def test_omitted_when_no_credits(self):
        assert "sources" not in RouteInfo(origin="LHR").to_dict()
        assert "sources" not in AircraftInfo(plane="A320").to_dict()

    def test_legacy_payload_degrades_to_no_credits(self):
        """Entries written before the field existed read back as uncredited."""
        route = RouteInfo.from_dict({"origin": "LHR", "destination": "GLA"})

        assert route.sources == {}
        assert route.origin == "LHR"

    def test_garbage_payload_forgiving(self):
        route = RouteInfo.from_dict(
            {"origin": "LHR", "sources": {"origin": "hexdb", 7: 42, "plane": 3}}
        )

        # Non-string credits (and non-string keys) are dropped, not fatal.
        assert route.sources == {"origin": "hexdb"}


# ---------------------------------------------------------------------------
# Merge provenance
# ---------------------------------------------------------------------------


class TestMergeProvenance:
    def test_fills_credit_the_merging_provider(self):
        route = RouteInfo()
        route.merge_missing(RouteInfo(plane="A320", origin="LHR"), source="tar1090")

        assert route.sources == {"plane": "tar1090", "origin": "tar1090"}

    def test_kept_fields_keep_their_credit(self):
        route = RouteInfo(origin="LHR")
        route.merge_missing(RouteInfo(origin="EDI"), source="b")

        # Higher-priority value never overwritten - nor is its credit.
        assert route.origin == "LHR"
        assert "origin" not in route.sources

    def test_fallback_credits_uncredited_fields(self):
        """Caller-provided source fills in where the update carries none."""
        route = RouteInfo()
        prefill = RouteInfo(plane="A320", origin="LHR")
        prefill.sources = {"plane": "tar1090"}

        route.merge_missing(prefill, source="hexdb")

        assert route.sources == {"plane": "tar1090", "origin": "hexdb"}

    def test_embedded_update_credits_win(self):
        """A cached record or prefill carries its own provenance with it."""
        route = RouteInfo()
        prefill = RouteInfo(plane="A320")
        prefill.sources = {"plane": "tar1090"}

        route.merge_missing(prefill, source="hexdb")

        assert route.sources == {"plane": "tar1090"}

    def test_pair_replacement_moves_pair_credits(self):
        route = RouteInfo(origin="SJU")
        route.sources["origin"] = "flyitalyadsb"

        pair = RouteInfo(
            origin="DFW",
            destination="KSJU",
            origin_name="Dallas Fort Worth",
            destination_name="Luis Munoz Marin",
        )
        route.merge_preferring_complete_pair(pair, source="adsbim")

        assert route.origin == "DFW"
        # The whole pair - codes and names - moves to its provider.
        for f in ("origin", "destination", "origin_name", "destination_name"):
            assert route.sources[f] == "adsbim"

    def test_pair_replacement_falls_back_to_caller_credit(self):
        route = RouteInfo(origin="SJU")

        route.merge_preferring_complete_pair(
            RouteInfo(origin="DFW", destination="SJU", airline_icao="AAL"),
            source="adsbim",
        )

        assert route.sources["origin"] == "adsbim"
        assert route.sources["airline_icao"] == "adsbim"

    def test_blank_pair_value_drops_the_stale_credit(self):
        """Name fields move wholesale - a blanked name loses its old credit.

        Names describing the wrong endpoint are worse than blank names
        (issue #161), so the blank overwrites the value; the credit for a
        value the record no longer carries must not survive it.
        """
        route = RouteInfo(origin="SJU")
        route.sources.update({"origin": "a", "origin_name": "a", "airline_icao": "a"})

        pair = RouteInfo(origin="DFW", destination="SJU")
        route.merge_preferring_complete_pair(pair)

        assert route.origin_name == ""
        assert "origin_name" not in route.sources
        # Fields the pair did not touch are unaffected.
        assert route.sources["airline_icao"] == "a"


# ---------------------------------------------------------------------------
# Pipeline provenance
# ---------------------------------------------------------------------------


class TestRoutePipelineProvenance:
    def ctx(self, callsign="BAW123"):
        return LookupContext(callsign=callsign)

    def test_each_provider_credits_what_it_filled(self):
        import utilities.lookups.routes as rs

        first = MagicMock()
        first.lookup_route.return_value = LookupResult.found(
            RouteInfo(origin="LHR", destination="GLA")
        )
        second = MagicMock()
        second.lookup_route.return_value = LookupResult.found(
            RouteInfo(airline_icao="BAW", plane="Airbus A320")
        )

        result, _answered, _hit = rs.run_route_pipeline(
            self.ctx(), [("hexdb", first), ("adsbdb", second)]
        )

        assert result.sources["origin"] == "hexdb"
        assert result.sources["destination"] == "hexdb"
        assert result.sources["airline_icao"] == "adsbdb"
        assert result.sources["plane"] == "adsbdb"

    def test_lower_priority_complete_pair_recredits(self):
        import utilities.lookups.routes as rs

        # Issue #161's AAL3082 shape: the top of the chain answered with
        # one end only, a lower provider knows the whole pair.
        first = MagicMock()
        first.lookup_route.return_value = LookupResult.found(RouteInfo(origin="SJU"))
        second = MagicMock()
        second.lookup_route.return_value = LookupResult.found(
            RouteInfo(origin="DFW", destination="SJU")
        )

        result, _answered, hit = rs.run_route_pipeline(
            self.ctx(), [("a", first), ("b", second)]
        )

        # The pair replaced the half answer, provenance and all.
        assert result.origin == "DFW"
        assert result.sources["origin"] == "b"
        assert result.sources["destination"] == "b"
        assert hit == "b"

    def test_detail_fields_credit_the_endpoint_provider(self, monkeypatch):
        """The airports.json fill is local - names inherit the code's source."""
        import utilities.overhead_utilities as ou
        from utilities.lookups.providers.common.airports import fill_airport_details

        monkeypatch.setattr(
            ou,
            "airport_info",
            lambda code: {"name": "Leeds Bradford", "municipality": "Leeds"},
        )

        route = RouteInfo(origin="EGNM")
        route.sources["origin"] = "hexdb"
        assert fill_airport_details(route, "origin") is True

        assert route.origin_name == "Leeds Bradford"
        assert route.sources["origin_name"] == "hexdb"

    def test_credits_survive_the_callsign_cache(self, monkeypatch):
        import utilities.lookups.aircraft as ac
        import utilities.lookups.cache as rc
        import utilities.lookups.routes as rs
        from utilities.lookups.enrichment import enrich

        route_adapter = MagicMock()
        route_adapter.lookup_route.return_value = LookupResult.found(
            RouteInfo(origin="LHR", destination="GLA")
        )
        monkeypatch.setattr(
            rs, "resolve_route_providers", lambda cfg=None: [("hexdb", route_adapter)]
        )
        aircraft_adapter = MagicMock()
        aircraft_adapter.lookup_aircraft.return_value = LookupResult.found(
            AircraftInfo(plane="A320", icao_type="A20N", registration="G-EUXM")
        )
        monkeypatch.setattr(
            ac,
            "lookup_aircraft",
            lambda ctx, cfg=None: aircraft_adapter.lookup_aircraft(ctx).value,
        )

        enrich(
            FlightObservation(
                callsign="BAW123", icao="400f5a", source="tar1090", plane="Airbus"
            )
        )

        payload = rc.get("BAW123", rc.KIND_ROUTE)
        assert payload is not None
        # Only the route pipeline's answer is cached under the callsign -
        # the feed prefill is live data and the airframe fields belong to
        # the mode-s cache.  The pair is credited to its provider.
        credits = payload["sources"]
        assert credits["origin"] == "hexdb"
        assert credits["destination"] == "hexdb"
        # Airport detail fields (filled from the bundled table just before
        # the cache write) inherit the endpoint's provider.
        assert credits["origin_name"] == "hexdb"

        # Reading it back (next poll) keeps the credits with the values.
        from_cache = RouteInfo.from_dict(payload)
        assert from_cache.sources == dict(credits)

    def test_cacheable_strips_airframe_field_credits(self):
        import utilities.lookups.routes as rs

        route = RouteInfo(origin="LHR", destination="GLA", operator_icao="BAW")
        route.sources = {"origin": "hexdb", "operator_icao": "adsbdb", "owner": "hexdb"}

        entry = rs._cacheable(route)

        assert entry["sources"] == {"origin": "hexdb"}


# ---------------------------------------------------------------------------
# Aircraft pipeline provenance
# ---------------------------------------------------------------------------


class TestAircraftPipelineProvenance:
    @pytest.fixture
    def install_providers(self, monkeypatch):
        """Return a helper that patches the aircraft provider resolver."""
        import utilities.lookups.aircraft as ac

        def _install(adapters):
            monkeypatch.setattr(
                ac, "resolve_aircraft_providers", lambda cfg=None: adapters
            )

        return _install

    def test_credits_per_provider(self):
        import utilities.lookups.aircraft as ac

        first = MagicMock()
        first.lookup_aircraft.return_value = LookupResult.found(
            AircraftInfo(plane="C172", registration="G-BSFE")
        )
        second = MagicMock()
        second.lookup_aircraft.return_value = LookupResult.found(
            AircraftInfo(operator_icao="FLY", owner="Flying Club")
        )

        info, _answered, _hit = ac.run_aircraft_pipeline(
            LookupContext(callsign="", mode_s="400f5a"),
            [("hexdb", first), ("adsbdb", second)],
        )

        assert info.sources == {
            "plane": "hexdb",
            "registration": "hexdb",
            "operator_icao": "adsbdb",
            "owner": "adsbdb",
        }

    def test_mode_s_cache_round_trip_keeps_credits(
        self, install_providers, monkeypatch
    ):
        import utilities.lookups.aircraft as ac
        import utilities.lookups.cache as rc

        first = MagicMock()
        first.lookup_aircraft.return_value = LookupResult.found(
            AircraftInfo(plane="C172", registration="G-BSFE", operator_icao="FLY")
        )
        install_providers([("hexdb", first)])

        ctx = LookupContext(callsign="", mode_s="400f5a")
        ac.lookup_aircraft(ctx)

        payload = rc.get("400f5a", rc.KIND_AIRCRAFT)
        assert payload["sources"] == {
            "plane": "hexdb",
            "registration": "hexdb",
            "operator_icao": "hexdb",
        }

        # Next poll: a cache hit reads back through from_dict, credits intact.
        never = MagicMock()
        install_providers([("hexdb", never)])
        again = ac.lookup_aircraft(ctx)
        assert again.sources == payload["sources"]
        never.lookup_aircraft.assert_not_called()

    def test_stale_merge_keeps_fresh_credit(self, install_providers):
        import utilities.lookups.aircraft as ac
        import utilities.lookups.cache as rc

        stale_ts = time.time() - (rc.ttl_for(rc.KIND_AIRCRAFT) + 2 * 86400)
        rc.put(
            "400f5a",
            {
                "plane": "A320",
                "registration": "G-EUXM",
                "operator_icao": "",
                "owner": "",
                "sources": {"plane": "hexdb", "registration": "hexdb"},
            },
            ts=stale_ts,
            kind=rc.KIND_AIRCRAFT,
        )

        adapter = MagicMock()
        adapter.lookup_aircraft.return_value = LookupResult.found(
            AircraftInfo(operator_icao="BAW")
        )
        install_providers([("adsbdb", adapter)])

        ctx = LookupContext(callsign="", mode_s="400f5a")
        info = ac.lookup_aircraft(ctx)

        assert info.plane == "A320"
        assert info.sources["plane"] == "hexdb"  # stale credit from payload
        assert info.sources["operator_icao"] == "adsbdb"  # fresh credit


# ---------------------------------------------------------------------------
# Enrichment + feed prefill provenance
# ---------------------------------------------------------------------------


class TestEnrichmentProvenance:
    def test_build_prefill_credits_the_feed(self):
        from utilities.lookups.enrichment import build_prefill

        obs = FlightObservation(
            callsign="BAW123",
            plane="Airbus A320",
            origin="LHR",
            destination="GLA",
            source="tar1090",
        )

        prefill = build_prefill(obs)

        assert prefill.sources == {
            "plane": "tar1090",
            "origin": "tar1090",
            "destination": "tar1090",
        }

    def test_unstamped_observation_prefill_has_no_credits(self):
        """Constructed observations (tests, future callers) work without one."""
        from utilities.lookups.enrichment import build_prefill

        prefill = build_prefill(FlightObservation(origin="LHR"))

        assert prefill.origin == "LHR"
        assert prefill.sources == {}

    def test_aircraft_fill_moves_provenance(self, monkeypatch):
        import utilities.lookups.aircraft as ac
        import utilities.lookups.routes as rs
        from utilities.lookups.enrichment import enrich

        route_adapter = MagicMock()
        route_adapter.lookup_route.return_value = LookupResult.not_found("nope")
        monkeypatch.setattr(
            rs,
            "resolve_route_providers",
            lambda cfg=None: [("routeprov", route_adapter)],
        )

        credited = AircraftInfo(
            plane="A320",
            registration="G-XLEH",
            operator_icao="BAW",
            owner="British Airways",
        )
        credited.sources = {
            "plane": "adsbdb",
            "registration": "adsbdb",
            "operator_icao": "adsbdb",
            "owner": "adsbdb",
        }
        monkeypatch.setattr(ac, "lookup_aircraft", lambda ctx, cfg=None: credited)

        route = enrich(FlightObservation(callsign="BAW123", icao="400f5a"))

        assert route.plane == "A320"
        assert route.operator_icao == "BAW"
        assert route.sources == {
            "plane": "adsbdb",
            "registration": "adsbdb",
            "operator_icao": "adsbdb",
            "owner": "adsbdb",
        }

    def test_operator_replacement_keeps_value_when_mode_s_blank(self, monkeypatch):
        """A blank mode-s answer must not erase a flight-level operator."""
        import utilities.lookups.aircraft as ac
        import utilities.lookups.routes as rs
        from utilities.lookups.enrichment import enrich

        route_adapter = MagicMock()
        route_adapter.lookup_route.return_value = LookupResult.found(
            RouteInfo(operator_icao="ZZZ", owner="Zoo Air")
        )
        monkeypatch.setattr(
            rs,
            "resolve_route_providers",
            lambda cfg=None: [("routeprov", route_adapter)],
        )

        blank_aircraft = MagicMock()
        blank_aircraft.lookup_aircraft.return_value = LookupResult.found(AircraftInfo())
        monkeypatch.setattr(
            ac,
            "resolve_aircraft_providers",
            lambda cfg=None: [("mode-s", blank_aircraft)],
        )

        route = enrich(FlightObservation(callsign="ZZ123", icao="aabbcc"))

        assert route.operator_icao == "ZZZ"
        assert route.owner == "Zoo Air"


# ---------------------------------------------------------------------------
# Feed stamping
# ---------------------------------------------------------------------------


class TestFetchProvenance:
    def test_fetch_flights_stamps_its_observations(self, monkeypatch):
        import utilities.lookups.flights as fs

        adapter = MagicMock()
        adapter.fetch.return_value = LookupResult.found(
            [FlightObservation(callsign="BAW123"), FlightObservation(callsign="BAW124")]
        )
        monkeypatch.setattr(fs, "_chain", lambda: [("tar1090", adapter)])

        outcome = fs.fetch_flights(object())

        assert outcome.provider_id == "tar1090"
        assert {o.source for o in outcome.observations} == {"tar1090"}


# ---------------------------------------------------------------------------
# Cache page summary
# ---------------------------------------------------------------------------


class TestCachePageSourcesSummary:
    @staticmethod
    def _name(provider_id):
        from utilities.lookups.registry import provider_spec

        return provider_spec(provider_id).name

    def test_groups_by_provider_in_fill_order(self):
        from web.app import _summarise_sources

        summary = _summarise_sources(
            {"plane": "tar1090", "origin": "hexdb", "destination": "hexdb"}
        )

        assert summary == [
            {"provider": self._name("tar1090"), "fields": ["model"]},
            {
                "provider": self._name("hexdb"),
                "fields": ["origin", "destination"],
            },
        ]

    def test_airport_detail_slots_collapse_into_the_endpoint(self):
        from web.app import _summarise_sources

        summary = _summarise_sources(
            {
                "origin": "hexdb",
                "origin_name": "hexdb",
                "origin_municipality": "hexdb",
                "destination": "hexdb",
            }
        )

        assert summary == [
            {
                "provider": self._name("hexdb"),
                "fields": ["origin", "destination"],
            }
        ]

    def test_empty_and_unknown_fields(self):
        from web.app import _summarise_sources

        assert _summarise_sources({}) == []
        assert _summarise_sources(None) == []
        # Unknown fields are hidden rather than crashing the page.
        assert _summarise_sources({"new_field": "hexdb"}) == []
