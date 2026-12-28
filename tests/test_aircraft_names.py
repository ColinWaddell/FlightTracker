"""Tests for utilities.aircraft_names - the designator -> make/model table."""

import pytest

from utilities import aircraft_names as an


@pytest.fixture(autouse=True)
def _reset_table_cache():
    an._table = None
    an._corpus = None
    yield
    an._table = None
    an._corpus = None


def test_name_of_resolves_a_designator():
    """#151: the reporter's Citation Longitude resolves by type code alone."""
    assert an.name_of("C700") == "Cessna Citation Longitude"


@pytest.mark.parametrize(
    "code, expected",
    [
        # Scrappers release lookups-2026-12-04-1634: operator/program
        # nickname rows suppressed from name selection.
        ("B350", "Beech King Air 350"),
        ("C130", "Lockheed Martin Hercules"),
        ("F16", "General Dynamics F-16 Fighting Falcon"),
        ("WW24", "IAI Westwind 1"),
        ("MD81", "McDonnell Douglas MD-81"),
        ("MD82", "McDonnell Douglas MD-82"),
        ("MD83", "McDonnell Douglas MD-83"),
        ("MD87", "McDonnell Douglas MD-87"),
        ("MD88", "McDonnell Douglas MD-88"),
        ("MD90", "McDonnell Douglas MD-90"),
    ],
)
def test_curated_nickname_suppressions(code, expected):
    """The reviewed name fixes ride every refresh - fence them here."""
    assert an.name_of(code) == expected


def test_name_of_is_case_insensitive():
    assert an.name_of("c700") == an.name_of("C700")


def test_name_of_surrounding_whitespace_is_trimmed():
    assert an.name_of(" C700 \n") == "Cessna Citation Longitude"


def test_name_of_unclassified_designator():
    """Military-only and fill codes have no key: blank, never a guess."""
    assert an.name_of("GL6T") == ""
    assert an.name_of("ZZZZ") == ""


def test_name_of_non_aircraft_codes_stay_blank():
    assert an.name_of("TWR") == ""
    assert an.name_of("GND") == ""
    assert an.name_of("") == ""


def test_missing_asset_degrades_to_empty(monkeypatch, tmp_path):
    """A broken/absent table file must never crash a poll - blank names."""
    monkeypatch.setattr(an, "_TABLE_PATH", tmp_path / "aircraft_names.json")
    an._table = None
    assert an.name_of("C700") == ""


# ---------------------------------------------------------------------------
# normalise_case - the display layer's case correction
# ---------------------------------------------------------------------------


def test_normalise_case_de_cases_the_caps_manufacturer():
    """#187: tar1090's desc names its manufacturer in block capitals."""
    assert an.normalise_case("BOMBARDIER Regional Jet CRJ-700") == (
        "Bombardier Regional Jet CRJ-700"
    )
    assert an.normalise_case("BOEING 737-800") == "Boeing 737-800"


def test_normalise_case_borrows_short_word_spellings():
    """Short caps tokens borrow the bundled table's published spelling, the
    only evidence that reads "JET" as a word and "ATR" as an initialism."""
    assert an.normalise_case("CANADAIR REGIONAL JET CL-600") == (
        "Canadair Regional Jet CL-600"
    )


def test_normalise_case_pins_the_fixed_forms():
    """Manufacturer-documented spellings outrank everything, including the
    corpus: Boeing spells the 737 programme in caps ("737 MAX 8") while
    the table's only "max" rows are the ultralight ("Mad Max"), and the
    table's own "Vtol"/"Stol" rows are generator noise against the
    regulatory acronyms."""
    assert an.normalise_case("BOEING 737 MAX 8") == "Boeing 737 MAX 8"
    assert an.normalise_case("BOEING 737 MAX 8 WINGLET") == ("Boeing 737 MAX 8 Winglet")
    assert an.normalise_case("AMERICAN EADS ASTRA") == "American EADS Astra"
    assert an.normalise_case("MIL VTOL UAV") == "MIL VTOL UAV"


