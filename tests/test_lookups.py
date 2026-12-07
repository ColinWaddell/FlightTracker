"""Tests for the lookups services - pipeline, caching rules, FR24 providers.

Replaces the legacy test_route_lookup.py suite, targeting the new
architecture: lookups.routes / lookups.aircraft services, the provider
adapters, and the FR24 bubble client.
"""

import sys
import time
import types
from unittest.mock import MagicMock

import pytest

from utilities.lookups.results import (
    AircraftInfo,
    FlightObservation,
    FlightQuery,
    LookupContext,
    LookupResult,
    RouteInfo,
)

# ---------------------------------------------------------------------------
# Stub the FlightRadar24 package so client.py's lazy import resolves.
# ---------------------------------------------------------------------------

if "FlightRadar24" not in sys.modules:
    _fr24_pkg = types.ModuleType("FlightRadar24")
    _fr24_api = types.ModuleType("FlightRadar24.api")
    _fr24_api.FlightRadar24API = MagicMock()
    _fr24_pkg.api = _fr24_api
    sys.modules["FlightRadar24"] = _fr24_pkg
    sys.modules["FlightRadar24.api"] = _fr24_api


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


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
    # Rate limiting defaults to off; gating tests re-patch _config with a
    # limiting FakeRateLimitConfig.
    monkeypatch.setattr(rr, "DB_PATH", tmp_path / "ratelimit.sqlite3")
    monkeypatch.setattr(rr, "_conn", None)
    monkeypatch.setattr(rr, "_warned", set())
    monkeypatch.setattr(rr, "_config", lambda: _RateLimitOff())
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


class StubConfig:
    """Minimal Config stand-in for service resolution."""

    def __init__(self, route_providers=None, settings=None):
        self.route_providers = route_providers or []
        self._settings = settings or {}

    def provider_settings(self, pid):
        return dict(self._settings.get(pid, {}))


class _RateLimitOff:
    """Default limiter config: global mode off, no per-provider settings."""

    api_limit_mode = "none"

    def provider_settings(self, pid):
        return {}


class FakeRateLimitConfig:
    """Config stand-in for the limiter: global mode + provider settings."""

    def __init__(self, mode="daily", settings=None):
        self.api_limit_mode = mode
        self._settings = settings or {}

    def provider_settings(self, pid):
        return dict(self._settings.get(pid, {}))


# ---------------------------------------------------------------------------
# hexdb parsing helpers
# ---------------------------------------------------------------------------


class TestParseRoute:
    def test_standard_route(self):
        from utilities.lookups.providers.hexdb.routes import parse_route

        assert parse_route("EGPF-LEMG") == ("EGPF", "LEMG")

    def test_lowercased(self):
        from utilities.lookups.providers.hexdb.routes import parse_route

        assert parse_route("egpf-lemg") == ("EGPF", "LEMG")

    def test_no_separator(self):
        from utilities.lookups.providers.hexdb.routes import parse_route

        assert parse_route("EGPF") == ("", "")

    def test_empty_string(self):
        from utilities.lookups.providers.hexdb.routes import parse_route

        assert parse_route("") == ("", "")


class TestParseAircraftType:
    def test_manufacturer_and_type(self):
        from utilities.lookups.providers.hexdb.aircraft import parse_aircraft_type

        data = {"Manufacturer": "Airbus", "ICAOTypeCode": "A320"}
        assert parse_aircraft_type(data) == "Airbus A320"

    def test_type_only(self):
        from utilities.lookups.providers.hexdb.aircraft import parse_aircraft_type

        assert (
            parse_aircraft_type({"Manufacturer": "", "ICAOTypeCode": "B738"}) == "B738"
        )

    def test_manufacturer_only(self):
        from utilities.lookups.providers.hexdb.aircraft import parse_aircraft_type

        assert (
            parse_aircraft_type({"Manufacturer": "Boeing", "ICAOTypeCode": ""})
            == "Boeing"
        )

    def test_missing_fields(self):
        from utilities.lookups.providers.hexdb.aircraft import parse_aircraft_type

        assert parse_aircraft_type({}) == ""


class TestHexdbParseIcaoType:
    def test_type_code(self):
        from utilities.lookups.providers.hexdb.aircraft import parse_icao_type

        assert parse_icao_type({"ICAOTypeCode": "A20N"}) == "A20N"

    def test_missing_field(self):
        from utilities.lookups.providers.hexdb.aircraft import parse_icao_type

        assert parse_icao_type({}) == ""


class TestHexdbParseOperatorIcao:
    def test_operator_flag_code(self):
        from utilities.lookups.providers.hexdb.aircraft import parse_operator_icao

        assert parse_operator_icao({"OperatorFlagCode": "RYR"}) == "RYR"

    def test_missing_field(self):
        from utilities.lookups.providers.hexdb.aircraft import parse_operator_icao

        assert parse_operator_icao({}) == ""

    def test_malformed_field_rejected(self):
        from utilities.lookups.providers.hexdb.aircraft import parse_operator_icao

        assert parse_operator_icao({"OperatorFlagCode": "G-ABCD"}) == ""


class TestOwnerLookup:
    """Registered owner name - the only identity a GA aircraft has."""

    def test_hexdb_parses_registered_owners(self):
        from utilities.lookups.providers.hexdb.aircraft import parse_owner

        assert (
            parse_owner({"RegisteredOwners": "Leading Edge Flight Training"})
            == "Leading Edge Flight Training"
        )

    def test_hexdb_owner_missing(self):
        from utilities.lookups.providers.hexdb.aircraft import parse_owner

        assert parse_owner({}) == ""


class TestCleanOperatorCode:
    def test_valid_code(self):
        from utilities.lookups.providers.common.operators import clean_operator_code

        assert clean_operator_code("BAW") == "BAW"

    def test_strips_whitespace(self):
        from utilities.lookups.providers.common.operators import clean_operator_code

        assert clean_operator_code(" RYR ") == "RYR"

    def test_rejects_wrong_length(self):
        from utilities.lookups.providers.common.operators import clean_operator_code

        assert clean_operator_code("AB") == ""
        assert clean_operator_code("ABCD") == ""

    def test_rejects_non_alpha(self):
        from utilities.lookups.providers.common.operators import clean_operator_code

        assert clean_operator_code("A1C") == ""

    def test_rejects_blank_and_none(self):
        from utilities.lookups.providers.common.operators import clean_operator_code

        assert clean_operator_code("") == ""
        assert clean_operator_code(None) == ""


# ---------------------------------------------------------------------------
# Route pipeline (run_route_pipeline with stub adapters)
# ---------------------------------------------------------------------------


class TestRoutePipeline:
    def _ctx(self, callsign="BAW123"):
        return LookupContext(callsign=callsign)

    def test_first_found_wins_higher_priority(self):
        import utilities.lookups.routes as rs

        first = MagicMock()
        first.lookup_route.return_value = LookupResult.found(
            RouteInfo(origin="LHR", destination="GLA")
        )
        second = MagicMock()
        second.lookup_route.return_value = LookupResult.found(
            RouteInfo(origin="EDI", destination="MAN", airline_icao="EZ Y")
        )

        result, answered, hit = rs.run_route_pipeline(
            self._ctx(), [("a", first), ("b", second)]
        )

        # Lower-priority providers do not overwrite; blanks fill only.
        assert result.origin == "LHR"
        assert result.destination == "GLA"
        assert hit == "a"
        # The route-only answer isn't flight-level complete (no airline),
        # so the pipeline kept walking for the remaining fields.
        assert second.lookup_route.call_count == 1

    def test_chain_stops_once_flight_level_data_known(self):
        """Route + airline known, airframe fields blank: the chain stops.

        Airframe identity (type/registration) is the mode-s aircraft
        pipeline's job - route providers are never re-queried for it.
        """
        import utilities.lookups.routes as rs

        first = MagicMock()
        first.lookup_route.return_value = LookupResult.found(
            RouteInfo(origin="LHR", destination="GLA", airline_icao="BAW")
        )
        second = MagicMock()

        result, _answered, _hit = rs.run_route_pipeline(
            self._ctx(), [("a", first), ("b", second)]
        )

        assert result.origin == "LHR"
        assert result.airline_icao == "BAW"
        # Flight-level data complete - even though plane/registration are
        # blank, the lower-priority provider is never consulted.
        assert result.plane == ""
        second.lookup_route.assert_not_called()

    def test_merge_fills_blanks_from_lower_priority(self):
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
            self._ctx(), [("a", first), ("b", second)]
        )

        # First answer lacks the airline, so the walk continues and the
        # lower-priority provider's answer fills the blanks.
        assert result.airline_icao == "BAW"
        assert result.plane == "Airbus A320"

    def test_complete_pair_from_lower_priority_replaces_single_end(self):
        import utilities.lookups.routes as rs

        # A half answer from the top of the chain: the newest observed
        # leg for this callsign gave up only its origin (issue #161's
        # AAL3082 - flyitalyadsb answered SJU with no destination).
        first = MagicMock()
        first.lookup_route.return_value = LookupResult.found(RouteInfo(origin="SJU"))
        # A lower provider knows the whole pair (adsb.im: DFW->SJU).
        second = MagicMock()
        second.lookup_route.return_value = LookupResult.found(
            RouteInfo(origin="DFW", destination="SJU", airline_icao="AAL")
        )

        result, _answered, hit = rs.run_route_pipeline(
            self._ctx(), [("a", first), ("b", second)]
        )

        # The coherent pair replaced the half answer wholesale: the old
        # rule would have grafted SJU onto DFW-SJU and drawn SJU->SJU.
        assert result.origin == "DFW"
        assert result.destination == "SJU"
        assert result.airline_icao == "AAL"
        assert hit == "b"

    def test_pair_replacement_moves_the_names_with_the_pair(self):
        import utilities.lookups.routes as rs

        first = MagicMock()
        first.lookup_route.return_value = LookupResult.found(
            RouteInfo(origin="SJU", origin_name="Luis Munoz Marin International")
        )
        second = MagicMock()
        second.lookup_route.return_value = LookupResult.found(
            RouteInfo(
                origin="DFW",
                destination="SJU",
                origin_name="Dallas Fort Worth International",
                destination_name="Luis Munoz Marin International",
            )
        )

        result, _answered, _hit = rs.run_route_pipeline(
            self._ctx(), [("a", first), ("b", second)]
        )

        # Names belong to their endpoint codes - they move wholesale,
        # never stay behind describing the wrong airport.
        assert result.origin_name == "Dallas Fort Worth International"
        assert result.destination_name == "Luis Munoz Marin International"

    def test_single_end_still_fills_blanks_in_priority_order(self):
        import utilities.lookups.routes as rs

        first = MagicMock()
        first.lookup_route.return_value = LookupResult.found(RouteInfo(origin="LHR"))
        second = MagicMock()
        second.lookup_route.return_value = LookupResult.found(
            RouteInfo(destination="GLA")
        )

        result, _answered, hit = rs.run_route_pipeline(
            self._ctx(), [("a", first), ("b", second)]
        )

        # No complete pair on offer: strict priority order applies - the
        # first provider keeps its endpoint, the other fills the blank.
        assert result.origin == "LHR"
        assert result.destination == "GLA"
        assert hit == "a"

    def test_not_found_continues_to_next_provider(self):
        import utilities.lookups.routes as rs

        first = MagicMock()
        first.lookup_route.return_value = LookupResult.not_found("nope")
        second = MagicMock()
        second.lookup_route.return_value = LookupResult.found(
            RouteInfo(origin="GLA", destination="AMS")
        )

        result, answered, hit = rs.run_route_pipeline(
            self._ctx(), [("a", first), ("b", second)]
        )

        assert result.origin == "GLA"
        assert answered is True
        assert hit == "b"

    def test_unavailable_quarantines_and_falls_through(self):
        import utilities.lookups.quarantine as q
        import utilities.lookups.routes as rs

        dead = MagicMock()
        dead.lookup_route.return_value = LookupResult.unavailable("429")
        healthy = MagicMock()
        healthy.lookup_route.return_value = LookupResult.found(
            RouteInfo(origin="GLA", destination="CDG")
        )

        result, answered, _hit = rs.run_route_pipeline(
            self._ctx(), [("dead", dead), ("healthy", healthy)]
        )

        assert result.origin == "GLA"
        assert answered is False  # silence is not ground truth
        assert q.QUARANTINE.is_quarantined("dead")

    def test_provider_crash_treated_as_unavailable(self):
        import utilities.lookups.quarantine as q
        import utilities.lookups.routes as rs

        bad = MagicMock()
        bad.lookup_route.side_effect = RuntimeError("boom")

        result, answered, _hit = rs.run_route_pipeline(self._ctx(), [("bad", bad)])

        assert result.origin == ""
        assert answered is False
        assert q.QUARANTINE.is_quarantined("bad")


