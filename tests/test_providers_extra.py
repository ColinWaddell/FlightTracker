"""Tests for the extra flight-position aggregators.

adsb.fi / ADSB.lol / airplanes.live share the readsb-format adapter in
providers.common.aggregator; the envelope key differs per host.
"""

from __future__ import annotations

import logging
import unittest.mock as mock

import pytest

from utilities.lookups.results import FlightQuery, LookupContext


def _record(**fields):
    record = {
        "hex": "406df5",
        "flight": "GSGTS  ",
        "r": "G-SGTS",
        "t": "DHC6",
        "desc": "De Havilland DHC-6 Twin Otter",
        "alt_baro": 6000,
        "gs": 161.1,
        "track": 151.0,
        "baro_rate": -512,
        "lat": 55.5,
        "lon": -4.0,
        "squawk": "6721",
    }
    record.update(fields)
    return record


def _response(payload, status=200):
    response = mock.Mock()
    response.status_code = status
    response.json.return_value = payload
    return response


def _provider(module_name, response):
    """Aggregator provider with a stubbed HTTP session."""
    import importlib

    flights = importlib.import_module(
        f"utilities.lookups.providers.{module_name}.flights"
    )
    provider = flights.FlightProvider({})
    provider._session = mock.Mock()
    provider._session.get.return_value = response
    return provider


def _query():
    return FlightQuery(
        zone={"tl_y": 56.0, "tl_x": -5.0, "br_y": 55.0, "br_x": -3.0},
        home=[55.5, -4.0, 6371.0],
        min_altitude_m=100.0,
        max_altitude_m=15000.0,
        max_results=5,
    )


@pytest.mark.parametrize(
    "module_name, envelope",
    [
        ("adsbfi", "aircraft"),
        ("adsblol", "ac"),
        ("airplaneslive", "ac"),
    ],
)
class TestFlightAggregators:
    def test_fetch_maps_fields(self, module_name, envelope):
        provider = _provider(module_name, _response({envelope: [_record()]}))

        result = provider.fetch(_query())

        assert result.is_found
        assert len(result.value) == 1
        obs = result.value[0]
        assert obs.icao == "406df5"
        assert obs.callsign == "GSGTS"
        assert obs.altitude_ft == 6000
        assert obs.plane == "De Havilland DHC-6 Twin Otter"
        assert obs.icao_type == "DHC6"
        assert obs.registration == "G-SGTS"
        assert obs.squawk == "6721"

    def test_type_designator_fills_plane_without_desc(self, module_name, envelope):
        """#151: a receiver record with only a type code still names the plane."""
        provider = _provider(module_name, _response({envelope: [_record(desc="")]}))

        obs = provider.fetch(_query()).value[0]

        assert obs.icao_type == "DHC6"
        assert obs.plane == "De Havilland Canada Twin Otter"

    def test_unnamed_designator_leaves_plane_blank(self, module_name, envelope):
        """Codes the name table does not carry answer blank, never a guess."""
        provider = _provider(
            module_name, _response({envelope: [_record(desc="", t="ZZZZ")]})
        )

        assert provider.fetch(_query()).value[0].plane == ""

    def test_non_aircraft_code_leaves_plane_blank(self, module_name, envelope):
        """TWR/GND transponders have no name entry - and no guess."""
        provider = _provider(
            module_name, _response({envelope: [_record(desc="", t="TWR")]})
        )

        obs = provider.fetch(_query()).value[0]

        assert obs.icao_type == "TWR"
        assert obs.plane == ""

    def test_filters_outliers_and_orders_by_distance(self, module_name, envelope):
        payload = {
            envelope: [
                _record(hex="111111", lat=57.0, lon=-4.0),  # out of zone
                _record(hex="333333", alt_baro=60000),  # above the band
                _record(hex="406df5"),  # overhead
                _record(hex="444444", lat=55.05, lon=-3.1),  # far corner
            ]
        }
        provider = _provider(module_name, _response(payload))

        result = provider.fetch(_query())

        # Overhead first, the far corner second; the out-of-zone and
        # out-of-band records never reach the display.
        assert [o.icao for o in result.value] == ["406df5", "444444"]

    def test_radius_cap_drops_box_corner(self, module_name, envelope):
        """#167: inside the box, but past the search-radius circle."""
        query = _query()
        query.max_distance_km = 25.0
        payload = {
            envelope: [
                _record(hex="222222", lat=55.95, lon=-3.1),  # box corner
                _record(hex="444444", lat=55.52, lon=-4.02),  # 2.6 km from home
            ]
        }
        provider = _provider(module_name, _response(payload))

        result = provider.fetch(query)

        # The corner is ~76 km away on the ground - the box let it in, the
        # radius cap (the metric {distance_to_home} shows) keeps it out.
        assert [o.icao for o in result.value] == ["444444"]

    def test_empty_sky_is_found_empty(self, module_name, envelope):
        provider = _provider(module_name, _response({}))

        result = provider.fetch(_query())

        assert result.is_found and result.value == []

    def test_unreachable_is_unavailable(self, module_name, envelope):
        import importlib

        import requests

        flights = importlib.import_module(
            f"utilities.lookups.providers.{module_name}.flights"
        )
        provider = flights.FlightProvider({})
        provider._session = mock.Mock()
        provider._session.get.side_effect = requests.ConnectionError("boom")

        result = provider.fetch(_query())

        assert result.is_unavailable


# ---------------------------------------------------------------------------
# ADSB.lol optional API key (#158) - keyed session requests, descriptor
# contract (the key is optional, so the provider stays configured blank)
# ---------------------------------------------------------------------------


class TestAdsbLolApiKey:
    def test_session_carries_key_when_set(self):
        import utilities.lookups.providers.adsblol.flights as adsblol

        provider = adsblol.FlightProvider({"api_key": " spaced_key "})

        assert provider._session.headers["X-Api-Key"] == "spaced_key"

    def test_no_key_header_when_unset(self):
        import utilities.lookups.providers.adsblol.flights as adsblol

        provider = adsblol.FlightProvider({})

        assert "X-Api-Key" not in provider._session.headers


class TestAdsbLolCatalogue:
    def test_config_defaults(self):
        from utilities.lookups.registry import provider_spec

        descriptor = provider_spec("adsblol").config

        assert descriptor.defaults()["api_key"] == ""
        # The key is optional: blank keeps the provider fully configured.
        assert descriptor.missing_required({}) == []
        assert "api_key" in [f.key for f in descriptor.sensitive_fields()]


# ---------------------------------------------------------------------------
# ADSB.im routeset route provider
# ---------------------------------------------------------------------------


def _route_entry(callsign="BAW123", **fields):
    entry = {
        "callsign": callsign,
        "airport_codes": "EGLL-OTHH",
        "_airport_codes_iata": "LHR-DOH",
        "airline_code": "BAW",
        "plausible": True,
    }
    entry.update(fields)
    return entry


