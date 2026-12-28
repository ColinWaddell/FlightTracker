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

Display casing is mostly independent of the table: the details bar renders
the plane name through :func:`plane_text`, which title-cases fully
upper-cased source names (:func:`normalise_case`) or restores the
historical all-caps look, keeping the feed's wording.  The one table
consult left is the published spelling of short tokens ("JET" -> "Jet"),
which is exactly the evidence the structural rules cannot decide for
themselves.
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


_corpus: dict[str, str | None] | None = None

_KEEP_CAPS = frozenset({"MAX"})
"""Short tokens whose block-capital form is the manufacturer's own spelling.

Checked before the corpus: a short caps token here stays caps however the
bundled name table publishes the word.  The corpus evidence for "max" is
an ultralight row ("Mad Max"), but Boeing's own documentation spells its
737 programme in caps ("737 MAX 8", "737 MAX 9").
"""


def _load_corpus() -> dict[str, str | None]:
    """Lower-case token -> the bundled table's published spelling.

    Built once from every name in the type table; a token published in
    two casings answers ``None``.  Consulted only for short all-caps
    tokens, where the structural rules alone cannot tell "Jet" from
    "ATR".
    """
    global _corpus
    if _corpus is None:
        built: dict[str, str | None] = {}
        for name in _load_table().values():
            for word in name.split():
                low = word.lower()
                if low in built and built[low] != word:
                    built[low] = None
                else:
                    built.setdefault(low, word)
        _corpus = built
    return _corpus


def normalise_case(name: str) -> str:
    """Mixed-case rewrite of *name*: block-capital words get proper case.

    Feeds such as tar1090 publish their desc aircraft names in block
    capitals ("BOMBARDIER Regional Jet CRJ-700").  The rewrite is
    case-only - wording, spacing and order stay exactly as supplied -
    and applies three rules token by token:

    * a token that carries a digit or a hyphen is a type designator
      ("737-800", "A320", "EMB-145EP", "BD-700") and keeps its spelling,
    * any other fully upper-cased token of four letters or more is a
      manufacturer or model word ("BOMBARDIER", "DREAMLINER") and gets
      its first letter capitalized,
    * a fully upper-cased token of three letters or fewer is the one
      class the structural rules cannot judge: in plane-name vocabulary
      those are mostly initialisms ("ATR", "TBM", "SRV"), but plain
      model words ("JET") hide among them.  Short tokens therefore
      borrow the bundled table's published spelling - "Jet", from the
      table's own "Regional Jet" rows - while a token the table
      publishes in caps ("ATR") or has no opinion on ("BCF", "NEO")
      keeps the source's spelling.  A token published in two casings is
      ambiguous and is left as supplied.  :data:`_KEEP_CAPS` sits ahead
      of the corpus and pins the short tokens whose block-capital form
      the manufacturer publishes itself, whatever the table says.

    Tokens that are not fully upper-cased pass through untouched, so a
    name that arrives correctly cased is returned unchanged.
    """
    out = []
    for word in name.split():
        if word.isalpha() and word.isupper():
            if len(word) >= 4:
                out.append(word.capitalize())
            else:
                cased = word if word in _KEEP_CAPS else _load_corpus().get(word.lower())
                out.append(cased or word)
        else:
            out.append(word)
    return " ".join(out)


def plane_text(name: str, correct_casing: bool) -> str:
    """Render the plane name for the details bar.

    With the "correct casing" setting off the name is upper-cased to
    match FlightTracker's historical all-caps look; with it on, a
    block-capital source name is rendered in mixed case by
    :func:`normalise_case`, and a name that is already mixed case passes
    through unchanged.
    """
    return normalise_case(name) if correct_casing else name.upper()
