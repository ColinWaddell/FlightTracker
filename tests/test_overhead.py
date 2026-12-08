"""Tests for the shared overhead helpers and the tar1090 flight adapter."""

import logging
from unittest.mock import MagicMock

import pytest

# ---------------------------------------------------------------------------
# Shared helpers (in overhead_utilities)
# ---------------------------------------------------------------------------
from utilities.lookups.providers.tar1090.flights import (
    FlightProvider as Tar1090FlightProvider,
)
from utilities.lookups.providers.tar1090.flights import _to_observation
from utilities.overhead_utilities import (
    airport_info,
    airport_name,
    bearing_from_home,
    clean_field,
    distance_from_home,
    ground_distance_from_home,
    in_radius,
    in_zone,
)


class TestInZone:
    def test_inside(self):
        zone = {"tl_y": 56.0, "tl_x": -5.0, "br_y": 55.0, "br_x": -3.0}
        assert in_zone(55.5, -4.0, zone) is True

    def test_outside_lat(self):
        zone = {"tl_y": 56.0, "tl_x": -5.0, "br_y": 55.0, "br_x": -3.0}
        assert in_zone(57.0, -4.0, zone) is False

    def test_outside_lon(self):
        zone = {"tl_y": 56.0, "tl_x": -5.0, "br_y": 55.0, "br_x": -3.0}
        assert in_zone(55.5, -6.0, zone) is False

    def test_on_boundary(self):
        zone = {"tl_y": 56.0, "tl_x": -5.0, "br_y": 55.0, "br_x": -3.0}
        # On the boundary should be included (<=, >=)
        assert in_zone(56.0, -5.0, zone) is True
        assert in_zone(55.0, -3.0, zone) is True


class TestInRadius:
    """The radius cap uses the surface metric {distance_to_home} shows (#167)."""

    HOME = [55.5, -4.0, 6371.0]  # observer at sea level

    def test_no_cap_always_passes(self):
        # None = advanced box mode: the corners stay authoritative.
        assert in_radius(50.0, 50.0, self.HOME, None) is True

    def test_inside_radius_passes(self):
        # ~2.6 km from home: 0.02 deg each way.
        assert in_radius(55.52, -4.02, self.HOME, 25.0) is True

    def test_box_corner_past_radius_fails(self):
        # ~76 km from home: inside a one-degree box, far past a 25 km radius.
        assert in_radius(55.95, -3.1, self.HOME, 25.0) is False

    def test_overhead_counts_as_zero(self):
        # An aircraft directly above sits at the observer in surface terms -
        # altitude never inflates the map distance the scroller displays.
        assert in_radius(55.5, -4.0, self.HOME, 0.0) is True

    def test_near_but_not_overhead(self):
        # ~4.5 km north of home: past a zero radius.
        assert in_radius(55.54, -4.0, self.HOME, 0.0) is False


