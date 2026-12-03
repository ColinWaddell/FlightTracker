"""
FlyItalyADSB provider package.

Capabilities: flights (point + radius on the global readsb network),
routes (observed flight-history pairs by callsign) and aircraft
(the per-airframe profile endpoint).  Free plan needs a free X-Api-Key
from flyitalyadsb.com; observed data is CC BY-SA 4.0.
"""

from __future__ import annotations

from utilities.lookups.providers.flyitalyadsb.config import PROVIDER  # noqa: F401