class TestAdsbImRoutes:
    def test_route_found(self, monkeypatch):
        import utilities.lookups.providers.adsbim.routes as adsbim

        monkeypatch.setattr(
            adsbim.requests, "post", lambda *a, **k: _response([_route_entry()])
        )

        result = adsbim.RouteProvider({}).lookup_route(_context("BAW123"))

        assert result.is_found
        assert result.value.origin == "LHR"
        assert result.value.destination == "DOH"
        assert result.value.airline_icao == "BAW"

    def test_implausible_is_not_found(self, monkeypatch):
        import utilities.lookups.providers.adsbim.routes as adsbim

        monkeypatch.setattr(
            adsbim.requests,
            "post",
            lambda *a, **k: _response([_route_entry("X", plausible=False)]),
        )

        result = adsbim.RouteProvider({}).lookup_route(_context("BAW123"))
        assert result.is_not_found

    def test_unknown_callsign_is_not_found(self, monkeypatch):
        import utilities.lookups.providers.adsbim.routes as adsbim

        monkeypatch.setattr(
            adsbim.requests,
            "post",
            lambda *a, **k: _response(
                [_route_entry(callsign="BAW123", airport_codes="unknown")]
            ),
        )

        result = adsbim.RouteProvider({}).lookup_route(_context("BAW123"))
        assert result.is_not_found

    def test_three_candidate_codes_keep_the_first_two(self, monkeypatch):
        """The service appends alternates after the weighed pair
        ("KMAF-KDAL-KMCI" is Midland->Dallas, not a three-way route)."""
        import utilities.lookups.providers.adsbim.routes as adsbim

        monkeypatch.setattr(
            adsbim.requests,
            "post",
            lambda *a, **k: _response(
                [
                    _route_entry(
                        "SWA557",
                        airport_codes="KMAF-KDAL-KMCI",
                        _airport_codes_iata="MAF-DAL-MCI",
                    )
                ]
            ),
        )

        result = adsbim.RouteProvider({}).lookup_route(
            _context("SWA557", 32.92, -96.78)
        )

        assert result.is_found
        assert result.value.origin == "MAF"
        assert result.value.destination == "DAL"

    def test_single_code_is_not_found(self, monkeypatch):
        """One code on both sides is no route, even with an echoed entry."""
        import utilities.lookups.providers.adsbim.routes as adsbim

        monkeypatch.setattr(
            adsbim.requests,
            "post",
            lambda *a, **k: _response(
                [
                    _route_entry(
                        callsign="BAW123", airport_codes="EGLL", _airport_codes_iata=""
                    )
                ]
            ),
        )

        result = adsbim.RouteProvider({}).lookup_route(_context("BAW123"))
        assert result.is_not_found

    def test_missing_position_is_not_found(self):
        import utilities.lookups.providers.adsbim.routes as adsbim

        ctx = LookupContext(callsign="BAW123")  # no lat/lng
        result = adsbim.RouteProvider({}).lookup_route(ctx)
        assert result.is_not_found

    def test_connection_error_is_unavailable(self, monkeypatch):
        import requests

        import utilities.lookups.providers.adsbim.routes as adsbim

        def boom(*args, **kwargs):
            raise requests.ConnectionError("down")

        monkeypatch.setattr(adsbim.requests, "post", boom)
        result = adsbim.RouteProvider({}).lookup_route(_context("BAW123", 55.0, -4.0))
        assert result.is_unavailable

    def test_refusal_logs_the_upstream_body(self, monkeypatch, caplog):
        """A 403 (or any refusal) is logged with the provider's own
        message, so a hold-off on the status page has a visible cause."""
        import logging

        import utilities.lookups.providers.adsbim.routes as adsbim

        response = _response(None, status=403)
        response.text = "usage requires prior approval by dirk@adsb.im"
        monkeypatch.setattr(adsbim.requests, "post", lambda *a, **k: response)

        with caplog.at_level(logging.WARNING):
            result = adsbim.RouteProvider({}).lookup_route(_context("BAW123"))

        assert result.is_unavailable
        assert "HTTP 403" in caplog.text
        assert "requires prior approval" in caplog.text

    def test_uses_plain_http_and_an_identifying_user_agent(self, monkeypatch):
        """The routeset policy: plain http + unique contact-bearing UA."""
        import utilities.lookups.providers.adsbim.routes as adsbim

        captured = {}

        def fake_post(url, json=None, headers=None, timeout=None):
            captured.update(url=url, headers=headers, planes=json["planes"])
            return _response([_route_entry()])

        monkeypatch.setattr(adsbim.requests, "post", fake_post)

        result = adsbim.RouteProvider({}).lookup_route(_context("BAW123"))

        assert result.is_found
        assert captured["url"] == "http://adsb.im/api/0/routeset"
        assert "FlightTracker" in captured["headers"]["User-Agent"]
        assert "ColinWaddell/FlightTracker" in captured["headers"]["User-Agent"]
        assert captured["planes"] == [{"callsign": "BAW123", "lat": 55.5, "lng": -4.0}]

    def _batch_provider(self, monkeypatch, entries, clock):
        """A RouteProvider whose routeset POSTs land in `posted`."""
        import utilities.lookups.providers.adsbim.routes as adsbim

        provider = adsbim.RouteProvider({}, clock=lambda: clock[0])
        posted = []

        def fake_post(url, json=None, headers=None, timeout=None):
            posted.append(json["planes"])
            return _response(list(entries))

        monkeypatch.setattr(adsbim.requests, "post", fake_post)
        return provider, posted

    def test_batch_prefetch_posts_once_and_serves_each_callsign(self, monkeypatch):
        entries = [
            _route_entry("BAW123"),
            _route_entry(
                callsign="RYR215",
                airport_codes="EGPF-EGAA",
                _airport_codes_iata="GLA-BFS",
                airline_code="RUK",
            ),
        ]
        provider, posted = self._batch_provider(monkeypatch, entries, clock=[1000.0])
        ctxs = [
            _context("BAW123"),
            LookupContext(callsign="RYR215", lat=56.5, lng=-4.0),
        ]

        assert provider.prefetch(ctxs) is True
        assert len(posted) == 1
        assert posted[0] == [
            {"callsign": "BAW123", "lat": 55.5, "lng": -4.0},
            {"callsign": "RYR215", "lat": 56.5, "lng": -4.0},
        ]

        first = provider.lookup_route(_context("BAW123"))
        second = provider.lookup_route(
            LookupContext(callsign="RYR215", lat=56.5, lng=-4.0)
        )
        # Both served from the batch - no further POSTs.
        assert len(posted) == 1
        assert first.is_found
        assert first.value.origin == "LHR"
        assert second.is_found
        assert second.value.destination == "BFS"

    def test_batch_prefetch_absent_callsign_is_not_found(self, monkeypatch):
        provider, posted = self._batch_provider(
            monkeypatch, [_route_entry("BAW123")], clock=[1000.0]
        )

        assert provider.prefetch([_context("BAW123"), _context("ZZZ999")]) is True

        assert provider.lookup_route(_context("BAW123")).is_found
        assert provider.lookup_route(_context("ZZZ999")).is_not_found
        assert len(posted) == 1

    def test_batch_prefetch_skips_positionless_entries(self, monkeypatch):
        provider, posted = self._batch_provider(
            monkeypatch, [_route_entry("BAW123")], clock=[1000.0]
        )
        ground = LookupContext(callsign="GND001")  # no position

        assert provider.prefetch([_context("BAW123"), ground]) is True
        assert posted[0] == [{"callsign": "BAW123", "lat": 55.5, "lng": -4.0}]

        result = provider.lookup_route(ground)
        assert result.is_not_found
        assert len(posted) == 1

    def test_batch_prefetch_marks_every_callsign_unavailable_on_refusal(
        self, monkeypatch, caplog
    ):
        import logging

        import utilities.lookups.providers.adsbim.routes as adsbim

        response = _response(None, status=403)
        response.text = "usage requires a unique UserAgent"
        monkeypatch.setattr(adsbim.requests, "post", lambda *a, **k: response)
        provider = adsbim.RouteProvider({}, clock=lambda: 1000.0)

        with caplog.at_level(logging.WARNING):
            assert provider.prefetch([_context("BAW123"), _context("RYR215")]) is True

        assert "HTTP 403" in caplog.text
        assert "unique UserAgent" in caplog.text
        assert provider.lookup_route(_context("BAW123")).is_unavailable
        assert provider.lookup_route(_context("RYR215")).is_unavailable

    def test_batch_prefetch_respects_the_minimum_interval(self, monkeypatch):
        clock = [1000.0]
        provider, posted = self._batch_provider(
            monkeypatch, [_route_entry("BAW123")], clock
        )

        assert provider.prefetch([_context("BAW123")]) is True

        clock[0] = 1010.0
        assert provider.prefetch([_context("BAW123")]) is False
        assert len(posted) == 1

        clock[0] = 1031.0
        assert provider.prefetch([_context("BAW123")]) is True
        assert len(posted) == 2

    def test_batch_prefetch_with_no_planes_posts_nothing(self, monkeypatch):
        provider, posted = self._batch_provider(
            monkeypatch, [_route_entry("BAW123")], clock=[1000.0]
        )
        ground = LookupContext(callsign="GND001")  # no lat/lng

        assert provider.prefetch([]) is False
        assert provider.prefetch([_context(callsign=""), ground]) is False
        assert posted == []


# ---------------------------------------------------------------------------
# FR24 free-feed - squawk via the FlightRadarAPI Flight attribute
# ---------------------------------------------------------------------------


class TestFr24FreeFeedSquawk:
    def _obs(self, **flight_attrs):
        from types import SimpleNamespace

        from utilities.lookups.providers.fr24.flights import _to_observation

        flight = SimpleNamespace(
            icao_24bit="406DF5",
            callsign="BAW1AB  ",
            number="BA1AB",
            latitude=55.5,
            longitude=-4.0,
            altitude=12000,
            ground_speed=400,
            heading=90,
            vertical_speed=-64,
            origin_airport_iata="LHR",
            destination_airport_iata="DOH",
            airline_icao="BAW",
            **flight_attrs,
        )
        return _to_observation(flight)

    def test_squawk_mapped(self):
        assert self._obs(squawk="1000").squawk == "1000"

    def test_missing_attribute_degrades_to_empty(self):
        """Older FlightRadarAPI builds without Flight.squawk stay healthy."""
        assert self._obs().squawk == ""


class TestFr24FreeFeedIcaoType:
    """The feed's aircraft-code slot (index 8) is the ICAO type designator."""

    _UNSET = object()

    def _obs(self, **flight_attrs):
        from types import SimpleNamespace

        from utilities.lookups.providers.fr24.flights import _to_observation

        fields = dict(
            icao_24bit="406DF5",
            callsign="BAW1AB  ",
            number="BA1AB",
            latitude=55.5,
            longitude=-4.0,
            altitude=12000,
            ground_speed=400,
            heading=90,
            vertical_speed=-64,
            origin_airport_iata="LHR",
            destination_airport_iata="DOH",
            airline_icao="BAW",
            aircraft_code="B738",
        )
        for key, value in flight_attrs.items():
            if value is self._UNSET:
                fields.pop(key, None)  # attribute absent - getattr path
            else:
                fields[key] = value
        return _to_observation(SimpleNamespace(**fields))

    def test_icao_type_mapped(self):
        assert self._obs().icao_type == "B738"

    def test_blank_code_degrades_to_empty(self):
        assert self._obs(aircraft_code="").icao_type == ""

    def test_missing_attribute_degrades_to_empty(self):
        """Older FlightRadarAPI builds without Flight.aircraft_code stay healthy."""
        assert self._obs(aircraft_code=self._UNSET).icao_type == ""

    def test_type_code_names_the_plane_locally(self):
        """The bundled designator->name table fills plane for typed flights."""
        assert self._obs().plane == "Boeing 737-800"

    def test_unnamed_code_leaves_plane_blank(self):
        assert self._obs(aircraft_code="ZZZZ").plane == ""

    def test_blank_code_leaves_plane_blank(self):
        assert self._obs(aircraft_code="").plane == ""


