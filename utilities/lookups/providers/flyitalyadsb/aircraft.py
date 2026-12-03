"""FlyItalyADSB aircraft lookup (API key required).

Probes the flyitalyadsb /profile endpoint: the aircraft database's
registration, ICAO type designator and free-text type description,
combined with live status and a track-history summary.  By design the
API carries no owner or operator identity (their stated policy), so
hexdb/adsbdb remain the providers that fill those fields in the
aircraft pipeline.
"""

from __future__ import annotations

import logging

from requests.exceptions import RequestException

from utilities.lookups.providers.flyitalyadsb.client import (
    RATE_LIMIT_CODES,
    flyitalyadsb_get,
)
from utilities.lookups.results import AircraftInfo, LookupResult

logger = logging.getLogger(__name__)


class AircraftProvider:
    """FlyItalyADSB aircraft capability (requires a free API key)."""

    def __init__(self, settings: dict | None = None):
        self._settings = settings or {}
        self.api_key = (self._settings.get("api_key") or "").strip()

    def lookup_aircraft(self, ctx) -> LookupResult:
        mode_s = (ctx.mode_s or "").strip().lower()
        if not mode_s:
            return LookupResult.not_found("no mode_s for flyitalyadsb aircraft")
        if not self.api_key:
            return LookupResult.unavailable("flyitalyadsb API key not configured")

        try:
            resp, data = flyitalyadsb_get(f"/profile/{mode_s}", self.api_key)
        except (RequestException, OSError) as e:
            logger.debug("flyitalyadsb aircraft lookup failed for %r: %s", mode_s, e)
            return LookupResult.unavailable(f"flyitalyadsb unreachable: {e}")

        if resp.status_code == 404:
            # Not received right now AND no track history: nothing to add.
            logger.debug("flyitalyadsb: no profile for aircraft %r", mode_s)
            return LookupResult.not_found("flyitalyadsb has no profile for this hex")

        if resp.status_code == 400:
            # Rejected parameters (an odd hex shape from the feed): a "no
            # answer", not a provider failure - must not quarantine.
            logger.debug("flyitalyadsb: rejected parameters for %r (HTTP 400)", mode_s)
            return LookupResult.not_found(
                "flyitalyadsb rejected the request parameters"
            )

        if resp.status_code in RATE_LIMIT_CODES:
            logger.warning(
                "flyitalyadsb: rate limit / quota exceeded (HTTP %d) for %r",
                resp.status_code,
                mode_s,
            )
            return LookupResult.unavailable(
                f"flyitalyadsb rate limited / refused (HTTP {resp.status_code})"
            )

        if resp.status_code >= 400:
            return LookupResult.unavailable(f"flyitalyadsb HTTP {resp.status_code}")

        info = parse_aircraft(data)
        if info is None or not (info.plane or info.registration or info.icao_type):
            return LookupResult.not_found("flyitalyadsb aircraft record empty")

        identity = " ".join(part for part in (info.plane, info.registration) if part)
        logger.debug("flyitalyadsb aircraft for %r: %s", mode_s, identity)
        return LookupResult.found(info)


# ---------------------------------------------------------------------------
# Response parsing (module-level so tests can exercise them directly)
# ---------------------------------------------------------------------------


def parse_aircraft(data) -> AircraftInfo | None:
    """Build an :class:`AircraftInfo` from a /profile response body."""
    if not isinstance(data, dict):
        return None
    identity = data.get("identity")
    if not isinstance(identity, dict):
        identity = {}
    return AircraftInfo(
        plane=(identity.get("type_description") or "").strip(),
        icao_type=(identity.get("icao_type") or "").strip().upper(),
        registration=(identity.get("registration") or "").strip(),
    )
