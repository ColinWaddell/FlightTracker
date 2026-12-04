"""FlyItalyADSB route lookup (API key required).

Queries the flyitalyadsb flight history by callsign: the
departure/arrival pairs the network's receivers observed for this
callsign over the last seven days, plus its most-frequent ("usual")
route.  The data is built nightly from observed tracks, not airline
schedules, so a callsign flown for the first time today resolves to no
answer until tomorrow's build - the pipeline treats that as a miss and
falls through to the next provider.

Rate-limit (429) and plan-refusal (403) responses are reported as
``UNAVAILABLE`` so the service layer quarantines the provider instead
of burning the remaining monthly quota on every aircraft.
"""

from __future__ import annotations

import logging

from utilities.lookups.providers.common.airports import fill_airport_details
from utilities.lookups.providers.flyitalyadsb.client import (
    RATE_LIMIT_CODES,
    flyitalyadsb_get,
)
from utilities.lookups.results import LookupResult, RouteInfo

logger = logging.getLogger(__name__)


class RouteProvider:
    """FlyItalyADSB route capability (requires a free API key)."""

    def __init__(self, settings: dict | None = None):
        self._settings = settings or {}
        self.api_key = (self._settings.get("api_key") or "").strip()

    def lookup_route(self, ctx) -> LookupResult:
        callsign = (ctx.callsign or "").strip()
        if not callsign:
            return LookupResult.not_found("no callsign")
        if not self.api_key:
            return LookupResult.unavailable("flyitalyadsb API key not configured")

        try:
            resp, data = flyitalyadsb_get(f"/flights/callsign/{callsign}", self.api_key)
        except Exception as e:
            logger.debug("flyitalyadsb route lookup failed for %r: %s", callsign, e)
            return LookupResult.unavailable(f"flyitalyadsb unreachable: {e}")

        if resp.status_code == 404:
            logger.debug("flyitalyadsb: no observed flights for %r", callsign)
            return LookupResult.not_found("flyitalyadsb has no route for this callsign")

        if resp.status_code == 400:
            # Rejected parameters (an odd callsign shape): a "no answer",
            # not a provider failure - must not quarantine.
            logger.debug(
                "flyitalyadsb: rejected parameters for %r (HTTP 400)", callsign
            )
            return LookupResult.not_found(
                "flyitalyadsb rejected the request parameters"
            )

        if resp.status_code in RATE_LIMIT_CODES:
            logger.warning(
                "flyitalyadsb: rate limit / quota exceeded (HTTP %d) for %r",
                resp.status_code,
                callsign,
            )
            return LookupResult.unavailable(
                f"flyitalyadsb rate limited / refused (HTTP {resp.status_code})"
            )

        if resp.status_code >= 400:
            return LookupResult.unavailable(f"flyitalyadsb HTTP {resp.status_code}")

        flights = data.get("flights") if isinstance(data, dict) else None
        usual = data.get("usual") if isinstance(data, dict) else None
        route = parse_route(flights, usual)
        if route is None or not (route.origin or route.destination):
            return LookupResult.not_found(
                "flyitalyadsb has no observed route for this callsign"
            )

        logger.debug(
            "flyitalyadsb route for %r: %s->%s",
            callsign,
            route.origin,
            route.destination,
        )
        return LookupResult.found(route)


# ---------------------------------------------------------------------------
# Response parsing (module-level so tests can exercise them directly)
# ---------------------------------------------------------------------------


def parse_route(flights, usual) -> RouteInfo | None:
    """Build a :class:`RouteInfo` from a ``CallsignFlights`` response body.

    ``flights`` is newest-first; the first flight with at least one end
    identified carries the most current route the network recorded for
    this callsign.  When no usable flight remains (an end the receivers
    did not see is ``null``), the most-frequent ``usual`` pair is the
    fallback.  ``None`` when neither yields anything.
    """
    if isinstance(flights, list):
        for flight in flights:
            route = _flight_to_route(flight)
            if route is not None:
                return route

    if isinstance(usual, list) and usual and isinstance(usual[0], dict):
        entry = usual[0]
        route = RouteInfo()
        route.origin = _display_code(entry.get("from_iata"), entry.get("from"))
        route.destination = _display_code(entry.get("to_iata"), entry.get("to"))
        if route.origin or route.destination:
            fill_airport_details(route, "origin")
            fill_airport_details(route, "destination")
            return route

    return None


def _flight_to_route(flight) -> RouteInfo | None:
    """Build a RouteInfo from one observed flight, or None when unusable.

    Needs at least one identified end; a flight with neither end (both
    ``null`` - receivers lost it, or it is still airborne) contributes
    nothing and the next-older flight is tried.
    """
    if not isinstance(flight, dict):
        return None
    departure = flight.get("from") if isinstance(flight.get("from"), dict) else {}
    arrival = flight.get("to") if isinstance(flight.get("to"), dict) else {}
    if not (departure or arrival):
        return None

    route = RouteInfo()
    route.origin = _display_code(departure.get("iata"), departure.get("airport"))
    route.destination = _display_code(arrival.get("iata"), arrival.get("airport"))
    # The response's own name/country fields seed the display data - they
    # cover small airfields missing from our bundled airports table.
    # fill_airport_details only fills blanks, so it layers on top.
    route.origin_name = str(departure.get("name") or "").strip()
    route.origin_country = str(departure.get("country") or "").strip()
    route.destination_name = str(arrival.get("name") or "").strip()
    route.destination_country = str(arrival.get("country") or "").strip()

    fill_airport_details(route, "origin")
    fill_airport_details(route, "destination")
    return route


def _display_code(iata, icao) -> str:
    """The display code for one airport end: IATA preferred, ICAO fallback.

    Mirrors the other route providers' convention: the panel's journey
    codes are IATA, with the API's own ICAO code used verbatim when the
    airport has no IATA, and "" when the end was not identified.
    """
    iata = str(iata or "").strip().upper()
    if iata:
        return iata
    return str(icao or "").strip().upper()