class TestFr24ClientModelInfo:
    """aircraft_model_info pairs the model text and ICAO type code from one
    details call, both falling back to the free feed aircraft code."""

    def _client(self, details, aircraft_code=""):
        from unittest.mock import MagicMock

        from utilities.lookups.providers.fr24.client import FR24Client

        client = FR24Client()
        client.flight_details = MagicMock(return_value=details)
        flight = type("_F", (), {"aircraft_code": aircraft_code})()
        return client, flight

    def test_text_and_code_from_details(self):
        details = {"aircraft": {"model": {"text": "Boeing 737-800", "code": "B738"}}}
        text, code = self._client(details)[0].aircraft_model_info(
            self._client(details)[1]
        )
        assert (text, code) == ("Boeing 737-800", "B738")

    def test_code_falls_back_to_feed_aircraft_code(self):
        details = {"aircraft": {"model": {"text": "Boeing 737-800"}}}
        client, flight = self._client(details, aircraft_code="B738")
        assert client.aircraft_model_info(flight) == ("Boeing 737-800", "B738")

    def test_text_falls_back_to_feed_aircraft_code(self):
        client, flight = self._client(None, aircraft_code="B738")
        assert client.aircraft_model_info(flight) == ("B738", "B738")

    def test_nothing_available_is_blank_pair(self):
        client, flight = self._client(None)
        assert client.aircraft_model_info(flight) == ("", "")


class TestAeroDataBoxIcaoType:
    """The aircraft record's icaoCode is the ICAO type designator."""

    def test_parsed_from_icao_code(self):
        from utilities.lookups.providers.aerodatabox.aircraft import parse_aircraft

        info = parse_aircraft(
            {"typeName": "Airbus A320", "icaoCode": "A320", "reg": "G-EUYO"}
        )
        assert info.icao_type == "A320"
        assert info.plane == "Airbus A320"

    def test_uppercased_and_absent_degrades(self):
        from utilities.lookups.providers.aerodatabox.aircraft import parse_aircraft

        assert parse_aircraft({"icaoCode": "b738"}).icao_type == "B738"
        assert parse_aircraft({"typeName": "Embraer E195"}).icao_type == ""
        assert parse_aircraft({}).icao_type == ""


# ---------------------------------------------------------------------------
# Body filter, fetch layer: known disallowed classes dropped before the
# max_results cap - the mechanism that keeps excluded aircraft out of the
# enrichment chains (the route/identity API-saving half of issue #140).
# ---------------------------------------------------------------------------


def _body_query(max_results=1, allowed=frozenset("t")):
    return FlightQuery(
        zone={"tl_y": 56.0, "tl_x": -5.0, "br_y": 55.0, "br_x": -3.0},
        home=[55.5, -4.0, 6371.0],
        min_altitude_m=100.0,
        max_altitude_m=15000.0,
        max_results=max_results,
        allowed_body_types=allowed,
    )


_TAR1090_BODY_AIRCRAFT = [
    {"hex": "111111", "t": "B77W", "lat": 55.5, "lon": -4.0, "alt_baro": 20000},
    {"hex": "222222", "t": "A320", "lat": 55.2, "lon": -3.6, "alt_baro": 20000},
    {"hex": "333333", "lat": 55.1, "lon": -3.2, "alt_baro": 20000},  # no t
]


@pytest.mark.parametrize(
    "module_name, envelope",
    [("adsbfi", "aircraft"), ("adsblol", "ac"), ("airplaneslive", "ac")],
)
class TestBodyFilterAggregators:
    def test_disallowed_dropped_before_cap(self, module_name, envelope):
        payload = {
            envelope: [
                _record(hex="111111", t="B77W"),  # nearest, disallowed
                _record(hex="333333", t=""),  # mid, unclassified
            ]
        }
        provider = _provider(module_name, _response(payload))

        result = provider.fetch(_body_query(max_results=1))

        # Cap of 1 is filled by the *unknown* record: the wide-body was
        # culled before the selection cut despite being closest.
        assert result.is_found
        assert [o.icao for o in result.value] == ["333333"]

    def test_unknown_type_survives_even_when_unknown_hidden(
        self, module_name, envelope
    ):
        payload = {envelope: [_record(hex="333333", t="")]}
        provider = _provider(module_name, _response(payload))

        result = provider.fetch(_body_query(allowed=frozenset("t")))

        assert [o.icao for o in result.value] == ["333333"]


class TestBodyFilterTar1090:
    def _provider(self, aircraft):
        from utilities.lookups.providers.tar1090.flights import FlightProvider

        provider = FlightProvider({"url": "http://localhost/data/aircraft.json"})
        provider._session = mock.Mock()
        provider._session.get.return_value = _response({"aircraft": aircraft})
        return provider

    def test_disallowed_dropped_preferentially(self):
        provider = self._provider(_TAR1090_BODY_AIRCRAFT)

        result = provider.fetch(_body_query(max_results=2))

        # Under a turboprop-only panel both known jet classes (the wide-body
        # nearest the observer and the mid-field narrow-body) are culled
        # pre-cap; the unclassified hex is the only survivor.
        assert [o.icao for o in result.value] == ["333333"]

    def test_narrow_and_unknown_survive_a_jets_panel(self):
        provider = self._provider(_TAR1090_BODY_AIRCRAFT)

        result = provider.fetch(_body_query(max_results=2, allowed=frozenset("tn")))

        assert [o.icao for o in result.value] == ["222222", "333333"]

    def test_filter_off_is_noop(self):
        provider = self._provider(_TAR1090_BODY_AIRCRAFT)
        # Defaults: no allowed_body_types - every record passes.
        result = provider.fetch(
            FlightQuery(
                zone={"tl_y": 56.0, "tl_x": -5.0, "br_y": 55.0, "br_x": -3.0},
                home=[55.5, -4.0, 6371.0],
                max_results=5,
            )
        )

        assert [o.icao for o in result.value] == [
            "111111",
            "222222",
            "333333",
        ]


class TestTar1090MakeModelIngest:
    """#151: the reporter's flight, reproduced record for record.

    tar1090's /data/aircraft.json row for N886QS carries a type designator
    but no desc entry - exactly the shape that rendered an empty make/model
    behind the "| |" gap in the reported template.
    """

    _EJA886 = {
        "hex": "ac358e",
        "flight": "EJA886  ",
        "r": "N886QS",
        "t": "C700",
        "alt_baro": 4100,
        "gs": 246.4,
        "track": 317.96,
        "lat": 32.954041,
        "lon": -96.831793,
        "seen": 0,
    }

    def _result(self, allowed=None):
        from utilities.lookups.providers.tar1090.flights import FlightProvider

        provider = FlightProvider({"url": "http://localhost/data/aircraft.json"})
        provider._session = mock.Mock()
        provider._session.get.return_value = _response({"aircraft": [self._EJA886]})
        query = FlightQuery(
            zone={"tl_y": 34.0, "tl_x": -97.5, "br_y": 32.0, "br_x": -95.5},
            home=[32.92, -96.78, 6371.0],
            max_results=1,
            allowed_body_types=allowed,
        )
        return provider.fetch(query)

    def test_type_code_names_the_plane(self):
        obs = self._result().value[0]

        assert obs.callsign == "EJA886"
        assert obs.icao_type == "C700"
        assert obs.registration == "N886QS"
        assert obs.plane == "Cessna Citation Longitude"

    def test_bizjet_filter_now_catches_the_reporters_panel(self):
        """Business Jets unticked: the fetch layer drops the flight pre-cap."""
        result = self._result(allowed=frozenset("wnr"))

        assert result.is_found and result.value == []


class TestBodyFilterFr24Free:
    def _fetch(self, flights, allowed=frozenset("t")):
        import utilities.lookups.providers.fr24.flights as fr24flights

        client = mock.Mock()
        client.get_zone_bounds.return_value = {
            "n": 56.0,
            "s": 55.0,
            "w": -5.0,
            "e": -3.0,
        }
        client.get_flights_in_bounds.return_value = flights
        with mock.patch.object(fr24flights, "get_client", return_value=client):
            return fr24flights.FlightProvider({}).fetch(_body_query(allowed=allowed))

    def test_disallowed_dropped_before_cap(self):
        from types import SimpleNamespace

        def _feed_flight(hex_, aircraft_code, altitude, lat, lon):
            return SimpleNamespace(
                icao_24bit=hex_,
                callsign=f"CS{altitude}",
                number="",
                latitude=lat,
                longitude=lon,
                altitude=altitude,
                ground_speed=400,
                heading=90,
                vertical_speed=0,
                origin_airport_iata="",
                destination_airport_iata="",
                airline_icao="",
                aircraft_code=aircraft_code,
            )

        # The disallowed wide-body is the *nearest* airframe; if it reached
        # the selection cut it would win the max_results=1 slot.
        flights = [
            _feed_flight("111111", "B77W", 40000, 55.49, -4.01),
            _feed_flight("333333", "AT76", 15000, 55.3, -3.9),
        ]

        result = self._fetch(flights)

        assert [o.icao for o in result.value] == ["333333"]


class TestBodyFilterFr24Api:
    def _fetch(self, records, allowed=frozenset("t"), max_results=1):
        import utilities.lookups.providers.fr24api.client as client
        import utilities.lookups.providers.fr24api.flights as fr24api

        client.get = mock.Mock(return_value=_fr24_response(records))
        return fr24api.FlightProvider({"api_key": "TOK"}).fetch(
            _body_query(allowed=allowed, max_results=max_results)
        )

    def test_disallowed_dropped_before_cap(self):
        records = [
            _fr24_record(hex="111111", type="A35K", lat=55.49, lon=-4.01),
            _fr24_record(hex="333333", type="E190", lat=55.2, lon=-3.8),
            _fr24_record(hex="444444", type="", lat=55.3, lon=-3.6),  # no type
        ]

        result = self._fetch(records)

        # E190 is regional (r) hence also disallowed under a tp-only panel;
        # the unclassified record was the *farthest* of the three, so
        # surviving the max_results=1 cut proves A35K dropped pre-cap.
        assert [o.icao for o in result.value] == ["444444"]

    def test_allowed_types_pass(self):
        records = [
            _fr24_record(hex="111111", type="AT76"),
            _fr24_record(hex="333333", type="", alt=9000),
        ]

        result = self._fetch(records, allowed=frozenset("t"), max_results=5)

        # Both pass; order follows distance (both share the home position,
        # where altitude tips the tie)
        assert sorted(o.icao for o in result.value) == ["111111", "333333"]


