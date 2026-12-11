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
# normalise_case - the display layer's case correction
# ---------------------------------------------------------------------------


def test_normalise_case_matches_the_reporter_flight():
    """#176: tar1090's desc agrees with the table apart from case."""
    assert an.normalise_case("BOEING 737-800", "B738") == "Boeing 737-800"


def test_normalise_case_recases_only_shared_words():
    """Model detail the table does not carry keeps its supplied casing."""
    assert an.normalise_case("CESSNA 750 Citation 10", "C750") == (
        "Cessna 750 Citation 10"
    )
    assert an.normalise_case("BOEING 737-800 BCF", "B738") == "Boeing 737-800 BCF"
    assert an.normalise_case("BOEING 737 MAX 8", "B38M") == "Boeing 737 MAX 8"


def test_normalise_case_never_rewrites_contents():
    """The answer is a case-only rewrite: tokens, spacing and order stay."""
    source = "BOMBARDIER BD-700 Global 6000/6500"
    result = an.normalise_case(source, "GLEX")
    assert result == "Bombardier BD-700 Global 6000/6500"
    assert result.lower() == source.lower()
    # ... and its casing still borrows the manufacturer word from the table.
    assert an.normalise_case("BOMBARDIER BD-700", "GLEX") == "Bombardier BD-700"


def test_normalise_case_unknown_type_returns_the_source():
    """No table title to borrow from - the string passes through."""
    assert an.normalise_case("CESSNA 172 SKYHAWK", "ZZZZ") == "CESSNA 172 SKYHAWK"
    assert an.normalise_case("CESSNA 172 SKYHAWK", "") == "CESSNA 172 SKYHAWK"


def test_normalise_case_blank_name_returns_blank():
    assert an.normalise_case("", "B738") == ""


def test_normalise_case_title_words_never_leak_into_the_source():
    """The answer borrows casing, never wording: a token of the title that
    has no counterpart in the source cannot appear in the answer."""
    # GLEX's table name ("Bombardier Sentinel") shares nothing with this
    # desc apart from the manufacturer word, so "Sentinel" must not leak.
    result = an.normalise_case("BOMBARDIER BD-700", "GLEX")
    assert result == "Bombardier BD-700"
    assert "Sentinel" not in result


def test_normalise_case_conflicting_casings_keep_the_source_spelling(monkeypatch):
    """A title carrying one token in two casings borrows nothing: the
    source's spelling survives for that token."""
    monkeypatch.setattr(
        an,
        "_table",
        {
            "ZQ1": "Foo AIR Air Two",  # the token twice, cased differently
            "ZQ2": "Foo AIR Two",  # the same token, unambiguous
        },
    )
    # The conflicted token never re-cases...
    assert an.normalise_case("BAR AIR Two", "ZQ1") == "BAR AIR Two"
    # ...while its unambiguous twin still does, in an otherwise-equal name.
    assert an.normalise_case("BAR AIR TWO", "ZQ2") == "BAR AIR Two"


def test_normalise_case_tokens_with_punctuation():
    """Compound tokens compare whole: '6000/6500' is one token."""
    assert an.normalise_case("G650/G700 FLEET", "GLF6") == "G650/G700 FLEET"


def test_corrupt_asset_degrades_to_empty(monkeypatch, tmp_path):
    bad = tmp_path / "aircraft_names.json"
    bad.write_text("not json", encoding="utf-8")
    monkeypatch.setattr(an, "_TABLE_PATH", bad)
    an._table = None
    assert an.name_of("C700") == ""
    # and the degraded state persists without re-reading the broken file
    assert an._load_table() == {}