# ---------------------------------------------------------------------------
# prefetch_routes (batched per-poll providers)
# ---------------------------------------------------------------------------


class TestPrefetchRoutes:
    def test_batch_capable_provider_receives_every_context(self, monkeypatch):
        import utilities.lookups.routes as rs

        batched = MagicMock()
        plain = MagicMock(spec=["lookup_route"])
        monkeypatch.setattr(
            rs,
            "resolve_route_providers",
            lambda cfg=None: [("adsbim", batched), ("fr24", plain)],
        )
        monkeypatch.setattr(rs.QUARANTINE, "is_quarantined", lambda pid: False)
        monkeypatch.setattr(rs.ratelimit, "gate", lambda pid: True)

        ctx = LookupContext(callsign="BAW123", mode_s="400f5a")
        rs.prefetch_routes([ctx])

        batched.prefetch.assert_called_once_with([ctx])
        plain.lookup_route.assert_not_called()

    def test_quarantined_provider_is_skipped(self, monkeypatch):
        import utilities.lookups.routes as rs

        batched = MagicMock()
        monkeypatch.setattr(
            rs, "resolve_route_providers", lambda cfg=None: [("adsbim", batched)]
        )
        monkeypatch.setattr(rs.QUARANTINE, "is_quarantined", lambda pid: True)

        rs.prefetch_routes([LookupContext(callsign="BAW123")])

        batched.prefetch.assert_not_called()

    def test_rate_limited_provider_is_skipped(self, monkeypatch):
        import utilities.lookups.routes as rs

        batched = MagicMock()
        monkeypatch.setattr(
            rs, "resolve_route_providers", lambda cfg=None: [("adsbim", batched)]
        )
        monkeypatch.setattr(rs.QUARANTINE, "is_quarantined", lambda pid: False)
        monkeypatch.setattr(rs.ratelimit, "gate", lambda pid: False)

        rs.prefetch_routes([LookupContext(callsign="BAW123")])

        batched.prefetch.assert_not_called()

    def test_prefetch_failure_is_swallowed(self, monkeypatch, caplog):
        import logging

        import utilities.lookups.routes as rs

        batched = MagicMock()
        batched.prefetch.side_effect = RuntimeError("boom")
        monkeypatch.setattr(
            rs, "resolve_route_providers", lambda cfg=None: [("adsbim", batched)]
        )
        monkeypatch.setattr(rs.QUARANTINE, "is_quarantined", lambda pid: False)
        monkeypatch.setattr(rs.ratelimit, "gate", lambda pid: True)

        with caplog.at_level(logging.WARNING):
            rs.prefetch_routes([LookupContext(callsign="BAW123")])

        assert "prefetch failed" in caplog.text

    def test_broken_configuration_is_skipped(self, monkeypatch):
        import utilities.lookups.routes as rs

        def broken(cfg=None):
            raise AttributeError("no route providers configured")

        monkeypatch.setattr(rs, "resolve_route_providers", broken)

        # A config the chain cannot resolve from must not break the poll.
        rs.prefetch_routes([LookupContext(callsign="BAW123")])

    def test_no_contexts_never_resolves_the_chain(self, monkeypatch):
        import utilities.lookups.routes as rs

        monkeypatch.setattr(
            rs,
            "resolve_route_providers",
            lambda cfg=None: pytest.fail("chain resolved for an empty poll"),
        )

        rs.prefetch_routes([])


# ---------------------------------------------------------------------------
# lookup_route service (cache interplay)
# ---------------------------------------------------------------------------


class TestLookupRouteService:
    def _providers(self, *adapters):
        return [(f"p{i}", a) for i, a in enumerate(adapters)]

    def test_positive_result_cached_under_callsign(self):
        import utilities.lookups.cache as rc
        import utilities.lookups.routes as rs

        adapter = MagicMock()
        adapter.lookup_route.return_value = LookupResult.found(
            RouteInfo(origin="LHR", destination="GLA", operator_icao="BAW", owner="BA")
        )

        ctx = LookupContext(callsign="BAW123")
        result = rs._run_pipeline_with_cache(ctx, "BAW123", [("a", adapter)])

        assert result.origin == "LHR"
        entry = rc.get("BAW123", rc.KIND_ROUTE)
        assert entry is not None
        assert entry["origin"] == "LHR"
        # operator/owner belong to the airframe, never the callsign key
        assert "operator_icao" not in entry
        assert "owner" not in entry

    def test_all_not_found_caches_miss(self):
        import utilities.lookups.cache as rc
        import utilities.lookups.routes as rs

        adapter = MagicMock()
        adapter.lookup_route.return_value = LookupResult.not_found("no route")

        ctx = LookupContext(callsign="ZZZ999")
        result = rs._run_pipeline_with_cache(ctx, "ZZZ999", [("a", adapter)])

        assert result.origin == ""
        entry = rc.get("ZZZ999", rc.KIND_ROUTE)
        assert entry is not None and entry.get("miss") is True

    def test_unavailable_not_miss_cached(self):
        import utilities.lookups.cache as rc
        import utilities.lookups.routes as rs

        adapter = MagicMock()
        adapter.lookup_route.return_value = LookupResult.unavailable("down")

        ctx = LookupContext(callsign="WWW111")
        rs._run_pipeline_with_cache(ctx, "WWW111", [("a", adapter)])

        assert rc.get("WWW111", rc.KIND_ROUTE) is None

    def test_not_found_walks_chain_without_quarantine(self):
        """(#101) A not-found answer (e.g. AeroAPI rejecting a tail-number
        ident with HTTP 400) must hand the lookup to the next provider and
        leave the provider out of quarantine."""
        import utilities.lookups.routes as rs
        from utilities.lookups.quarantine import QUARANTINE

        first = MagicMock()
        first.lookup_route.return_value = LookupResult.not_found(
            "aeroapi: ident is not in fa_flight_id format"
        )
        second = MagicMock()
        second.lookup_route.return_value = LookupResult.found(
            RouteInfo(origin="LHR", destination="GLA")
        )

        result = rs._run_pipeline_with_cache(
            LookupContext(callsign="N40726"),
            "N40726",
            [("flightaware", first), ("hexdb", second)],
        )

        assert result.destination == "GLA"
        second.lookup_route.assert_called_once()
        assert not QUARANTINE.is_quarantined("flightaware")

    def test_miss_entry_skips_providers(self):
        import utilities.lookups.cache as rc
        import utilities.lookups.routes as rs

        rc.put("ZZZ999", {"miss": True}, ttl=rc.CACHE_TTL_MISS, kind=rc.KIND_ROUTE)
        adapter = MagicMock()

        result = rs.lookup_route(
            LookupContext(callsign="ZZZ999"),
            cfg=StubConfig(route_providers=[{"provider": "a", "enabled": True}]),
        )

        adapter.lookup_route.assert_not_called()
        assert result.origin == ""

    def test_cached_route_returned_without_providers(self):
        import utilities.lookups.cache as rc
        import utilities.lookups.routes as rs

        rc.put(
            "BAW123",
            {
                "origin": "LHR",
                "destination": "GLA",
                "origin_name": "",
                "airline_icao": "BAW",
                "plane": "A319",
                "registration": "G-EUPD",
            },
            kind=rc.KIND_ROUTE,
        )
        adapter = MagicMock()

        result = rs.lookup_route(
            LookupContext(callsign="BAW123"),
            cfg=StubConfig(route_providers=[{"provider": "a", "enabled": True}]),
        )

        adapter.lookup_route.assert_not_called()
        assert result.origin == "LHR"
        assert result.plane == "A319"

    def test_stale_entry_reused_when_providers_fail(self, monkeypatch):
        import utilities.lookups.cache as rc
        import utilities.lookups.routes as rs

        # Seed a stale (expired-but-within-7-days) entry directly.
        stale_ts = time.time() - 2 * rs.cache.CACHE_TTL
        rc.put(
            "BAW123",
            {"origin": "LHR", "destination": "GLA"},
            ts=stale_ts,
            kind=rc.KIND_ROUTE,
        )

        adapter = MagicMock()
        adapter.lookup_route.return_value = LookupResult.not_found("nope")

        ctx = LookupContext(callsign="BAW123")
        result = rs._run_pipeline_with_cache(ctx, "BAW123", [("a", adapter)])

        assert result.origin == "LHR"
        # Re-cached with the timestamp advanced 4h.  (The entry stays past
        # its normal TTL by design - it re-expires quickly so providers are
        # retried again soon - so assert on the raw entry, not get().)
        refreshed_ts = rc.get_stale("BAW123", rc.KIND_ROUTE)["_ts"]
        assert refreshed_ts == pytest.approx(stale_ts + rc.STALE_RECACHE_ADVANCE)

    def test_stale_entry_past_7_days_not_reused(self, monkeypatch):
        import utilities.lookups.cache as rc
        import utilities.lookups.routes as rs

        ancient_ts = time.time() - (rc.CACHE_TTL_STALE + 86400)
        rc.put(
            "BAW123",
            {"origin": "LHR", "destination": "GLA"},
            ts=ancient_ts,
            kind=rc.KIND_ROUTE,
        )

        adapter = MagicMock()
        adapter.lookup_route.return_value = LookupResult.not_found("nope")

        ctx = LookupContext(callsign="BAW123")
        result = rs._run_pipeline_with_cache(ctx, "BAW123", [("a", adapter)])

        assert result.origin == ""
        # A miss was cached instead.
        assert rc.get("BAW123", rc.KIND_ROUTE).get("miss")

    def test_no_providers_dont_cache_miss(self):
        import utilities.lookups.cache as rc
        import utilities.lookups.routes as rs

        ctx = LookupContext(callsign="EMPTYY")
        rs._run_pipeline_with_cache(ctx, "EMPTYY", [])

        assert rc.get("EMPTYY", rc.KIND_ROUTE) is None