def _context(callsign="BAW123", lat=55.5, lng=-4.0):
    return LookupContext(callsign=callsign, lat=lat, lng=lng)


# ---------------------------------------------------------------------------
# OpenSky state vector - squawk (index 14)
# ---------------------------------------------------------------------------


class TestOpenSkySquawk:
    def _sv(self, overrides=None):
        """A minimal-but-real OpenSky state vector (indices 0-16)."""
        sv = [
            "406df5",  # 0  icao24
            "BAW1AB  ",  # 1  callsign
            "United Kingdom",  # 2 origin_country
            1700000000,  # 3 time_position
            1700000010,  # 4 last_contact
            -4.0,  # 5 longitude
            55.5,  # 6 latitude
            3657.6,  # 7 baro_altitude (m)
            False,  # 8 on_ground
            205.0,  # 9 velocity (m/s)
            90.0,  # 10 true_track
            0.0,  # 11 vertical_rate (m/s)
            [],  # 12 sensors
            3657.6,  # 13 geo_altitude
            "7700",  # 14 squawk
            False,  # 15 spi
            0,  # 16 position_source
        ]
        for index, value in (overrides or {}).items():
            sv[index] = value
        return sv

    def _obs(self, overrides=None):
        from utilities.lookups.providers.opensky.flights import (
            _sv_to_observation,
        )

        return _sv_to_observation(self._sv(overrides))

    def test_squawk_mapped(self):
        assert self._obs().squawk == "7700"

    def test_null_squawk_is_empty(self):
        assert self._obs(overrides={14: None}).squawk == ""

    def test_short_vector_is_empty(self):
        """Partial vectors the feed occasionally yields don't raise."""
        sv = self._sv()[:12]
        from utilities.lookups.providers.opensky.flights import (
            _sv_to_observation,
        )

        assert _sv_to_observation(sv).squawk == ""


class TestOpenSkyStateFiltering:
    """_get_states culls off-band, on-ground and past-radius vectors."""

    @staticmethod
    def _sv(icao, lat, lon, baro_alt_m=3657.6):
        return [
            icao,  # 0  icao24
            "BAW1AB  ",  # 1  callsign
            "United Kingdom",  # 2  origin_country
            1700000000,  # 3  time_position
            1700000010,  # 4  last_contact
            lon,  # 5  longitude
            lat,  # 6  latitude
            baro_alt_m,  # 7  baro_altitude (m)
            False,  # 8  on_ground
            205.0,  # 9  velocity
            90.0,  # 10 true_track
            0.0,  # 11 vertical_rate
            [],  # 12 sensors
            3657.6,  # 13 geo_altitude
            "7700",  # 14 squawk
            False,  # 15 spi
            0,  # 16 position_source
        ]

    def _provider(self):
        from unittest.mock import MagicMock

        import utilities.lookups.providers.opensky.flights as osn

        provider = osn.FlightProvider({"client_id": "id", "client_secret": "sec"})
        provider._session = MagicMock()
        provider._auth_headers = MagicMock(return_value={})
        return provider

    def test_radius_cap_drops_box_corner(self):
        """#167: inside the box, but past the search-radius circle."""
        from unittest.mock import MagicMock

        provider = self._provider()
        payload = {
            "states": [
                self._sv("222222", 55.95, -3.1),  # box corner, ~76 km out
                self._sv("444444", 55.52, -4.02),  # 2.6 km from home
            ]
        }
        response = MagicMock()
        response.raise_for_status = MagicMock()
        response.json.return_value = payload
        provider._session.get.return_value = response

        query = FlightQuery(
            zone={"tl_y": 56.0, "tl_x": -5.0, "br_y": 55.0, "br_x": -3.0},
            home=[55.5, -4.0, 6371.0],
            max_distance_km=25.0,
        )

        kept = provider._get_states(query)

        # The corner is ~76 km away on the ground despite sitting in-box.
        assert [sv[0] for sv in kept] == ["444444"]

    def test_overhead_high_flight_kept(self):
        """Altitude plays no part in the surface-radius cap (#167)."""
        from unittest.mock import MagicMock

        provider = self._provider()
        payload = {
            "states": [
                self._sv(
                    "555555",
                    55.5,
                    -4.0,
                    baro_alt_m=10668.0,  # 35000 ft straight up
                )
            ]
        }
        response = MagicMock()
        response.raise_for_status = MagicMock()
        response.json.return_value = payload
        provider._session.get.return_value = response

        query = FlightQuery(
            zone={"tl_y": 56.0, "tl_x": -5.0, "br_y": 55.0, "br_x": -3.0},
            home=[55.5, -4.0, 6371.0],
            max_altitude_m=12000.0,  # 35000 ft must pass the altitude band
            max_distance_km=25.0,
        )

        assert [sv[0] for sv in provider._get_states(query)] == ["555555"]


# ---------------------------------------------------------------------------
# AirLabs + FlightAware (keyed route providers)
# ---------------------------------------------------------------------------


class TestAirLabs:
    def test_route_found(self):
        import utilities.lookups.providers.airlabs.routes as airlabs

        provider = airlabs.RouteProvider({"api_key": "k"})
        response = _response(
            {
                "response": [
                    {"airline_icao": "BAW", "dep_iata": "LHR", "arr_iata": "JFK"}
                ]
            }
        )
        with mock.patch.object(airlabs.requests, "get", return_value=response):
            result = provider.lookup_route(_context("BAW123"))

        assert result.is_found
        assert result.value.origin == "LHR"
        assert result.value.destination == "JFK"
        assert result.value.airline_icao == "BAW"

    def test_missing_key_is_unavailable(self):
        from utilities.lookups.providers.airlabs.routes import RouteProvider

        result = RouteProvider({}).lookup_route(_context("BAW123"))
        assert result.is_unavailable

    def test_empty_response_is_not_found(self):
        import utilities.lookups.providers.airlabs.routes as airlabs

        provider = airlabs.RouteProvider({"api_key": "k"})
        with mock.patch.object(airlabs.requests, "get", return_value=_response({})):
            result = provider.lookup_route(_context("BAW123"))
        assert result.is_not_found

    def test_route_found_with_icao_to_iata(self):
        import utilities.lookups.providers.flightaware.routes as flightaware

        provider = flightaware.RouteProvider({"api_key": "k"})
        response = _response(
            {"flights": [{"origin": {"code": "EGLL"}, "destination": {"code": "KJFK"}}]}
        )
        with mock.patch.object(flightaware.requests, "get", return_value=response):
            result = provider.lookup_route(_context("BAW123"))

        assert result.is_found
        # AeroAPI answers in ICAO codes; the bundled table restores IATA.
        assert result.value.origin == "LHR"
        assert result.value.destination == "JFK"

    def test_404_is_not_found(self):
        import utilities.lookups.providers.flightaware.routes as flightaware

        provider = flightaware.RouteProvider({"api_key": "k"})
        response = _response({}, status=404)
        with mock.patch.object(flightaware.requests, "get", return_value=response):
            result = provider.lookup_route(_context("BAW123"))
        assert result.is_not_found

    def test_auth_error_is_unavailable(self):
        import utilities.lookups.providers.flightaware.routes as flightaware

        provider = flightaware.RouteProvider({"api_key": "k"})
        with mock.patch.object(
            flightaware.requests, "get", return_value=_response({}, status=401)
        ):
            result = provider.lookup_route(_context("BAW123"))
        assert result.is_unavailable

    def test_callsign_sends_designator_type(self):
        """Callsign lookups are disambiguated with the documented
        ident_type=designator, and only documented parameters are sent:
        AeroAPI rejects unknown query arguments with HTTP 400 - the app
        used to send max_results on every call (#101).  Response shape
        matches the 2026-08-31 live probe capture for AAY430.
        """
        import utilities.lookups.providers.flightaware.routes as flightaware

        provider = flightaware.RouteProvider({"api_key": "k"})
        response = _response(
            {
                "links": {"next": None},
                "num_pages": 1,
                "flights": [
                    {
                        "ident": "AAY430",
                        "registration": "N250NV",
                        "origin": {"code": "KCVG"},
                        "destination": {"code": "KFLL"},
                    }
                ],
            }
        )
        with mock.patch.object(
            flightaware.requests, "get", return_value=response
        ) as mocked:
            result = provider.lookup_route(_context("AAY430"))

        assert result.is_found
        assert result.value.origin == "CVG"
        assert result.value.destination == "FLL"
        assert mocked.call_count == 1
        assert mocked.call_args.kwargs["params"] == {"ident_type": "designator"}
        assert mocked.call_args.args[0].endswith("/flights/AAY430")

    def test_tail_number_sends_registration_type(self):
        """Tail numbers are disambiguated with ident_type=registration (#101)."""
        import utilities.lookups.providers.flightaware.routes as flightaware

        provider = flightaware.RouteProvider({"api_key": "k"})
        with mock.patch.object(
            flightaware.requests,
            "get",
            return_value=_response({"num_pages": 1, "flights": []}),
        ) as mocked:
            result = provider.lookup_route(_context("N40726"))

        assert result.is_not_found
        assert mocked.call_args.kwargs["params"] == {"ident_type": "registration"}
        assert mocked.call_args.args[0].endswith("/flights/N40726")

    def test_position_only_flights_are_not_found(self):
        """Live probe: N40726's recent flights carry no origin/destination -
        the lookup walks them all and reads as not-found, not unavailable."""
        import utilities.lookups.providers.flightaware.routes as flightaware

        provider = flightaware.RouteProvider({"api_key": "k"})
        response = _response(
            {
                "num_pages": 1,
                "flights": [
                    {"ident": "N40726", "origin": None, "destination": None},
                    {"ident": "N40726", "registration": "N40726"},
                ],
            }
        )
        with mock.patch.object(
            flightaware.requests, "get", return_value=response
        ) as mocked:
            result = provider.lookup_route(_context("N40726"))

        assert result.is_not_found
        assert mocked.call_count == 1

    def test_ambiguous_ident_omits_ident_type(self):
        """Shapes that are neither obviously a callsign nor a registration
        rely on the API's default interpretation - and never undocumented
        parameters (#101)."""
        import utilities.lookups.providers.flightaware.routes as flightaware

        provider = flightaware.RouteProvider({"api_key": "k"})
        with mock.patch.object(
            flightaware.requests,
            "get",
            return_value=_response({"num_pages": 1, "flights": []}),
        ) as mocked:
            result = provider.lookup_route(_context("A835AB"))

        assert result.is_not_found
        assert mocked.call_args.kwargs["params"] == {}

    def test_400_reads_as_not_found_single_call(self, caplog):
        """AeroAPI 400s on unparseable requests (unsupported parameter or
        malformed ident).  The body is logged, the lookup reads as
        not-found, and no retry spends a second billed call (#101)."""
        import utilities.lookups.providers.flightaware.routes as flightaware

        provider = flightaware.RouteProvider({"api_key": "k"})
        response = _response(
            {
                "title": "Error Parsing Arguments",
                "reason": "PARSING_ERROR",
                "detail": "Invalid argument 'max_results' supplied",
                "status": 400,
            },
            status=400,
        )
        with (
            mock.patch.object(
                flightaware.requests, "get", side_effect=[response]
            ) as mocked,
            caplog.at_level(logging.DEBUG),
        ):
            result = provider.lookup_route(_context("AAY430"))

        assert result.is_not_found
        assert not result.is_unavailable
        assert mocked.call_count == 1  # a retry would exhaust side_effect
        assert "Invalid argument 'max_results' supplied" in caplog.text

    def test_ident_with_space_is_url_encoded(self):
        """Whitespace in feed idents must not corrupt the request path."""
        import utilities.lookups.providers.flightaware.routes as flightaware

        provider = flightaware.RouteProvider({"api_key": "k"})
        with mock.patch.object(
            flightaware.requests,
            "get",
            return_value=_response({"num_pages": 1, "flights": []}),
        ) as mocked:
            result = provider.lookup_route(_context("BA 123"))

        assert result.is_not_found
        assert mocked.call_args.args[0].endswith("/flights/BA%20123")

    def test_rate_limit_is_still_unavailable(self):
        import utilities.lookups.providers.flightaware.routes as flightaware

        provider = flightaware.RouteProvider({"api_key": "k"})
        with mock.patch.object(
            flightaware.requests, "get", return_value=_response({}, status=429)
        ):
            result = provider.lookup_route(_context("BAW123"))
        assert result.is_unavailable


