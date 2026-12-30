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
the plane name through :func:`plane_text`, which de-duplicates a doubled
manufacturer first (:func:`deduplicate_name`) and then rewrites tokens
through :class:`normalise_case` (:func:`_normalise_token`) - block capitals and
lower-case forms borrow the spelling the bundled table publishes
(:func:`_published_casing`, settled by row count where the table itself
disagrees), fixed manufacturer forms (:data:`_SPECIAL_FORMS`) outrank the
corpus, Airbus's lower-cased "neo"/"ceo" suffixes are handled by
:data:`_BRAND_SUFFIX`, designator tokens pass through, and mixed-case
tokens are trusted as mixed.  The wording always stays the source's.
"""

from __future__ import annotations

import json
import re

from utilities.lookup_data import LOOKUPS_DIR

_TABLE_PATH = LOOKUPS_DIR / "aircraft_names.json"
_table: dict[str, str] | None = None


def _load_table() -> dict[str, str]:
    """Load the bundled table once; a missing/broken file degrades to empty.

    A loaded table keeps only string-keyed, string-valued rows: a single
    mis-typed entry (a ``null`` value in a hand-edited release) must not
    reach :func:`name_of` or the corpus builder.
    """
    global _table
    if _table is None:
        try:
            with open(_TABLE_PATH, encoding="utf-8") as fh:
                loaded = json.load(fh)
            if not isinstance(loaded, dict):
                loaded = {}
            _table = {
                key: value
                for key, value in loaded.items()
                if isinstance(key, str) and isinstance(value, str)
            }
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


_BRAND_SUFFIX = re.compile(r"(a\d{2,3}(?:-\d{3})?)(neo|ceo)", re.IGNORECASE)

_SPECIAL_FORMS = {
    # Block-capital forms the manufacturers themselves publish; pinned
    # ahead of the corpus, which carries only unrelated evidence for the
    # word ("Mad Max" for max) or spells it differently ("Vtol"/"Stol"
    # rows) or not at all (EADS).  A table release that carries proper
    # rows retires the pin.
    "MAX": "MAX",
    "EADS": "EADS",
    "VTOL": "VTOL",
    "STOL": "STOL",
    # Avro is the manufacturer's own published style (504K, Anson,
    # Lancaster...); the table ships the marque in caps only ("AVRO
    # 504", "AVRO Lancaster").
    "AVRO": "Avro",
    # Camel-case model forms and the brand-styled E-Jets family, which
    # the shipped table does not publish at all; borrowed from the
    # manufacturers' own usage.
    "JETRANGER": "JetRanger",
    "LONGRANGER": "LongRanger",
    "E-JET": "E-Jet",
    "E-JETS": "E-Jets",
    # Airbus house style lower-cases the engine-option suffix, both
    # attached to the designator ("A320neo") and written on its own.
    "NEO": "neo",
    "CEO": "ceo",
}
"""Fixed renderings for tokens whose proper form no structural rule or
table evidence can produce: manufacturer-documented spellings checked
ahead of everything else, keyed by the upper-cased token, for uniformly
cased tokens.  The pins are word-anchored, not context-aware - a
uniformly cased "MAX" renders pinned wherever it appears, so the
ultralight "MAD MAX" renders "Mad MAX".  Contextual rules would only
be worth their complexity if Flight Tracker ever received such a
name."""


_corpus: dict[str, dict[str, int]] | None = None


def _load_corpus() -> dict[str, dict[str, int]]:
    """Casing counts for every word the bundled table publishes.

    Built once from the table's names, keyed by the lower-case token and
    valued by how each published spelling is spelled.  Only alpha tokens
    land here; the display layer consults them wherever the structural
    rules alone cannot tell "Jet" from "ATR".
    """
    global _corpus
    if _corpus is None:
        built: dict[str, dict[str, int]] = {}
        for name in _load_table().values():
            for word in name.split():
                if not word.isalpha():
                    continue
                counts = built.setdefault(word.lower(), {})
                counts[word] = counts.get(word, 0) + 1
        _corpus = built
    return _corpus


def _published_casing(
    casings: dict[str, int] | None, settle_conflicts: bool
) -> str | None:
    """The spelling a corpus word settles to, or ``None`` when unset.

    A word the table publishes in one casing settles it.  A conflict is
    settled by row count where the caller asks for it - "Air", from 51
    table rows, beats the three "AIR" rows; "SUD" beats its one "Sud"
    row - and an exact tie and every unsettled conflict answer ``None``
    so the caller can keep the source's spelling.
    """
    if not casings:
        return None
    if len(casings) == 1:
        return next(iter(casings))
    ranked = sorted(casings, key=casings.__getitem__, reverse=True)
    if settle_conflicts and casings[ranked[0]] > casings[ranked[1]]:
        return ranked[0]
    return None


def normalise_case(name: str) -> str:
    """Mixed-case rewrite of *name*: tokens get their proper published case.

    Feeds such as tar1090 publish their desc aircraft names in block
    capitals ("BOMBARDIER Regional Jet CRJ-700").  The rewrite is
    case-only - token boundaries, spacing and order stay exactly as
    supplied - and applies three rules token by token:

    * a uniformly cased token whose upper-cased spelling is in
      :data:`_SPECIAL_FORMS` renders as that table entry - the
      manufacturers' own documented forms ("MAX", "JetRanger", Airbus's
      lower-cased "neo"); a token that arrives already mixed case keeps
      that spelling instead,
    * a token that carries a digit, hyphen or any other punctuation is
      a type designator ("737-800", "A320", "EMB-145EP", "BD-700",
      "XLS+") and keeps its spelling, its lower-case form ("dc-9")
      re-styled to the upper-case document spelling - Airbus
      engine-option suffixes are the one exception, matched before this
      rule, so "A320NEO", "A320Neo" and "a320neo" all render
      "A320neo",
    * a uniformly cased alphabetic token normalises from its upper-cased
      form, so the answer does not depend on which case the source
      chose: the bundled table's published spelling is borrowed where
      the table publishes the word in one casing ("bombardier" and
      "BOMBARDIER" both become "Bombardier", "mcdonnell" becomes
      "McDonnell", "JET" becomes "Jet", the initialism class - "ATR",
      "TBM", "SRV", "II" - stays caps because that is how the table
      publishes it).  A word the table publishes in two casings is a
      conflict: it settles by published-row count when the word is
      short ("Air" rides 51 King Air rows against the three "AIR"
      rows), and capitalizes when the word is four letters or longer
      (the conflicted long vocabulary is ordinary words, "BELL"/"Bell")
      - leaving an exact tie to render the block-capital form, its
      natural shape.  A word the table does not name capitalizes when
      long ("winglet" -> "Winglet") and renders block caps when short
      ("abc" -> "ABC").

    Mixed-case alpha tokens pass through untouched, along with every
    token boundary, so a name that arrives correctly cased
    ("McDonnell", "JetRanger", "XLS+") is not mangled by the rewrite.
    """
    return re.sub(r"\S+", lambda match: _normalise_token(match.group()), name)


def _normalise_token(word: str) -> str:
    """The rules of :func:`normalise_case`, applied to one token.

    The fixed forms apply to uniform-cased tokens only - a mixed-case
    token already carries its publisher's casing ("Mad Max",
    "JetRanger") and is left alone apart from the Airbus brand-suffix
    rule, which is specific enough to run whatever the casing is.
    """
    uniform = word.isupper() or word.islower()
    if uniform:
        special = _SPECIAL_FORMS.get(word.upper())
        if special is not None:
            return special

    brand = _BRAND_SUFFIX.fullmatch(word)
    if brand is not None:
        prefix, suffix = brand.groups()
        return prefix.upper() + suffix.lower()

    if not word.isalpha():
        # A lower-case designator form ("dc-9", "a320") is the source's
        # styling, not its document spelling; parenthesized qualifiers
        # ("(turbine)") carry no digits and pass through.
        return (
            word.upper() if word.islower() and any(c.isdigit() for c in word) else word
        )

    if not uniform:
        # A mixed-case alpha token already carries its publisher's casing
        # ("Mad Max", "JetRanger", "PropJet", "XLS+") and is left alone.
        return word

    # Uniform cased alpha tokens normalise from their upper-cased form, so
    # the answer does not depend on which case the source chose.
    upper = word.upper()
    casings = _load_corpus().get(upper.lower())
    if len(upper) <= 3:
        # Conflicts settle by published-row count - "Air" rides 51 King
        # Air rows against the three "AIR" rows - and an exact tie and a
        # token the table does not name render in block capitals, the
        # shape this class overwhelmingly is (initialisms: "ATR", "ABS").
        return _published_casing(casings, settle_conflicts=True) or upper
    # Conflicted long words are ordinary terms ("BELL"/"Bell", "dart"):
    # the capitalized mixed form is the natural normal.  A single-casing
    # word borrows the table's spelling ("McDonnell").
    return _published_casing(casings, settle_conflicts=False) or word.capitalize()


def _echoes(previous: str, token: str) -> bool:
    """Whether *token* stutters from *previous*, case-insensitively.

    Two shapes repeat the manufacturer into the model string: a verbatim
    repeat ("Aeropup Aeropup"), and a token echoed inside a hyphenated
    form ("ATR ATR-42-500").  The hyphen boundary is the rule's whole
    precision - "DH" does not echo "DHC-6"- so the maker+dash prefix is
    matched explicitly rather than by substring.
    """
    if not previous:
        return False
    lower_previous = previous.lower()
    lower_token = token.lower()
    return lower_token == lower_previous or lower_token.startswith(lower_previous + "-")


def deduplicate_name(name: str) -> str:
    """Collapse a doubled manufacturer in *name*, wording-only.

    "ATR ATR-42-500" renders as "ATR-42-500" and "Commander Commander
    114" as "Commander 114": wherever a token echoes the previous kept
    token, the earlier copy and the whitespace run that led into it
    disappear, leaving the later - richer - token as the survivor.  The
    pass runs the same way over feeds that stutter the maker into a
    designator, the table rows built from the same models snapshot, and
    names that genuinely repeat ("Aeropup Aeropup" reads fine once).

    Everything except the echoed token and its joining run of
    whitespace is preserved byte for byte - separators elsewhere, the
    source's casing and wording all stay exactly as supplied, and the
    walk is idempotent.  The bundled table is not consulted: the rule
    is structural, so it covers descriptions the table has never seen,
    and no lookup can go stale.
    """
    parts: list[str] = []
    previous = ""
    for part in re.finditer(r"\S+|\s+", name):
        piece = part.group()
        if piece.isspace():
            parts.append(piece)
            continue
        if _echoes(previous, piece):
            # parts ends with the kept token and the run that separated
            # it from this one; both go, the stuttering token stays.
            parts.pop()
            parts.pop()
        previous = piece
        parts.append(piece)
    return "".join(parts)


def plane_text(name: str, correct_casing: bool) -> str:
    """Render the plane name for the details bar.

    The name is de-duplicated first - source databases stutter the
    manufacturer into the model string, so "ATR ATR-42-500" arrives
    named that way and "Commander Commander 114" appears in the type
    table - and then with the "correct casing" setting off the result
    is upper-cased to match FlightTracker's historical all-caps look;
    with it on, the block-capital source name is rendered in mixed case
    by :func:`normalise_case`, and a name that is already mixed case
    passes through unchanged.
    """
    deduplicated = deduplicate_name(name)
    return normalise_case(deduplicated) if correct_casing else deduplicated.upper()
