"""Tests for scenes/flight/custom_details.py - template parser and span builder."""

from unittest.mock import MagicMock

import pytest

from display.spans import Span
from scenes.flight.custom_details import (
    AVAILABLE_FIELDS,
    NOT_DEFINED_TEXT,
    SYMBOL_MAP,
    ElseToken,
    EndIfToken,
    FieldToken,
    IfToken,
    LiteralToken,
    SymbolToken,
    build_custom_spans,
    parse_template,
    validate_template,
)
from utilities.flight import Flight

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def make_flight(**kwargs) -> Flight:
    """Build a Flight with sensible defaults for testing."""
    defaults = dict(
        callsign="BAW123",
        icao_callsign="BAW123",
        airline_icao="BAW",
        plane="Boeing 787-9",
        registration="G-ZBKA",
        origin="EGLL",
        destination="KBOS",
        origin_name="London Heathrow",
        destination_name="Boston Logan Intl",
        origin_municipality="London",
        destination_municipality="Boston",
        origin_country="United Kingdom",
        destination_country="United States",
        altitude=38000,
        ground_speed=480,
        heading=270,
        vertical_speed=0,
    )
    defaults.update(kwargs)
    return Flight(**defaults)


def make_cfg(**kwargs):
    """Build a mock Config with sensible defaults."""
    cfg = MagicMock()
    cfg.height_unit = kwargs.get("height_unit", "ft")
    cfg.speed_unit = kwargs.get("speed_unit", "kts")
    cfg.number_separator = kwargs.get("number_separator", "none")
    cfg.details_correct_casing = kwargs.get("details_correct_casing", False)
    return cfg


# ---------------------------------------------------------------------------
# parse_template - tokenization
# ---------------------------------------------------------------------------


class TestParseTemplate:
    def test_empty_string(self):
        assert parse_template("") == []

    def test_pure_literal(self):
        tokens = parse_template("hello world")
        assert len(tokens) == 1
        assert isinstance(tokens[0], LiteralToken)
        assert tokens[0].text == "hello world"

    def test_single_field_tag(self):
        tokens = parse_template("{plane}")
        assert len(tokens) == 1
        assert isinstance(tokens[0], FieldToken)
        assert tokens[0].field == "plane"
        assert tokens[0].unit is None
        assert tokens[0].colour is None

    def test_field_with_unit(self):
        tokens = parse_template("{altitude:ft}")
        assert len(tokens) == 1
        assert isinstance(tokens[0], FieldToken)
        assert tokens[0].field == "altitude"
        assert tokens[0].unit == "ft"

    def test_field_with_colour(self):
        tokens = parse_template("{altitude:#FF8800}")
        assert len(tokens) == 1
        assert isinstance(tokens[0], FieldToken)
        assert tokens[0].field == "altitude"
        assert tokens[0].colour == "#FF8800"
        assert tokens[0].unit is None

    def test_field_with_unit_and_colour(self):
        tokens = parse_template("{altitude:ft:#FF8800}")
        assert len(tokens) == 1
        assert isinstance(tokens[0], FieldToken)
        assert tokens[0].field == "altitude"
        assert tokens[0].unit == "ft"
        assert tokens[0].colour == "#FF8800"

    def test_symbol_tag(self):
        tokens = parse_template("{symbol:altitude}")
        assert len(tokens) == 1
        assert isinstance(tokens[0], SymbolToken)
        assert tokens[0].name == "altitude"
        assert tokens[0].colour is None

    def test_symbol_with_colour(self):
        tokens = parse_template("{symbol:altitude:#FF0000}")
        assert len(tokens) == 1
        assert isinstance(tokens[0], SymbolToken)
        assert tokens[0].name == "altitude"
        assert tokens[0].colour == "#FF0000"

    def test_mixed_literal_and_tags(self):
        tokens = parse_template("{plane} | {origin} to {destination}")
        assert len(tokens) == 5
        assert isinstance(tokens[0], FieldToken)
        assert isinstance(tokens[1], LiteralToken)
        assert tokens[1].text == " | "
        assert isinstance(tokens[2], FieldToken)
        assert isinstance(tokens[3], LiteralToken)
        assert tokens[3].text == " to "
        assert isinstance(tokens[4], FieldToken)

    def test_unknown_field_becomes_literal(self):
        tokens = parse_template("{unknown_field}")
        assert len(tokens) == 1
        assert isinstance(tokens[0], LiteralToken)
        assert tokens[0].text == "{unknown_field}"

    def test_empty_tag_becomes_literal(self):
        tokens = parse_template("{}")
        assert len(tokens) == 1
        assert isinstance(tokens[0], LiteralToken)
        assert tokens[0].text == "{}"

    def test_unclosed_brace_treated_as_literal(self):
        # The regex only matches complete {…} pairs, so an unclosed brace
        # ends up as literal text.
        tokens = parse_template("hello {world")
        assert len(tokens) == 1
        assert isinstance(tokens[0], LiteralToken)
        assert tokens[0].text == "hello {world"

    def test_text_field_with_unit_becomes_literal(self):
        # Text fields don't accept units - should fall back to literal.
        tokens = parse_template("{plane:ft}")
        assert len(tokens) == 1
        assert isinstance(tokens[0], LiteralToken)

    def test_invalid_unit_for_telemetry_becomes_literal(self):
        tokens = parse_template("{altitude:knots}")
        assert len(tokens) == 1
        assert isinstance(tokens[0], LiteralToken)

    def test_invalid_colour_becomes_literal(self):
        tokens = parse_template("{altitude:#XYZ}")
        assert len(tokens) == 1
        assert isinstance(tokens[0], LiteralToken)

    def test_knots_alias(self):
        tokens = parse_template("{ground_speed:knots}")
        assert len(tokens) == 1
        assert isinstance(tokens[0], FieldToken)
        assert tokens[0].unit == "knots"

    def test_kph_alias(self):
        tokens = parse_template("{ground_speed:kph}")
        assert len(tokens) == 1
        assert isinstance(tokens[0], FieldToken)
        assert tokens[0].unit == "kph"

    def test_distance_field_tag(self):
        tokens = parse_template("{distance_to_home}")
        assert len(tokens) == 1
        assert isinstance(tokens[0], FieldToken)
        assert tokens[0].field == "distance_to_home"
        assert tokens[0].unit is None

    def test_distance_with_unit(self):
        tokens = parse_template("{distance_to_home:nm}")
        assert len(tokens) == 1
        assert isinstance(tokens[0], FieldToken)
        assert tokens[0].field == "distance_to_home"
        assert tokens[0].unit == "nm"

    def test_distance_yards_unit(self):
        tokens = parse_template("{distance_to_home:yards}")
        assert len(tokens) == 1
        assert isinstance(tokens[0], FieldToken)
        assert tokens[0].unit == "yards"

    def test_distance_metric_auto_unit(self):
        tokens = parse_template("{distance_to_home:metric_auto}")
        assert len(tokens) == 1
        assert isinstance(tokens[0], FieldToken)
        assert tokens[0].unit == "metric_auto"

    def test_distance_imperial_auto_unit(self):
        tokens = parse_template("{distance_to_home:imperial_auto}")
        assert len(tokens) == 1
        assert isinstance(tokens[0], FieldToken)
        assert tokens[0].unit == "imperial_auto"

    def test_auto_units_rejected_on_altitude(self):
        # The automatic ladder is a distance-only unit choice - the
        # reporter's own ticket rules out auto units on altitude
        tokens = parse_template("{altitude:metric_auto}")
        assert len(tokens) == 1
        assert isinstance(tokens[0], LiteralToken)

    def test_bearing_field_tag(self):
        tokens = parse_template("{bearing_from_home}")
        assert len(tokens) == 1
        assert isinstance(tokens[0], FieldToken)
        assert tokens[0].field == "bearing_from_home"
        assert tokens[0].unit is None

    def test_bearing_direction_tag(self):
        tokens = parse_template("{bearing_from_home_direction}")
        assert len(tokens) == 1
        assert isinstance(tokens[0], SymbolToken)
        assert tokens[0].name == "bearing_from_home_direction"
        assert tokens[0].colour is None

    def test_bearing_arrow_tag_with_colour(self):
        tokens = parse_template("{bearing_from_home_arrow:#00FF00}")
        assert len(tokens) == 1
        assert isinstance(tokens[0], SymbolToken)
        assert tokens[0].name == "bearing_from_home_arrow"
        assert tokens[0].colour == "#00FF00"

    def test_invalid_bearing_tag_colour_becomes_literal(self):
        tokens = parse_template("{bearing_from_home_arrow:#XYZ}")
        assert len(tokens) == 1
        assert isinstance(tokens[0], LiteralToken)


# ---------------------------------------------------------------------------
# build_custom_spans - span construction
# ---------------------------------------------------------------------------