# ---------------------------------------------------------------------------
# FlightRadar24 API (official, commercial)
# ---------------------------------------------------------------------------


def _fr24_record(**fields):
    record = {
        "fr24_id": "abc123",
        "hex": "406DF5",
        "callsign": "BAW1AB",
        "flight": "BA1AB",
        "lat": 55.5,
        "lon": -4.0,
        "alt": 12000,
        "gspeed": 400,
        "track": 90,
        "vspeed": -64,
        "orig_iata": "LHR",
        "orig_icao": "EGLL",
        "dest_iata": "DOH",
        "dest_icao": "OTHH",
        "painted_as": "BAW",
        "type": "A35K",
        "reg": "G-XWBA",
        "sqr": "1000",
    }
    record.update(fields)
    return record


def _fr24_response(data, status=200):
    response = mock.Mock()
    response.status_code = status
    response.json.return_value = {"data": data}
    return response


@pytest.fixture
def fresh_fr24api_cache():
    """Isolate the module-level fr24api callsign dedup cache per test."""
    import utilities.lookups.providers.fr24api.client as client

    client.clear_position_cache()
    yield
    client.clear_position_cache()


class TestFr24ApiFlights:
    def _fetch(self, monkeypatch, data=None, status=200, **query_fields):
        import utilities.lookups.providers.fr24api.flights as fr24api
        from utilities.lookups.results import FlightQuery

        captured = {}

        def fake_get(path, token, params=None):
            captured["path"] = path
            captured["token"] = token
            captured["params"] = params
            return _fr24_response(data or [], status)

        monkeypatch.setattr(fr24api, "_get_explicit", fake_get, raising=False)
        # The provider imports get() inside fetch(); patch the client module.
        import utilities.lookups.providers.fr24api.client as client

        monkeypatch.setattr(client, "get", fake_get)

        query = FlightQuery(
            zone={"tl_y": 56.0, "tl_x": -5.0, "br_y": 55.0, "br_x": -3.0},
            home=[55.5, -4.0, 100],
            **query_fields,
        )
        result = fr24api.FlightProvider({"api_key": "TOK"}).fetch(query)
        return result, captured

    def test_found_and_mapped(self, monkeypatch):
        result, captured = self._fetch(
            monkeypatch,
            data=[_fr24_record(), _fr24_record(hex="222222", lat=54.0)],
        )
        assert result.is_found
        assert [o.icao for o in result.value] == ["406df5"]
        obs = result.value[0]
        assert obs.callsign == "BAW1AB"
        assert obs.flight_number == "BA1AB"
        assert obs.altitude_ft == 12000
        assert obs.ground_speed_kt == 400
        assert obs.heading_deg == 90
        assert obs.vertical_speed_fpm == -64
        assert obs.origin == "LHR"
        assert obs.destination == "DOH"
        assert obs.airline_icao == "BAW"
        assert obs.squawk == "1000"
        # The record's ICAO type designator rides along as pre-fill.
        assert obs.icao_type == "A35K"
        # Bounds use the zone corners, north-south-west-east order.
        assert captured["path"] == "/api/live/flight-positions/full"
        assert captured["params"]["bounds"] == "56.0,55.0,-5.0,-3.0"
        assert captured["token"] == "TOK"

    def test_sorted_by_distance_from_home(self, monkeypatch):
        result, _ = self._fetch(
            monkeypatch,
            data=[
                _fr24_record(hex="far", lat=55.05, lon=-3.1),
                _fr24_record(hex="near", lat=55.5, lon=-4.0),
            ],
        )
        assert result.is_found
        # Observer is at (55.5, -4.0): the overhead flight sorts first even
        # though the feed listed it second.
        assert [o.icao for o in result.value] == ["near", "far"]

    def test_radius_cap_drops_box_corner(self, monkeypatch):
        """#167: a corner aircraft past the search-radius circle never displays."""
        result, _ = self._fetch(
            monkeypatch,
            data=[
                _fr24_record(hex="far", lat=55.95, lon=-3.1),
                _fr24_record(hex="near"),
            ],
            max_distance_km=25.0,
        )
        assert result.is_found
        # The corner is ~76 km away on the ground despite sitting in-box.
        assert [o.icao for o in result.value] == ["near"]

    def test_no_token_is_unavailable(self):
        import utilities.lookups.providers.fr24api.flights as fr24api

        result = fr24api.FlightProvider({}).fetch(_query())
        assert result.is_unavailable

    def test_auth_and_credit_errors_are_unavailable(self, monkeypatch):
        import utilities.lookups.providers.fr24api.client as client
        import utilities.lookups.providers.fr24api.flights as fr24api

        monkeypatch.setattr(
            client, "get", lambda *a, **k: _fr24_response([], status=402)
        )
        from utilities.lookups.results import FlightQuery

        result = fr24api.FlightProvider({"api_key": "TOK"}).fetch(
            FlightQuery(
                zone={"tl_y": 56.0, "tl_x": -5.0, "br_y": 55.0, "br_x": -3.0},
                home=[55.5, -4.0, 100],
            )
        )
        assert result.is_unavailable
        assert "credit" in result.reason

    def test_transport_error_is_unavailable(self, monkeypatch):
        import requests

        import utilities.lookups.providers.fr24api.client as client
        import utilities.lookups.providers.fr24api.flights as fr24api

        def boom(*args, **kwargs):
            raise requests.ConnectionError("down")

        monkeypatch.setattr(client, "get", boom)
        from utilities.lookups.results import FlightQuery

        result = fr24api.FlightProvider({"api_key": "TOK"}).fetch(
            FlightQuery(
                zone={"tl_y": 56.0, "tl_x": -5.0, "br_y": 55.0, "br_x": -3.0},
                home=[55.5, -4.0, 100],
            )
        )
        assert result.is_unavailable