# ---------------------------------------------------------------------------
# Gap-fill back-off (cached-but-incomplete routes)
# ---------------------------------------------------------------------------


class TestGapFillBackoff:
    def _seed(self, callsign="BAW123"):
        import utilities.lookups.cache as rc

        rc.put(callsign, {"origin": "LHR"}, kind=rc.KIND_ROUTE)

    def _adapter_filling(self):
        adapter = MagicMock()
        adapter.lookup_route.return_value = LookupResult.found(
            RouteInfo(destination="GLA")
        )
        return adapter

    def _lookup(self, callsign="BAW123", cfg=None):
        import utilities.lookups.routes as rs

        return rs.lookup_route(LookupContext(callsign=callsign), cfg=cfg)

    def test_gapfill_blocked_within_retry_window(self, monkeypatch):
        """A second poll inside the back-off window must not call providers."""
        import utilities.lookups.routes as rs

        monkeypatch.setattr(rs, "_gapfill_last_attempt", {})
        adapter = self._adapter_filling()
        monkeypatch.setattr(
            rs, "resolve_chain", lambda cfg, chains: [("hexdb", adapter)]
        )
        self._seed()

        first = self._lookup()
        assert first.destination == "GLA"
        adapter.lookup_route.assert_called_once()

        # Still incomplete (no airline anywhere) - second poll backs off.
        second = self._lookup()
        assert second.destination == "GLA"  # cached answer still returned
        adapter.lookup_route.assert_called_once()

    def test_gapfill_retries_after_window(self, monkeypatch):
        import time as _time

        import utilities.lookups.routes as rs

        old = _time.monotonic() - rs.GAPFILL_RETRY_SECONDS - 1
        monkeypatch.setattr(rs, "_gapfill_last_attempt", {"BAW123": old})
        adapter = self._adapter_filling()
        monkeypatch.setattr(
            rs, "resolve_chain", lambda cfg, chains: [("hexdb", adapter)]
        )
        self._seed()

        self._lookup()
        adapter.lookup_route.assert_called_once()

    def test_gapfill_independent_per_callsign(self, monkeypatch):
        """One callsign's back-off must not throttle another callsign."""
        import utilities.lookups.routes as rs

        monkeypatch.setattr(rs, "_gapfill_last_attempt", {"OTHER1": time.monotonic()})
        adapter = self._adapter_filling()
        monkeypatch.setattr(
            rs, "resolve_chain", lambda cfg, chains: [("hexdb", adapter)]
        )
        self._seed("BAW123")

        result = self._lookup("BAW123")
        assert result.destination == "GLA"
        adapter.lookup_route.assert_called_once()

    def test_gapfill_complete_pair_replaces_cached_half_route(self, monkeypatch):
        """A cached half-route yields to a provider's complete pair.

        The cache row may hold half of a different leg of the same
        callsign - keeping it would graft the new provider's endpoints
        onto it (issue #161 drew SJU->SJU from exactly such a row).
        """
        import utilities.lookups.cache as rc
        import utilities.lookups.routes as rs

        monkeypatch.setattr(rs, "_gapfill_last_attempt", {})
        adapter = MagicMock()
        adapter.lookup_route.return_value = LookupResult.found(
            RouteInfo(origin="DFW", destination="SJU", airline_icao="AAL")
        )
        monkeypatch.setattr(
            rs, "resolve_chain", lambda cfg, chains: [("hexdb", adapter)]
        )
        self._seed()  # {"origin": "LHR"} - half of an older answer

        result = self._lookup()

        assert result.origin == "DFW"
        assert result.destination == "SJU"
        # The improved entry was re-cached.
        assert rc.get("BAW123", rc.KIND_ROUTE)["origin"] == "DFW"

    def test_gapfill_gate_is_atomic_decision_and_record(self, monkeypatch):
        import utilities.lookups.routes as rs

        monkeypatch.setattr(rs, "_gapfill_last_attempt", {})
        assert rs._gapfill_gate("BAW123") is True
        # The attempt was recorded by the same call that allowed it.
        assert rs._gapfill_gate("BAW123") is False

    def test_first_full_run_arms_the_backoff(self, monkeypatch):
        """The initial cache-miss chain run counts as the first attempt,
        so the next poll doesn't re-walk the chain immediately."""
        import utilities.lookups.routes as rs

        monkeypatch.setattr(rs, "_gapfill_last_attempt", {})
        adapter = self._adapter_filling()
        monkeypatch.setattr(
            rs, "resolve_chain", lambda cfg, chains: [("hexdb", adapter)]
        )

        first = self._lookup(cfg=StubConfig())  # cache miss - full chain runs
        assert first.destination == "GLA"
        adapter.lookup_route.assert_called_once()

        second = self._lookup()  # cached, still incomplete - back off
        assert second.destination == "GLA"
        adapter.lookup_route.assert_called_once()


# ---------------------------------------------------------------------------
# Aircraft pipeline
# ---------------------------------------------------------------------------


class TestAircraftPipeline:
    @pytest.fixture
    def install_providers(self, monkeypatch):
        """Return a helper that patches the aircraft provider resolver."""
        import utilities.lookups.aircraft as ac

        def _install(adapters):
            monkeypatch.setattr(
                ac, "resolve_aircraft_providers", lambda cfg=None: adapters
            )

        return _install

    def test_first_hit_wins(self):
        import utilities.lookups.aircraft as ac

        first = MagicMock()
        first.lookup_aircraft.return_value = LookupResult.found(
            AircraftInfo(plane="C172", registration="G-BSFE")
        )
        second = MagicMock()

        ctx = LookupContext(callsign="", mode_s="400f5a")
        info, answered, hit = ac.run_aircraft_pipeline(
            ctx, [("a", first), ("b", second)]
        )

        assert info.plane == "C172"
        # A C172/G-BSFE answer lacks operator_icao, so the pipeline kept
        # walking to fill the remaining identity fields.
        assert second.lookup_aircraft.call_count == 1
        assert hit == "a"

    def test_identity_only_does_not_stop_chain(self):
        """A provider returning only operator/owner is retained but the
        chain keeps walking for the type (legacy chain behaviour)."""
        import utilities.lookups.aircraft as ac

        identity_only = MagicMock()
        identity_only.lookup_aircraft.return_value = LookupResult.found(
            AircraftInfo(operator_icao="FLY", owner="Flying Club")
        )
        full = MagicMock()
        full.lookup_aircraft.return_value = LookupResult.found(
            AircraftInfo(plane="C172", registration="G-BSFE")
        )

        ctx = LookupContext(callsign="", mode_s="400f5a")
        info, _answered, _hit = ac.run_aircraft_pipeline(
            ctx, [("a", identity_only), ("b", full)]
        )

        # merge_missing keeps the identity fields and fills type/registration
        assert info.plane == "C172"
        assert info.operator_icao == "FLY"
        assert info.owner == "Flying Club"

    def test_blank_result_cached_24h_when_all_answered(self, install_providers):
        import utilities.lookups.aircraft as ac
        import utilities.lookups.cache as rc

        adapter = MagicMock()
        adapter.lookup_aircraft.return_value = LookupResult.not_found("404")
        install_providers([("hexdb", adapter)])

        ctx = LookupContext(callsign="", mode_s="000000")
        info = ac.lookup_aircraft(ctx)

        assert not info.plane
        entry = rc.get("000000", rc.KIND_AIRCRAFT)
        assert entry is not None
        assert entry["plane"] == ""

    def test_unavailable_not_cached(self, install_providers):
        import utilities.lookups.aircraft as ac
        import utilities.lookups.cache as rc

        adapter = MagicMock()
        adapter.lookup_aircraft.return_value = LookupResult.unavailable("dead")
        install_providers([("hexdb", adapter)])

        ctx = LookupContext(callsign="", mode_s="111111")
        ac.lookup_aircraft(ctx)

        assert rc.get("111111", rc.KIND_AIRCRAFT) is None

    def test_cached_positive_short_circuits(self, install_providers):
        import utilities.lookups.aircraft as ac
        import utilities.lookups.cache as rc

        rc.put(
            "400f5a", {"plane": "A320", "registration": "G-EUXM"}, kind=rc.KIND_AIRCRAFT
        )
        adapter = MagicMock()
        install_providers([("hexdb", adapter)])

        ctx = LookupContext(callsign="", mode_s="400f5a")
        info = ac.lookup_aircraft(ctx)

        adapter.lookup_aircraft.assert_not_called()
        assert info.plane == "A320"

    def test_cached_type_code_round_tripped(self, install_providers):
        import utilities.lookups.aircraft as ac
        import utilities.lookups.cache as rc

        rc.put(
            "40772f",
            {"plane": "Airbus A20N", "icao_type": "A20N", "registration": "G-UZHZ"},
            kind=rc.KIND_AIRCRAFT,
        )
        adapter = MagicMock()
        install_providers([("hexdb", adapter)])

        ctx = LookupContext(callsign="", mode_s="40772f")
        info = ac.lookup_aircraft(ctx)

        assert info.icao_type == "A20N"

    def test_cached_entry_without_type_code_reads_back_blank(self, install_providers):
        """Entries written before the icao_type field existed degrade to blank."""
        import utilities.lookups.aircraft as ac
        import utilities.lookups.cache as rc

        rc.put(
            "400f5b",
            {"plane": "A320", "registration": "G-EUXM"},  # no icao_type key
            kind=rc.KIND_AIRCRAFT,
        )
        adapter = MagicMock()
        install_providers([("hexdb", adapter)])

        ctx = LookupContext(callsign="", mode_s="400f5b")
        info = ac.lookup_aircraft(ctx)

        assert info.icao_type == ""

    def test_stale_reused_with_fresh_identity(self, install_providers, monkeypatch):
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
            },
            ts=stale_ts,
            kind=rc.KIND_AIRCRAFT,
        )

        adapter = MagicMock()
        # Fresh answer: nothing useful, but resolves the operator.
        adapter.lookup_aircraft.return_value = LookupResult.found(
            AircraftInfo(operator_icao="BAW")
        )
        install_providers([("hexdb", adapter)])

        ctx = LookupContext(callsign="", mode_s="400f5a")
        info = ac.lookup_aircraft(ctx)

        assert info.plane == "A320"  # stale
        assert info.operator_icao == "BAW"  # fresh beats blank
        # Re-cached with the advanced timestamp.
        assert rc.get_stale("400f5a", rc.KIND_AIRCRAFT)["_ts"] == pytest.approx(
            stale_ts + rc.STALE_RECACHE_ADVANCE
        )


