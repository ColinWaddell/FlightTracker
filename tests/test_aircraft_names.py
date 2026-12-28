"""Tests for utilities.aircraft_names - the designator -> make/model table."""

import pytest

from utilities import aircraft_names as an


@pytest.fixture(autouse=True)
def _reset_table_cache():
    an._table = None
    yield
    an._table = None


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
# title_case - the display layer's case correction
# ---------------------------------------------------------------------------


def test_title_case_de_cases_the_caps_manufacturer():
    """#187: tar1090's desc names its manufacturer in block capitals."""
    assert an.title_case("BOMBARDIER Regional Jet CRJ-700") == (
        "Bombardier Regional Jet CRJ-700"
    )
    assert an.title_case("BOEING 737-800") == "Boeing 737-800"


def test_title_case_leaves_initialisms_alone():
    """Three-letter tokens are initialisms in plane-name vocabulary; their
    all-caps form is the published spelling, never a caps-style word."""
    assert an.title_case("ATR 42-500") == "ATR 42-500"
    assert an.title_case("BOEING 737 MAX 8") == "Boeing 737 MAX 8"
    assert an.title_case("BOEING 737-800 BCF") == "Boeing 737-800 BCF"
    assert an.title_case("Cirrus SRV") == "Cirrus SRV"
    assert an.title_case("Cessna 402 II") == "Cessna 402 II"


def test_title_case_leaves_designators_alone():
    """Tokens that carry digits or hyphens are type designators."""
    assert an.title_case("ILYUSHIN IL-96") == "Ilyushin IL-96"
    assert an.title_case("EMBRAER EMB-145EP") == "Embraer EMB-145EP"
    assert an.title_case("AIRBUS A400M ATLAS") == "Airbus A400M Atlas"
    assert an.title_case("G650/G700 FLEET") == "G650/G700 Fleet"


def test_title_case_works_without_a_table_row():
    """The correction is local: no type designator is consulted."""
    assert an.title_case("CESSNA 172 SKYHAWK") == "Cessna 172 Skyhawk"


def test_title_case_is_a_case_only_rewrite():
    """The answer touches casing only: tokens, spacing and order stay."""
    source = "BOMBARDIER BD-700 Global 6000/6500"
    result = an.title_case(source)
    assert result == "Bombardier BD-700 Global 6000/6500"
    assert result.lower() == source.lower()


def test_title_case_mixed_input_passes_through():
    assert an.title_case("Boeing 787-9") == "Boeing 787-9"
    assert an.title_case("") == ""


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