@pytest.mark.usefixtures("fresh_fr24api_cache")
class TestFr24ApiRoutes:
    def _lookup(self, monkeypatch, data=None, status=200, callsign="BAW1AB"):
        import utilities.lookups.providers.fr24api.client as client
        import utilities.lookups.providers.fr24api.routes as fr24api

        monkeypatch.setattr(
            client, "get", lambda *a, **k: _fr24_response(data or [], status)
        )
        return fr24api.RouteProvider({"api_key": "TOK"}).lookup_route(
            _context(callsign)
        )

    def test_found(self, monkeypatch):
        result = self._lookup(monkeypatch, data=[_fr24_record()])
        assert result.is_found
        assert result.value.origin == "LHR"
        assert result.value.destination == "DOH"
        assert result.value.airline_icao == "BAW"
        assert result.value.icao_type == "A35K"

    def test_icao_only_codes_converted(self, monkeypatch):
        record = {
            "orig_iata": "",
            "orig_icao": "EGLL",
            "dest_iata": "",
            "dest_icao": "KJFK",
        }
        result = self._lookup(monkeypatch, data=[record])
        assert result.is_found
        assert result.value.origin == "LHR"
        assert result.value.destination == "JFK"

    def test_unroutable_flight_is_not_found(self, monkeypatch):
        record = {"orig_iata": "", "dest_iata": "", "orig_icao": "", "dest_icao": ""}
        result = self._lookup(monkeypatch, data=[record])
        assert result.is_not_found

    def test_unknown_callsign_is_not_found(self, monkeypatch):
        result = self._lookup(monkeypatch, data=[])
        assert result.is_not_found

    def test_no_callsign_is_not_found(self):
        from utilities.lookups.providers.fr24api.routes import RouteProvider

        assert RouteProvider({"api_key": "TOK"}).lookup_route(_context("")).is_not_found

    def test_missing_token_is_unavailable(self):
        from utilities.lookups.providers.fr24api.routes import RouteProvider

        result = RouteProvider({}).lookup_route(_context("BAW1AB"))
        assert result.is_unavailable

    def test_credit_error_is_unavailable(self, monkeypatch):
        result = self._lookup(monkeypatch, data=[], status=402)
        assert result.is_unavailable
        assert "credit" in result.reason


@pytest.mark.usefixtures("fresh_fr24api_cache")
class TestFr24ApiAircraft:
    def test_found(self, monkeypatch):
        import utilities.lookups.providers.fr24api.aircraft as fr24api
        import utilities.lookups.providers.fr24api.client as client

        monkeypatch.setattr(
            client, "get", lambda *a, **k: _fr24_response([_fr24_record()])
        )
        result = fr24api.AircraftProvider({"api_key": "TOK"}).lookup_aircraft(
            _context("BAW1AB")
        )
        assert result.is_found
        assert result.value.registration == "G-XWBA"
        assert result.value.plane == "A35K"
        # FR24's "type" doubles as the ICAO type code.
        assert result.value.icao_type == "A35K"
        assert result.value.operator_icao == "BAW"

    def test_unknown_callsign_is_not_found(self, monkeypatch):
        import utilities.lookups.providers.fr24api.aircraft as fr24api
        import utilities.lookups.providers.fr24api.client as client

        monkeypatch.setattr(client, "get", lambda *a, **k: _fr24_response([]))
        result = fr24api.AircraftProvider({"api_key": "TOK"}).lookup_aircraft(
            _context("BAW1AB")
        )
        assert result.is_not_found

    def test_no_callsign_is_not_found(self):
        import utilities.lookups.providers.fr24api.aircraft as fr24api

        result = fr24api.AircraftProvider({"api_key": "TOK"}).lookup_aircraft(
            _context("")
        )
        assert result.is_not_found

    def test_missing_token_is_unavailable(self):
        import utilities.lookups.providers.fr24api.aircraft as fr24api

        result = fr24api.AircraftProvider({}).lookup_aircraft(_context("BAW1AB"))
        assert result.is_unavailable

    def test_route_and_aircraft_share_one_billed_call(self, monkeypatch):
        """Route + aircraft fire the IDENTICAL callsign request; the client
        dedups them into one billed call (every call is billed - measured
        2026-08-31 at ~8 credits/record, rapid re-calls 429)."""
        import utilities.lookups.providers.fr24api.aircraft as fr24_aircraft
        import utilities.lookups.providers.fr24api.client as client
        import utilities.lookups.providers.fr24api.routes as fr24_routes

        calls = []

        def fake_get(path, token, params=None):
            calls.append((path, token, params))
            return _fr24_response([_fr24_record()])

        monkeypatch.setattr(client, "get", fake_get)

        route = fr24_routes.RouteProvider({"api_key": "TOK"}).lookup_route(
            _context("BAW1AB")
        )
        plane = fr24_aircraft.AircraftProvider({"api_key": "TOK"}).lookup_aircraft(
            _context("BAW1AB")
        )

        assert route.is_found
        assert route.value.origin == "LHR"
        assert route.value.destination == "DOH"
        assert plane.is_found
        assert plane.value.registration == "G-XWBA"
        assert len(calls) == 1
        assert calls[0][2] == {"callsigns": "BAW1AB", "limit": 1}

    def test_error_answers_are_never_cached(self, monkeypatch):
        """A 400 on the route walk must not poison the aircraft walk's own
        request - errors re-issue (and re-bill) per capability."""
        import utilities.lookups.providers.fr24api.aircraft as fr24_aircraft
        import utilities.lookups.providers.fr24api.client as client
        import utilities.lookups.providers.fr24api.routes as fr24_routes

        calls = []
        responses = [
            _fr24_response([], status=400),  # route walk rejected
            _fr24_response([_fr24_record()]),  # aircraft walk succeeds
        ]

        def fake_get(path, token, params=None):
            calls.append(params)
            return responses.pop(0)

        monkeypatch.setattr(client, "get", fake_get)

        route = fr24_routes.RouteProvider({"api_key": "TOK"}).lookup_route(
            _context("BAW1AB")
        )
        plane = fr24_aircraft.AircraftProvider({"api_key": "TOK"}).lookup_aircraft(
            _context("BAW1AB")
        )

        assert route.is_not_found  # 400 -> not-found, never unavailable
        assert plane.is_found
        assert len(calls) == 2  # the 400 was not cached
        assert calls[0] == calls[1]  # identical request re-issued


class TestFr24ApiCatalogue:
    def test_registered(self):
        from utilities.lookups.registry import PROVIDERS

        spec = PROVIDERS["fr24api"]
        assert spec.implements("flights")
        assert spec.implements("routes")
        assert spec.implements("aircraft")

    def test_config_defaults(self):
        from setup.configuration import DEFAULTS

        assert DEFAULTS["providers"]["fr24api"] == {"api_key": ""}
        assert any(e["provider"] == "fr24api" for e in DEFAULTS["flight_providers"])
        assert any(e["provider"] == "fr24api" for e in DEFAULTS["route_providers"])

    def test_completeness_pass_appends_fr24api_disabled(self):
        from setup.configuration import _complete_provider_lists

        data = {
            "flight_providers": [{"provider": "fr24", "enabled": True}],
            "route_providers": [{"provider": "hexdb", "enabled": True}],
            "providers": {},
        }
        _complete_provider_lists(data)
        flight = {e["provider"]: e["enabled"] for e in data["flight_providers"]}
        route = {e["provider"] for e in data["route_providers"]}
        assert flight["fr24api"] is False
        assert "fr24api" in route

    def test_billing_warning_surfaces_for_users(self):
        """Provider description carries the warning Colin trimmed to his
        preferred short wording (11:32 tidy-up): billing is per returned
        record and continuous polling is discouraged."""
        from utilities.lookups.registry import PROVIDERS

        spec = PROVIDERS["fr24api"]
        text = spec.description  # description is a plain str
        assert "Billing warning" in text
        assert "Billed per returned record" in text
        assert "free providers" in text


class TestAirplanesLiveCard:
    def test_contributor_limitation_surfaces_for_users(self):
        """The card must explain api.airplanes.live only answers callers
        already feeding the network (#123)."""
        from utilities.lookups.registry import PROVIDERS

        spec = PROVIDERS["airplaneslive"]
        text = spec.description  # description is a plain str
        assert "contributor" in text.lower()
        assert "403" in text
        assert "how-to-feed" in text


# ---------------------------------------------------------------------------
# 4xx ident-rejection semantics (#101 family): providers must treat
# parameter/format rejections as NOT_FOUND and never quarantine.
# ---------------------------------------------------------------------------


class TestAdsbDbRejectedIdent:
    def test_route_400_is_not_found(self):
        import utilities.lookups.providers.adsbdb.routes as adsbdb

        provider = adsbdb.RouteProvider({})
        with mock.patch.object(adsbdb, "_get", return_value=_response({}, status=400)):
            result = provider.lookup_route(_context("BA 123"))
        assert result.is_not_found
        assert not result.is_unavailable

    def test_route_server_error_is_unavailable(self):
        # fail-closed still works: 500 is a provider failure
        import requests

        import utilities.lookups.providers.adsbdb.routes as adsbdb

        response = _response({}, status=500)
        response.raise_for_status.side_effect = requests.exceptions.HTTPError("500")
        provider = adsbdb.RouteProvider({})
        with mock.patch.object(adsbdb, "_get", return_value=response):
            result = provider.lookup_route(_context("BAW123"))
        assert result.is_unavailable

    def test_aircraft_400_is_not_found(self):
        import utilities.lookups.providers.adsbdb.aircraft as adsbdb_aircraft

        provider = adsbdb_aircraft.AircraftProvider({})
        with mock.patch.object(
            adsbdb_aircraft, "_get", return_value=_response({}, status=400)
        ):
            result = provider.lookup_aircraft(
                LookupContext(callsign="", mode_s="zz zz")
            )
        assert result.is_not_found


