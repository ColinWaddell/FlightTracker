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

Display casing is independent of the table: the details bar renders the
plane name through :func:`plane_text`, which title-cases fully upper-cased
source names (:func:`title_case`) or restores the historical all-caps
look, so wording stays the feed's and the table never gates the render.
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


def title_case(name: str) -> str:
    """Mixed-case render of *name*: fully upper-cased words get title case.

    Feeds such as tar1090 publish their desc aircraft names in block
    capitals ("BOMBARDIER Regional Jet CRJ-700").  The correction is
    purely structural, with no table consulted, and only ever touches
    casing - wording, spacing and order stay exactly as supplied:

    * a token that carries a digit or a hyphen is a type designator
      ("737-800", "A320", "EMB-145EP", "BD-700") and keeps its spelling,
    * a fully upper-cased token of three letters or fewer keeps it too -
      in plane-name vocabulary those are initialisms ("ATR", "MAX",
      "BCF", "SRV", "II"), not words caught out by a caps source,
    * every other fully upper-cased token is a manufacturer or model
      word ("BOMBARDIER", "DREAMLINER") and gets its first letter
      capitalized.

    Tokens that are not fully upper-cased pass through untouched, so a
    name that arrives correctly cased is returned unchanged.
    """
    out = []
    for word in name.split():
        if any(ch.isdigit() or ch == "-" for ch in word):
            out.append(word)
        elif word.isalpha() and word.isupper() and len(word) >= 4:
            out.append(word.capitalize())
        else:
            out.append(word)
    return " ".join(out)


def plane_text(name: str, correct_casing: bool) -> str:
    """Render the plane name for the details bar.

    With the "correct casing" setting off the name is upper-cased to
    match FlightTracker's historical all-caps look; with it on, a
    block-capital source name is rendered in mixed case by
    :func:`title_case`, and a name that is already mixed case passes
    through unchanged.
    """
    return title_case(name) if correct_casing else name.upper()
