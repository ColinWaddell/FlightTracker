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


def test_corrupt_asset_degrades_to_empty(monkeypatch, tmp_path):
    bad = tmp_path / "aircraft_names.json"
    bad.write_text("not json", encoding="utf-8")
    monkeypatch.setattr(an, "_TABLE_PATH", bad)
    an._table = None
    assert an.name_of("C700") == ""
    # and the degraded state persists without re-reading the broken file
    assert an._load_table() == {}