class TestAdsbDbAircraftType:
    """adsbdb carries the ICAO type designator alongside its full model."""

    _RESPONSE = {
        "response": {
            "aircraft": {
                "type": "A320 251NSL",
                "icao_type": "A20N",
                "manufacturer": "Airbus",
                "mode_s": "40772F",
                "registration": "G-UZHZ",
                "registered_owner_operator_flag_code": "EZY",
                "registered_owner": "easyJet Airline",
            }
        }
    }

    def test_parse_keeps_short_code(self):
        import utilities.lookups.providers.adsbdb.aircraft as adsbdb_aircraft

        info = adsbdb_aircraft.parse_aircraft(self._RESPONSE)

        assert info.plane == "Airbus A20N"
        assert info.icao_type == "A20N"

    def test_parse_without_short_code(self):
        import utilities.lookups.providers.adsbdb.aircraft as adsbdb_aircraft

        data = {
            "response": {
                "aircraft": {
                    "type": "A320 251NSL",
                    "icao_type": "",
                    "manufacturer": "Airbus",
                    "registration": "G-UZHZ",
                }
            }
        }
        info = adsbdb_aircraft.parse_aircraft(data)

        assert info.plane == "A320 251NSL"
        assert info.icao_type == ""

    def test_provider_found_passes_short_code_through(self):
        import utilities.lookups.providers.adsbdb.aircraft as adsbdb_aircraft

        provider = adsbdb_aircraft.AircraftProvider({})
        with mock.patch.object(
            adsbdb_aircraft, "_get", return_value=_response(self._RESPONSE)
        ):
            result = provider.lookup_aircraft(
                LookupContext(callsign="", mode_s="40772f")
            )

        assert result.is_found
        assert result.value.icao_type == "A20N"


class TestAeroDataBoxRejectedParams:
    @pytest.mark.parametrize("status", [400, 422])
    def test_routes_rejected_parameters_are_not_found(self, status):
        import utilities.lookups.providers.aerodatabox.routes as aerodatabox

        response = _response({}, status=status)
        with mock.patch.object(
            aerodatabox, "aerodatabox_get", return_value=(response, None)
        ):
            result = aerodatabox.RouteProvider({"api_key": "***"}).lookup_route(
                _context("BA 123")
            )
        assert result.is_not_found
        assert not result.is_unavailable

    def test_routes_rate_limit_is_unavailable(self):
        import utilities.lookups.providers.aerodatabox.routes as aerodatabox

        response = _response({}, status=429)
        with mock.patch.object(
            aerodatabox, "aerodatabox_get", return_value=(response, None)
        ):
            result = aerodatabox.RouteProvider({"api_key": "***"}).lookup_route(
                _context("BAW123")
            )
        assert result.is_unavailable

    def test_routes_server_error_is_unavailable(self):
        import requests

        import utilities.lookups.providers.aerodatabox.routes as aerodatabox

        with mock.patch.object(
            aerodatabox,
            "aerodatabox_get",
            side_effect=requests.exceptions.HTTPError("boom"),
        ):
            result = aerodatabox.RouteProvider({"api_key": "***"}).lookup_route(
                _context("BAW123")
            )
        assert result.is_unavailable

    @pytest.mark.parametrize("status", [400, 422])
    def test_aircraft_rejected_parameters_are_not_found(self, status):
        import utilities.lookups.providers.aerodatabox.aircraft as aerodatabox

        response = _response({}, status=status)
        with mock.patch.object(
            aerodatabox, "aerodatabox_get", return_value=(response, None)
        ):
            result = aerodatabox.AircraftProvider({"api_key": "***"}).lookup_aircraft(
                LookupContext(callsign="", mode_s="40 6df5")
            )
        assert result.is_not_found


class TestAirLabsRejectedIdent:
    @pytest.mark.parametrize("status", [400, 404])
    def test_rejected_ident_is_not_found(self, status):
        import utilities.lookups.providers.airlabs.routes as airlabs

        provider = airlabs.RouteProvider({"api_key": "k"})
        with mock.patch.object(
            airlabs.requests, "get", return_value=_response({}, status=status)
        ):
            result = provider.lookup_route(_context("BA 123"))
        assert result.is_not_found
        assert not result.is_unavailable

    def test_auth_error_is_unavailable(self):
        import utilities.lookups.providers.airlabs.routes as airlabs

        provider = airlabs.RouteProvider({"api_key": "k"})
        with mock.patch.object(
            airlabs.requests, "get", return_value=_response({}, status=401)
        ):
            result = provider.lookup_route(_context("BAW123"))
        assert result.is_unavailable


class TestFr24ApiRejectedIdent:
    def test_routes_400_is_not_found(self, monkeypatch):
        import utilities.lookups.providers.fr24api.client as client
        import utilities.lookups.providers.fr24api.routes as fr24api

        monkeypatch.setattr(client, "get", lambda *a, **k: _fr24_response([], 400))
        result = fr24api.RouteProvider({"api_key": "TOK"}).lookup_route(
            _context("BA 123")
        )
        assert result.is_not_found
        assert not result.is_unavailable

    def test_routes_server_error_is_unavailable(self, monkeypatch):
        import utilities.lookups.providers.fr24api.client as client
        import utilities.lookups.providers.fr24api.routes as fr24api

        monkeypatch.setattr(client, "get", lambda *a, **k: _fr24_response([], 500))
        result = fr24api.RouteProvider({"api_key": "TOK"}).lookup_route(
            _context("BAW123")
        )
        assert result.is_unavailable

    def test_aircraft_400_is_not_found(self, monkeypatch):
        import utilities.lookups.providers.fr24api.aircraft as fr24api
        import utilities.lookups.providers.fr24api.client as client

        monkeypatch.setattr(client, "get", lambda *a, **k: _fr24_response([], 400))
        result = fr24api.AircraftProvider({"api_key": "TOK"}).lookup_aircraft(
            _context("BA 123")
        )
        assert result.is_not_found


# ---------------------------------------------------------------------------
# FlyItalyADSB - flights (readsb dialect, km radius, with=route prefill),
# routes (observed flight history) and aircraft (profile endpoint)
# ---------------------------------------------------------------------------


def _flights_route(from_iata=None, from_icao=None, to_iata=None, to_icao=None):
    """A with=route object as FlyItalyADSB rides onto a live record."""
    route = {"count": 4, "last_day": "2026-12-01", "source": "observed"}
    if from_icao:
        route["from"] = from_icao
        route["from_iata"] = from_iata
    if to_icao:
        route["to"] = to_icao
        route["to_iata"] = to_iata
    return route


class TestFlyItalyAdsbFlights:
    def test_session_carries_key_and_user_agent(self):
        import utilities.lookups.providers.flyitalyadsb.flights as fia

        provider = fia.FlightProvider({"api_key": "fia_test_key"})

        assert provider._session.headers["X-Api-Key"] == "fia_test_key"
        assert provider._session.headers["User-Agent"].startswith("FlightTracker/")

    def test_radius_is_expressed_in_kilometres(self):
        from utilities.lookups.providers.common.aggregator import zone_radius_nm

        provider = _provider("flyitalyadsb", _response({"ac": [_record()]}))
        provider.fetch(_query())

        call = provider._session.get.call_args
        url, kwargs = call.args[0], call.kwargs
        expected_km = round(zone_radius_nm(_query().zone) * 1.852, 1)
        # The endpoint segment is the same distance in km, not NM.
        assert f"/dist/{expected_km}" in url
        assert "/lat/55.5/lon/-4.0/" in url
        assert kwargs.get("params") == {"with": "route"}

    def test_fetch_maps_fields(self):
        provider = _provider("flyitalyadsb", _response({"ac": [_record()]}))

        result = provider.fetch(_query())

        assert result.is_found
        assert len(result.value) == 1
        obs = result.value[0]
        assert obs.icao == "406df5"
        assert obs.callsign == "GSGTS"
        assert obs.altitude_ft == 6000
        assert obs.registration == "G-SGTS"
        assert obs.icao_type == "DHC6"

    def test_route_prefill_from_records(self):
        payload = {
            "ac": [
                _record(
                    route=_flights_route(
                        from_iata="BWI",
                        from_icao="KBWI",
                        to_iata="DAL",
                        to_icao="KDAL",
                    )
                )
            ]
        }
        provider = _provider("flyitalyadsb", _response(payload))

        result = provider.fetch(_query())

        assert result.is_found
        assert result.value[0].origin == "BWI"
        assert result.value[0].destination == "DAL"

    def test_route_prefill_converts_bare_icao(self):
        payload = {
            "ac": [
                _record(
                    route=_flights_route(
                        from_icao="EGSS",
                        to_icao="EIDW",
                    )
                )
            ]
        }
        provider = _provider("flyitalyadsb", _response(payload))

        result = provider.fetch(_query())

        assert result.value[0].origin == "STN"
        assert result.value[0].destination == "DUB"

    def test_no_route_object_leaves_prefill_blank(self):
        provider = _provider("flyitalyadsb", _response({"ac": [_record()]}))

        result = provider.fetch(_query())

        obs = result.value[0]
        assert obs.origin == ""
        assert obs.destination == ""

    def test_unreachable_is_unavailable(self):
        import requests

        provider = _provider("flyitalyadsb", _response({}))
        provider._session.get.side_effect = requests.ConnectionError("boom")

        result = provider.fetch(_query())
        assert result.is_unavailable


def _callsign_flights(flights, usual=None):
    """A CallsignFlights response body (newest flight first)."""
    return {
        "callsign": "SWA1190",
        "count": len(flights),
        "flights": flights,
        "usual": usual or [],
    }