def test_normalise_case_borrows_long_word_spellings():
    """Long caps tokens borrow the table's spelling too: the corpus carries
    the internal capitals of "McDonnell Douglas".  An absent long token
    capitalizes ("Learjet", from the "LEARJET" desc form)."""
    assert an.normalise_case("MCDONNELL DOUGLAS DC-9") == "McDonnell Douglas DC-9"
    assert an.normalise_case("BOMBARDIER LEARJET 45") == "Bombardier Learjet 45"


def test_normalise_case_settles_conflicts_by_row_count():
    """A word published in two casings settles to the spelling the table
    itself publishes most: "Air" rides the dozens of King Air rows
    against the three "AIR" rows, and "SUD" holds its caps against a
    single "Sud" row."""
    assert an.normalise_case("BEECHCRAFT KING AIR 200") == "Beechcraft King Air 200"
    assert an.normalise_case("SUD DJINN") == "SUD Djinn"


def test_normalise_case_uses_the_manufacturer_camel_forms():
    """The shipped table does not publish Bell's JetRanger branding; the
    fixed forms carry it, in caps or lower-case source spelling alike.
    A token that arrives already mixed keeps that spelling."""
    assert an.normalise_case("BELL 206 JETRANGER") == "Bell 206 JetRanger"
    assert an.normalise_case("BELL 206 LONGRANGER") == "Bell 206 LongRanger"
    assert an.normalise_case("EMBRAER E-JETS") == "Embraer E-Jets"
    assert an.normalise_case("bell 206 jetranger") == "Bell 206 JetRanger"
    assert an.normalise_case("Bell JetRanger") == "Bell JetRanger"


def test_normalise_case_airbus_brand_suffixes():
    """Airbus' neo/ceo engine options render in house style, attached or
    not, whatever casing the source used."""
    assert an.normalise_case("AIRBUS A320NEO") == "Airbus A320neo"
    assert an.normalise_case("AIRBUS A330-800NEO") == "Airbus A330-800neo"
    assert an.normalise_case("A321CEO") == "A321ceo"
    assert an.normalise_case("AIRBUS A320 NEO") == "Airbus A320 neo"
    assert an.normalise_case("a320neo") == "A320neo"


def test_normalise_case_leaves_initialisms_alone():
    """The table publishes its own initialisms in caps, so they stay caps,
    whether borrowed from the corpus or unmentioned by any row."""
    assert an.normalise_case("ATR 42-500") == "ATR 42-500"
    assert an.normalise_case("Cirrus SRV") == "Cirrus SRV"
    assert an.normalise_case("Cessna Citation XLS") == "Cessna Citation XLS"
    assert an.normalise_case("IAI WESTWIND") == "IAI Westwind"
    # Tokens the table has no opinion on pass through as supplied.
    assert an.normalise_case("BOEING 737-800 BCF") == "Boeing 737-800 BCF"
    assert an.normalise_case("Cessna 402 II") == "Cessna 402 II"
    assert an.normalise_case("CESSNA 208B GRAND CARAVAN III") == (
        "Cessna 208B Grand Caravan III"
    )


def test_normalise_case_borrows_lowercase_sources():
    """A lower-case name borrows the table's spellings where the table is
    unambiguous; a conflicted word capitalizes ("Bell", "dc-9") rather
    than leaking the majority's caps rows, and unnamed words keep the
    source's spelling."""
    assert an.normalise_case("cessna 172 skyhawk") == "Cessna 172 Skyhawk"
    assert an.normalise_case("mcdonnell douglas dc-9") == "McDonnell Douglas DC-9"
    assert an.normalise_case("bell 206 jetranger") == "Bell 206 JetRanger"
    assert an.normalise_case("xxy 407") == "xxy 407"


def test_normalise_case_leaves_mixed_tokens_alone():
    """A token that is already mixed case carries its publisher's casing;
    the rewrite neither mangles nor forces it."""
    assert an.normalise_case("Mad Max Aero Mad Max") == "Mad Max Aero Mad Max"
    assert an.normalise_case("Bell JetRanger") == "Bell JetRanger"
    assert an.normalise_case("Cessna Citation XLS+") == "Cessna Citation XLS+"
    assert an.normalise_case("MIKoyan GUREVICH") == "MIKoyan Gurevich"


