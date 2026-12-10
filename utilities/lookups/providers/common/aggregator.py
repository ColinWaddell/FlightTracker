"""
Shared adapter plumbing for community ADS-B aggregators.

adsb.fi, ADSB.lol and airplanes.live (plus local tar1090 receivers) all
publish aircraft in the "readsb" JSON dialect: positional records with
``hex`` / ``flight`` / ``r`` / ``alt_baro`` / ``gs`` / ``track`` keys,
wrapped in an envelope that differs per host (``aircraft`` on tar1090 and
adsb.fi, ``ac`` on ADSB.lol and airplanes.live).

This module owns the record -> :class:`FlightObservation` mapping once,
so each provider package is just its endpoint configuration.
"""

from __future__ import annotations

import logging
import math

from utilities.aircraft_names import name_of
from utilities.aircraft_types import provider_allows
from utilities.lookups.results import FlightObservation, LookupResult
from utilities.overhead_utilities import clean_field

logger = logging.getLogger(__name__)


def _as_int(value, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def observation_from_record(ac: dict) -> FlightObservation:
    """Map one readsb-format aircraft record to an observation.

    Accepts both readsb/tar1090-style field names (``alt_baro``, ``gs``,
    ``baro_rate``) and dump1090-style names (``altitude``, ``speed``,
    ``vert_rate``) so the parser works with every dialect in the family.
    """
    # readsb reports the string "ground" for alt_baro on ground traffic;
    # dump1090 forks (and some aggregators) use the "altitude" key.
    # Accept either field name, and only numeric values.
    alt = ac.get("alt_baro")
    if not isinstance(alt, (int, float)):
        alt = ac.get("altitude")
    if not isinstance(alt, (int, float)):
        alt = None

    vertical_rate = _as_int(
        ac.get("baro_rate") or ac.get("geom_rate") or ac.get("vert_rate") or 0
    )

    # FlyItalyADSB's ?with=route option rides an extra object onto each
    # record: the callsign's most-frequent observed route over the last
    # seven days of their flight history.  Same free prefill FR24's feed
    # supplies - IATA codes preferred, with the bundled ICAO->IATA table
    # converting bare ICAO codes; left blank rather than guessed, so the
    # route pipeline asks the next provider instead of drawing a wrong
    # airport.  Records from every other aggregator carry no "route" key.
    origin = destination = ""
    route = ac.get("route")
    if isinstance(route, dict):
        origin = _route_end_code(route.get("from_iata"), route.get("from"))
        destination = _route_end_code(route.get("to_iata"), route.get("to"))

    icao_type = clean_field(ac.get("t"))
    # tar1090's desc is its local aircraft-database entry; the public
    # aggregators carry the same field.  It rides along as pre-filled
    # enrichment, so it outranks remote lookups.  Records carrying only
    # the designator name the airframe from the bundled designator->name
    # table (same source as the body-class table), so a receiver without
    # a desc row still renders a make/model with no lookup call.
    plane = clean_field(ac.get("desc")) or name_of(icao_type)

    return FlightObservation(
        icao=(ac.get("hex") or "").strip().lower(),
        callsign=clean_field(ac.get("flight")),
        latitude=ac.get("lat"),
        longitude=ac.get("lon"),
        altitude_ft=_as_int(alt, 0),
        ground_speed_kt=_as_int(ac.get("gs") or ac.get("speed"), 0),
        heading_deg=_as_int(ac.get("track", 0), 0),
        vertical_speed_fpm=vertical_rate,
        plane=plane,
        # readsb feeds add the ICAO type designator (e.g. "A20N") from the
        # same local database row that fills desc - free airframe identity.
        icao_type=icao_type,
        registration=clean_field(ac.get("r")),
        # Standard readsb field - present whenever the aircraft
        # transmits Mode A.  Some forks report it as an int; clean_field
        # normalises both to text.
        squawk=clean_field(ac.get("squawk")),
        origin=origin,
        destination=destination,
    )


def _route_end_code(iata, icao) -> str:
    """The display code for one route end: IATA preferred, ICAO converted.

    Mirrors the adsb.im provider's convention - the panel shows IATA
    codes, and an ICAO code the bundled table cannot convert counts as
    "unknown" rather than being shown in a mixed format.
    """
    from utilities.lookups.providers.common.airports import icao_to_iata_code

    iata = clean_field(iata)
    if iata:
        return iata
    icao = clean_field(icao)
    if not icao:
        return ""
    return icao_to_iata_code(icao)


def zone_radius_nm(zone: dict) -> float | None:
    """Half-diagonal of *zone* in nautical miles, padded 25%, capped at 250.

    The aggregators all accept a point + radius (NM) and reject radii
    above 250, so the bounding box is expressed as its centre-to-corner
    distance, padded 25% to keep edge aircraft inside the answer.
    """
    try:
        lat_c = (zone["tl_y"] + zone["br_y"]) / 2
        lng_c = (zone["tl_x"] + zone["br_x"]) / 2
        half_lat_km = abs(zone["tl_y"] - lat_c) * 111.0
        half_lng_km = abs(zone["tl_x"] - lng_c) * 111.0 * math.cos(math.radians(lat_c))
    except (KeyError, TypeError):
        return None

    radius_km = (half_lat_km**2 + half_lng_km**2) ** 0.5
    radius_nm = radius_km / 1.852
    return min(250.0, max(10.0, round(radius_nm * 1.25, 1)))


class AggregatorFlightProvider:
    """Base adapter for remote aggregators speaking the readsb dialect.

    Subclasses provide :attr:`endpoint` (a template taking ``{lat}``,
    ``{lon}`` and ``{radius}`` - the radius in nautical miles unless
    :attr:`radius_scale` says otherwise).  The response envelope differs
    per host (``aircraft`` on tar1090/adsb.fi, ``ac`` on
    ADSB.lol/airplanes.live) - both are accepted, in that order.
    """

    endpoint = ""
    timeout_seconds = 10
    envelope_keys = ("aircraft", "ac")

    # Unit of the {radius} URL slot.  The base computes the zone radius
    # in nautical miles and every aggregator takes NM; endpoints that
    # expect kilometres (FlyItalyADSB - free plan max 500 km, above the
    # 250 NM our zone maths caps at) scale the value instead of
    # subclassing fetch().
    radius_scale = 1.0

    # Query parameters sent with every request (e.g. FlyItalyADSB's
    # ?with=route option).  None by default - most aggregator URLs are
    # self-contained.
    fetch_params = None

    # Log/display name - subclasses override so log lines identify the
    # feed (every subclass is named "FlightProvider").
    name = "aggregator"

    def __init__(self, settings: dict | None = None):
        self._settings = settings or {}
        import requests

        self._session = requests.Session()

    def _records(self, payload: dict):
        for key in self.envelope_keys:
            records = payload.get(key)
            if records:
                return records
        return []

    def fetch(self, query):
        from utilities.overhead_utilities import (
            ground_distance_from_home,
            in_radius,
            in_zone,
        )

        radius_nm = zone_radius_nm(query.zone)
        if radius_nm is None:
            return LookupResult.unavailable("flight zone is unusable")

        lat = (query.zone["tl_y"] + query.zone["br_y"]) / 2
        lon = (query.zone["tl_x"] + query.zone["br_x"]) / 2
        radius = round(radius_nm * self.radius_scale, 1)
        url = self.endpoint.format(lat=lat, lon=lon, radius=radius)

        try:
            response = self._session.get(
                url, params=self.fetch_params, timeout=self.timeout_seconds
            )
            response.raise_for_status()
            payload = response.json()
        except Exception as e:
            logger.warning("%s fetch failed: %s", self.name, e)
            return LookupResult.unavailable(f"aggregator unreachable: {e}")

        min_alt_ft = query.min_altitude_m / 0.3048
        max_alt_ft = query.max_altitude_m / 0.3048

        candidates = []
        for record in self._records(payload):
            lat = record.get("lat")
            lon = record.get("lon")
            alt = record.get("alt_baro")
            if lat is None or lon is None or not isinstance(alt, (int, float)):
                continue
            if not (min_alt_ft < alt < max_alt_ft):
                continue
            if not in_zone(lat, lon, query.zone):
                continue
            # Surface-radius cap (#167): mirrors the tar1090 loop - the box
            # alone lets corner aircraft exceed the configured radius.
            if not in_radius(lat, lon, query.home, query.max_distance_km):
                continue
            if not provider_allows(record.get("t"), query.allowed_body_types):
                continue
            candidates.append(record)

        candidates.sort(
            key=lambda record: ground_distance_from_home(
                record.get("lat"), record.get("lon"), query.home
            )
        )
        observations = [
            observation_from_record(record)
            for record in candidates[: query.max_results]
        ]
        logger.debug("%s fetch complete - %d flight(s)", self.name, len(observations))
        return LookupResult.found(observations)