class TestBuildCustomSpans:
    def test_empty_template_returns_warning(self):
        flight = make_flight()
        cfg = make_cfg()
        spans = build_custom_spans("", flight, cfg)
        assert len(spans) == 1
        assert spans[0].text == NOT_DEFINED_TEXT

    def test_whitespace_only_template_returns_warning(self):
        flight = make_flight()
        cfg = make_cfg()
        spans = build_custom_spans("   ", flight, cfg)
        assert len(spans) == 1
        assert spans[0].text == NOT_DEFINED_TEXT

    def test_returns_list_of_spans(self):
        flight = make_flight()
        cfg = make_cfg()
        spans = build_custom_spans("{plane}", flight, cfg)
        assert isinstance(spans, list)
        assert all(isinstance(s, Span) for s in spans)

    def test_text_field_span(self):
        flight = make_flight()
        cfg = make_cfg()
        spans = build_custom_spans("{plane}", flight, cfg)
        assert len(spans) == 1
        assert spans[0].text == "BOEING 787-9"  # uppercased like model_spans

    def test_text_field_span_mixed_case(self):
        flight = make_flight()
        cfg = make_cfg(details_correct_casing=True)
        spans = build_custom_spans("{plane}", flight, cfg)
        assert len(spans) == 1
        # No type designator: the supplied spelling passes through.
        assert spans[0].text == "Boeing 787-9"

    def test_text_and_symbols_use_the_small_fonts(self):
        """Text draws in fonts.small; telemetry and symbols in small_symbols."""
        from setup import fonts

        flight = make_flight()
        spans = build_custom_spans(
            "{plane} {symbol:speed} {ground_speed}", flight, make_cfg()
        )
        text = [s for s in spans if s.font is fonts.small]
        symbols = [s for s in spans if s.font is fonts.small_symbols]
        # The plane name and the literal separators carry the small font.
        assert any(s.text == "BOEING 787-9" for s in text)
        # The symbol glyph and the number carry the small-symbol font.
        assert any(s.text == "~" for s in symbols)
        assert any(s.text.isdigit() for s in symbols)
        # Every span comes from the 5x8 pair - the letters are identical
        # across it, so the whole bar renders at one text size.
        assert all(s.font in (fonts.small, fonts.small_symbols) for s in spans)

    def test_correct_casing_leaves_fonts_alone(self):
        """Correct casing changes the spelling only, never the fonts."""
        from setup import fonts

        flight = make_flight()
        template = "{plane} {symbol:speed} {ground_speed}"
        upper = build_custom_spans(template, flight, make_cfg())
        mixed = build_custom_spans(
            template, flight, make_cfg(details_correct_casing=True)
        )
        assert [s.font for s in upper] == [s.font for s in mixed]
        assert all(s.font in (fonts.small, fonts.small_symbols) for s in upper)

    def test_correct_casing_recases_plane_from_the_type_table(self):
        """The model name re-cases against the table; its wording stays."""
        # Matches this module's fixture model, upper-cased like a tar1090 desc.
        flight = make_flight(plane="BOEING 787-9 DREAMLINER", icao_type="B789")
        cfg = make_cfg(details_correct_casing=True)
        spans = build_custom_spans("{plane}", flight, cfg)
        assert spans[0].text == "Boeing 787-9 Dreamliner"

    def test_other_text_fields_ignore_correct_casing(self):
        """The setting only changes how the plane model renders."""
        flight = make_flight(origin_country="United Kingdom")
        cfg_mixed = make_cfg(details_correct_casing=True)
        spans = build_custom_spans("{origin_country}", flight, cfg_mixed)
        assert spans[0].text == "United Kingdom"
        cfg_upper = make_cfg(details_correct_casing=False)
        spans = build_custom_spans("{origin_country}", flight, cfg_upper)
        assert spans[0].text == "United Kingdom"

    def test_callsign_span(self):
        flight = make_flight()
        cfg = make_cfg()
        spans = build_custom_spans("{callsign}", flight, cfg)
        assert len(spans) == 1
        assert spans[0].text == "BAW123"

    def test_registration_span(self):
        flight = make_flight()
        cfg = make_cfg()
        spans = build_custom_spans("{registration}", flight, cfg)
        assert len(spans) == 1
        assert spans[0].text == "G-ZBKA"

    def test_icao_type_span(self):
        flight = make_flight(icao_type="A20N")
        cfg = make_cfg()
        spans = build_custom_spans("{icao_type}", flight, cfg)
        assert len(spans) == 1
        assert spans[0].text == "A20N"

    def test_icao_type_omitted_when_unknown(self):
        """The {reg} - {icao_type} pattern degrades to just the reg."""
        flight = make_flight(icao_type="")
        cfg = make_cfg()
        spans = build_custom_spans("{registration} - {icao_type}", flight, cfg)
        texts = [s.text for s in spans if s.text]
        # The empty field is dropped; template literals render as usual.
        assert texts == ["G-ZBKA", " - "]

    def test_squawk_span(self):
        flight = make_flight(squawk="7700")
        cfg = make_cfg()
        spans = build_custom_spans("{squawk}", flight, cfg)
        assert len(spans) == 1
        assert spans[0].text == "7700"

    def test_origin_destination_spans(self):
        flight = make_flight()
        cfg = make_cfg()
        spans = build_custom_spans("{origin} to {destination}", flight, cfg)
        texts = [s.text for s in spans if s.text]
        assert "EGLL" in texts
        assert " to " in texts
        assert "KBOS" in texts

    def test_altitude_default_unit_ft(self):
        flight = make_flight(altitude=38000)
        cfg = make_cfg(height_unit="ft")
        spans = build_custom_spans("{altitude}", flight, cfg)
        texts = [s.text for s in spans]
        assert "38000" in texts
        assert "ft" in texts

    def test_altitude_unit_m(self):
        flight = make_flight(altitude=38000)
        cfg = make_cfg(height_unit="m")
        spans = build_custom_spans("{altitude}", flight, cfg)
        texts = [s.text for s in spans]
        # 38000 ft * 0.3048 = 11582 m
        assert "11582" in texts
        assert "m" in texts

    def test_altitude_explicit_unit_ft(self):
        flight = make_flight(altitude=38000)
        cfg = make_cfg(height_unit="m")  # config says m, but tag overrides
        spans = build_custom_spans("{altitude:ft}", flight, cfg)
        texts = [s.text for s in spans]
        assert "38000" in texts
        assert "ft" in texts

    def test_altitude_explicit_unit_m(self):
        flight = make_flight(altitude=38000)
        cfg = make_cfg(height_unit="ft")  # config says ft, but tag overrides
        spans = build_custom_spans("{altitude:m}", flight, cfg)
        texts = [s.text for s in spans]
        assert "11582" in texts
        assert "m" in texts

    def test_ground_speed_default_unit_kts(self):
        flight = make_flight(ground_speed=480)
        cfg = make_cfg(speed_unit="kts")
        spans = build_custom_spans("{ground_speed}", flight, cfg)
        texts = [s.text for s in spans]
        assert "480" in texts
        assert "kts" in texts

    def test_ground_speed_kmh(self):
        flight = make_flight(ground_speed=480)
        cfg = make_cfg(speed_unit="kmh")
        spans = build_custom_spans("{ground_speed}", flight, cfg)
        texts = [s.text for s in spans]
        # 480 kts * 1.852 = 888.96 -> int = 888 kmh
        assert "888" in texts
        assert "kmh" in texts

    def test_ground_speed_mph(self):
        flight = make_flight(ground_speed=480)
        cfg = make_cfg(speed_unit="mph")
        spans = build_custom_spans("{ground_speed}", flight, cfg)
        texts = [s.text for s in spans]
        # 480 kts * 1.15078 = 552 mph
        assert "552" in texts
        assert "mph" in texts

    def test_ground_speed_knots_alias(self):
        flight = make_flight(ground_speed=480)
        cfg = make_cfg(speed_unit="kmh")
        spans = build_custom_spans("{ground_speed:knots}", flight, cfg)
        texts = [s.text for s in spans]
        assert "480" in texts
        assert "kts" in texts  # normalised to "kts"

    def test_ground_speed_kph_alias(self):
        flight = make_flight(ground_speed=480)
        cfg = make_cfg(speed_unit="kts")
        spans = build_custom_spans("{ground_speed:kph}", flight, cfg)
        texts = [s.text for s in spans]
        # 480 kts * 1.852 = 888.96 -> int = 888 kmh
        assert "888" in texts
        assert "kmh" in texts  # normalised to "kmh"

    def test_heading_no_unit(self):
        flight = make_flight(heading=270)
        cfg = make_cfg()
        spans = build_custom_spans("{heading}", flight, cfg)
        assert len(spans) == 1
        assert spans[0].text == "270"

    def test_vertical_speed_fpm(self):
        flight = make_flight(vertical_speed=500)
        cfg = make_cfg()
        spans = build_custom_spans("{vertical_speed:fpm}", flight, cfg)
        texts = [s.text for s in spans]
        assert "500" in texts
        assert "fpm" in texts

    def test_vertical_speed_ms(self):
        flight = make_flight(vertical_speed=500)
        cfg = make_cfg()
        spans = build_custom_spans("{vertical_speed:ms}", flight, cfg)
        texts = [s.text for s in spans]
        # 500 fpm * 0.00508 = 2.54 -> int = 2
        assert "2" in texts
        assert "ms" in texts

    def test_distance_follows_height_unit_ft(self):
        # Bare tag follows the Height and Distance preference - feet -> ft
        flight = make_flight(distance_to_home=12.5)
        cfg = make_cfg(height_unit="ft")
        spans = build_custom_spans("{distance_to_home}", flight, cfg)
        texts = [s.text for s in spans]
        # 12.5 km * 3280.84 = 41010.5 -> 41011 ft (rounded)
        assert "41011" in texts
        assert "ft" in texts

    def test_distance_follows_height_unit_m(self):
        # Bare tag follows the Height and Distance preference - metres keeps km
        flight = make_flight(distance_to_home=12.5)
        cfg = make_cfg(height_unit="m")
        spans = build_custom_spans("{distance_to_home}", flight, cfg)
        texts = [s.text for s in spans]
        # 12.5 km rounds half-up to 13
        assert "13" in texts
        assert "km" in texts

    def test_distance_m(self):
        flight = make_flight(distance_to_home=12.5)
        cfg = make_cfg()
        spans = build_custom_spans("{distance_to_home:m}", flight, cfg)
        texts = [s.text for s in spans]
        # 12.5 km * 1000 = 12500 m
        assert "12500" in texts
        assert "m" in texts

    def test_distance_ft(self):
        flight = make_flight(distance_to_home=12.5)
        cfg = make_cfg()
        spans = build_custom_spans("{distance_to_home:ft}", flight, cfg)
        texts = [s.text for s in spans]
        # 12.5 km * 3280.84 = 41010.5 -> 41011 ft (rounded)
        assert "41011" in texts
        assert "ft" in texts

    def test_distance_miles(self):
        flight = make_flight(distance_to_home=12.5)
        cfg = make_cfg()
        spans = build_custom_spans("{distance_to_home:miles}", flight, cfg)
        texts = [s.text for s in spans]
        # 12.5 km * 0.621371 = 7.77 -> "7.8" (rounded to the nearest 0.1)
        assert "7.8" in texts
        assert "mi" in texts

    def test_distance_mi_alias(self):
        flight = make_flight(distance_to_home=12.5)
        cfg = make_cfg()
        spans = build_custom_spans("{distance_to_home:mi}", flight, cfg)
        texts = [s.text for s in spans]
        assert "7.8" in texts
        assert "mi" in texts

    def test_distance_nm(self):
        flight = make_flight(distance_to_home=12.5)
        cfg = make_cfg()
        spans = build_custom_spans("{distance_to_home:nm}", flight, cfg)
        texts = [s.text for s in spans]
        # 12.5 km * 0.539957 = 6.75 -> "6.7" (rounded to the nearest 0.1)
        assert "6.7" in texts
        assert "nm" in texts

    def test_distance_knots_alias(self):
        # "knots" is accepted as a nautical-mile alias, suffix normalised to nm
        flight = make_flight(distance_to_home=12.5)
        cfg = make_cfg()
        spans = build_custom_spans("{distance_to_home:knots}", flight, cfg)
        texts = [s.text for s in spans]
        assert "6.7" in texts
        assert "nm" in texts

    def test_distance_knts_alias(self):
        flight = make_flight(distance_to_home=12.5)
        cfg = make_cfg()
        spans = build_custom_spans("{distance_to_home:knts}", flight, cfg)
        texts = [s.text for s in spans]
        assert "6.7" in texts
        assert "nm" in texts

    def test_distance_yards(self):
        # 12.5 km * 3280.84 / 3 = 13670.2 -> 13670 yd (whole, past 10)
        flight = make_flight(distance_to_home=12.5)
        cfg = make_cfg()
        spans = build_custom_spans("{distance_to_home:yards}", flight, cfg)
        texts = [s.text for s in spans]
        assert "13670" in texts
        assert "yd" in texts

    def test_distance_yd_alias(self):
        flight = make_flight(distance_to_home=12.5)
        cfg = make_cfg()
        spans = build_custom_spans("{distance_to_home:yd}", flight, cfg)
        texts = [s.text for s in spans]
        assert "13670" in texts
        assert "yd" in texts

    def test_distance_metric_auto_stays_metres(self):
        # Below the 1,000-metre cutoff the metres reading stands
        flight = make_flight(distance_to_home=0.9)
        cfg = make_cfg()
        spans = build_custom_spans("{distance_to_home:metric_auto}", flight, cfg)
        texts = [s.text for s in spans]
        assert "900" in texts
        assert "m" in texts

    def test_distance_metric_auto_cutoff_boundary_stays_metres(self):
        # "Exceeds 1,000" is strict - exactly 1,000 m does not convert
        flight = make_flight(distance_to_home=1.0)
        cfg = make_cfg()
        spans = build_custom_spans("{distance_to_home:metric_auto}", flight, cfg)
        texts = [s.text for s in spans]
        assert "1000" in texts
        assert "m" in texts

    def test_distance_metric_auto_steps_to_km(self):
        # The reporter's metric example (issue #177): 1,300 m exceeds the
        # cutoff, so the distance shows as kilometres - the sub-2 fine
        # band keeps two decimals
        flight = make_flight(distance_to_home=1.3)
        cfg = make_cfg()
        spans = build_custom_spans("{distance_to_home:metric_auto}", flight, cfg)
        texts = [s.text for s in spans]
        assert "1.30" in texts
        assert "km" in texts

    def test_distance_metric_auto_separator(self):
        # Whole-kilometre readings still gain the thousands separator
        flight = make_flight(distance_to_home=2000)
        cfg = make_cfg(number_separator="comma")
        spans = build_custom_spans("{distance_to_home:metric_auto}", flight, cfg)
        texts = [s.text for s in spans]
        assert "2,000" in texts
        assert "km" in texts

    def test_distance_imperial_auto_feet(self):
        # Reporter's example (issue #177): 760 ft sits inside the cutoff
        flight = make_flight(distance_to_home=760 / 3280.84)
        cfg = make_cfg()
        spans = build_custom_spans("{distance_to_home:imperial_auto}", flight, cfg)
        texts = [s.text for s in spans]
        assert "760" in texts
        assert "ft" in texts

    def test_distance_imperial_auto_yards(self):
        # Reporter's example: 2,640 ft exceeds 1,000 -> 880 yards
        flight = make_flight(distance_to_home=2640 / 3280.84)
        cfg = make_cfg()
        spans = build_custom_spans("{distance_to_home:imperial_auto}", flight, cfg)
        texts = [s.text for s in spans]
        assert "880" in texts
        assert "yd" in texts

    def test_distance_imperial_auto_yards_from_feet(self):
        # 2,700 ft -> 900 yd: inside the cutoff the yards reading stands
        flight = make_flight(distance_to_home=2700 / 3280.84)
        cfg = make_cfg()
        spans = build_custom_spans("{distance_to_home:imperial_auto}", flight, cfg)
        texts = [s.text for s in spans]
        assert "900" in texts
        assert "yd" in texts

    def test_distance_imperial_auto_miles(self):
        # Reporter's example: 6,336 ft -> 2,112 yd -> 1.2 mi; the sub-2
        # fine band keeps two decimals
        flight = make_flight(distance_to_home=6336 / 3280.84)
        cfg = make_cfg()
        spans = build_custom_spans("{distance_to_home:imperial_auto}", flight, cfg)
        texts = [s.text for s in spans]
        assert "1.20" in texts
        assert "mi" in texts

    def test_distance_imperial_auto_medium_band_miles(self):
        # 20,000 ft is 3.79 mi, a 2-10 mile reading that the automatic
        # ladder lands whole-and-a-tenth like any explicit unit does
        flight = make_flight(distance_to_home=20000 / 3280.84)
        cfg = make_cfg()
        spans = build_custom_spans("{distance_to_home:imperial_auto}", flight, cfg)
        texts = [s.text for s in spans]
        assert "3.8" in texts
        assert "mi" in texts

    def test_distance_3d_miles(self):
        # The 3-D companion field rides the same conversion pipeline:
        # 12.5 km * 0.621371 = 7.77 -> "7.8" (rounded to the nearest 0.1)
        flight = make_flight(distance_to_home_3d=12.5)
        cfg = make_cfg()
        spans = build_custom_spans("{distance_to_home_3d:miles}", flight, cfg)
        texts = [s.text for s in spans]
        assert "7.8" in texts
        assert "mi" in texts

    def test_distance_3d_follows_height_unit_m(self):
        # Bare {distance_to_home_3d} follows the Height and Distance
        # preference exactly like {distance_to_home}: metres keeps km.
        flight = make_flight(distance_to_home_3d=12.5)
        cfg = make_cfg(height_unit="m")
        spans = build_custom_spans("{distance_to_home_3d}", flight, cfg)
        texts = [s.text for s in spans]
        assert "13" in texts
        assert "km" in texts

    def test_distance_3d_imperial_auto(self):
        # The 3-D companion field rides the same automatic pipeline:
        # 2,640 ft -> 880 yd (the reporter's issue #177 example)
        flight = make_flight(distance_to_home_3d=2640 / 3280.84)
        cfg = make_cfg()
        spans = build_custom_spans("{distance_to_home_3d:imperial_auto}", flight, cfg)
        texts = [s.text for s in spans]
        assert "880" in texts
        assert "yd" in texts

    def test_distance_sub_two_renders_two_decimals(self):
        # Close aircraft render to the nearest 0.05 with two decimals:
        # 1.5 km is 0.932 mi -> "0.95", not a truncating "0"
        flight = make_flight(distance_to_home=1.5)
        cfg = make_cfg()
        spans = build_custom_spans("{distance_to_home:miles}", flight, cfg)
        texts = [s.text for s in spans]
        assert "0.95" in texts
        assert "mi" in texts

    def test_distance_sub_two_nm(self):
        # Same rule for nautical miles: 1.5 km = 0.81 nm -> "0.80"
        flight = make_flight(distance_to_home=1.5)
        cfg = make_cfg()
        spans = build_custom_spans("{distance_to_home:nm}", flight, cfg)
        texts = [s.text for s in spans]
        assert "0.80" in texts
        assert "nm" in texts

    def test_distance_sub_two_keeps_trailing_zeros(self):
        # No trailing-zero trimming: 0.48 km renders "0.50", not "0.5"
        flight = make_flight(distance_to_home=0.48)
        cfg = make_cfg()
        spans = build_custom_spans("{distance_to_home:km}", flight, cfg)
        texts = [s.text for s in spans]
        assert "0.50" in texts
        assert "km" in texts

    def test_distance_metres_stay_whole(self):
        # Metre values sit well past the sub-2 band, so they stay whole
        flight = make_flight(distance_to_home=0.48)
        cfg = make_cfg()
        spans = build_custom_spans("{distance_to_home:m}", flight, cfg)
        texts = [s.text for s in spans]
        assert "480" in texts
        assert "m" in texts

    def test_distance_band_boundary_rounds_across_two(self):
        # The band is chosen before rounding: 1.98 km (< 2) rounds past the
        # boundary but keeps the two-decimal form
        flight = make_flight(distance_to_home=1.98)
        cfg = make_cfg()
        spans = build_custom_spans("{distance_to_home:km}", flight, cfg)
        texts = [s.text for s in spans]
        assert "2.00" in texts
        assert "km" in texts

    def test_distance_two_to_ten_renders_one_decimal(self):
        # From 2 up to 10 the value rounds to the nearest 0.1: 2.5 km
        # renders "2.5" instead of the plateauing "3"
        flight = make_flight(distance_to_home=2.5)
        cfg = make_cfg()
        spans = build_custom_spans("{distance_to_home:km}", flight, cfg)
        texts = [s.text for s in spans]
        assert "2.5" in texts
        assert "km" in texts

    def test_distance_two_to_ten_miles(self):
        # 3.5 km is 2.17 mi -> "2.2": a receding aircraft climbs
        # 2.0, 2.1, 2.2 ... instead of sitting on "2" then jumping to "3"
        flight = make_flight(distance_to_home=3.5)
        cfg = make_cfg()
        spans = build_custom_spans("{distance_to_home:miles}", flight, cfg)
        texts = [s.text for s in spans]
        assert "2.2" in texts
        assert "mi" in texts

    def test_distance_two_boundary_lands_in_medium_band(self):
        # The band is chosen before rounding: a value of exactly 2.0 is
        # the medium band's lower edge, so it keeps one decimal
        flight = make_flight(distance_to_home=2.0)
        cfg = make_cfg()
        spans = build_custom_spans("{distance_to_home:km}", flight, cfg)
        texts = [s.text for s in spans]
        assert "2.0" in texts
        assert "km" in texts

    def test_distance_ten_and_above_render_whole(self):
        # From 10 the value rounds half-up to a whole number
        flight = make_flight(distance_to_home=12.5)
        cfg = make_cfg()
        spans = build_custom_spans("{distance_to_home:km}", flight, cfg)
        texts = [s.text for s in spans]
        assert "13" in texts
        assert "km" in texts

    def test_distance_ten_boundary_lands_whole(self):
        # 9.98 km is still inside the medium band and rounds past the
        # boundary, keeping the one-decimal form
        flight = make_flight(distance_to_home=9.98)
        cfg = make_cfg()
        spans = build_custom_spans("{distance_to_home:km}", flight, cfg)
        texts = [s.text for s in spans]
        assert "10.0" in texts
        assert "km" in texts

    def test_distance_whole_values_gain_separator(self):
        # Thousands separators still apply to whole-number distances
        flight = make_flight(distance_to_home=1234.5)
        cfg = make_cfg(number_separator="comma")
        spans = build_custom_spans("{distance_to_home:km}", flight, cfg)
        texts = [s.text for s in spans]
        # 1234.5 km rounds half-up to 1235
        assert "1,235" in texts
        assert "km" in texts

    def test_distance_fractional_bypasses_separator(self):
        # Fractional values arrive pre-formatted; the separator step must
        # pass them through unharmed
        flight = make_flight(distance_to_home=1.2345)
        cfg = make_cfg(number_separator="comma")
        spans = build_custom_spans("{distance_to_home:km}", flight, cfg)
        texts = [s.text for s in spans]
        assert "1.25" in texts
        assert "km" in texts

    def test_distance_zero_renders_zero(self):
        # 0 = unknown, but renders like the other telemetry fields do - the
        # sub-2 band keeps its two decimals, so zero renders as "0.00"
        flight = make_flight(distance_to_home=0)
        cfg = make_cfg(height_unit="m")  # metres preference maps to km
        spans = build_custom_spans("{distance_to_home}", flight, cfg)
        texts = [s.text for s in spans]
        assert "0.00" in texts
        assert "km" in texts

    def test_distance_custom_colour(self):
        flight = make_flight(distance_to_home=12.5)
        cfg = make_cfg()
        spans = build_custom_spans("{distance_to_home:km:#FF8800}", flight, cfg)
        from display.rgbpanel import Colour

        for s in spans:
            if s.text.isdigit() or s.text == "km":
                assert s.colour == Colour(255, 136, 0)

    def test_bearing_degrees_span(self):
        # Like heading: a bare number, no unit suffix
        flight = make_flight(bearing_from_home=233.7)
        cfg = make_cfg()
        spans = build_custom_spans("{bearing_from_home}", flight, cfg)
        assert len(spans) == 1
        assert spans[0].text == "233"

    def test_bearing_zero_is_due_north(self):
        # 0 is a real bearing - it must render, not read as "no data"
        flight = make_flight(bearing_from_home=0.0)
        cfg = make_cfg()
        spans = build_custom_spans("{bearing_from_home}", flight, cfg)
        assert len(spans) == 1
        assert spans[0].text == "0"

    def test_bearing_unknown_omitted(self):
        # None = no usable position - the field vanishes while the rest of
        # the template still renders.
        flight = make_flight(bearing_from_home=None)
        cfg = make_cfg()
        spans = build_custom_spans("{bearing_from_home}{symbol:degree}", flight, cfg)
        assert [s.text for s in spans] == ["*"]

    def test_symbol_span(self):
        flight = make_flight()
        cfg = make_cfg()
        spans = build_custom_spans("{symbol:altitude}", flight, cfg)
        assert len(spans) == 1
        assert spans[0].text == "^"

    def test_symbol_speed(self):
        spans = build_custom_spans("{symbol:speed}", make_flight(), make_cfg())
        assert spans[0].text == "~"

    def test_symbol_heading(self):
        spans = build_custom_spans("{symbol:heading}", make_flight(), make_cfg())
        assert spans[0].text == "}"

    def test_symbol_degree(self):
        spans = build_custom_spans("{symbol:degree}", make_flight(), make_cfg())
        assert spans[0].text == "*"

    def test_symbol_origin_arrow(self):
        spans = build_custom_spans("{symbol:origin_arrow}", make_flight(), make_cfg())
        assert spans[0].text == ">"

    def test_symbol_dest_arrow(self):
        spans = build_custom_spans("{symbol:dest_arrow}", make_flight(), make_cfg())
        assert spans[0].text == "<"

    def test_full_telemetry_template(self):
        flight = make_flight(altitude=38000, ground_speed=480, heading=270)
        cfg = make_cfg(height_unit="ft", speed_unit="kts")
        template = (
            "{symbol:altitude} {altitude} {symbol:speed} {ground_speed} "
            "{symbol:heading} {heading}{symbol:degree}"
        )
        spans = build_custom_spans(template, flight, cfg)
        texts = [s.text for s in spans]
        assert "^" in texts
        assert "38000" in texts
        assert "ft" in texts
        assert "~" in texts
        assert "480" in texts
        assert "kts" in texts
        assert "}" in texts
        assert "270" in texts
        assert "*" in texts

    def test_literal_text_preserved(self):
        spans = build_custom_spans(
            "{origin} -> {destination}", make_flight(), make_cfg()
        )
        texts = [s.text for s in spans]
        assert " -> " in texts

    def test_empty_field_value_skipped(self):
        flight = make_flight(plane="")
        cfg = make_cfg()
        spans = build_custom_spans("{plane}", flight, cfg)
        # Empty plane -> all spans empty -> warning
        assert len(spans) == 1
        assert spans[0].text == NOT_DEFINED_TEXT

    def test_mixed_empty_and_nonempty_fields(self):
        flight = make_flight(plane="", callsign="BAW123")
        cfg = make_cfg()
        spans = build_custom_spans("{plane} {callsign}", flight, cfg)
        texts = [s.text for s in spans if s.text]
        # plane is empty (skipped), space literal, callsign present
        assert "BAW123" in texts

    def test_empty_squawk_dropped(self):
        """Non-transponding aircraft show the squawk placeholder."""
        flight = make_flight(callsign="BAW123", squawk="")
        cfg = make_cfg()
        spans = build_custom_spans("{callsign} | {squawk}", flight, cfg)
        texts = [s.text for s in spans if s.text]
        assert texts == ["BAW123", " | ", "----"]

    def test_empty_field_without_placeholder_dropped(self):
        """Empty text fields without a placeholder are still omitted."""
        flight = make_flight(callsign="BAW123", registration="")
        cfg = make_cfg()
        spans = build_custom_spans("{callsign} | {registration}", flight, cfg)
        texts = [s.text for s in spans if s.text]
        assert texts == ["BAW123", " | "]

    def test_squawk_placeholder_colour(self):
        flight = make_flight(squawk="")
        cfg = make_cfg()
        spans = build_custom_spans("{squawk:#FF0000}", flight, cfg)
        from display.rgbpanel import Colour

        assert spans[0].colour == Colour(255, 0, 0)
        assert spans[0].text == "----"

    def test_custom_colour_applied(self):
        flight = make_flight()
        cfg = make_cfg()
        spans = build_custom_spans("{altitude:#FF8800}", flight, cfg)
        # The value span should have the custom colour
        from display.rgbpanel import Colour

        value_span = [s for s in spans if s.text.isdigit()][0]
        assert value_span.colour == Colour(255, 136, 0)

    def test_custom_colour_on_symbol(self):
        flight = make_flight()
        cfg = make_cfg()
        spans = build_custom_spans("{symbol:altitude:#00FF00}", flight, cfg)
        from display.rgbpanel import Colour

        assert spans[0].colour == Colour(0, 255, 0)

    def test_custom_colour_on_text_field(self):
        flight = make_flight()
        cfg = make_cfg()
        spans = build_custom_spans("{callsign:#0000FF}", flight, cfg)
        from display.rgbpanel import Colour

        assert spans[0].colour == Colour(0, 0, 255)

    def test_squawk_custom_colour(self):
        flight = make_flight(squawk="7700")
        cfg = make_cfg()
        spans = build_custom_spans("{squawk:#FF0000}", flight, cfg)
        from display.rgbpanel import Colour

        assert spans[0].colour == Colour(255, 0, 0)
        assert spans[0].text == "7700"

    def test_custom_colour_with_unit(self):
        flight = make_flight(altitude=38000)
        cfg = make_cfg(height_unit="ft")
        spans = build_custom_spans("{altitude:ft:#FF8800}", flight, cfg)
        from display.rgbpanel import Colour

        # Both value and unit spans should have the custom colour
        for s in spans:
            if s.text.isdigit() or s.text == "ft":
                assert s.colour == Colour(255, 136, 0)


