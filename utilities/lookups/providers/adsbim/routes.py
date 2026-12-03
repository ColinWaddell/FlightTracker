"""ADSB.im community route lookup (the standing-data service tar1090 uses).

POSTs the aircraft's callsign + live position to the adsb.im route
service, which answers with candidate airport pairs weighed against the
aircraft's movement (a ``plausible`` flag) plus the operating airline's
ICAO code and flight number.  Free, no key required.  IATA codes are
preferred for display; the service's ICAO pair is the fallback.

Access policy (adsb.im tightened its API in 2026, see
https://adsb.im/api): permitted usage is plain ``http`` (the TLS
endpoint is refused), a unique User-Agent that carries a contact link,
and batched requests - callsigns grouped for at least thirty seconds
rather than one POST per aircraft.  Non-compliant requests are answered
HTTP 403 with an explanatory JSON body, which this provider echoes into
its warning log so a hold-off on the status page has a visible cause.

The display poll loop batches through :meth:`RouteProvider.prefetch`
(one POST per cycle via the route service's prefetch hook); the
per-callsign fallback in :meth:`RouteProvider.lookup_route` keeps
working for the CLI and any direct pipeline use.
"""

from __future__ import annotations

import logging
import threading
import time

import requests
from requests.exceptions import RequestException

from utilities.lookups.providers.common.airports import (
    fill_airport_details,
    icao_to_iata_code,
)
from utilities.lookups.results import LookupResult, RouteInfo

logger = logging.getLogger(__name__)


def _user_agent() -> str:
    """Contact-bearing User-Agent per the adsb.im API statement."""
    from version import VERSION

    version = ".".join(str(part) for part in VERSION)
    return f"FlightTracker/{version} (+https://github.com/ColinWaddell/FlightTracker)"


# Unique and identifying, as the routeset policy wants ("means to
# contact you").
USER_AGENT = _user_agent()

# Plain http by policy - the https endpoint answers 403.
ROUTESET_URL = "http://adsb.im/api/0/routeset"

# Request timeout (seconds).
PROVIDER_TIMEOUT = 10

# Minimum spacing between routeset POSTs: adsb.im asks for callsigns
# grouped for at least 30 seconds.  The poll loop's prefetch meets this
# exactly; the per-callsign fallback below may still post per lookup,
# which is the same rate the per-lookup code always had.
BATCH_INTERVAL_S = 30

# Batch answers stay valid across to the next poll, so a callsign asked
# again right after a prefetch is served from cache, not re-posted.
ANSWER_TTL_S = 40


def _pair_codes(codes: str) -> tuple[str, str]:
    """The leading airport pair of a "XXX-YYY..." candidate string.

    The service lists the weighed origin-destination pair first, then
    alternates (e.g. "KMAF-KDAL-KMCI" for a Midland->Dallas flight with
    Kansas City as the next candidate) - anything past the second code
    is not part of the route.
    """
    parts = [part.strip().upper() for part in (codes or "").split("-") if part.strip()]
    if len(parts) < 2:
        return "", ""
    return parts[0], parts[1]


def _map_entries(entries) -> dict[str, dict]:
    """Routeset entries keyed by their callsign (upper-cased)."""
    if not isinstance(entries, list):
        return {}
    index: dict[str, dict] = {}
    for entry in entries:
        callsign = (entry.get("callsign") or "").strip().upper()
        if callsign:
            index[callsign] = entry
    return index


