"""Shared request plumbing for FlyItalyADSB API endpoints.

The docs' Cloudflare guidance: send the ``X-Api-Key`` header on every
request and use a User-Agent of our own (not the python-requests
default), or requests are stopped before reaching the API.
"""

from __future__ import annotations

import logging

import requests

logger = logging.getLogger(__name__)

BASE = "https://api.flyitalyadsb.com/v2"

# Request timeout (seconds).
PROVIDER_TIMEOUT_S = 10

# HTTP statuses this API uses for quota/plan refusals: 429 is the
# per-minute limit or the month's quota, 403 is a plan-related refusal
# (radius, history depth, feature).  Callers report both as
# UNAVAILABLE so the service layer quarantines the provider instead of
# burning the rest of the monthly quota on repeated refusals.
# (Check order in callers: rate-limit status first, then 404, then
# rejected parameters, then other errors.)
RATE_LIMIT_CODES = frozenset({429, 403})


def _version_string() -> str:
    try:
        from version import VERSION

        return ".".join(str(part) for part in VERSION)
    except Exception:  # pragma: no cover - version module always present
        return "0.0.0"


def headers_for(api_key: str) -> dict:
    """Headers shared by every FlyItalyADSB request."""

    return {
        "X-Api-Key": (api_key or "").strip(),
        "Accept": "application/json",
        "User-Agent": f"FlightTracker/{_version_string()}",
    }


def flyitalyadsb_get(path: str, api_key: str, timeout: int = PROVIDER_TIMEOUT_S):
    """GET a FlyItalyADSB endpoint.

    Returns ``(response, parsed_json_or_None)`` without raising for HTTP
    error statuses - callers classify:

    - connection failures raise ``requests.RequestException``
    - 429/403 = rate limit / quota / plan refusal (``RATE_LIMIT_CODES``)
    - 404 = not found (aircraft not seen, unknown identifier)
    - 400 = rejected parameters - callers treat as "no answer", not a
      provider failure
    - other non-2xx = error (body not parsed)
    - 2xx with unparseable body raises ``ValueError``
    """
    resp = requests.get(f"{BASE}{path}", headers=headers_for(api_key), timeout=timeout)
    if resp.status_code == 404 or resp.status_code in RATE_LIMIT_CODES:
        return resp, None
    if resp.status_code == 400:
        # Malformed request parameters: surface the raw response so the
        # caller classifies it as "no answer" rather than a provider
        # failure.  (#101 family)
        return resp, None
    if resp.status_code >= 400:
        resp.raise_for_status()
    return resp, resp.json()