# ---------------------------------------------------------------------------
# FR24 route provider (client mocked)
# ---------------------------------------------------------------------------


def _feed_flight(callsign="BAW123", origin="LHR", dest="GLA", registration="G-EUPX"):
    flight = MagicMock()
    flight.callsign = callsign
    flight.origin_airport_iata = origin
    flight.destination_airport_iata = dest
    flight.registration = registration
    flight.airline_icao = "BAW"
    flight.aircraft_code = "A319"
    return flight


class TestFr24RouteProvider:
    @pytest.fixture
    def client(self):
        client = MagicMock()
        client.recently_missed.return_value = False
        client.match_in_bubble.return_value = None
        return client

    @pytest.fixture
    def provider(self, client, monkeypatch):
        import utilities.lookups.providers.fr24.routes as fr

        monkeypatch.setattr(fr, "get_client", lambda: client)
        from utilities.lookups.providers.fr24.routes import RouteProvider

        return RouteProvider({})

    def test_no_callsign_is_not_found(self, provider):
        result = provider.lookup_route(LookupContext(callsign="", lat=55, lng=-4))
        assert result.is_not_found

    def test_no_position_is_not_found(self, provider):
        result = provider.lookup_route(LookupContext(callsign="BAW123"))
        assert result.is_not_found

    def test_recent_miss_short_circuits(self, provider, client):
        client.recently_missed.return_value = True

        result = provider.lookup_route(LookupContext(callsign="BAW123", lat=55, lng=-4))

        assert result.is_not_found
        client.match_in_bubble.assert_not_called()

    def test_no_bubble_match_records_feed_miss(self, provider, client):
        client.match_in_bubble.return_value = None

        ctx = LookupContext(callsign="ZZZ999", lat=55.0, lng=-4.0, ground_speed_mps=100)
        result = provider.lookup_route(ctx)

        assert result.is_not_found
        client.record_feed_miss.assert_called_once_with("ZZZ999")

    def test_match_found_route(self, provider, client):
        client.match_in_bubble.return_value = _feed_flight()

        ctx = LookupContext(callsign="BAW123", lat=55.0, lng=-4.0)
        result = provider.lookup_route(ctx)

        assert result.is_found
        assert result.value.origin == "LHR"
        assert result.value.destination == "GLA"
        assert result.value.airline_icao == "BAW"
        client.clear_feed_miss.assert_called_once_with("BAW123")

    def test_match_without_route_data_is_not_found(self, provider, client):
        """A matched flight with no route fields doesn't claim FOUND and
        leaves the feed miss cleared (the aircraft provider may still
        resolve the type from the same bubble)."""
        client.match_in_bubble.return_value = _feed_flight(origin="", dest="")

        ctx = LookupContext(callsign="BAW123", lat=55.0, lng=-4.0)
        result = provider.lookup_route(ctx)

        assert result.is_not_found
        client.record_feed_miss.assert_not_called()
        client.clear_feed_miss.assert_not_called()

    def test_qqq_origin_falls_back_to_icao_code(self, provider, client, monkeypatch):
        """FR24 stamps QQQ when an airport has no IATA code (N63VG case);
        the details ICAO (KMQJ) resolves in the bundled database, so the
        ICAO is kept and the airport name fills from the bundled table."""
        client.match_in_bubble.return_value = _feed_flight(
            callsign="N63VG", origin="QQQ", dest="CTY"
        )
        client.flight_details.return_value = {
            "airport": {
                "origin": {"code": {"iata": "QQQ", "icao": "KMQJ"}},
                "destination": {"code": {"iata": "CTY", "icao": "KCTY"}},
            }
        }
        # KMQJ lives in the opt-in full airport table (no-IATA rows).
        from utilities import overhead_utilities as oh

        monkeypatch.setattr(
            oh, "_selected_airports_filename", lambda: "airports-full.json"
        )
        oh.reset_airports_cache()
        try:
            result = provider.lookup_route(
                LookupContext(
                    callsign="N63VG", lat=37.0, lng=-84.7, ground_speed_mps=80
                )
            )
        finally:
            oh.reset_airports_cache()

        assert result.is_found
        assert result.value.origin == "KMQJ"
        assert result.value.origin_name == "Indianapolis Regional Airport"
        assert result.value.destination == "CTY"

    def test_qqq_falls_back_to_bundled_iata_when_known(self, provider, client):
        """When the bundled ICAO->IATA table knows the details ICAO, the
        converted IATA code is preferred over the raw ICAO."""
        client.match_in_bubble.return_value = _feed_flight(origin="QQQ")
        client.flight_details.return_value = {
            "airport": {"origin": {"code": {"iata": "QQQ", "icao": "KCTY"}}}
        }

        result = provider.lookup_route(
            LookupContext(callsign="BAW123", lat=55.0, lng=-4.0)
        )

        assert result.is_found
        assert result.value.origin == "CTY"

    def test_qqq_without_fallback_is_blanked(self, provider, client):
        """No resolvable fallback: the filler slot is blanked (the display
        falls back to journey_blank_filler) while the valid side stays."""
        client.match_in_bubble.return_value = _feed_flight(origin="QQQ", dest="GLA")
        client.flight_details.return_value = None

        result = provider.lookup_route(
            LookupContext(callsign="BAW123", lat=55.0, lng=-4.0)
        )

        assert result.is_found
        assert result.value.origin == ""
        assert result.value.origin_name == ""
        assert result.value.destination == "GLA"

    def test_qqq_destination_without_fallback_is_blanked(self, provider, client):
        client.match_in_bubble.return_value = _feed_flight(origin="LHR", dest="QQQ")
        client.flight_details.return_value = None

        result = provider.lookup_route(
            LookupContext(callsign="BAW123", lat=55.0, lng=-4.0)
        )

        assert result.is_found
        assert result.value.origin == "LHR"
        assert result.value.destination == ""

    def test_all_qqq_without_fallback_is_not_found(self, provider, client):
        client.match_in_bubble.return_value = _feed_flight(origin="QQQ", dest="QQQ")
        client.flight_details.return_value = None

        result = provider.lookup_route(
            LookupContext(callsign="BAW123", lat=55.0, lng=-4.0)
        )

        assert result.is_not_found

    def test_no_details_call_without_filler(self, provider, client):
        """Clean routes must not trigger the (rate-limited) details API."""
        client.match_in_bubble.return_value = _feed_flight()

        result = provider.lookup_route(
            LookupContext(callsign="BAW123", lat=55.0, lng=-4.0)
        )

        assert result.is_found
        client.flight_details.assert_not_called()


# ---------------------------------------------------------------------------
# FR24 aircraft provider (client mocked)
# ---------------------------------------------------------------------------


class TestFr24AircraftProvider:
    @pytest.fixture
    def client(self):
        client = MagicMock()
        client.recently_missed.return_value = False
        client.match_in_bubble.return_value = None
        client.aircraft_model_info.return_value = ("Airbus A319", "A319")
        return client

    @pytest.fixture
    def provider(self, client, monkeypatch):
        import utilities.lookups.providers.fr24.aircraft as fr

        monkeypatch.setattr(fr, "get_client", lambda: client)
        from utilities.lookups.providers.fr24.aircraft import AircraftProvider

        return AircraftProvider({})

    def _ctx(self, want_plane=True):
        return LookupContext(
            callsign="BAW123", lat=55.0, lng=-4.0, want_plane=want_plane
        )

    def test_plane_not_requested_is_not_found(self, provider, client):
        result = provider.lookup_aircraft(self._ctx(want_plane=False))
        assert result.is_not_found
        client.match_in_bubble.assert_not_called()

    def test_no_match_records_miss(self, provider, client):
        client.match_in_bubble.return_value = None
        result = provider.lookup_aircraft(self._ctx())
        assert result.is_not_found
        client.record_feed_miss.assert_called_once()

    def test_model_text_found(self, provider, client):
        client.match_in_bubble.return_value = _feed_flight()
        result = provider.lookup_aircraft(self._ctx())
        assert result.is_found
        assert result.value.plane == "Airbus A319"
        assert result.value.registration == "G-EUPX"
        # The details call's ICAO type code rides along for the body filter.
        assert result.value.icao_type == "A319"

    def test_no_model_text_is_not_found(self, provider, client):
        client.match_in_bubble.return_value = _feed_flight()
        client.aircraft_model_info.return_value = ("", "")
        result = provider.lookup_aircraft(self._ctx())
        assert result.is_not_found


# ---------------------------------------------------------------------------
# FR24 client singleton behaviour
# ---------------------------------------------------------------------------