class TestDistanceFromHome:
    def test_directly_overhead(self):
        # Same lat/lon, different altitude
        home = [55.0, -4.0, 6371.0]  # on the surface
        dist = distance_from_home(55.0, -4.0, 10000, home)
        # Should be approximately the altitude converted to km
        assert 1.0 < dist < 5.0  # rough range for 10000ft

    def test_same_point_zero_altitude(self):
        home = [55.0, -4.0, 6371.0]
        dist = distance_from_home(55.0, -4.0, 0, home)
        assert dist == pytest.approx(0.0, abs=0.1)

    def test_far_apart(self):
        home = [55.0, -4.0, 6371.0]
        dist = distance_from_home(60.0, 10.0, 30000, home)
        assert dist > 500.0  # many hundreds of km

    def test_ground_track_matches_haversine(self):
        # 1 degree of longitude at 55N ~ 63.8 km of great-circle ground track
        home = [55.0, -4.0, 6371.0]
        dist = distance_from_home(55.0, -3.0, 0, home)
        assert dist == pytest.approx(63.8, abs=0.5)

    def test_altitude_is_the_vertical_leg(self):
        # 10000 ft directly overhead -> 3.048 km straight up
        home = [55.0, -4.0, 6371.0]
        dist = distance_from_home(55.0, -4.0, 10000, home)
        assert dist == pytest.approx(3.048, abs=0.01)

    def test_observer_above_sea_level(self):
        # home radius 1 km above EARTH_RADIUS_KM, aircraft at ground level
        home = [55.0, -4.0, 6371.0 + 1.0]
        dist = distance_from_home(55.0, -4.0, 0, home)
        assert dist == pytest.approx(1.0, abs=0.01)

    def test_malformed_home_sorts_last(self, caplog):
        with caplog.at_level(logging.WARNING):
            assert distance_from_home(55.0, -4.0, 10000, None) == 1e6
            assert distance_from_home(55.0, -4.0, 10000, [55.0]) == 1e6
            assert distance_from_home(55.0, -4.0, 10000, [55.0, -4.0]) == 1e6
        assert "malformed home" in caplog.text

    def test_non_numeric_position_sorts_last(self, caplog):
        home = [55.0, -4.0, 6371.0]
        with caplog.at_level(logging.WARNING):
            assert distance_from_home("55.0", -4.0, 10000, home) == 1e6
            assert distance_from_home(55.0, -4.0, None, home) == 1e6
            assert distance_from_home(55.0, -4.0, 10000, [None, -4.0, 6371.0]) == 1e6
        assert "non-numeric" in caplog.text

    def test_nan_inf_and_bool_sort_last(self):
        home = [55.0, -4.0, 6371.0]
        assert distance_from_home(float("nan"), -4.0, 10000, home) == 1e6
        assert distance_from_home(55.0, float("inf"), 10000, home) == 1e6
        assert distance_from_home(True, -4.0, 10000, home) == 1e6
        assert distance_from_home(55.0, -4.0, float("nan"), home) == 1e6


class TestGroundDistanceFromHome:
    """The surface metric behind {distance_to_home} and the radius cap."""

    def test_same_point_is_zero(self):
        home = [55.0, -4.0, 6371.0]
        assert ground_distance_from_home(55.0, -4.0, home) == pytest.approx(
            0.0, abs=0.01
        )

    def test_one_degree_of_latitude(self):
        home = [55.0, -4.0, 6371.0]
        dist = ground_distance_from_home(56.0, -4.0, home)
        assert dist == pytest.approx(111.2, abs=0.5)

    def test_matches_the_slant_metric_at_zero_altitude(self):
        # With the aircraft at ground level and the observer at sea level
        # the two metrics must agree - the slant form is the surface leg
        # hypot'd with a zero vertical leg.
        home = [55.0, -4.0, 6371.0]
        ground = ground_distance_from_home(60.0, 10.0, home)
        slant = distance_from_home(60.0, 10.0, 0, home)
        assert ground == pytest.approx(slant)

    def test_observer_altitude_ignored(self):
        # "As if on the same altitude as the user": an observer kilometre
        # above sea level changes nothing about the surface distance.
        home = [55.0, -4.0, 6371.0 + 1.0]
        ground = ground_distance_from_home(56.0, -4.0, home)
        assert ground == pytest.approx(111.2, abs=0.5)

    def test_malformed_input_sorts_last(self, caplog):
        with caplog.at_level(logging.WARNING):
            assert ground_distance_from_home(55.0, -4.0, None) == 1e6
            assert ground_distance_from_home(55.0, -4.0, [55.0]) == 1e6
            assert (
                ground_distance_from_home(float("nan"), -4.0, [55.0, -4.0, 6371.0])
                == 1e6
            )
        assert "malformed home" in caplog.text
        assert "non-numeric" in caplog.text