class RouteProvider:
    """adsb.im community route lookup (requires callsign + live position)."""

    def __init__(self, settings: dict | None = None, clock=time.monotonic):
        self._settings = settings or {}
        self._clock = clock
        # Prefetch answers, upper-cased callsign -> (cached_at, result).
        # The poll loop's batch fills these; the per-callsign fallback
        # also caches, so one lookup never repeats inside a poll cycle.
        self._answers: dict[str, tuple[float, LookupResult]] = {}
        self._last_post: float | None = None
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # Batched poll-loop path
    # ------------------------------------------------------------------

    def prefetch(self, ctxs) -> bool:
        """Answer *ctxs* from one batched POST (the display poll loop).

        adsb.im asks for lookups grouped for at least 30 seconds, so the
        route service calls this once per fetch cycle and
        ``lookup_route`` then serves the answers from cache.  Returns
        True when a POST was sent (the answer cache was refreshed).

        Never raises.
        """
        with self._lock:
            now = self._clock()
            if self._last_post is not None and now - self._last_post < BATCH_INTERVAL_S:
                return False

            planes = []
            for ctx in ctxs:
                callsign = (ctx.callsign or "").strip()
                if not callsign:
                    continue
                if ctx.lat is None or ctx.lng is None:
                    # The service weighs routes against the aircraft's
                    # movement, so it cannot answer without a position.
                    if callsign.upper() not in self._answers:
                        self._answers[callsign.upper()] = (
                            now,
                            LookupResult.not_found("no position for adsb.im route"),
                        )
                    continue
                planes.append({"callsign": callsign, "lat": ctx.lat, "lng": ctx.lng})

            if not planes:
                return False

            self._post_routeset(planes, now)
            return True

    def _post_routeset(self, planes: list[dict], now: float) -> None:
        """POST *planes* to the routeset, caching per-callsign answers.

        The caller holds ``self._lock``; *now* is the POST timestamp.
        Every failure outcome (transport, refusal, bad body) marks each
        requested callsign unavailable, so the pipelines see the same
        truth a per-call POST would report - once, not once per call.
        """
        try:
            resp = requests.post(
                ROUTESET_URL,
                json={"planes": planes},
                headers={"User-Agent": USER_AGENT},
                timeout=PROVIDER_TIMEOUT,
            )
        except (RequestException, OSError) as e:
            logger.warning("adsb.im routeset unreachable (%s)", e)
            self._cache_all(
                planes,
                LookupResult.unavailable(f"adsb.im unreachable: {e}"),
                now,
            )
            self._last_post = now
            return

        if resp.status_code != 200:
            # Echo the refusal (the routeset's 403 body explains its
            # access policy) so hold-offs have a visible cause.
            logger.warning(
                "adsb.im routeset refused (HTTP %s): %s",
                resp.status_code,
                (resp.text or "")[:200],
            )
            self._cache_all(
                planes,
                LookupResult.unavailable(f"adsb.im HTTP {resp.status_code}"),
                now,
            )
            self._last_post = now
            return

        try:
            entries = resp.json()
        except ValueError as e:
            logger.warning("adsb.im routeset returned a bad response: %s", e)
            self._cache_all(
                planes,
                LookupResult.unavailable(f"adsb.im returned a bad response: {e}"),
                now,
            )
            self._last_post = now
            return

        index = _map_entries(entries)
        for plane in planes:
            callsign = plane["callsign"]
            self._answers[callsign.upper()] = (
                now,
                _result_for_entry(callsign, index.get(callsign.upper())),
            )
        self._last_post = now

    def _cache_all(self, planes: list[dict], result: LookupResult, now: float) -> None:
        """Cache *result* for every callsign in *planes* (lock held)."""
        for plane in planes:
            self._answers[plane["callsign"].upper()] = (now, result)

    # ------------------------------------------------------------------
    # Per-callsign path (CLI, direct pipeline use)
    # ------------------------------------------------------------------

    def lookup_route(self, ctx) -> LookupResult:
        """Route answer for one aircraft: batch cache first, one POST if not."""
        callsign = (ctx.callsign or "").strip()
        if not callsign:
            return LookupResult.not_found("no callsign")
        if ctx.lat is None or ctx.lng is None:
            # The service weighs routes against the aircraft's movement,
            # so it cannot answer without a position.
            return LookupResult.not_found("no position for adsb.im route")

        with self._lock:
            cached = self._answers.get(callsign.upper())
            if cached is not None and self._clock() - cached[0] <= ANSWER_TTL_S:
                return cached[1]

            try:
                resp = requests.post(
                    ROUTESET_URL,
                    json={
                        "planes": [
                            {"callsign": callsign, "lat": ctx.lat, "lng": ctx.lng}
                        ]
                    },
                    headers={"User-Agent": USER_AGENT},
                    timeout=PROVIDER_TIMEOUT,
                )
            except (RequestException, OSError) as e:
                logger.debug("adsb.im route lookup failed for %r: %s", callsign, e)
                return LookupResult.unavailable(f"adsb.im unreachable: {e}")

            if resp.status_code != 200:
                logger.warning(
                    "adsb.im routeset refused (HTTP %s) for %r: %s",
                    resp.status_code,
                    callsign,
                    (resp.text or "")[:200],
                )
                return LookupResult.unavailable(f"adsb.im HTTP {resp.status_code}")

            try:
                entries = resp.json()
            except ValueError as e:
                logger.debug("adsb.im route response unparseable: %s", e)
                return LookupResult.unavailable(f"adsb.im returned a bad response: {e}")

            index = _map_entries(entries)
            entry = index.get(callsign.upper())
            if entry is None and isinstance(entries, list) and entries:
                # The single-plane POST answers one entry - the service
                # may not echo the callsign back.
                entry = entries[0]

            route = _result_for_entry(callsign, entry)
            self._answers[callsign.upper()] = (self._clock(), route)
            self._last_post = self._clock()
            return route


def _result_for_entry(callsign: str, entry: dict | None) -> LookupResult:
    """Route answer for one *entry*; None entries read as no data."""
    route = _entry_to_route(entry) if entry else None
    if route is None:
        return LookupResult.not_found("adsb.im has no plausible route")

    logger.debug(
        "adsb.im route for %r: %s->%s", callsign, route.origin, route.destination
    )
    return LookupResult.found(route)


def _entry_to_route(entry: dict) -> RouteInfo | None:
    """Build a RouteInfo from one routeset entry, or None when unusable.

    Routes the service marks "unknown" or not ``plausible`` count as
    no-data: an implausible pair would confidently draw the wrong line.
    IATA codes are preferred (the display format), with the ICAO pair
    converted via the bundled airport table as fallback.
    """
    codes = (entry.get("airport_codes") or "").strip()
    if not codes or codes.lower() == "unknown":
        return None
    if entry.get("plausible") is False:
        return None

    icao_origin, icao_dest = _pair_codes(entry.get("airport_codes", ""))
    iata_origin, iata_dest = _pair_codes(entry.get("_airport_codes_iata", ""))

    route = RouteInfo()
    route.origin = iata_origin or icao_to_iata_code(icao_origin)
    route.destination = iata_dest or icao_to_iata_code(icao_dest)
    route.airline_icao = (entry.get("airline_code") or "").strip()

    if not route.origin and not route.destination:
        return None

    fill_airport_details(route, "origin")
    fill_airport_details(route, "destination")
    return route