class TestFr24Client:
    def test_bubble_radius_bounds(self):
        from utilities.lookups.providers.fr24.client import bubble_radius_for

        assert bubble_radius_for(0) == 1000  # baseline
        assert bubble_radius_for(10) == 1000  # 10*30=300 -> baseline
        assert bubble_radius_for(100) == 3000  # 100*30
        assert bubble_radius_for(1000) == 20000  # capped

    def test_bubble_memo_shares_one_feed_call(self):
        from utilities.lookups.providers.fr24 import client as fc

        c = fc.FR24Client()
        api = MagicMock()
        api.get_bounds_by_point.return_value = {"b": 1}
        api.get_flights.return_value = [_feed_flight()]
        c._api = api

        first = c.bubble_flights("BAW123", 55.0, -4.0, 100)
        second = c.bubble_flights("BAW123", 55.0, -4.0, 100)

        assert api.get_flights.call_count == 1
        assert first == second

    def test_miss_ttl_expiry(self, monkeypatch):
        from utilities.lookups.providers.fr24 import client as fc

        c = fc.FR24Client()
        fake_time = [1000.0]
        monkeypatch.setattr(fc.time, "monotonic", lambda: fake_time[0])

        c.record_feed_miss("BAW123")
        assert c.recently_missed("BAW123") is True

        fake_time[0] += fc.MISS_TTL_S + 1
        assert c.recently_missed("BAW123") is False

    def test_get_client_singleton(self):
        from utilities.lookups.providers.fr24 import client as fc

        fc.reset_client()
        assert fc.get_client() is fc.get_client()
        fc.reset_client()
        assert fc._client is None


# ---------------------------------------------------------------------------
# Flights service
# ---------------------------------------------------------------------------


class TestFlightsService:
    def _query(self):
        return FlightQuery(
            zone={"tl_y": 56.0, "tl_x": -5.0, "br_y": 55.0, "br_x": -3.0},
            home=[55.5, -4.0, 6371.0],
        )

    def _patch_resolution(self, monkeypatch, providers):
        """Patch provider resolution so [(pid, adapter)] stubs are used."""
        import utilities.lookups.flights as fs

        monkeypatch.setattr(fs, "_chain", lambda: providers)

    def test_first_provider_answers(self, monkeypatch):
        import utilities.lookups.flights as fs

        obs = [FlightObservation(callsign="BAW123")]
        adapter = MagicMock()
        adapter.fetch.return_value = LookupResult.found(obs)
        self._patch_resolution(monkeypatch, [("fr24", adapter)])

        outcome = fs.fetch_flights(self._query())
        assert outcome.ok is True
        assert outcome.provider_id == "fr24"
        assert outcome.observations == obs

    def test_unavailable_falls_through(self, monkeypatch):
        import utilities.lookups.flights as fs

        dead = MagicMock()
        dead.fetch.return_value = LookupResult.unavailable("429")
        good = MagicMock()
        good.fetch.return_value = LookupResult.found(
            [FlightObservation(callsign="KLM1")]
        )
        self._patch_resolution(monkeypatch, [("dead", dead), ("good", good)])

        outcome = fs.fetch_flights(self._query())
        assert outcome.ok is True
        assert outcome.provider_id == "good"

    def test_all_unavailable_is_error(self, monkeypatch):
        import utilities.lookups.flights as fs

        dead = MagicMock()
        dead.fetch.return_value = LookupResult.unavailable("down")
        self._patch_resolution(monkeypatch, [("dead", dead)])

        outcome = fs.fetch_flights(self._query())
        assert outcome.ok is False
        assert outcome.errors

    def test_empty_list_is_ok_empty_sky(self, monkeypatch):
        import utilities.lookups.flights as fs

        adapter = MagicMock()
        adapter.fetch.return_value = LookupResult.found([])
        self._patch_resolution(monkeypatch, [("empty", adapter)])

        outcome = fs.fetch_flights(self._query())
        assert outcome.ok is True
        assert outcome.observations == []

    def test_quarantined_provider_skipped(self, monkeypatch):
        import utilities.lookups.flights as fs
        from utilities.lookups.quarantine import QUARANTINE

        QUARANTINE.record_failure("skipped")
        skipped = MagicMock()
        healthy = MagicMock()
        healthy.fetch.return_value = LookupResult.found(
            [FlightObservation(callsign="X")]
        )
        self._patch_resolution(
            monkeypatch, [("skipped", skipped), ("healthy", healthy)]
        )

        outcome = fs.fetch_flights(self._query())
        skipped.fetch.assert_not_called()
        assert outcome.provider_id == "healthy"

    def test_adapter_crash_quarantines(self, monkeypatch):
        import utilities.lookups.flights as fs
        from utilities.lookups.quarantine import QUARANTINE

        crashy = MagicMock()
        crashy.fetch.side_effect = RuntimeError("boom")
        self._patch_resolution(monkeypatch, [("crashy", crashy)])

        outcome = fs.fetch_flights(self._query())
        assert outcome.ok is False
        assert QUARANTINE.is_quarantined("crashy")


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------


class TestRegistry:
    def test_normalise_drops_unknown_provider(self):
        from utilities.lookups.registry import normalise_provider_list

        clean, warnings = normalise_provider_list(
            [{"provider": "nosuch", "enabled": True}], "flights"
        )
        assert clean == []
        assert warnings

    def test_normalise_drops_capability_mismatch(self):
        from utilities.lookups.registry import normalise_provider_list

        # hexdb cannot serve flights
        clean, _warnings = normalise_provider_list(
            [{"provider": "hexdb", "enabled": True}], "flights"
        )
        assert clean == []

    def test_normalise_coerces_enabled_to_bool(self):
        from utilities.lookups.registry import normalise_provider_list

        clean, _warnings = normalise_provider_list(
            [{"provider": "fr24", "enabled": "yes"}], "flights"
        )
        assert clean == [{"provider": "fr24", "enabled": True}]

    def test_normalise_dedupes(self):
        from utilities.lookups.registry import normalise_provider_list

        clean, warnings = normalise_provider_list(
            [
                {"provider": "fr24", "enabled": True},
                {"provider": "fr24", "enabled": False},
            ],
            "flights",
        )
        assert len(clean) == 1
        assert clean[0]["enabled"] is True

    def test_catalogue_capabilities(self):
        from utilities.lookups.registry import PROVIDERS

        assert "flights" in PROVIDERS["fr24"].capabilities
        assert "routes" in PROVIDERS["fr24"].capabilities
        assert "aircraft" in PROVIDERS["fr24"].capabilities
        assert "flights" in PROVIDERS["tar1090"].capabilities
        assert "routes" not in PROVIDERS["tar1090"].capabilities
        assert "routes" in PROVIDERS["hexdb"].capabilities
        assert "aircraft" in PROVIDERS["hexdb"].capabilities
        assert "flights" not in PROVIDERS["adsbdb"].capabilities
        assert "flights" in PROVIDERS["flyitalyadsb"].capabilities
        assert "routes" in PROVIDERS["flyitalyadsb"].capabilities
        assert "aircraft" in PROVIDERS["flyitalyadsb"].capabilities


# ---------------------------------------------------------------------------
# Enrichment
# ---------------------------------------------------------------------------


