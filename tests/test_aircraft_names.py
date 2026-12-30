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
    """A lower-case name follows the same uniform-case rules, so the same
    answers come back from either casing: the table's spellings are
    borrowed where it publishes one, lower-case designator forms are
    re-styled, and unnamed short words render in block caps."""
    assert an.normalise_case("cessna 172 skyhawk") == "Cessna 172 Skyhawk"
    assert an.normalise_case("mcdonnell douglas dc-9") == "McDonnell Douglas DC-9"
    assert an.normalise_case("bell 206 jetranger") == "Bell 206 JetRanger"
    assert an.normalise_case("xxy 407") == "XXY 407"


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


def test_normalise_case_review_battery():
    """Real-world desc shapes, gathered during the casing review."""
    cases = [
        ("MCDONNELL DOUGLAS MD-11", "McDonnell Douglas MD-11"),
        ("AIRBUS A320NEO", "Airbus A320neo"),
        ("AIRBUS A321-200NEO", "Airbus A321-200neo"),
        ("BELL 206B JETRANGER", "Bell 206B JetRanger"),
        ("CESSNA CITATION XLS+", "Cessna Citation XLS+"),
        ("PIPER PA-28-181 ARCHER III", "Piper PA-28-181 Archer III"),
        ("BOEING 777-300ER", "Boeing 777-300ER"),
        ("EMBRAER E-JET E195-E2", "Embraer E-Jet E195-E2"),
        # Avro is the manufacturer's own published style; the table ships
        # the marque in caps only ("AVRO 504", "AVRO Lancaster"), so the
        # documented form is pinned ahead of the corpus, mirroring the
        # MAX pin.
        ("BAE SYSTEMS AVRO RJ100", "BAE Systems Avro RJ100"),
    ]
    for source, expected in cases:
        assert an.normalise_case(source) == expected, source


def test_normalise_case_is_consistent_beside_the_input_case():
    """Uniform-cased words render the same answer whatever uniform case
    the source chose."""
    for uniform in ("UNKNOWN", "unknown"), ("WINGLET", "winglet"), ("ABC", "abc"):
        assert an.normalise_case(uniform[0]) == an.normalise_case(uniform[1]), uniform
    assert an.normalise_case("UNKNOWN") == "Unknown"
    assert an.normalise_case("WINGLET") == "Winglet"
    assert an.normalise_case("abc") == "ABC"


def test_normalise_case_honours_the_source_spacing():
    """Token boundaries are preserved byte for byte."""
    assert an.normalise_case("BOMBARDIER  Regional  Jet") == (
        "Bombardier  Regional  Jet"
    )
    assert an.normalise_case("BOEING\t737-800") == "Boeing\t737-800"
    assert an.normalise_case("CESSNA\t\t172  SKYHAWK") == "Cessna\t\t172  Skyhawk"


def test_normalise_case_pins_are_word_anchored():
    """The fixed forms have no context: the ultralight's own name renders
    its pinned token in caps.  Contextual rules carry their weight only
    if such a name ever really shows up, so this stays documented
    behaviour rather than a special case."""
    assert an.normalise_case("Mad Max Aero MAD MAX") == "Mad Max Aero Mad MAX"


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


def test_normalise_case_is_idempotent_across_the_table():
    """Settled answers are stable over every name the bundled table
    carries."""
    for name in an._load_table().values():
        normalised = an.normalise_case(name)
        assert an.normalise_case(normalised) == normalised, name