class TestBearingFromHome:
    """Initial bearing from the observer toward the aircraft."""

    HOME = [55.5, -4.0, 6371.0]

    def test_due_north(self):
        # Meridians are great circles - the bearing is exact.
        bearing = bearing_from_home(55.6, -4.0, self.HOME)
        assert bearing == pytest.approx(0.0, abs=0.5)

    def test_due_south(self):
        bearing = bearing_from_home(55.4, -4.0, self.HOME)
        assert bearing == pytest.approx(180.0, abs=0.5)

    def test_due_east(self):
        # East along a parallel is not a great circle: the initial bearing
        # leans a fraction north of due east at this latitude.
        bearing = bearing_from_home(55.5, -3.9, self.HOME)
        assert 88.0 < bearing < 92.0

    def test_due_west(self):
        bearing = bearing_from_home(55.5, -4.1, self.HOME)
        assert 268.0 < bearing < 272.0

    def test_wraps_into_half_open_range(self):
        # North and a hair west stays near 360 - never negative.
        bearing = bearing_from_home(55.6, -4.001, self.HOME)
        assert 0.0 <= bearing < 360.0
        assert bearing > 350.0

    def test_directly_overhead_stays_in_range(self):
        # Zero distance: the azimuth is degenerate, any in-range value is
        # acceptable but it must not crash or go negative.
        bearing = bearing_from_home(55.5, -4.0, self.HOME)
        assert 0.0 <= bearing < 360.0

    def test_malformed_home_returns_sentinel(self, caplog):
        with caplog.at_level(logging.WARNING):
            assert bearing_from_home(55.0, -4.0, None) == -1.0
            assert bearing_from_home(55.0, -4.0, [55.0]) == -1.0
            assert bearing_from_home(55.0, -4.0, [55.0, -4.0]) == -1.0
        assert "malformed home" in caplog.text

    def test_non_numeric_position_returns_sentinel(self, caplog):
        home = [55.0, -4.0, 6371.0]
        with caplog.at_level(logging.WARNING):
            assert bearing_from_home("55.0", -4.0, home) == -1.0
            assert bearing_from_home(55.0, None, home) == -1.0
            assert bearing_from_home(55.0, -4.0, [None, -4.0, 6371.0]) == -1.0
        assert "non-numeric" in caplog.text

    def test_nan_inf_and_bool_return_sentinel(self):
        home = [55.0, -4.0, 6371.0]
        assert bearing_from_home(float("nan"), -4.0, home) == -1.0
        assert bearing_from_home(55.0, float("inf"), home) == -1.0
        assert bearing_from_home(True, -4.0, home) == -1.0


class TestAirportInfo:
    def test_known_airport(self):
        # GLA should be in the bundled airports.json
        info = airport_info("GLA")
        assert isinstance(info, dict)
        # It may or may not have "name" but it should be a dict
        if info:
            assert "name" in info or "municipality" in info

    def test_unknown_airport(self):
        info = airport_info("ZZZ")
        assert info == {}

    def test_lowercase_normalised(self):
        # Should uppercase the input
        info_g = airport_info("gla")
        info_G = airport_info("GLA")
        assert info_g == info_G

    def test_empty_string(self):
        assert airport_info("") == {}


class TestAirportLookupToggle:
    """The airport_lookup_full toggle selects the bundled table.

    The opt-in airports-full.json adds FAA/local-code keys (0I8, 98KY)
    for US municipal airports and hospital heliports, plus ICAO/gps
    codes (KRGA) for airports without an IATA code.  Both files ship
    in assets/; tests exercise the real ones.
    """

    @pytest.fixture
    def lookup(self, monkeypatch):
        from utilities import overhead_utilities as oh

        def use(filename):
            monkeypatch.setattr(oh, "_selected_airports_filename", lambda: filename)
            oh.reset_airports_cache()

        yield use
        # Restore the default table for whichever test runs next.
        oh.reset_airports_cache()

    def test_default_table_has_no_local_codes(self, lookup):
        lookup("airports.json")
        assert airport_info("0I8") == {}
        assert airport_info("98KY") == {}

    def test_full_table_resolves_local_codes(self, lookup):
        lookup("airports-full.json")
        info = airport_info("0I8")
        assert info["name"] == "Cynthiana-Harrison County Airport"
        assert airport_info("98KY")["municipality"] == "Corbin"

    def test_full_table_resolves_icao_style_codes(self, lookup):
        # Central Kentucky Regional has no IATA code; OurAirports knows it
        # only by its gps code (KRGA), which is what route services answer
        # with.
        lookup("airports-full.json")
        info = airport_info("KRGA")
        assert info["name"] == "Central Kentucky Regional Airport"
        assert info["municipality"] == "Richmond"
        lookup("airports.json")
        assert airport_info("KRGA") == {}

    def test_full_table_keeps_iata_entries(self, lookup):
        lookup("airports-full.json")
        assert airport_name("GLA") != ""

    def test_toggle_switches_tables(self, lookup):
        lookup("airports.json")
        assert airport_info("0I8") == {}
        lookup("airports-full.json")
        assert airport_info("0I8") != {}
        lookup("airports.json")
        assert airport_info("0I8") == {}