class TestEnrichment:
    def test_prefill_priority_over_providers(self, monkeypatch):
        import utilities.lookups.routes as rs
        from utilities.lookups.enrichment import enrich

        adapter = MagicMock()
        adapter.lookup_route.return_value = LookupResult.found(
            RouteInfo(origin="EDI", destination="MAN")  # must NOT win
        )

        def fake_resolver(cfg=None):
            return [("hexdb", adapter)]

        monkeypatch.setattr(rs, "resolve_route_providers", fake_resolver)

        obs = FlightObservation(
            callsign="BAW123",
            icao="400f5a",
            latitude=55.9,
            longitude=-4.3,
            origin="LHR",
            destination="GLA",
        )
        route = enrich(obs)
        assert route.origin == "LHR"
        assert route.destination == "GLA"

    def test_operator_icao_replaced_by_aircraft_pipeline(self, monkeypatch):
        import utilities.lookups.aircraft as ac
        import utilities.lookups.routes as rs
        from utilities.lookups.enrichment import enrich

        # The route pipeline is unavailable for the callsign; a distinct
        # (non-quarantined) provider supplies the airframe answer.
        route_adapter = MagicMock()
        route_adapter.lookup_route.return_value = LookupResult.unavailable("none")

        monkeypatch.setattr(
            rs,
            "resolve_route_providers",
            lambda cfg=None: [("routeprov", route_adapter)],
        )

        aircraft_adapter = MagicMock()
        aircraft_adapter.lookup_aircraft.return_value = LookupResult.found(
            AircraftInfo(
                plane="A320",
                icao_type="A20N",
                registration="G-XLEH",
                operator_icao="BAW",
            )
        )
        monkeypatch.setattr(
            ac,
            "resolve_aircraft_providers",
            lambda cfg=None: [("aircraftprov", aircraft_adapter)],
        )

        obs = FlightObservation(callsign="BAW123", icao="400f5a")
        route = enrich(obs)
        assert route.plane == "A320"
        assert route.icao_type == "A20N"
        assert route.operator_icao == "BAW"

    def test_prefill_type_code_beats_providers(self, monkeypatch):
        """A feed's own type designator is the final answer for the airframe."""
        import utilities.lookups.aircraft as ac
        import utilities.lookups.routes as rs
        from utilities.lookups.enrichment import enrich

        route_adapter = MagicMock()
        route_adapter.lookup_route.return_value = LookupResult.unavailable("none")

        monkeypatch.setattr(
            rs,
            "resolve_route_providers",
            lambda cfg=None: [("routeprov", route_adapter)],
        )

        aircraft_adapter = MagicMock()
        aircraft_adapter.lookup_aircraft.return_value = LookupResult.found(
            AircraftInfo(plane="A320", icao_type="A320", registration="G-EUXM")
        )
        monkeypatch.setattr(
            ac,
            "resolve_aircraft_providers",
            lambda cfg=None: [("aircraftprov", aircraft_adapter)],
        )

        obs = FlightObservation(callsign="BAW123", icao="400f5a", icao_type="A20N")
        route = enrich(obs)
        assert route.icao_type == "A20N"

    def test_names_prefill_beats_cached_half_answer(self, monkeypatch):
        """#151: a registration-only cached airframe can't blank the plane field.

        The reporter's tar1090 record carries the type designator but their
        receiver database has no desc row, so the bundled designator->name
        table names the airframe locally.  A mode-s cache entry (7-day TTL)
        holding only the registration must never overwrite that prefill - and
        a flight the table can name no longer advertises want_plane to the
        provider whose job is to spend calls naming it.
        """
        import utilities.lookups.aircraft as ac
        import utilities.lookups.routes as rs
        from utilities.lookups.enrichment import build_context, enrich

        route_adapter = MagicMock()
        route_adapter.lookup_route.return_value = LookupResult.unavailable("none")

        monkeypatch.setattr(
            rs,
            "resolve_route_providers",
            lambda cfg=None: [("routeprov", route_adapter)],
        )

        aircraft_adapter = MagicMock()
        aircraft_adapter.lookup_aircraft.return_value = LookupResult.found(
            AircraftInfo(plane="", icao_type="", registration="N886QS")
        )
        monkeypatch.setattr(
            ac,
            "resolve_aircraft_providers",
            lambda cfg=None: [("aircraftprov", aircraft_adapter)],
        )

        obs = FlightObservation(
            callsign="EJA886",
            icao="ac358e",
            plane="Cessna Citation Longitude",
            icao_type="C700",
            registration="N886QS",
        )
        assert build_context(obs).want_plane is False

        route = enrich(obs)

        assert route.plane == "Cessna Citation Longitude"
        assert route.registration == "N886QS"
        # the chain still ran once for the registered-operator gap
        aircraft_adapter.lookup_aircraft.assert_called_once()

    def test_no_callsign_still_enriches_airframe(self, monkeypatch):
        """GA aircraft without a callsign still get their type resolved."""
        import utilities.lookups.aircraft as ac
        from utilities.lookups.enrichment import enrich

        aircraft_adapter = MagicMock()
        aircraft_adapter.lookup_aircraft.return_value = LookupResult.found(
            AircraftInfo(plane="C172", registration="G-BSFE")
        )
        monkeypatch.setattr(
            ac,
            "resolve_aircraft_providers",
            lambda cfg=None: [("hexdb", aircraft_adapter)],
        )

        obs = FlightObservation(callsign="", icao="400f5a")
        route = enrich(obs)
        assert route.plane == "C172"

    def test_aircraft_pipeline_runs_when_route_complete(self, monkeypatch):
        """Route fully known but airframe identity missing: the aircraft
        pipeline still runs (route completeness no longer gates it)."""
        import utilities.lookups.aircraft as ac
        import utilities.lookups.routes as rs
        from utilities.lookups.enrichment import enrich

        route_adapter = MagicMock()
        route_adapter.lookup_route.return_value = LookupResult.found(
            RouteInfo(
                origin="LHR",
                destination="GLA",
                airline_icao="BAW",
                plane="A320",
                registration="G-XLEH",
            )
        )
        monkeypatch.setattr(
            rs,
            "resolve_route_providers",
            lambda cfg=None: [("routeprov", route_adapter)],
        )

        aircraft_adapter = MagicMock()
        aircraft_adapter.lookup_aircraft.return_value = LookupResult.found(
            AircraftInfo(operator_icao="BAW", owner="British Airways")
        )
        monkeypatch.setattr(
            ac,
            "resolve_aircraft_providers",
            lambda cfg=None: [("aircraftprov", aircraft_adapter)],
        )

        obs = FlightObservation(callsign="BAW123", icao="400f5a")
        route = enrich(obs)
        # Route is flight-level complete, yet the operator was still filled
        # by the mode-s lookup (authoritative for the airframe).
        aircraft_adapter.lookup_aircraft.assert_called_once()
        assert route.operator_icao == "BAW"

    def test_aircraft_pipeline_skipped_when_identity_complete(self, monkeypatch):
        """Type, registration and operator all known: no aircraft lookup."""
        import utilities.lookups.aircraft as ac
        import utilities.lookups.routes as rs
        from utilities.lookups.enrichment import enrich

        route_adapter = MagicMock()
        route_adapter.lookup_route.return_value = LookupResult.found(
            RouteInfo(
                origin="LHR",
                destination="GLA",
                airline_icao="BAW",
                plane="A320",
                registration="G-XLEH",
                operator_icao="BAW",
                owner="British Airways",
            )
        )
        monkeypatch.setattr(
            rs,
            "resolve_route_providers",
            lambda cfg=None: [("routeprov", route_adapter)],
        )

        aircraft_adapter = MagicMock()
        monkeypatch.setattr(
            ac,
            "resolve_aircraft_providers",
            lambda cfg=None: [("aircraftprov", aircraft_adapter)],
        )

        obs = FlightObservation(callsign="BAW123", icao="400f5a")
        route = enrich(obs)
        aircraft_adapter.lookup_aircraft.assert_not_called()
        assert route.plane == "A320"
        assert route.operator_icao == "BAW"


# ---------------------------------------------------------------------------
# ICAO->IATA conversion + hexdb airport enrichment (real bundled table)
# ---------------------------------------------------------------------------


class TestIcaoToIata:
    def test_known_code(self):
        from utilities.lookups.providers.common.airports import icao_to_iata_code

        assert icao_to_iata_code("EGPF") == "GLA"

    def test_unknown_code_returns_empty(self):
        from utilities.lookups.providers.common.airports import icao_to_iata_code

        assert icao_to_iata_code("ZZZZ") == ""

    def test_blank_and_none(self):
        from utilities.lookups.providers.common.airports import icao_to_iata_code

        assert icao_to_iata_code("") == ""
        assert icao_to_iata_code(None) == ""

    def test_lowercase_normalised(self):
        from utilities.lookups.providers.common.airports import icao_to_iata_code

        assert icao_to_iata_code("egpf") == "GLA"


class TestHexdbRouteLookup:
    """End-to-end route adapter test with a stubbed HTTP layer."""

    @pytest.fixture
    def adapter(self):
        from utilities.lookups.providers.hexdb.routes import RouteProvider

        return RouteProvider({})

    def test_route_found_and_enriched(self, adapter, monkeypatch):
        from utilities.lookups.providers.hexdb import routes as hex_routes

        response = MagicMock()
        response.status_code = 200
        response.json.return_value = {"route": "EGPF-EGAA"}
        monkeypatch.setattr(hex_routes, "_get", lambda url, timeout=10: response)

        result = adapter.lookup_route(LookupContext(callsign="BAW123"))

        assert result.is_found
        # ICAO codes converted via the bundled table (EGPF->GLA, EGAA->BFS)
        assert result.value.origin == "GLA"
        assert result.value.destination == "BFS"
        # Airport names enriched from the bundled airports.json
        assert result.value.origin_name != ""
        assert result.value.destination_name != ""

    def test_404_is_not_found(self, adapter, monkeypatch):
        from utilities.lookups.providers.hexdb import routes as hex_routes

        response = MagicMock()
        response.status_code = 404
        monkeypatch.setattr(hex_routes, "_get", lambda url, timeout=10: response)

        result = adapter.lookup_route(LookupContext(callsign="ZZZ999"))
        assert result.is_not_found

    def test_unconvertible_codes_are_not_found(self, adapter, monkeypatch):
        from utilities.lookups.providers.hexdb import routes as hex_routes

        response = MagicMock()
        response.status_code = 200
        response.json.return_value = {"route": "ZZZZ-QQQQ"}
        monkeypatch.setattr(hex_routes, "_get", lambda url, timeout=10: response)

        result = adapter.lookup_route(LookupContext(callsign="BAW123"))
        assert result.is_not_found

    def test_connection_error_is_unavailable(self, adapter, monkeypatch):
        from requests.exceptions import ConnectionError as ReqConnError

        from utilities.lookups.providers.hexdb import routes as hex_routes

        def boom(url, timeout=10):
            raise ReqConnError("nope")

        monkeypatch.setattr(hex_routes, "_get", boom)

        result = adapter.lookup_route(LookupContext(callsign="BAW123"))
        assert result.is_unavailable


# ---------------------------------------------------------------------------
# Provider usage tallies
# ---------------------------------------------------------------------------


def _provider_tallies(us, kind, provider):
    """Flush and return the summary bucket for one provider (or None)."""
    us.flush()
    result = us.summary()
    return result["providers"].get(kind, {}).get(provider)


def _cache_tallies(us, kind):
    us.flush()
    return us.summary()["cache"][kind]


class TestRouteUsageTallies:
    def test_found_records_attempt_only(self):
        import utilities.lookups.routes as rs

        adapter = MagicMock()
        adapter.lookup_route.return_value = LookupResult.found(
            RouteInfo(origin="LHR", destination="GLA", operator_icao="BAW", owner="BA")
        )
        rs._run_pipeline_with_cache(
            LookupContext(callsign="BAW123"), "BAW123", [("a", adapter)]
        )

        import utilities.lookups.usage as us

        assert _provider_tallies(us, "routes", "a") == {"attempts": 1, "no_results": 0}

    def test_not_found_records_attempt_and_no_result(self):
        import utilities.lookups.routes as rs

        adapter = MagicMock()
        adapter.lookup_route.return_value = LookupResult.not_found("nope")
        rs._run_pipeline_with_cache(
            LookupContext(callsign="ZZZ999"), "ZZZ999", [("a", adapter)]
        )

        import utilities.lookups.usage as us

        assert _provider_tallies(us, "routes", "a") == {"attempts": 1, "no_results": 1}

    def test_unavailable_records_attempt_only(self):
        import utilities.lookups.routes as rs

        adapter = MagicMock()
        adapter.lookup_route.return_value = LookupResult.unavailable("down")
        rs._run_pipeline_with_cache(
            LookupContext(callsign="WWW111"), "WWW111", [("a", adapter)]
        )

        import utilities.lookups.usage as us

        assert _provider_tallies(us, "routes", "a") == {"attempts": 1, "no_results": 0}

    def test_crash_records_attempt_only(self):
        import utilities.lookups.routes as rs

        adapter = MagicMock()
        adapter.lookup_route.side_effect = Exception("boom")
        rs._run_pipeline_with_cache(
            LookupContext(callsign="EXPLODE"), "EXPLODE", [("a", adapter)]
        )

        import utilities.lookups.usage as us

        assert _provider_tallies(us, "routes", "a") == {"attempts": 1, "no_results": 0}