@pytest.mark.parametrize(
    "code, published, normalised",
    [
        ("A504", "AVRO 504", "Avro 504"),
        ("AI10", "IKAR Ikar", "Ikar Ikar"),
        ("ANSN", "AVRO Anson", "Avro Anson"),
        ("AVIN", "AVRO Avian", "Avro Avian"),
        ("B06", "BELL 406", "Bell 406"),
        ("B212", "BELL 212", "Bell 212"),
        ("B214", "BELL 214B", "Bell 214B"),
        ("B222", "BELL 222", "Bell 222"),
        ("B230", "BELL 230", "Bell 230"),
        ("B407", "BELL 407", "Bell 407"),
        ("B412", "BELL 412", "Bell 412"),
        ("B427", "BELL 427", "Bell 427"),
        ("B429", "BELL GlobalRanger", "Bell GlobalRanger"),
        ("B430", "BELL 430", "Bell 430"),
        ("B47G", "BELL 47D", "Bell 47D"),
        ("B47J", "BELL HH-13", "Bell HH-13"),
        ("B505", "BELL Jet Ranger X", "Bell Jet Ranger X"),
        ("B525", "BELL Relentless", "Bell Relentless"),
        ("BSTP", "BELL SuperTransport", "Bell SuperTransport"),
        ("D1", "WING Derringer", "Wing Derringer"),
        ("DRTG", "DART G", "Dart G"),
        ("ELIT", "AIR Epic Elite", "Air Epic Elite"),
        ("ESCA", "AIR Epic Escape", "Air Epic Escape"),
        ("EVIC", "AIR Epic Victory", "Air Epic Victory"),
        ("HUCO", "BELL HueyCobra", "Bell HueyCobra"),
        ("J3", "CUB Cub", "Cub Cub"),
        ("JACE", "ACE Junior Ace", "Ace Junior Ace"),
        ("LANC", "AVRO Lancaster", "Avro Lancaster"),
        ("P39", "BELL Airacobra", "Bell Airacobra"),
        ("P63", "BELL Kingcobra", "Bell Kingcobra"),
        ("SACE", "ACE Super Ace", "Ace Super Ace"),
        ("TUTR", "AVRO Tutor", "Avro Tutor"),
        ("UH1", "BELL 204", "Bell 204"),
        ("UH1Y", "BELL UH-1Y", "Bell UH-1Y"),
        ("V280", "BELL Valor", "Bell Valor"),
        ("W11", "WOLF Boredom Fighter", "Wolf Boredom Fighter"),
        ("WAC9", "WACO 9", "Waco 9"),
        ("WACA", "WACO IBA", "Waco IBA"),
        ("WACC", "WACO C", "Waco C"),
        ("WACD", "WACO D", "Waco D"),
        ("WACE", "WACO Aristocrat", "Waco Aristocrat"),
        ("WACF", "WACO F", "Waco F"),
        ("WACG", "WACO G", "Waco G"),
        ("WACM", "WACO JWM", "Waco JWM"),
        ("WACN", "WACO AVN", "Waco AVN"),
        ("WACO", "WACO O", "Waco O"),
        ("WACT", "WACO RPT", "Waco RPT"),
    ],
)
def test_normalise_case_of_the_published_rows(code, published, normalised):
    """The bundled table is the authority the rewrite borrows from, yet
    47 of its own rows render differently - 42 stray block capitals the
    display normalises ("BELL 204" titles render "Bell 204") plus the
    five pinned AVRO rows.  Pinned row by row so a new render or a
    refreshed table has to be reviewed, not trusted."""
    assert an.normalise_case(published) == normalised
    assert an.normalise_case("Mad Max Aero MAD MAX") == "Mad Max Aero Mad MAX"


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
# deduplicate_name - the display layer's de-stuttering pass
# ---------------------------------------------------------------------------


def test_deduplicate_name_collapses_the_maker_into_a_designator():
    """Receivers publish the maker twice: the model string repeats it."""
    assert an.deduplicate_name("ATR ATR-42-500") == "ATR-42-500"
    assert an.deduplicate_name("IPE IPE-06A") == "IPE-06A"
    assert an.deduplicate_name("LAK LAK-17AT") == "LAK-17AT"


def test_deduplicate_name_collapses_a_verbatim_repeat():
    assert an.deduplicate_name("Aeropup Aeropup") == "Aeropup"
    assert an.deduplicate_name("COMMANDER COMMANDER 114") == "COMMANDER 114"