class TestAirportName:
    def test_returns_string(self):
        name = airport_name("GLA")
        assert isinstance(name, str)

    def test_unknown_returns_empty(self):
        assert airport_name("ZZZ") == ""


class TestCleanField:
    def test_strips_whitespace(self):
        assert clean_field("  BAW123  ") == "BAW123"

    def test_none_input(self):
        assert clean_field(None) == ""

    def test_empty_string(self):
        assert clean_field("") == ""

    def test_integer_input(self):
        # clean_field should handle non-string types
        assert clean_field(123) == "123" or clean_field(123) == ""


# ---------------------------------------------------------------------------
# tar1090 flight adapter - observation parsing
# ---------------------------------------------------------------------------


class TestTar1090ObservationParsing:
    def test_readsb_field_names(self):
        """tar1090/readsb-style alt_baro/gs/baro_rate parse correctly."""
        obs = _to_observation(
            {
                "hex": "400f5a",
                "flight": "BAW506 ",
                "lat": 55.5,
                "lon": -4.0,
                "alt_baro": 35000,
                "gs": 450,
                "track": 90,
                "baro_rate": 0,
                "desc": "A320",
                "r": "G-EUUA",
                "squawk": "6072",
            }
        )
        assert obs.icao == "400f5a"
        assert obs.callsign == "BAW506"
        assert obs.altitude_ft == 35000
        assert obs.ground_speed_kt == 450
        assert obs.heading_deg == 90
        assert obs.vertical_speed_fpm == 0
        assert obs.plane == "A320"
        assert obs.registration == "G-EUUA"
        assert obs.squawk == "6072"

    def test_squawk_normalisation(self):
        """Missing squawk degrades to ''; integer values become text."""
        obs = _to_observation({"hex": "c", "alt_baro": 10000, "squawk": 1200})
        assert obs.squawk == "1200"
        obs = _to_observation({"hex": "c", "alt_baro": 10000})
        assert obs.squawk == ""

    def test_dump1090_field_names(self):
        """dump1090-style altitude/speed/vert_rate parse correctly (issue #90)."""
        obs = _to_observation(
            {
                "hex": "485779",
                "flight": "KLM1127 ",
                "lat": 55.5,
                "lon": -4.0,
                "altitude": 34000,  # dump1090 name (no alt_baro)
                "speed": 415,  # dump1090 name (no gs)
                "vert_rate": 64,  # dump1090 name (no baro_rate)
                "track": 277,
            }
        )
        assert obs.icao == "485779"
        assert obs.callsign == "KLM1127"
        assert obs.altitude_ft == 34000
        assert obs.ground_speed_kt == 415
        assert obs.heading_deg == 277
        assert obs.vertical_speed_fpm == 64

    def test_mixed_field_names_prefer_readsb(self):
        """When both forks' fields are present the readsb value wins."""
        obs = _to_observation(
            {"hex": "a", "alt_baro": 10000, "latitude_dummy": 0, "altitude": 9999}
        )
        assert obs.altitude_ft == 10000

    def test_none_alt_baro_string(self):
        """tar1090 reports 'ground' as alt_baro - not a usable altitude."""
        obs = _to_observation({"hex": "b", "alt_baro": "ground", "altitude": None})
        assert obs.altitude_ft == 0


