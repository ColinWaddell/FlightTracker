"""Airport coordinate lookup for the flight-timing fields.

Backs the timing estimator with the bundled
``assets/lookups/airport_coordinates.json`` table (built by the
FlightTracker-Scrappers project from the same OurAirports CSV as the
airport name tables).  The table maps airport codes to
``[lat_deg, lon_deg]``:

* the ``iata`` map holds three-letter IATA codes;
* the ``icao`` map holds four-letter ICAO codes, for airports whose
  route services answer with them.

A route endpoint resolves IATA-first, then ICAO.  Everything here is a
silent miss by construction: an absent table (older lookups bundles do
not carry the file), a missing airport, or malformed coordinates all
read as "unknown", and the timing fields simply do not render.  A
wrong coordinate, by contrast, would print plausible-looking fiction -
hence the source table's own rules (no GPS/local codes in the ICAO map,
no ``(0, 0)`` sentinel rows) are trusted upstream and never second-
guessed here.
"""

from __future__ import annotations

import json

from utilities.lookup_data import LOOKUPS_DIR

_TABLE_PATH = LOOKUPS_DIR / "airport_coordinates.json"
_table: dict[str, dict[str, list[float]]] | None = None


def _load_table() -> dict[str, dict[str, list[float]]]:
    """Load the bundled table once; missing/broken degrades to empty.

    The shipped shape is ``{"iata": {...}, "icao": {...}}``; anything
    else is treated as no data rather than trusted.
    """
    global _table
    if _table is None:
        table = {"iata": {}, "icao": {}}
        try:
            with open(_TABLE_PATH) as fh:
                loaded = json.load(fh)
            if isinstance(loaded, dict):
                for key in ("iata", "icao"):
                    mapping = loaded.get(key)
                    if isinstance(mapping, dict):
                        table[key] = mapping
        except Exception:  # noqa: BLE001 - asset problems must never crash a poll
            pass
        _table = table
    return _table


def resolve(code: str) -> tuple[float, float] | None:
    """Coordinates for an airport code, IATA first then ICAO.

    Blank, unknown and malformed codes read as unknown.
    """
    candidate = (code or "").strip().upper()
    if not candidate:
        return None
    table = _load_table()
    entry = table["iata"].get(candidate)
    if entry is None:
        entry = table["icao"].get(candidate)
    if not isinstance(entry, (list, tuple)) or len(entry) != 2:
        return None
    try:
        return float(entry[0]), float(entry[1])
    except (TypeError, ValueError):
        return None