# ---------------------------------------------------------------------------
# Number separator formatting
# ---------------------------------------------------------------------------


class TestNumberSeparator:
    def test_none_separator(self):
        flight = make_flight(altitude=38000)
        cfg = make_cfg(height_unit="ft", number_separator="none")
        spans = build_custom_spans("{altitude}", flight, cfg)
        texts = [s.text for s in spans]
        assert "38000" in texts

    def test_comma_separator(self):
        flight = make_flight(altitude=38000)
        cfg = make_cfg(height_unit="ft", number_separator="comma")
        spans = build_custom_spans("{altitude}", flight, cfg)
        texts = [s.text for s in spans]
        assert "38,000" in texts

    def test_period_separator(self):
        flight = make_flight(altitude=38000)
        cfg = make_cfg(height_unit="ft", number_separator="period")
        spans = build_custom_spans("{altitude}", flight, cfg)
        texts = [s.text for s in spans]
        assert "38.000" in texts

    def test_comma_separator_speed(self):
        flight = make_flight(ground_speed=1200)
        cfg = make_cfg(speed_unit="kts", number_separator="comma")
        spans = build_custom_spans("{ground_speed}", flight, cfg)
        texts = [s.text for s in spans]
        assert "1,200" in texts

    def test_separator_applies_to_heading(self):
        flight = make_flight(heading=270)
        cfg = make_cfg(number_separator="comma")
        spans = build_custom_spans("{heading}", flight, cfg)
        texts = [s.text for s in spans]
        # 270 is below 1000 so no separator visible, but should still work
        assert "270" in texts