class TestTar1090Fetch:
    @pytest.fixture
    def provider(self):
        return Tar1090FlightProvider(
            {"url": "http://localhost/tar1090/data/aircraft.json"}
        )

    @pytest.fixture
    def query(self):
        from utilities.lookups.results import FlightQuery

        return FlightQuery(
            zone={"tl_y": 56.0, "tl_x": -5.0, "br_y": 55.0, "br_x": -3.0},
            home=[55.5, -4.0, 6371.0],
            min_altitude_m=100.0,
            max_altitude_m=15000.0,
            max_results=5,
        )

    def _mock_response(self, aircraft):
        response = MagicMock()
        response.json.return_value = {"aircraft": aircraft}
        response.raise_for_status = MagicMock()
        return response

    def test_empty_sky_is_found_with_empty_list(self, provider, query):
        provider._session.get = MagicMock(return_value=self._mock_response([]))
        result = provider.fetch(query)
        assert result.is_found
        assert result.value == []

    def test_connection_error_is_unavailable(self, provider, query):
        from requests.exceptions import ConnectionError as ReqConnError

        provider._session.get = MagicMock(
            side_effect=ReqConnError("Connection refused")
        )
        result = provider.fetch(query)
        assert result.is_unavailable

    def test_altitude_and_zone_filtering(self, provider, query):
        aircraft = [
            {  # inside zone, inside altitudes
                "hex": "400f5a",
                "lat": 55.5,
                "lon": -4.0,
                "alt_baro": 35000,
                "gs": 450,
            },
            {  # below min altitude
                "hex": "111111",
                "lat": 55.5,
                "lon": -4.0,
                "alt_baro": 100,  # ~30m - below 100m min
                "gs": 100,
            },
            {  # outside zone (north)
                "hex": "222222",
                "lat": 57.0,
                "lon": -4.0,
                "alt_baro": 20000,
                "gs": 300,
            },
            {  # no position
                "hex": "333333",
                "alt_baro": 20000,
            },
        ]
        provider._session.get = MagicMock(return_value=self._mock_response(aircraft))
        result = provider.fetch(query)
        assert result.is_found
        assert len(result.value) == 1
        assert result.value[0].icao == "400f5a"

    def test_sorted_by_distance_from_home(self, provider, query):
        aircraft = [
            {"hex": "near", "lat": 55.6, "lon": -4.1, "alt_baro": 20000, "gs": 300},
            {"hex": "far", "lat": 55.1, "lon": -3.1, "alt_baro": 20000, "gs": 300},
        ]
        provider._session.get = MagicMock(return_value=self._mock_response(aircraft))
        result = provider.fetch(query)
        assert result.value[0].icao == "near"

    def test_unconfigured_url_is_unavailable(self, query):
        provider = Tar1090FlightProvider({})
        result = provider.fetch(query)
        assert result.is_unavailable

    def test_max_results_respected(self, provider, query):
        query.max_results = 2
        aircraft = [
            {
                "hex": str(i % 10) * 6,
                "lat": 55.5 + i * 0.01,
                "lon": -4.0,
                "alt_baro": 20000,
                "gs": 400,
            }
            for i in range(5)
        ]
        provider._session.get = MagicMock(return_value=self._mock_response(aircraft))
        result = provider.fetch(query)
        assert len(result.value) == 2

    def test_radius_cap_drops_box_corner(self, provider, query):
        """#167: the box lets corners sit past the search radius; the cap holds it."""
        query.max_distance_km = 25.0
        aircraft = [
            {  # inside the box, but ~76 km from home at the NE corner
                "hex": "222222",
                "lat": 55.95,
                "lon": -3.1,
                "alt_baro": 20000,
                "gs": 300,
            },
            {  # comfortably inside the radius
                "hex": "444444",
                "lat": 55.52,
                "lon": -4.02,
                "alt_baro": 2000,
                "gs": 300,
            },
            {  # 35000 ft straight up: altitude is irrelevant to the surface
                # cap - the aircraft sits ON the observer in map terms
                "hex": "555555",
                "lat": 55.5,
                "lon": -4.0,
                "alt_baro": 35000,
                "gs": 300,
            },
        ]
        provider._session.get = MagicMock(return_value=self._mock_response(aircraft))

        result = provider.fetch(query)

        assert result.is_found
        # Nearest on the ground first: overhead, then 2.6 km out.
        assert [o.icao for o in result.value] == ["555555", "444444"]

    def test_no_cap_keeps_box_semantics(self, provider, query):
        """max_distance_km=None (advanced mode) - a corner flight still passes."""
        aircraft = [
            {"hex": "222222", "lat": 55.95, "lon": -3.1, "alt_baro": 20000, "gs": 300},
        ]
        provider._session.get = MagicMock(return_value=self._mock_response(aircraft))

        result = provider.fetch(query)

        assert [o.icao for o in result.value] == ["222222"]