class TestAircraftUsageTallies:
    def _install(self, monkeypatch, providers):
        import utilities.lookups.aircraft as ac

        monkeypatch.setattr(
            ac, "resolve_aircraft_providers", lambda cfg=None: providers
        )

    def test_found_records_attempt_only(self, monkeypatch):
        import utilities.lookups.aircraft as ac

        adapter = MagicMock()
        adapter.lookup_aircraft.return_value = LookupResult.found(
            AircraftInfo(plane="C172", registration="G-BSFE")
        )
        self._install(monkeypatch, [("a", adapter)])
        ac.lookup_aircraft(LookupContext(callsign="", mode_s="400f5a"))

        import utilities.lookups.usage as us

        assert _provider_tallies(us, "aircraft", "a") == {
            "attempts": 1,
            "no_results": 0,
        }

    def test_not_found_records_no_result(self, monkeypatch):
        import utilities.lookups.aircraft as ac

        adapter = MagicMock()
        adapter.lookup_aircraft.return_value = LookupResult.not_found("404")
        self._install(monkeypatch, [("a", adapter)])
        ac.lookup_aircraft(LookupContext(callsign="", mode_s="000000"))

        import utilities.lookups.usage as us

        assert _provider_tallies(us, "aircraft", "a") == {
            "attempts": 1,
            "no_results": 1,
        }


class TestFlightsUsageTallies:
    def _query(self):
        return FlightQuery(
            zone={"tl_y": 56.0, "tl_x": -5.0, "br_y": 55.0, "br_x": -3.0},
            home=[55.5, -4.0, 6371.0],
        )

    def test_found_observations_sum(self, monkeypatch):
        import utilities.lookups.flights as fs

        obs = [
            FlightObservation(callsign="BAW1"),
            FlightObservation(callsign="BAW2"),
            FlightObservation(callsign="BAW3"),
        ]
        adapter = MagicMock()
        adapter.fetch.return_value = LookupResult.found(obs)
        monkeypatch.setattr(fs, "_chain", lambda: [("fr24", adapter)])

        outcome = fs.fetch_flights(self._query())
        assert outcome.ok is True

        import utilities.lookups.usage as us

        assert _provider_tallies(us, "flights", "fr24") == {
            "api_calls": 1,
            "aircraft": 3,
        }

    def test_empty_sky_counts_call_only(self, monkeypatch):
        import utilities.lookups.flights as fs

        adapter = MagicMock()
        adapter.fetch.return_value = LookupResult.found([])
        monkeypatch.setattr(fs, "_chain", lambda: [("fr24", adapter)])

        assert fs.fetch_flights(self._query()).ok is True

        import utilities.lookups.usage as us

        assert _provider_tallies(us, "flights", "fr24") == {
            "api_calls": 1,
            "aircraft": 0,
        }

    def test_unavailable_counts_call_only(self, monkeypatch):
        import utilities.lookups.flights as fs
        import utilities.lookups.usage as us

        adapter = MagicMock()
        adapter.fetch.return_value = LookupResult.unavailable("503")
        monkeypatch.setattr(fs, "_chain", lambda: [("dead", adapter)])

        assert fs.fetch_flights(self._query()).ok is False

        assert _provider_tallies(us, "flights", "dead") == {
            "api_calls": 1,
            "aircraft": 0,
        }


class TestCacheUsageTallies:
    def test_cached_complete_route_is_hit_without_providers(self):
        import utilities.lookups.cache as rc
        import utilities.lookups.routes as rs

        adapter = MagicMock()
        rc.put(
            "BAW123",
            {
                "origin": "LHR",
                "destination": "GLA",
                "plane": "A319",
                "registration": "G-EUPD",
            },
            kind=rc.KIND_ROUTE,
        )
        rs.lookup_route(
            LookupContext(callsign="BAW123"),
            cfg=StubConfig(route_providers=[]),
        )

        import utilities.lookups.usage as us

        assert _cache_tallies(us, "routes") == {"hits": 1, "misses": 0}
        adapter.lookup_route.assert_not_called()

    def test_uncached_route_is_miss(self):
        import utilities.lookups.routes as rs

        rs.lookup_route(
            LookupContext(callsign="ZZZ999"),
            cfg=StubConfig(route_providers=[]),
        )

        import utilities.lookups.usage as us

        assert _cache_tallies(us, "routes") == {"hits": 0, "misses": 1}

    def test_negative_entry_counts_as_hit(self):
        import utilities.lookups.cache as rc
        import utilities.lookups.routes as rs

        rc.put("ZZZ999", {"miss": True}, ttl=rc.CACHE_TTL_MISS, kind=rc.KIND_ROUTE)
        rs.lookup_route(
            LookupContext(callsign="ZZZ999"),
            cfg=StubConfig(route_providers=[{"provider": "a", "enabled": True}]),
        )

        import utilities.lookups.usage as us

        assert _cache_tallies(us, "routes") == {"hits": 1, "misses": 0}
        assert us.summary()["providers"]["routes"] == {}

    def test_blank_aircraft_entry_is_hit(self):
        import utilities.lookups.aircraft as ac
        import utilities.lookups.cache as rc

        rc.put("400f5a", {}, kind=rc.KIND_AIRCRAFT)
        ac.lookup_aircraft(LookupContext(callsign="", mode_s="400f5a"))

        import utilities.lookups.usage as us

        assert _cache_tallies(us, "aircraft") == {"hits": 1, "misses": 0}

    def test_gap_fill_records_hit_and_attempt(self, monkeypatch):
        """A cached-but-incomplete route hits the cache AND still calls providers."""
        import utilities.lookups.cache as rc
        import utilities.lookups.routes as rs

        # Fresh throttle state - the table is module-level and shared.
        monkeypatch.setattr(rs, "_gapfill_last_attempt", {})

        rc.put("BAW123", {"origin": "LHR"}, kind=rc.KIND_ROUTE)
        adapter = MagicMock()
        adapter.lookup_route.return_value = LookupResult.found(
            RouteInfo(destination="GLA")
        )
        monkeypatch.setattr(
            rs, "resolve_chain", lambda cfg, chains: [("hexdb", adapter)]
        )

        result = rs.lookup_route(LookupContext(callsign="BAW123"), cfg=StubConfig())
        assert result.destination == "GLA"

        import utilities.lookups.usage as us

        assert _cache_tallies(us, "routes")["hits"] == 1
        assert _provider_tallies(us, "routes", "hexdb") == {
            "attempts": 1,
            "no_results": 0,
        }


# ---------------------------------------------------------------------------
# Rate limiting (see utilities/lookups/ratelimit.py)
#
# The limiter gates all three lookup pipelines.  Over-limit behaves
# exactly like a quarantine-skip: fall through to lower-priority
# providers, no quarantine recorded, never cached as a miss.
# ---------------------------------------------------------------------------


class TestRateLimitGating:
    def _ctx(self, callsign="BAW123", mode_s="400000"):
        return LookupContext(callsign=callsign, mode_s=mode_s)

    def _query(self):
        return FlightQuery(
            zone={"tl_y": 56.0, "tl_x": -5.0, "br_y": 55.0, "br_x": -3.0},
            home=[55.5, -4.0, 6371.0],
        )

    @staticmethod
    def _enable(monkeypatch, rr, pids, limit=1, mode="daily"):
        """Turn daily limiting on for *pids* with one allowed call each."""
        settings = {
            pid: {"api_limiting_enabled": True, "api_limit": limit} for pid in pids
        }
        monkeypatch.setattr(rr, "_config", lambda: FakeRateLimitConfig(mode, settings))

    # --- routes ------------------------------------------------------------

    def test_route_pipeline_skips_over_limit_provider(self, monkeypatch):
        import utilities.lookups.ratelimit as rr
        import utilities.lookups.routes as rs

        self._enable(monkeypatch, rr, ["limited", "healthy"])
        rr.gate("limited")  # burn the single allowed call

        limited = MagicMock()
        healthy = MagicMock()
        healthy.lookup_route.return_value = LookupResult.found(
            RouteInfo(origin="EDI", destination="MAN")
        )

        result, answered, hit = rs.run_route_pipeline(
            self._ctx(), [("limited", limited), ("healthy", healthy)]
        )

        limited.lookup_route.assert_not_called()
        assert result.origin == "EDI"
        assert result.destination == "MAN"
        assert hit == "healthy"

    def test_route_pipeline_skip_is_not_quarantined(self, monkeypatch):
        import utilities.lookups.ratelimit as rr
        import utilities.lookups.routes as rs

        self._enable(monkeypatch, rr, ["limited"])
        rr.gate("limited")

        limited = MagicMock()
        result, answered, _hit = rs.run_route_pipeline(
            self._ctx(), [("limited", limited)]
        )

        assert result == RouteInfo()
        assert answered is False
        limited.lookup_route.assert_not_called()
        # The limiter's skip never quarantines the provider.
        from utilities.lookups.quarantine import QUARANTINE

        assert not QUARANTINE.is_quarantined("limited")

    def test_lookup_route_never_cached_as_miss_when_over_limit(self, monkeypatch):
        """The limiter's silence is not ground truth - no miss entry."""
        import utilities.lookups.cache as rc
        import utilities.lookups.ratelimit as rr
        import utilities.lookups.routes as rs

        self._enable(monkeypatch, rr, ["limited"])
        rr.gate("limited")

        limited = MagicMock()
        # Single-provider chain, exactly what a CLI forced-provider
        # lookup produces - forced lookups are gated too.
        monkeypatch.setattr(
            rs, "resolve_chain", lambda cfg, cap: [("limited", limited)]
        )

        result = rs.lookup_route(self._ctx())

        assert not (result.origin or result.destination)
        assert rc.get("BAW123", rc.KIND_ROUTE) is None

    def test_lookup_route_still_caches_miss_when_limiting_off(self, monkeypatch):
        """Sanity: with limiting off the usual all-answered miss rule holds."""
        import utilities.lookups.cache as rc
        import utilities.lookups.routes as rs

        empty = MagicMock()
        empty.lookup_route.return_value = LookupResult.not_found()
        monkeypatch.setattr(rs, "resolve_chain", lambda cfg, cap: [("e", empty)])

        result = rs.lookup_route(self._ctx())

        assert not (result.origin or result.destination)
        assert rc.get("BAW123", rc.KIND_ROUTE) == {"miss": True}

    # --- aircraft ----------------------------------------------------------

    def test_aircraft_pipeline_skips_over_limit_provider(self, monkeypatch):
        import utilities.lookups.aircraft as aircraft_service
        import utilities.lookups.ratelimit as rr

        self._enable(monkeypatch, rr, ["limited", "healthy"])
        rr.gate("limited")

        limited = MagicMock()
        healthy = MagicMock()
        healthy.lookup_aircraft.return_value = LookupResult.found(
            AircraftInfo(plane="B738")
        )

        info, _answered, hit = aircraft_service.run_aircraft_pipeline(
            self._ctx(), [("limited", limited), ("healthy", healthy)]
        )

        limited.lookup_aircraft.assert_not_called()
        assert info.plane == "B738"
        assert hit == "healthy"

    # --- flights -----------------------------------------------------------

    def test_fetch_flights_skips_over_limit_provider(self, monkeypatch):
        import utilities.lookups.flights as fs
        import utilities.lookups.ratelimit as rr

        self._enable(monkeypatch, rr, ["limited", "healthy"])
        rr.gate("limited")

        limited = MagicMock()
        healthy = MagicMock()
        healthy.fetch.return_value = LookupResult.found(
            [FlightObservation(callsign="BAW123")]
        )
        monkeypatch.setattr(
            fs, "_chain", lambda: [("limited", limited), ("healthy", healthy)]
        )

        outcome = fs.fetch_flights(self._query())

        limited.fetch.assert_not_called()
        assert outcome.ok is True
        assert outcome.provider_id == "healthy"

    def test_fetch_flights_all_over_limit_reports_the_providers(self, monkeypatch):
        import utilities.lookups.flights as fs
        import utilities.lookups.ratelimit as rr

        self._enable(monkeypatch, rr, ["limited"])
        rr.gate("limited")

        limited = MagicMock()
        monkeypatch.setattr(fs, "_chain", lambda: [("limited", limited)])

        outcome = fs.fetch_flights(self._query())

        assert outcome.ok is False
        assert any("limit" in err for err in outcome.errors)

    # --- the limiter is bypassed entirely when off -------------------------

    def test_mode_none_costs_nothing(self, monkeypatch):
        import utilities.lookups.ratelimit as rr
        import utilities.lookups.routes as rs

        adapter = MagicMock()
        adapter.lookup_route.return_value = LookupResult.found(RouteInfo(origin="LHR"))
        rs.run_route_pipeline(self._ctx(), [("a", adapter)])

        # Mode "none": the store was never even opened.
        assert rr._conn is None

    def test_startup_ping_probe_consumes_no_quota(self, monkeypatch):
        """Startup reachability probes never pass through the pipelines."""
        import utilities.lookups.ratelimit as rr
        import utilities.lookups.routes as rs

        self._enable(monkeypatch, rr, ["probed"])
        adapter = MagicMock()
        adapter.ping.return_value = True
        monkeypatch.setattr(rs, "resolve_chain", lambda cfg, cap: [("probed", adapter)])

        assert rs.check_routing() is True
        adapter.ping.assert_called_once()
        # The probe did not count against the provider's limit.
        assert rr._conn is None