# ---------------------------------------------------------------------------
# validate_template
# ---------------------------------------------------------------------------


class TestValidateTemplate:
    def test_empty_template_valid(self):
        assert validate_template("") == []

    def test_whitespace_only_valid(self):
        assert validate_template("   ") == []

    def test_valid_simple_field(self):
        assert validate_template("{plane}") == []

    def test_valid_field_with_unit(self):
        assert validate_template("{altitude:ft}") == []

    def test_valid_field_with_colour(self):
        assert validate_template("{altitude:#FF8800}") == []

    def test_valid_field_with_unit_and_colour(self):
        assert validate_template("{altitude:ft:#FF8800}") == []

    def test_valid_symbol(self):
        assert validate_template("{symbol:altitude}") == []

    def test_valid_symbol_with_colour(self):
        assert validate_template("{symbol:altitude:#FF0000}") == []

    def test_valid_mixed(self):
        template = "{plane} | {symbol:altitude} {altitude:ft} {callsign:#00FF00}"
        assert validate_template(template) == []

    def test_unknown_field(self):
        errors = validate_template("{unknown_field}")
        assert len(errors) == 1
        assert "unknown_field" in errors[0]

    def test_unknown_symbol(self):
        errors = validate_template("{symbol:unknown}")
        assert len(errors) == 1
        assert "unknown" in errors[0]

    def test_invalid_unit_for_altitude(self):
        errors = validate_template("{altitude:knots}")
        assert len(errors) == 1
        assert "knots" in errors[0]
        assert "altitude" in errors[0]

    def test_unit_on_text_field(self):
        errors = validate_template("{plane:ft}")
        assert len(errors) == 1
        assert "plane" in errors[0]

    def test_invalid_colour_format(self):
        errors = validate_template("{altitude:#XYZ}")
        assert len(errors) == 1
        assert "#XYZ" in errors[0]

    def test_invalid_colour_too_short(self):
        errors = validate_template("{altitude:#FF}")
        assert len(errors) == 1

    def test_empty_tag_error(self):
        errors = validate_template("{}")
        assert len(errors) == 1
        assert "Empty tag" in errors[0]

    def test_unclosed_brace_error(self):
        errors = validate_template("hello {world")
        assert len(errors) == 1
        assert "Mismatched braces" in errors[0]

    def test_multiple_errors(self):
        errors = validate_template("{bad_field} {altitude:knots} {}")
        assert len(errors) == 3

    def test_all_fields_valid(self):
        # Every field in AVAILABLE_FIELDS should validate without a unit.
        for field in sorted(AVAILABLE_FIELDS):
            assert validate_template("{{" + field + "}}") == []

    def test_all_symbols_valid(self):
        for name in sorted(SYMBOL_MAP):
            if name == "heading_arrow":
                # heading_arrow uses {heading_arrow} not {symbol:heading_arrow}
                assert validate_template("{heading_arrow}") == []
            else:
                assert validate_template("{symbol:" + name + "}") == []

    def test_all_telemetry_units_valid(self):
        from scenes.flight.custom_details import TELEMETRY_FIELDS

        for field, (units, _, _) in TELEMETRY_FIELDS.items():
            for unit in units:
                assert validate_template("{" + field + ":" + unit + "}") == []

    def test_valid_distance_units(self):
        for unit in (
            "km",
            "m",
            "ft",
            "yards",
            "yd",
            "miles",
            "mi",
            "nm",
            "knots",
            "knts",
            "imperial_auto",
            "metric_auto",
        ):
            assert validate_template("{distance_to_home:" + unit + "}") == []

    def test_invalid_distance_unit(self):
        # "kts" is a speed unit, not a distance one
        errors = validate_template("{distance_to_home:kts}")
        assert len(errors) == 1
        assert "kts" in errors[0]
        assert "distance_to_home" in errors[0]

    def test_auto_units_rejected_on_other_fields(self):
        # The automatic ladders only exist for the distance fields
        errors = validate_template("{altitude:imperial_auto}")
        assert len(errors) == 1
        assert "imperial_auto" in errors[0]
        assert "altitude" in errors[0]

    def test_distance_auto_unit_with_colour(self):
        template = "{distance_to_home:metric_auto:#FF8800}"
        assert validate_template(template) == []