def test_normalise_case_leaves_designators_alone():
    """Tokens that carry digits or hyphens are type designators."""
    assert an.normalise_case("ILYUSHIN IL-96") == "Ilyushin IL-96"
    assert an.normalise_case("EMBRAER EMB-145EP") == "Embraer EMB-145EP"
    assert an.normalise_case("AIRBUS A400M ATLAS") == "Airbus A400M Atlas"
    assert an.normalise_case("G650/G700 FLEET") == "G650/G700 Fleet"


def test_normalise_case_conflicting_short_word_keeps_the_source(monkeypatch):
    """A table publishing one short token in two casings the same number
    of times is ambiguous, and the source's spelling survives."""
    monkeypatch.setattr(an, "_table", {"ZQ1": "Foo AIR Air"})
    an._corpus = None
    assert an.normalise_case("Foo AIR") == "Foo AIR"


def test_normalise_case_majority_conflict_borrows_the_majority(monkeypatch):
    """A strict majority settles even a conflicted short word."""
    monkeypatch.setattr(an, "_table", {"ZQ2": "Foo Air Air AIR"})
    an._corpus = None
    assert an.normalise_case("Foo AIR") == "Foo Air"


def test_normalise_case_works_without_a_relevant_table_row():
    """Long caps words correct locally; the corpus rides along unused."""
    assert an.normalise_case("CESSNA 172 SKYHAWK") == "Cessna 172 Skyhawk"


def test_normalise_case_is_a_case_only_rewrite():
    """The answer touches casing only: tokens, spacing and order stay."""
    source = "BOMBARDIER BD-700 Global 6000/6500"
    result = an.normalise_case(source)
    assert result == "Bombardier BD-700 Global 6000/6500"
    assert result.lower() == source.lower()


def test_normalise_case_is_idempotent():
    """Re-running the rewrite on its own answer is a no-op."""
    for name in (
        "BOMBARDIER Regional Jet CRJ-700",
        "BOEING 737 MAX 8",
        "MCDONNELL DOUGLAS DC-9",
        "BEECHCRAFT KING AIR 200",
        "AIRBUS A330-800NEO",
        "cessna 172 skyhawk",
        "Mad Max Aero Mad Max",
    ):
        result = an.normalise_case(name)
        assert an.normalise_case(result) == result, name


def test_normalise_case_mixed_input_passes_through():
    assert an.normalise_case("Boeing 787-9") == "Boeing 787-9"
    assert an.normalise_case("") == ""


def test_normalise_case_degrades_when_the_table_is_missing(monkeypatch, tmp_path):
    """The corpus degrades with the table: correction falls back to pass-through."""
    monkeypatch.setattr(an, "_TABLE_PATH", tmp_path / "missing.json")
    an._table = None
    an._corpus = None
    # Long caps words still correct structurally; short caps words keep
    # the source's spelling with no corpus to borrow from.
    assert an.normalise_case("BOEING 737 JET") == "Boeing 737 JET"


# ---------------------------------------------------------------------------
# plane_text - the details bar's render policy
# ---------------------------------------------------------------------------


def test_plane_text_upper_cases_with_the_legacy_look():
    assert an.plane_text("Boeing 787-9", False) == "BOEING 787-9"


def test_plane_text_title_cases_with_correct_casing():
    assert an.plane_text("BOMBARDIER Regional Jet CRJ-700", True) == (
        "Bombardier Regional Jet CRJ-700"
    )
    assert an.plane_text("Boeing 787-9", True) == "Boeing 787-9"


def test_corrupt_asset_degrades_to_empty(monkeypatch, tmp_path):
    bad = tmp_path / "aircraft_names.json"
    bad.write_text("not json", encoding="utf-8")
    monkeypatch.setattr(an, "_TABLE_PATH", bad)
    an._table = None
    assert an.name_of("C700") == ""
    # and the degraded state persists without re-reading the broken file
    assert an._load_table() == {}