def _flight_end(airport="KBWI", iata="BWI", name=None, country=None):
    end = {"airport": airport, "iata": iata, "seen": "ground", "time": 1793882940}
    if name:
        end["name"] = name
    if country:
        end["country"] = country
    return end


def _flight(departure, arrival):
    return {
        "icao": "abe4b9",
        "callsign": "SWA1190",
        "r": "N8657B",
        "t": "B738",
        "from": departure,
        "to": arrival,
        "day": "2026-12-01",
    }


class TestFlyItalyAdsbRoutes:
    def test_newest_complete_flight_wins(self, monkeypatch):
        import utilities.lookups.providers.flyitalyadsb.routes as fia

        body = _callsign_flights(
            [
                _flight(_flight_end("KDAL", "DAL"), _flight_end("KBWI", "BWI")),
                _flight(_flight_end("KHOU", "HOU"), _flight_end("KDAL", "DAL")),
            ]
        )
        monkeypatch.setattr(
            fia, "flyitalyadsb_get", lambda *a, **k: (_response(body), body)
        )

        result = fia.RouteProvider({"api_key": "k"}).lookup_route(_context("SWA1190"))

        assert result.is_found
        assert result.value.origin == "DAL"
        assert result.value.destination == "BWI"

    def test_flight_with_only_one_end_answers_partially(self, monkeypatch):
        import utilities.lookups.providers.flyitalyadsb.routes as fia

        # The receivers missed yesterday's landing: the end is null.  The
        # origin is still this flight's truth; the destination stays blank
        # and the route pipeline merges it from the next provider.
        body = _callsign_flights([_flight(_flight_end("KDAL", "DAL"), None)])
        monkeypatch.setattr(
            fia, "flyitalyadsb_get", lambda *a, **k: (_response(body), body)
        )

        result = fia.RouteProvider({"api_key": "k"}).lookup_route(_context("SWA1190"))

        assert result.is_found
        assert result.value.origin == "DAL"
        assert result.value.destination == ""

    def test_flight_with_neither_end_falls_to_the_next_older(self, monkeypatch):
        import utilities.lookups.providers.flyitalyadsb.routes as fia

        body = _callsign_flights(
            [
                _flight(None, None),  # airborne, ends not yet identified
                _flight(_flight_end("KBWI", "BWI"), _flight_end("KDAL", "DAL")),
                _flight(_flight_end("KHOU", "HOU"), _flight_end("KDAL", "DAL")),
            ]
        )
        monkeypatch.setattr(
            fia, "flyitalyadsb_get", lambda *a, **k: (_response(body), body)
        )

        result = fia.RouteProvider({"api_key": "k"}).lookup_route(_context("SWA1190"))

        assert result.is_found
        assert result.value.origin == "BWI"
        assert result.value.destination == "DAL"

    def test_usual_pair_is_the_fallback(self, monkeypatch):
        import utilities.lookups.providers.flyitalyadsb.routes as fia

        body = _callsign_flights(
            [],
            usual=[
                {
                    "from": "KBWI",
                    "from_iata": "BWI",
                    "to": "KDAL",
                    "to_iata": "DAL",
                    "count": 4,
                    "last_day": "2026-11-30",
                }
            ],
        )
        monkeypatch.setattr(
            fia, "flyitalyadsb_get", lambda *a, **k: (_response(body), body)
        )

        result = fia.RouteProvider({"api_key": "k"}).lookup_route(_context("SWA1190"))

        assert result.is_found
        assert result.value.origin == "BWI"
        assert result.value.destination == "DAL"

    def test_no_flights_is_not_found(self, monkeypatch):
        import utilities.lookups.providers.flyitalyadsb.routes as fia

        # No observed flights in the period answers 200 with count 0.
        body = _callsign_flights([])
        monkeypatch.setattr(
            fia, "flyitalyadsb_get", lambda *a, **k: (_response(body), body)
        )

        result = fia.RouteProvider({"api_key": "k"}).lookup_route(_context("NEW123"))
        assert result.is_not_found
        assert not result.is_unavailable

    @pytest.mark.parametrize("status", [400, 404])
    def test_rejected_or_unknown_is_not_found(self, status, monkeypatch):
        import utilities.lookups.providers.flyitalyadsb.routes as fia

        response = _response({}, status=status)
        monkeypatch.setattr(fia, "flyitalyadsb_get", lambda *a, **k: (response, None))
        result = fia.RouteProvider({"api_key": "k"}).lookup_route(_context("BA 123"))
        assert result.is_not_found
        assert not result.is_unavailable

    @pytest.mark.parametrize("status", [401, 403, 429, 503])
    def test_limit_and_server_errors_are_unavailable(self, status, monkeypatch):
        import utilities.lookups.providers.flyitalyadsb.routes as fia

        response = _response({}, status=status)
        monkeypatch.setattr(fia, "flyitalyadsb_get", lambda *a, **k: (response, None))
        result = fia.RouteProvider({"api_key": "k"}).lookup_route(_context("BAW123"))
        assert result.is_unavailable

    def test_names_seed_from_the_response(self, monkeypatch):
        import utilities.lookups.providers.flyitalyadsb.routes as fia

        name = "Baltimore/Washington International Airport"
        body = _callsign_flights(
            [
                _flight(
                    _flight_end("KBWI", "BWI", name=name, country="US"),
                    _flight_end("KDAL", "DAL"),
                )
            ]
        )
        monkeypatch.setattr(
            fia, "flyitalyadsb_get", lambda *a, **k: (_response(body), body)
        )

        result = fia.RouteProvider({"api_key": "k"}).lookup_route(_context("SWA1190"))

        assert result.value.origin_name == name
        assert result.value.origin_country == "US"

    def test_no_callsign_is_not_found(self):
        import utilities.lookups.providers.flyitalyadsb.routes as fia

        result = fia.RouteProvider({"api_key": "k"}).lookup_route(_context(""))
        assert result.is_not_found


def _profile(identity):
    return {"icao": "abe4b9", "identity": identity, "live": {"seen_now": False}}


class TestFlyItalyAdsbAircraft:
    def test_identity_maps_to_aircraft_info(self, monkeypatch):
        import utilities.lookups.providers.flyitalyadsb.aircraft as fia

        body = _profile(
            {
                "registration": "N8657B",
                "icao_type": "B738",
                "type_description": "Boeing 737-800",
                "year": 2015,
            }
        )
        monkeypatch.setattr(
            fia, "flyitalyadsb_get", lambda *a, **k: (_response(body), body)
        )

        result = fia.AircraftProvider({"api_key": "k"}).lookup_aircraft(
            LookupContext(callsign="", mode_s="abe4b9")
        )

        assert result.is_found
        assert result.value.registration == "N8657B"
        assert result.value.icao_type == "B738"
        assert result.value.plane == "Boeing 737-800"
        assert result.value.operator_icao == ""  # their API carries none

    def test_unknown_aircraft_is_not_found(self, monkeypatch):
        import utilities.lookups.providers.flyitalyadsb.aircraft as fia

        response = _response({}, status=404)  # not seen now, no history
        monkeypatch.setattr(fia, "flyitalyadsb_get", lambda *a, **k: (response, None))
        result = fia.AircraftProvider({"api_key": "k"}).lookup_aircraft(
            LookupContext(callsign="", mode_s="abc123")
        )
        assert result.is_not_found

    @pytest.mark.parametrize("status", [401, 403, 429])
    def test_limit_and_auth_errors_are_unavailable(self, status, monkeypatch):
        import utilities.lookups.providers.flyitalyadsb.aircraft as fia

        response = _response({}, status=status)
        monkeypatch.setattr(fia, "flyitalyadsb_get", lambda *a, **k: (response, None))
        result = fia.AircraftProvider({"api_key": "k"}).lookup_aircraft(
            LookupContext(callsign="", mode_s="abe4b9")
        )
        assert result.is_unavailable

    def test_rejected_parameters_are_not_found(self, monkeypatch):
        import utilities.lookups.providers.flyitalyadsb.aircraft as fia

        response = _response({}, status=400)
        monkeypatch.setattr(fia, "flyitalyadsb_get", lambda *a, **k: (response, None))
        result = fia.AircraftProvider({"api_key": "k"}).lookup_aircraft(
            LookupContext(callsign="", mode_s="zz")
        )
        assert result.is_not_found
        assert not result.is_unavailable

    def test_no_mode_s_is_not_found(self):
        import utilities.lookups.providers.flyitalyadsb.aircraft as fia

        result = fia.AircraftProvider({"api_key": "k"}).lookup_aircraft(
            _context("SWA1190")
        )
        assert result.is_not_found


class TestFlyItalyAdsbCatalogue:
    def test_registered(self):
        from utilities.lookups.registry import provider_spec

        spec = provider_spec("flyitalyadsb")
        assert spec is not None
        assert spec.name == "FlyItalyADSB"
        assert spec.factories.keys() == {"flights", "routes", "aircraft"}

    def test_config_defaults(self):
        from utilities.lookups.registry import provider_spec

        descriptor = provider_spec("flyitalyadsb").config
        assert descriptor.defaults()["api_key"] == ""
        assert descriptor.missing_required({}) == ["api_key"]
        assert descriptor.sensitive_fields()[0].key == "api_key"

    def test_flight_startup_probe_wired(self):
        from utilities.lookups.registry import provider_spec

        spec = provider_spec("flyitalyadsb")

        # Flights-capable providers get their startup_check(settings)
        # probe wired automatically from the flights module.
        assert spec.startup_check is not None
        import utilities.lookups.providers.flyitalyadsb.flights as fia

        assert spec.startup_check({}) is fia.startup_check({})