# ---------------------------------------------------------------------------
# heading_arrow - dynamic directional symbol
# ---------------------------------------------------------------------------


class TestHeadingArrow:
    """Verify {heading_arrow} selects the correct glyph for each heading."""

    def test_north_0(self):
        spans = build_custom_spans(
            "{heading_arrow}", make_flight(heading=0), make_cfg()
        )
        assert len(spans) == 1
        assert spans[0].text == chr(129)  # N

    def test_north_360(self):
        spans = build_custom_spans(
            "{heading_arrow}", make_flight(heading=360), make_cfg()
        )
        assert spans[0].text == chr(129)  # N

    def test_northeast_45(self):
        spans = build_custom_spans(
            "{heading_arrow}", make_flight(heading=45), make_cfg()
        )
        assert spans[0].text == chr(130)  # NE

    def test_east_90(self):
        spans = build_custom_spans(
            "{heading_arrow}", make_flight(heading=90), make_cfg()
        )
        assert spans[0].text == chr(131)  # E

    def test_southeast_135(self):
        spans = build_custom_spans(
            "{heading_arrow}", make_flight(heading=135), make_cfg()
        )
        assert spans[0].text == chr(132)  # SE

    def test_south_180(self):
        spans = build_custom_spans(
            "{heading_arrow}", make_flight(heading=180), make_cfg()
        )
        assert spans[0].text == chr(133)  # S

    def test_southwest_225(self):
        spans = build_custom_spans(
            "{heading_arrow}", make_flight(heading=225), make_cfg()
        )
        assert spans[0].text == chr(134)  # SW

    def test_west_270(self):
        spans = build_custom_spans(
            "{heading_arrow}", make_flight(heading=270), make_cfg()
        )
        assert spans[0].text == chr(135)  # W

    def test_northwest_315(self):
        spans = build_custom_spans(
            "{heading_arrow}", make_flight(heading=315), make_cfg()
        )
        assert spans[0].text == chr(136)  # NW

    def test_boundary_22_rounds_to_ne(self):
        # 22 / 45 = 0.49 -> round = 0 -> N
        spans = build_custom_spans(
            "{heading_arrow}", make_flight(heading=22), make_cfg()
        )
        assert spans[0].text == chr(129)  # N

    def test_boundary_23_rounds_to_ne(self):
        # 23 / 45 = 0.51 -> round = 1 -> NE
        spans = build_custom_spans(
            "{heading_arrow}", make_flight(heading=23), make_cfg()
        )
        assert spans[0].text == chr(130)  # NE

    def test_boundary_337_rounds_to_nw(self):
        # 337 / 45 = 7.49 -> round = 7 -> NW
        spans = build_custom_spans(
            "{heading_arrow}", make_flight(heading=337), make_cfg()
        )
        assert spans[0].text == chr(136)  # NW

    def test_boundary_338_rounds_to_n(self):
        # 338 / 45 = 7.51 -> round = 8 -> 8 % 8 = 0 -> N
        spans = build_custom_spans(
            "{heading_arrow}", make_flight(heading=338), make_cfg()
        )
        assert spans[0].text == chr(129)  # N

    def test_heading_zero_default(self):
        # heading=0 (falsy) should still produce N
        spans = build_custom_spans(
            "{heading_arrow}", make_flight(heading=0), make_cfg()
        )
        assert spans[0].text == chr(129)

    def test_custom_colour(self):
        spans = build_custom_spans(
            "{heading_arrow:#00FF00}", make_flight(heading=90), make_cfg()
        )
        from display.rgbpanel import Colour

        assert spans[0].colour == Colour(0, 255, 0)

    def test_combined_with_heading_value(self):
        flight = make_flight(heading=270)
        cfg = make_cfg()
        spans = build_custom_spans(
            "{heading}{symbol:degree} {heading_arrow}", flight, cfg
        )
        texts = [s.text for s in spans]
        assert "270" in texts
        assert "*" in texts  # degree symbol
        assert chr(135) in texts  # W arrow

    def test_validate_heading_arrow_valid(self):
        assert validate_template("{heading_arrow}") == []

    def test_validate_heading_arrow_with_colour(self):
        assert validate_template("{heading_arrow:#FF0000}") == []

    def test_validate_heading_arrow_in_mixed_template(self):
        template = "{callsign} {heading}{symbol:degree} {heading_arrow}"
        assert validate_template(template) == []