def test_deduplicate_name_handles_cascades_and_word_stutters():
    """One pass settles any run of stutters, whatever their shape."""
    assert an.deduplicate_name("Eclipse Eclipse Eclipse 500") == "Eclipse 500"
    assert an.deduplicate_name("ATR ATR P-72") == "ATR P-72"


def test_deduplicate_name_needs_the_hyphen_boundary():
    """Echoes stop at a hyphen: near-miss real names pass through."""
    assert an.deduplicate_name("DH DHC-6") == "DH DHC-6"
    assert an.deduplicate_name("Bell Bellanca") == "Bell Bellanca"
    assert an.deduplicate_name("Boeing 737 MAX 8") == "Boeing 737 MAX 8"
    assert an.deduplicate_name("BOMBARDIER Regional Jet CRJ-700") == (
        "BOMBARDIER Regional Jet CRJ-700"
    )


def test_deduplicate_name_preserves_the_source_wording_and_whitespace():
    """Case and wording survive untouched, boundaries only change where a
    token was removed, and trailing separators stay."""
    assert an.deduplicate_name("Atr Atr-42-500") == "Atr-42-500"
    assert an.deduplicate_name("ATR  \t ATR-42-500") == "ATR-42-500"
    assert an.deduplicate_name("Aeropup Aeropup  ") == "Aeropup  "
    assert an.deduplicate_name("") == ""


def test_deduplicate_name_is_idempotent():
    for name in ("ATR ATR-42-500", "Eclipse Eclipse Eclipse 500", "Boeing 737 MAX 8"):
        deduplicated = an.deduplicate_name(name)
        assert an.deduplicate_name(deduplicated) == deduplicated, name


# ---------------------------------------------------------------------------
# plane_text - the details bar's render policy
# ---------------------------------------------------------------------------


def test_plane_text_deduplicates_for_the_details_bar():
    """The stutter shows in either casing mode - the fix is a wording
    pass, not a setting."""
    assert an.plane_text("ATR ATR-42-500", True) == "ATR-42-500"
    assert an.plane_text("ATR ATR-42-500", False) == "ATR-42-500"
    assert an.plane_text("Commander Commander 114", False) == "COMMANDER 114"
    assert an.plane_text("Commander Commander 114", True) == "Commander 114"


def test_plane_text_upper_cases_with_the_legacy_look():
    assert an.plane_text("Boeing 787-9", False) == "BOEING 787-9"


def test_plane_text_title_cases_with_correct_casing():
    assert an.plane_text("BOMBARDIER Regional Jet CRJ-700", True) == (
        "Bombardier Regional Jet CRJ-700"
    )
    assert an.plane_text("Boeing 787-9", True) == "Boeing 787-9"


def test_load_table_drops_mis_typed_rows(monkeypatch, tmp_path):
    """Rows of the wrong shape degrade at load: a null value, a list
    payload or any non-string entry can never reach name_of or the
    corpus builder."""
    mis_typed = tmp_path / "aircraft_names.json"
    mis_typed.write_text(
        '{"C172": "Cessna Skyhawk", "C700": null, "GL6T": ["nope"]}',
        encoding="utf-8",
    )
    monkeypatch.setattr(an, "_TABLE_PATH", mis_typed)
    an._table = None
    an._corpus = None
    assert an._load_table() == {"C172": "Cessna Skyhawk"}
    assert an.name_of("C172") == "Cessna Skyhawk"
    assert an.name_of("C700") == ""
    assert an.normalise_case("Cessna C172 SKYHAWK") == "Cessna C172 Skyhawk"


def test_corrupt_asset_degrades_to_empty(monkeypatch, tmp_path):
    bad = tmp_path / "aircraft_names.json"
    bad.write_text("not json", encoding="utf-8")
    monkeypatch.setattr(an, "_TABLE_PATH", bad)
    an._table = None
    assert an.name_of("C700") == ""
    # and the degraded state persists without re-reading the broken file
    assert an._load_table() == {}