# ---------------------------------------------------------------------------
# Overhead._to_flight - distance_to_home computation
# ---------------------------------------------------------------------------


class TestToFlightDistance:
    """The custom scroller's distance fields are computed at fetch time.

    ``{distance_to_home}`` measures the map distance at the observer's
    altitude; ``{distance_to_home_slant}`` adds the aircraft's altitude as
    the vertical leg (#167).
    """

    HOME = [55.5, -4.0, 6371.0]

    @pytest.fixture(autouse=True)
    def _cfg(self, monkeypatch):
        # _to_flight resolves the display callsign via Config.instance();
        # stub it so tests never touch the real config store.
        from setup.configuration import Config

        monkeypatch.setattr(
            Config,
            "instance",
            classmethod(lambda cls: MagicMock(callsign_format="icao")),
        )

    @staticmethod
    def _observation(**kwargs):
        from utilities.lookups.results import FlightObservation

        defaults = dict(
            icao="400f5a",
            callsign="BAW123",
            latitude=55.5,
            longitude=-4.0,
            altitude_ft=10000,
        )
        defaults.update(kwargs)
        return FlightObservation(**defaults)

    @staticmethod
    def _enrichment():
        from utilities.lookups.results import RouteInfo

        enrichment = MagicMock()
        enrichment.enrich.return_value = RouteInfo()
        return enrichment

    def test_ground_and_slant_computed(self):
        from utilities.overhead import Overhead

        flight = Overhead()._to_flight(
            self._observation(), self._enrichment(), home=self.HOME
        )
        # Directly overhead at 10000 ft: 0 km on the ground, ~3.048 km
        # straight up as the slant companion field.
        assert flight.distance_to_home == pytest.approx(0.0, abs=0.01)
        assert flight.distance_to_home_slant == pytest.approx(3.048, abs=0.05)

    def test_slant_geq_ground_away_from_home(self):
        from utilities.overhead import Overhead

        flight = Overhead()._to_flight(
            self._observation(latitude=56.5, altitude_ft=10000),
            self._enrichment(),
            home=self.HOME,
        )
        assert flight.distance_to_home == pytest.approx(111.2, abs=0.5)
        assert flight.distance_to_home_slant > flight.distance_to_home

    def test_distance_unknown_without_position(self):
        from utilities.overhead import Overhead

        flight = Overhead()._to_flight(
            self._observation(latitude=None, longitude=None),
            self._enrichment(),
            home=self.HOME,
        )
        assert flight.distance_to_home == 0
        assert flight.distance_to_home_slant == 0

    def test_distance_unknown_without_home(self):
        from utilities.overhead import Overhead

        flight = Overhead()._to_flight(
            self._observation(), self._enrichment(), home=None
        )
        assert flight.distance_to_home == 0
        assert flight.distance_to_home_slant == 0

    def test_distance_sentinel_becomes_unknown(self):
        from utilities.overhead import Overhead

        # Malformed home -> sentinel -> displayed as unknown (0)
        flight = Overhead()._to_flight(
            self._observation(), self._enrichment(), home=[55.5]
        )
        assert flight.distance_to_home == 0
        assert flight.distance_to_home_slant == 0

    def test_legacy_call_without_home_kwarg(self):
        from utilities.overhead import Overhead

        flight = Overhead()._to_flight(self._observation(), self._enrichment())
        assert flight.distance_to_home == 0
        assert flight.distance_to_home_slant == 0


# ---------------------------------------------------------------------------
# Overhead._to_flight - bearing_from_home computation
# ---------------------------------------------------------------------------