# ---------------------------------------------------------------------------
# heading_direction - dynamic cardinal-direction text tag
# ---------------------------------------------------------------------------


class TestHeadingDirection:
    """Verify {heading_direction} outputs the correct cardinal text for each heading."""

    def test_north_0(self):
        spans = build_custom_spans(
            "{heading_direction}", make_flight(heading=0), make_cfg()
        )
        assert len(spans) == 1
        assert spans[0].text == "N"

    def test_north_360(self):
        spans = build_custom_spans(
            "{heading_direction}", make_flight(heading=360), make_cfg()
        )
        assert spans[0].text == "N"

    def test_northeast_45(self):
        spans = build_custom_spans(
            "{heading_direction}", make_flight(heading=45), make_cfg()
        )
        assert spans[0].text == "NE"

    def test_east_90(self):
        spans = build_custom_spans(
            "{heading_direction}", make_flight(heading=90), make_cfg()
        )
        assert spans[0].text == "E"

    def test_southeast_135(self):
        spans = build_custom_spans(
            "{heading_direction}", make_flight(heading=135), make_cfg()
        )
        assert spans[0].text == "SE"

    def test_south_180(self):
        spans = build_custom_spans(
            "{heading_direction}", make_flight(heading=180), make_cfg()
        )
        assert spans[0].text == "S"

    def test_southwest_225(self):
        spans = build_custom_spans(
            "{heading_direction}", make_flight(heading=225), make_cfg()
        )
        assert spans[0].text == "SW"

    def test_west_270(self):
        spans = build_custom_spans(
            "{heading_direction}", make_flight(heading=270), make_cfg()
        )
        assert spans[0].text == "W"

    def test_northwest_315(self):
        spans = build_custom_spans(
            "{heading_direction}", make_flight(heading=315), make_cfg()
        )
        assert spans[0].text == "NW"

    def test_boundary_22_rounds_to_n(self):
        # 22 / 45 = 0.49 -> round = 0 -> N
        spans = build_custom_spans(
            "{heading_direction}", make_flight(heading=22), make_cfg()
        )
        assert spans[0].text == "N"

    def test_boundary_23_rounds_to_ne(self):
        # 23 / 45 = 0.51 -> round = 1 -> NE
        spans = build_custom_spans(
            "{heading_direction}", make_flight(heading=23), make_cfg()
        )
        assert spans[0].text == "NE"

    def test_boundary_337_rounds_to_nw(self):
        # 337 / 45 = 7.49 -> round = 7 -> NW
        spans = build_custom_spans(
            "{heading_direction}", make_flight(heading=337), make_cfg()
        )
        assert spans[0].text == "NW"

    def test_boundary_338_rounds_to_n(self):
        # 338 / 45 = 7.51 -> round = 8 -> 8 % 8 = 0 -> N
        spans = build_custom_spans(
            "{heading_direction}", make_flight(heading=338), make_cfg()
        )
        assert spans[0].text == "N"

    def test_heading_zero_default(self):
        # heading=0 (falsy) should still produce N
        spans = build_custom_spans(
            "{heading_direction}", make_flight(heading=0), make_cfg()
        )
        assert spans[0].text == "N"

    def test_custom_colour(self):
        spans = build_custom_spans(
            "{heading_direction:#00FF00}", make_flight(heading=90), make_cfg()
        )
        from display.rgbpanel import Colour

        assert spans[0].text == "E"
        assert spans[0].colour == Colour(0, 255, 0)

    def test_combined_with_heading_value(self):
        flight = make_flight(heading=270)
        cfg = make_cfg()
        spans = build_custom_spans(
            "{heading}{symbol:degree} {heading_direction}", flight, cfg
        )
        texts = [s.text for s in spans]
        assert "270" in texts
        assert "*" in texts  # degree symbol
        assert "W" in texts  # cardinal direction

    def test_validate_heading_direction_valid(self):
        assert validate_template("{heading_direction}") == []

    def test_validate_heading_direction_with_colour(self):
        assert validate_template("{heading_direction:#FF0000}") == []

    def test_validate_heading_direction_in_mixed_template(self):
        template = "{callsign} {heading}{symbol:degree} {heading_direction}"
        assert validate_template(template) == []

    def test_symbol_heading_direction_rejected(self):
        # {symbol:heading_direction} should be rejected because
        # heading_direction is NOT in SYMBOL_MAP.
        errors = validate_template("{symbol:heading_direction}")
        assert len(errors) == 1
        assert "Unknown symbol" in errors[0]


# ---------------------------------------------------------------------------
# bearing_from_home - degrees field pointing from the observer to the plane
# ---------------------------------------------------------------------------


class TestBearingFromHomeValidate:
    def test_validate_bearing_field_valid(self):
        assert validate_template("{bearing_from_home}") == []

    def test_validate_bearing_in_mixed_template(self):
        template = (
            "{distance_to_home}km {bearing_from_home}{symbol:degree} "
            "{bearing_from_home_direction}"
        )
        assert validate_template(template) == []


# ---------------------------------------------------------------------------
# bearing_from_home_arrow - dynamic where-to-look arrow
# ---------------------------------------------------------------------------


class TestBearingFromHomeArrow:
    """Verify {bearing_from_home_arrow} points from the observer to the plane."""

    @pytest.mark.parametrize(
        "bearing,glyph",
        [
            (0, chr(129)),  # N
            (45, chr(130)),  # NE
            (90, chr(131)),  # E
            (135, chr(132)),  # SE
            (180, chr(133)),  # S
            (225, chr(134)),  # SW
            (270, chr(135)),  # W
            (315, chr(136)),  # NW
            (22, chr(129)),  # 22 / 45 = 0.49 -> N
            (23, chr(130)),  # 23 / 45 = 0.51 -> NE
            (337, chr(136)),  # 337 / 45 = 7.49 -> NW
            (338, chr(129)),  # 338 / 45 = 7.51 -> wraps to N
            (359.9, chr(129)),  # near-360 wraps to N
        ],
    )
    def test_glyph_per_bearing(self, bearing, glyph):
        spans = build_custom_spans(
            "{bearing_from_home_arrow}",
            make_flight(bearing_from_home=bearing),
            make_cfg(),
        )
        assert len(spans) == 1
        assert spans[0].text == glyph

    def test_unknown_bearing_renders_nothing(self):
        spans = build_custom_spans(
            "A{bearing_from_home_arrow}B",
            make_flight(bearing_from_home=None),
            make_cfg(),
        )
        assert [s.text for s in spans] == ["A", "B"]

    def test_custom_colour(self):
        spans = build_custom_spans(
            "{bearing_from_home_arrow:#00FF00}",
            make_flight(bearing_from_home=90),
            make_cfg(),
        )
        from display.rgbpanel import Colour

        assert spans[0].colour == Colour(0, 255, 0)

    def test_combined_with_bearing_value(self):
        flight = make_flight(bearing_from_home=225)
        cfg = make_cfg()
        spans = build_custom_spans(
            "{bearing_from_home}{symbol:degree} {bearing_from_home_arrow}",
            flight,
            cfg,
        )
        texts = [s.text for s in spans]
        assert "225" in texts
        assert "*" in texts  # degree symbol
        assert chr(134) in texts  # SW arrow

    def test_validate_valid(self):
        assert validate_template("{bearing_from_home_arrow}") == []
        assert validate_template("{bearing_from_home_arrow:#FF0000}") == []

    def test_validate_in_mixed_template(self):
        template = (
            "{callsign} {bearing_from_home}{symbol:degree} {bearing_from_home_arrow}"
        )
        assert validate_template(template) == []

    def test_symbol_form_rejected(self):
        # {symbol:bearing_from_home_arrow} should be rejected because
        # bearing_from_home_arrow is NOT in SYMBOL_MAP.
        errors = validate_template("{symbol:bearing_from_home_arrow}")
        assert len(errors) == 1
        assert "Unknown symbol" in errors[0]