# ---------------------------------------------------------------------------
# Per-provider polling rate
# ---------------------------------------------------------------------------


class TestPollingDescriptors:
    """The shared polling_interval field on flight provider descriptors."""

    # The shipped rates (formerly flights.REFRESH_INTERVALS), now the
    # descriptor defaults.  Pinned here so a silent drift shows up red.
    SHIPPED_RATES = {
        "tar1090": 10,
        "adsbfi": 15,
        "adsblol": 15,
        "airplaneslive": 15,
        "flyitalyadsb": 15,
        "opensky": 22,
        "fr24": 30,
        "fr24api": 30,
    }

    def test_every_flight_provider_declares_polling_rate(self):
        from utilities.lookups.registry import PROVIDERS

        assert len(PROVIDERS) == 14
        for pid, spec in PROVIDERS.items():
            field = spec.config.field("polling_interval")
            if "flights" in spec.capabilities:
                assert field is not None, pid
                assert field.type == "float", pid
                assert field.default == self.SHIPPED_RATES[pid], pid
            else:
                assert field is None, pid

    def test_polling_defaults_fill_on_validation(self):
        from utilities.lookups.config import validate_provider_settings
        from utilities.lookups.registry import PROVIDERS

        for pid, rate in self.SHIPPED_RATES.items():
            clean, warnings = validate_provider_settings(PROVIDERS[pid].config, {})
            assert clean["polling_interval"] == rate, pid
            assert not warnings, pid

    def test_existing_subtree_gains_polling_rate_without_migration(self):
        from utilities.lookups.config import validate_provider_settings
        from utilities.lookups.registry import provider_spec

        clean, warnings = validate_provider_settings(
            provider_spec("tar1090").config, {"url": "http://receiver/tar1090"}
        )
        assert not warnings
        assert clean["url"] == "http://receiver/tar1090"
        assert clean["polling_interval"] == 10
        assert clean["api_limiting_enabled"] is False

    def test_descriptor_view_carries_default_for_the_ui(self):
        from utilities.lookups.registry import provider_spec

        field = provider_spec("tar1090").config.field("polling_interval")
        view = field.as_dict_view()
        assert view["default"] == 10


class _PollingConfig:
    """Config stand-in: provider_settings() over a plain subtree."""

    def __init__(self, settings=None):
        self._settings = settings or {}

    def provider_settings(self, pid):
        return dict(self._settings.get(pid, {}))


class TestResolvePollingInterval:
    """The one band rule every stored / posted rate passes through."""

    def _tar1090(self):
        from utilities.lookups.registry import provider_spec

        return provider_spec("tar1090").config

    def test_user_value_wins_within_the_band(self):
        from utilities.lookups.config import resolve_polling_interval

        assert (
            resolve_polling_interval(self._tar1090(), {"polling_interval": 3}, 30) == 3
        )
        assert (
            resolve_polling_interval(self._tar1090(), {"polling_interval": 0.5}, 30)
            == 0.5
        )
        assert (
            resolve_polling_interval(self._tar1090(), {"polling_interval": 1.5}, 30)
            == 1.5
        )
        assert (
            resolve_polling_interval(
                self._tar1090(), {"polling_interval": "7"}, 30
            )  # post-validation leftovers arrive as strings too
            == 7
        )
        assert (
            resolve_polling_interval(self._tar1090(), {"polling_interval": 300}, 30)
            == 300
        )

    def test_above_ceiling_clamps_down(self):
        from utilities.lookups.config import resolve_polling_interval

        assert (
            resolve_polling_interval(self._tar1090(), {"polling_interval": 301}, 30)
            == 300
        )
        assert (
            resolve_polling_interval(self._tar1090(), {"polling_interval": 900}, 30)
            == 300
        )

    def test_missing_zero_negative_and_garbled_use_the_shipped_default(self):
        from utilities.lookups.config import resolve_polling_interval

        tar1090 = self._tar1090()
        cases = (
            {},
            {"polling_interval": None},
            {"polling_interval": ""},
            {"polling_interval": 0},
            {"polling_interval": -5},
            {"polling_interval": 0.4},  # below the twice-a-second floor
            {"polling_interval": "abc"},
        )
        for settings in cases:
            assert resolve_polling_interval(tar1090, settings, 30) == 10, settings

    def test_booleans_never_arm_a_one_second_poll(self):
        from utilities.lookups.config import resolve_polling_interval

        assert (
            resolve_polling_interval(self._tar1090(), {"polling_interval": True}, 30)
            == 10
        )

    def test_no_descriptor_field_falls_back(self):
        from utilities.lookups.config import resolve_polling_interval
        from utilities.lookups.registry import provider_spec

        assert resolve_polling_interval(provider_spec("hexdb").config, {}, 30) == 30
        assert resolve_polling_interval(None, {}, 30) == 30


class TestRefreshInterval:
    """utilities.lookups.flights.refresh_interval - the effective rate."""

    def _patch(self, monkeypatch, providers, settings=None, broken=False):
        import setup.configuration as sc
        import utilities.lookups.flights as fs

        if broken:

            def _raise(*args, **kwargs):
                raise RuntimeError("config unavailable")

            monkeypatch.setattr(sc.Config, "instance", classmethod(_raise))
        else:
            cfg = _PollingConfig(settings)
            monkeypatch.setattr(sc.Config, "instance", classmethod(lambda cls: cfg))
        monkeypatch.setattr(fs, "_chain", lambda: providers)

    def test_shipped_default_when_untouched(self, monkeypatch):
        import utilities.lookups.flights as fs

        self._patch(monkeypatch, [("tar1090", MagicMock())])
        assert fs.refresh_interval() == 10

    def test_aggregator_shipped_default(self, monkeypatch):
        import utilities.lookups.flights as fs

        self._patch(monkeypatch, [("adsbfi", MagicMock())])
        assert fs.refresh_interval() == 15

    def test_half_second_override_polls_twice_a_second(self, monkeypatch):
        import utilities.lookups.flights as fs

        self._patch(
            monkeypatch,
            [("tar1090", MagicMock())],
            settings={"tar1090": {"polling_interval": 0.5}},
        )
        assert fs.refresh_interval() == 0.5

    def test_user_override_wins(self, monkeypatch):
        import utilities.lookups.flights as fs

        self._patch(
            monkeypatch,
            [("tar1090", MagicMock())],
            settings={"tar1090": {"polling_interval": 2}},
        )
        assert fs.refresh_interval() == 2

    def test_one_second_is_allowed_for_local_receivers(self, monkeypatch):
        import utilities.lookups.flights as fs

        self._patch(
            monkeypatch,
            [("tar1090", MagicMock())],
            settings={"tar1090": {"polling_interval": 1}},
        )
        assert fs.refresh_interval() == 1

    def test_ceiling_clamps_slow_rates(self, monkeypatch):
        import utilities.lookups.flights as fs

        self._patch(
            monkeypatch,
            [("tar1090", MagicMock())],
            settings={"tar1090": {"polling_interval": 900}},
        )
        assert fs.refresh_interval() == 300

    def test_zero_and_garbled_values_fall_back_to_shipped(self, monkeypatch):
        import utilities.lookups.flights as fs

        self._patch(
            monkeypatch,
            [("tar1090", MagicMock())],
            settings={"tar1090": {"polling_interval": "abc"}},
        )
        assert fs.refresh_interval() == 10

        self._patch(
            monkeypatch,
            [("tar1090", MagicMock())],
            settings={"tar1090": {"polling_interval": 0}},
        )
        assert fs.refresh_interval() == 10

    def test_unreadable_config_falls_back(self, monkeypatch):
        import utilities.lookups.flights as fs

        self._patch(monkeypatch, [("tar1090", MagicMock())], broken=True)
        assert fs.refresh_interval() == 10

    def test_non_flight_provider_falls_back(self, monkeypatch):
        import utilities.lookups.flights as fs

        self._patch(monkeypatch, [("hexdb", MagicMock())])
        assert fs.refresh_interval() == 30

    def test_no_providers_falls_back(self, monkeypatch):
        import utilities.lookups.flights as fs

        self._patch(monkeypatch, [])
        assert fs.refresh_interval() == 30
