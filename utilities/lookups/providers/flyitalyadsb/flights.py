"""FlyItalyADSB live flight observations (keyed community aggregator).

Speaks the same readsb dialect as adsb.fi / ADSB.lol through the shared
aggregators adapter.  Differences handled here: the endpoint's radius
is in kilometres rather than nautical miles (``radius_scale``), every
request must carry the ``X-Api-Key`` header and a custom User-Agent
(Cloudflare guidance, set from ``client.headers_for``), and the
``?with=route`` option makes each record carry the callsign's
most-frequent observed route - which the shared record mapping turns
into a free origin/destination prefill, the same ride-along FR24's
feed supplies.
"""

from __future__ import annotations

import requests

from utilities.lookups.providers.common.aggregator import AggregatorFlightProvider
from utilities.lookups.providers.flyitalyadsb.client import headers_for


class FlightProvider(AggregatorFlightProvider):
    """Live aircraft from the FlyItalyADSB volunteer receiver network."""

    endpoint = "https://api.flyitalyadsb.com/v2/lat/{lat}/lon/{lon}/dist/{radius}"
    # The endpoint takes kilometres; the shared adapter computes the
    # zone radius in nautical miles (the free plan allows up to 500 km,
    # above the 250 NM our zone maths caps at).
    radius_scale = 1.852
    # Add each aircraft's most-frequent observed route (their flight
    # history, last 7 days) to the answer; the shared record mapping
    # turns it into a free origin/destination prefill.
    fetch_params = {"with": "route"}
    name = "FlyItalyADSB"

    def __init__(self, settings: dict | None = None):
        super().__init__(settings)
        key = (self._settings.get("api_key") or "").strip()
        self._session.headers.update(headers_for(key))


def startup_check(settings: dict | None = None) -> bool:
    """Reachability probe for the startup screen (status-agnostic)."""
    try:
        requests.get("https://flyitalyadsb.com", timeout=5)
        return True
    except Exception:
        return False