# ---------------------------------------------------------------------------
# bearing_from_home_direction - dynamic cardinal-direction text tag
# ---------------------------------------------------------------------------


class TestBearingFromHomeDirection:
    """Verify {bearing_from_home_direction} names the way to look."""

    @pytest.mark.parametrize(
        "bearing,text",
        [
            (0, "N"),
            (45, "NE"),
            (90, "E"),
            (135, "SE"),
            (180, "S"),
            (225, "SW"),
            (270, "W"),
            (315, "NW"),
            (22, "N"),
            (23, "NE"),
            (337, "NW"),
            (338, "N"),
            (359.9, "N"),
        ],
    )
    def test_direction_per_bearing(self, bearing, text):
        spans = build_custom_spans(
            "{bearing_from_home_direction}",
            make_flight(bearing_from_home=bearing),
            make_cfg(),
        )
        assert len(spans) == 1
        assert spans[0].text == text

    def test_unknown_bearing_renders_nothing(self):
        spans = build_custom_spans(
            "A{bearing_from_home_direction}B",
            make_flight(bearing_from_home=None),
            make_cfg(),
        )
        assert [s.text for s in spans] == ["A", "B"]

    def test_custom_colour(self):
        spans = build_custom_spans(
            "{bearing_from_home_direction:#00FF00}",
            make_flight(bearing_from_home=90),
            make_cfg(),
        )
        from display.rgbpanel import Colour

        assert spans[0].text == "E"
        assert spans[0].colour == Colour(0, 255, 0)

    def test_combined_with_bearing_value(self):
        flight = make_flight(bearing_from_home=225)
        cfg = make_cfg()
        spans = build_custom_spans(
            "{bearing_from_home}{symbol:degree} {bearing_from_home_direction}",
            flight,
            cfg,
        )
        texts = [s.text for s in spans]
        assert "225" in texts
        assert "*" in texts  # degree symbol
        assert "SW" in texts  # cardinal direction

    def test_validate_valid(self):
        assert validate_template("{bearing_from_home_direction}") == []
        assert validate_template("{bearing_from_home_direction:#FF0000}") == []

    def test_validate_in_mixed_template(self):
        template = (
            "{callsign} {bearing_from_home}{symbol:degree} "
            "{bearing_from_home_direction}"
        )
        assert validate_template(template) == []

    def test_symbol_form_rejected(self):
        # {symbol:bearing_from_home_direction} should be rejected because
        # bearing_from_home_direction is NOT in SYMBOL_MAP.
        errors = validate_template("{symbol:bearing_from_home_direction}")
        assert len(errors) == 1
        assert "Unknown symbol" in errors[0]


# ---------------------------------------------------------------------------
# {% if %} directives - parsing
# ---------------------------------------------------------------------------


class TestIfStatementParsing:
    """Verify {% if %} / {% else %} / {% endif %} tokenize as directives."""

    def test_if_else_endif_tokens(self):
        tokens = parse_template("{% if owner %}| {owner}{% endif %}")
        assert tokens == [
            IfToken(condition="owner"),
            LiteralToken("| "),
            FieldToken(field="owner", unit=None, colour=None),
            EndIfToken(),
        ]

    def test_if_token_holds_condition_as_written(self):
        tokens = parse_template("{% if not owner %}")
        assert tokens == [IfToken(condition="not owner")]

    def test_tight_braces(self):
        # {%if owner%} with no padding still parses.
        tokens = parse_template("{%if owner%}x{%endif%}")
        assert tokens == [IfToken(condition="owner"), LiteralToken("x"), EndIfToken()]

    def test_else_token(self):
        tokens = parse_template("{% if owner %}a{% else %}b{% endif %}")
        assert tokens == [
            IfToken(condition="owner"),
            LiteralToken("a"),
            ElseToken(),
            LiteralToken("b"),
            EndIfToken(),
        ]

    def test_tags_inside_block(self):
        tokens = parse_template("{% if owner %}{callsign}{symbol:speed}{% endif %}")
        assert tokens == [
            IfToken(condition="owner"),
            FieldToken(field="callsign", unit=None, colour=None),
            SymbolToken(name="speed", colour=None),
            EndIfToken(),
        ]

    def test_unknown_condition_field_becomes_literal(self):
        tokens = parse_template("{% if flibberty %}x{% endif %}")
        assert tokens == [
            LiteralToken("{% if flibberty %}"),
            LiteralToken("x"),
            EndIfToken(),
        ]

    def test_missing_condition_becomes_literal(self):
        tokens = parse_template("{% if %}")
        assert tokens == [LiteralToken("{% if %}")]

    def test_unknown_directive_becomes_literal(self):
        tokens = parse_template("{% bogus %}")
        assert tokens == [LiteralToken("{% bogus %}")]


# ---------------------------------------------------------------------------
# {% if %} directives - rendering
# ---------------------------------------------------------------------------


