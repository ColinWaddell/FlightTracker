"""ADSB.lol live flight observations (community readsb aggregator)."""

from __future__ import annotations

from utilities.lookups.providers.common.aggregator import AggregatorFlightProvider


class FlightProvider(AggregatorFlightProvider):
    """Live aircraft from the ADSB.lol community network.

    Same readsb dialect as adsb.fi; the envelope key is ``ac``.  An
    optional free API key (#158) rides the ``X-Api-Key`` header to raise
    the daily request limit - keyless requests are unchanged.
    """

    endpoint = "https://api.adsb.lol/v2/lat/{lat}/lon/{lon}/dist/{radius}"
    name = "adsb.lol"

    def __init__(self, settings: dict | None = None):
        super().__init__(settings)
        key = (self._settings.get("api_key") or "").strip()
        if key:
            # Header only when a key is configured: keyless users send
            # exactly the requests they sent before (the docs answer
            # 500 requests/day per IP without one).
            self._session.headers["X-Api-Key"] = key


def startup_check(settings: dict | None = None) -> bool:
    """Reachability probe for the startup screen (status-agnostic)."""
    import requests

    try:
        requests.get("https://api.adsb.lol", timeout=5)
        return True
    except Exception:
        return False
