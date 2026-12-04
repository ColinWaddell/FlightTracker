"""ICAO type designator -> make/model display lookup for the plane field.

Backs the observation mappers with the bundled
``assets/lookups/aircraft_names.json`` table, generated from the same
aircraft_models snapshot as ``aircraft_types.json`` (see the README's
Attribution section).  Each entry maps a designator (``C700``, ``B738``,
``A20N``) to a mixed-case make-and-model string (``"Cessna Citation
Longitude"``), so a feed record that carries only the ``t`` type code
renders a human model name without any remote lookup.

Two rules govern when a mapper consults it:

* A record's own ``desc`` aircraft name always wins - the table answers
  only records that carry a designator but no description.
* Designators the generator could not name (the curated fill codes with no
  documented model, the non-aircraft ``TWR``/``GND`` codes, military-only
  rows) have no key and answer blank; the mode-s pipeline still runs for
  those, unchanged.

The enrichment merge treats the mapper's answer as observation prefill:
providers may only fill blanks, so remote answers can never overwrite it,
and a cached airframe entry that stored a blank plane loses to the
prefill's table name on every poll.  Because the prefill also feeds
``want_plane``, a locally-named record no longer triggers providers whose
job is to spend calls turning a type code into the plane text.
"""

from __future__ import annotations

import json

from utilities.lookup_data import LOOKUPS_DIR

_TABLE_PATH = LOOKUPS_DIR / "aircraft_names.json"
_table: dict[str, str] | None = None


def _load_table() -> dict[str, str]:
    """Load the bundled table once; a missing/broken file degrades to empty."""
    global _table
    if _table is None:
        try:
            with open(_TABLE_PATH) as fh:
                loaded = json.load(fh)
            _table = loaded if isinstance(loaded, dict) else {}
        except Exception:  # noqa: BLE001 - asset problems must never crash a poll
            _table = {}
    return _table


def name_of(icao_type: str) -> str:
    """Make-and-model string for *icao_type*, or blank when unnamable.

    Case-insensitive; blank or unknown designators answer ``""`` so the
    enrichment pipeline simply sees no prefill.
    """
    if not icao_type:
        return ""
    return _load_table().get(icao_type.strip().upper(), "")