class TestIfStatementRender:
    """Verify blocks collapse to their active branch at render time."""

    def test_condition_true_renders_section(self):
        flight = make_flight(owner="John Smith")
        cfg = make_cfg()
        spans = build_custom_spans(
            "{callsign}{% if owner %} | {owner}{% endif %}", flight, cfg
        )
        texts = [s.text for s in spans]
        assert texts == ["BAW123", " | ", "John Smith"]

    def test_condition_false_drops_section(self):
        # make_flight leaves owner empty.
        cfg = make_cfg()
        spans = build_custom_spans(
            "{callsign}{% if owner %} | {owner}{% endif %}", make_flight(), cfg
        )
        assert [s.text for s in spans] == ["BAW123"]

    def test_user_layout_example(self):
        # The reporter's example - a separator kept for the value's sake.
        flight = make_flight(owner="John Smith")
        spans = build_custom_spans(
            "{% if owner %}| {owner}{% endif %}", flight, make_cfg()
        )
        texts = [s.text for s in spans]
        assert texts == ["| ", "John Smith"]

    def test_empty_template_of_false_conditions_shows_warning(self):
        # A template whose only content sits in a false branch has nothing
        # to scroll - the "<custom scroller not defined>" sentinel covers it.
        spans = build_custom_spans(
            "{% if owner %}x{% endif %}", make_flight(), make_cfg()
        )
        assert len(spans) == 1
        assert spans[0].text == NOT_DEFINED_TEXT

    def test_else_branch_renders_when_false(self):
        flight = make_flight()  # owner empty
        cfg = make_cfg()
        spans = build_custom_spans(
            "{plane}{% if owner %} (owned){% else %} (private){% endif %}", flight, cfg
        )
        texts = [s.text for s in spans]
        assert " (private)" in texts
        assert " (owned)" not in texts

    def test_then_branch_renders_when_true(self):
        flight = make_flight(owner="John Smith")
        cfg = make_cfg()
        spans = build_custom_spans(
            "{plane}{% if owner %} (owned){% else %} (private){% endif %}", flight, cfg
        )
        texts = [s.text for s in spans]
        assert " (owned)" in texts
        assert " (private)" not in texts

    def test_not_negates_the_condition(self):
        spans = build_custom_spans(
            "{callsign}{% if not owner %} no owner{% endif %}",
            make_flight(),
            make_cfg(),
        )
        texts = [s.text for s in spans]
        assert " no owner" in texts

    def test_not_false_when_field_has_value(self):
        spans = build_custom_spans(
            "{% if not owner %}x{% endif %}",
            make_flight(owner="John Smith"),
            make_cfg(),
        )
        assert len(spans) == 1
        assert spans[0].text == NOT_DEFINED_TEXT

    def test_telemetry_zero_counts_as_false(self):
        # jinja2-style truthiness: 0 is "no value" - often what a template
        # wants, e.g. showing vertical speed only when the aircraft climbs
        # or descends.
        cfg = make_cfg()
        template = "{altitude}{% if vertical_speed %} VS:{vertical_speed}{% endif %}"
        spans = build_custom_spans(template, make_flight(vertical_speed=0), cfg)
        assert [s.text for s in spans] == ["38000", "ft"]

    def test_telemetry_nonzero_counts_as_true(self):
        cfg = make_cfg()
        template = "{altitude}{% if vertical_speed %} VS:{vertical_speed}{% endif %}"
        spans = build_custom_spans(template, make_flight(vertical_speed=500), cfg)
        assert " VS:" in [s.text for s in spans]

    def test_none_telemetry_counts_as_false(self):
        # An unknown bearing renders nothing in the bare tag and its
        # section too.
        cfg = make_cfg()
        template = (
            "{callsign}{% if bearing_from_home %}B:{bearing_from_home}{% endif %}"
        )
        spans = build_custom_spans(template, make_flight(bearing_from_home=None), cfg)
        assert [s.text for s in spans] == ["BAW123"]

    def test_zero_bearing_is_a_real_bearing(self):
        # 0 is falsey but None is the "no data" case - here both are false
        # by truthiness, so use zero-bearing content outside such a section.
        # (Documented behaviour; the bare tag itself still renders 0.)
        flight = make_flight(bearing_from_home=0.0)
        cfg = make_cfg()
        spans = build_custom_spans("{bearing_from_home}", flight, cfg)
        assert spans[0].text == "0"

    def test_nested_blocks(self):
        flight = make_flight(callsign="BAW123", squawk="7700", owner="")
        cfg = make_cfg()
        template = (
            "{callsign}{% if callsign %}A{% if squawk %}B{% endif %}C"
            "{% else %}D{% endif %}"
        )
        spans = build_custom_spans(template, flight, cfg)
        assert [s.text for s in spans] == ["BAW123", "A", "B", "C"]

    def test_nested_blocks_dropped_with_parent(self):
        # A false parent block hides its inner blocks whole; the inner
        # condition is never even evaluated.
        flight = make_flight(callsign="BAW123", owner="")
        cfg = make_cfg()
        template = "{callsign}{% if owner %}X{% if squawk %}Y{% endif %}{% endif %}"
        spans = build_custom_spans(template, flight, cfg)
        assert [s.text for s in spans] == ["BAW123"]

    def test_nested_blocks_else_branch(self):
        flight = make_flight(callsign="BAW123", owner="")
        cfg = make_cfg()
        template = (
            "{callsign}{% if owner %}X{% else %}{% if squawk %}S"
            "{% else %}N{% endif %}{% endif %}"
        )
        # Nested else inside a taken else-branch: squawk is empty -> "N".
        spans = build_custom_spans(template, flight, cfg)
        assert [s.text for s in spans] == ["BAW123", "N"]

    def test_block_between_regular_tags(self):
        flight = make_flight()
        cfg = make_cfg()
        spans = build_custom_spans(
            "{plane}{% if owner %}x{% endif %}{symbol:altitude}", flight, cfg
        )
        texts = [s.text for s in spans]
        assert texts[0] == "BOEING 787-9"
        assert texts[-1] == "^"

    def test_stray_endif_shows_raw(self):
        spans = build_custom_spans("{% endif %}", make_flight(), make_cfg())
        assert [s.text for s in spans] == ["{% endif %}"]

    def test_stray_else_shows_raw(self):
        spans = build_custom_spans("{% else %}", make_flight(), make_cfg())
        assert [s.text for s in spans] == ["{% else %}"]

    def test_duplicate_else_shows_raw(self):
        flight = make_flight()  # owner empty -> else branch renders
        cfg = make_cfg()
        spans = build_custom_spans(
            "{% if owner %}A{% else %}B{% else %}C{% endif %}", flight, cfg
        )
        texts = [s.text for s in spans]
        assert "B" in texts
        assert "{% else %}" in texts

    def test_unclosed_if_shows_raw_directive(self):
        # Unterminated block: the directive shows raw and the content it
        # cut off is dropped.
        spans = build_custom_spans("{% if owner %}y", make_flight(), make_cfg())
        assert [s.text for s in spans] == ["{% if owner %}"]

    def test_unclosed_nested_if_shows_raw(self):
        spans = build_custom_spans(
            "{% if owner %}{% if squawk %}y", make_flight(), make_cfg()
        )
        texts = [s.text for s in spans]
        assert texts == ["{% if owner %}", "{% if squawk %}"]

    def test_empty_else_branch(self):
        spans = build_custom_spans(
            "{% if owner %}A{% else %}{% endif %}", make_flight(), make_cfg()
        )
        assert len(spans) == 1
        assert spans[0].text == NOT_DEFINED_TEXT


# ---------------------------------------------------------------------------
# {% if %} directives - the interpreter is not eval
# ---------------------------------------------------------------------------


class TestIfStatementSafety:
    """Conditions are field look-ups, never executed code."""

    def test_dunder_condition_is_inert(self):
        # An attribute-chasing condition is not a field, so it can not
        # parse as a directive; it renders as the raw characters typed and
        # nothing is ever evaluated.
        spans = build_custom_spans(
            "{% if owner.__class__ %}HACK{% endif %}", make_flight(), make_cfg()
        )
        texts = [s.text for s in spans]
        assert "{% if owner.__class__ %}" in texts
        assert "HACK" in texts  # inert literal text, not branch output
        assert validate_template("{% if owner.__class__ %}HACK{% endif %}")

    def test_expression_condition_is_inert(self):
        # No arithmetic or grammar is ever interpreted.
        spans = build_custom_spans(
            "{% if 1 + 1 %}HACK{% endif %}", make_flight(), make_cfg()
        )
        texts = [s.text for s in spans]
        assert "{% if 1 + 1 %}" in texts
        assert validate_template("{% if 1 + 1 %}HACK{% endif %}")

    def test_import_like_condition_is_inert(self):
        build_custom_spans(
            "{% if __import__ %}HACK{% endif %}", make_flight(), make_cfg()
        )
        assert validate_template("{% if __import__ %}HACK{% endif %}")

    def test_body_of_false_block_never_builds(self):
        # Tokens inside a dropped branch are not turned into spans, so a
        # flight whose value is absent really produces nothing.
        cfg = make_cfg()
        spans = build_custom_spans(
            "{% if owner %}{owner}{owner}{owner}{% endif %}", make_flight(), cfg
        )
        assert [s.text for s in spans] == [NOT_DEFINED_TEXT]


# ---------------------------------------------------------------------------
# {% if %} directives - validate_template
# ---------------------------------------------------------------------------


class TestIfStatementValidate:
    def test_valid_example(self):
        assert validate_template("{% if owner %}| {owner}{% endif %}") == []

    def test_valid_not(self):
        assert validate_template("{% if not owner %}x{% endif %}") == []

    def test_valid_else(self):
        assert validate_template("{% if owner %}x{% else %}y{% endif %}") == []

    def test_valid_nested(self):
        template = "{% if owner %}{% if squawk %}x{% endif %}{% endif %}"
        assert validate_template(template) == []

    def test_valid_tight_braces(self):
        assert validate_template("{%if owner%}x{%endif%}") == []

    def test_every_field_is_a_valid_condition(self):
        for field in sorted(AVAILABLE_FIELDS):
            assert validate_template(f"{{% if {field} %}}x{{% endif %}}") == []

    def test_missing_endif(self):
        errors = validate_template("{% if owner %}x")
        assert errors == ["'{% if ... %}' without a matching '{% endif %}'."]

    def test_missing_endif_with_else(self):
        errors = validate_template("{% if owner %}x{% else %}y")
        assert errors == ["'{% if ... %}' without a matching '{% endif %}'."]

    def test_stray_endif(self):
        errors = validate_template("x{% endif %}")
        assert errors == ["'{% endif %}' without a matching '{% if ... %}'."]

    def test_stray_else(self):
        errors = validate_template("x{% else %}y")
        assert errors == [
            "'{% else %}' must directly follow an '{% if ... %}' (once per block)."
        ]

    def test_duplicate_else(self):
        errors = validate_template("{% if owner %}x{% else %}y{% else %}z{% endif %}")
        assert len(errors) == 1
        assert "{% else %}" in errors[0]

    def test_else_after_else_not_from_if(self):
        # A closed block's {% else %} does not attach to an outer block.
        errors = validate_template("{% if owner %}{% endif %}{% else %}x{% endif %}")
        assert errors == [
            "'{% else %}' must directly follow an '{% if ... %}' (once per block).",
            "'{% endif %}' without a matching '{% if ... %}'.",
        ]

    def test_missing_condition(self):
        errors = validate_template("{% if %}x{% endif %}")
        assert errors == [
            "'{% if %}' needs a condition - a field name, e.g. '{% if owner %}'."
        ]

    def test_unknown_condition_field(self):
        errors = validate_template("{% if flibberty %}x{% endif %}")
        assert len(errors) == 1
        assert "flibberty" in errors[0]
        assert "Unknown field" in errors[0]

    def test_condition_with_unit_rejected(self):
        # Conditions are plain field names - units and colours have no
        # meaning there.
        errors = validate_template("{% if owner:#FF8800 %}x{% endif %}")
        assert len(errors) == 1
        assert "Unknown field" in errors[0]

    def test_unknown_directive(self):
        errors = validate_template("{% bogus %}")
        assert len(errors) == 1
        assert "Unknown directive" in errors[0]
        assert "{% bogus %}" in errors[0]

    def test_directives_reported_alongside_field_errors(self):
        errors = validate_template("{bad_field} {% if unknown %}x{% endif %}")
        assert len(errors) == 2

    def test_mixed_valid_template(self):
        template = (
            "{plane}{% if owner %} - {owner}{% endif %}"
            " {symbol:altitude} {altitude:ft}"
        )
        assert validate_template(template) == []