class TestToFlightBearing:
    """The custom scroller's {bearing_from_home} is computed at fetch time.

    Unknown bearing is None, not 0 - due north is a real bearing.
    """

    HOME = [55.5, -4.0, 6371.0]

    @pytest.fixture(autouse=True)
    def _cfg(self, monkeypatch):
        # _to_flight resolves the display callsign via Config.instance();
        # stub it so tests never touch the real config store.
        from setup.configuration import Config

        monkeypatch.setattr(
            Config,
            "instance",
            classmethod(lambda cls: MagicMock(callsign_format="icao")),
        )

    @staticmethod
    def _observation(**kwargs):
        from utilities.lookups.results import FlightObservation

        defaults = dict(
            icao="400f5a",
            callsign="BAW123",
            latitude=55.5,
            longitude=-3.9,  # due east of home
            altitude_ft=10000,
        )
        defaults.update(kwargs)
        return FlightObservation(**defaults)

    @staticmethod
    def _enrichment():
        from utilities.lookups.results import RouteInfo

        enrichment = MagicMock()
        enrichment.enrich.return_value = RouteInfo()
        return enrichment

    def test_bearing_computed(self):
        from utilities.overhead import Overhead

        flight = Overhead()._to_flight(
            self._observation(), self._enrichment(), home=self.HOME
        )
        # Due east of home at this latitude reads just shy of 90.
        assert flight.bearing_from_home == pytest.approx(89.96, abs=2.0)
        assert 0.0 <= flight.bearing_from_home < 360.0

    def test_bearing_unknown_without_position(self):
        from utilities.overhead import Overhead

        flight = Overhead()._to_flight(
            self._observation(latitude=None, longitude=None),
            self._enrichment(),
            home=self.HOME,
        )
        assert flight.bearing_from_home is None

    def test_bearing_unknown_without_home(self):
        from utilities.overhead import Overhead

        flight = Overhead()._to_flight(
            self._observation(), self._enrichment(), home=None
        )
        assert flight.bearing_from_home is None

    def test_bearing_sentinel_becomes_unknown(self):
        from utilities.overhead import Overhead

        # Malformed home -> sentinel -> displayed as unknown (None)
        flight = Overhead()._to_flight(
            self._observation(), self._enrichment(), home=[55.5]
        )
        assert flight.bearing_from_home is None

    def test_legacy_call_without_home_kwarg(self):
        from utilities.overhead import Overhead

        flight = Overhead()._to_flight(self._observation(), self._enrichment())
        assert flight.bearing_from_home is None


# ---------------------------------------------------------------------------
# Overhead._to_flight - ICAO type designator precedence
# ---------------------------------------------------------------------------


class TestToFlightIcaoType:
    """The custom scroller's {icao_type} - feed prefill beats lookups."""

    @pytest.fixture(autouse=True)
    def _cfg(self, monkeypatch):
        from setup.configuration import Config

        monkeypatch.setattr(
            Config,
            "instance",
            classmethod(lambda cls: MagicMock(callsign_format="icao")),
        )

    @staticmethod
    def _observation(**kwargs):
        from utilities.lookups.results import FlightObservation

        defaults = dict(icao="40772f", callsign="EZY3128")
        defaults.update(kwargs)
        return FlightObservation(**defaults)

    @staticmethod
    def _enrichment(route):
        enrichment = MagicMock()
        enrichment.enrich.return_value = route
        return enrichment

    @staticmethod
    def _route(icao_type="A20N"):
        from utilities.lookups.results import RouteInfo

        return RouteInfo(plane="Airbus A20N", icao_type=icao_type)

    def test_observation_outranks_lookup(self):
        from utilities.overhead import Overhead

        flight = Overhead()._to_flight(
            self._observation(icao_type="A20N"),
            self._enrichment(self._route("B738")),
        )
        assert flight.icao_type == "A20N"

    def test_lookup_fills_blank_observation(self):
        from utilities.overhead import Overhead

        flight = Overhead()._to_flight(
            self._observation(), self._enrichment(self._route())
        )
        assert flight.icao_type == "A20N"

    def test_missing_everywhere_stays_blank(self):
        from utilities.overhead import Overhead

        flight = Overhead()._to_flight(
            self._observation(), self._enrichment(self._route(""))
        )
        assert flight.icao_type == ""
