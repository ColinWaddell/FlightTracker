"""Curly apostrophe rendering in strings from outside sources.

The panel's bundled 5x8 faces draw codepoint 39 as a curly glyph, so
every straight apostrophe arriving from outside sources (airports,
airlines, owners) renders as a proper quote mark with no per-call-site
code. The only display-side fold a provider may still need is for a
real U+2019: a character the small faces do not carry, folded onto the
same slot so one consistent mark renders.

These tests pin the glyph in the fonts and the fold at every wired
span-build site. A missing glyph matters on this panel: the project
renderer eats a blank column for a character the font lacks and the
rgbmatrix C++ path glues the word shut, so a broken pin fails loudly
rather than silently.
"""

from __future__ import annotations

import os
from unittest.mock import MagicMock

from display.bdf_font import BDFFont, render_pixels
from display.spans import fold_curly_apostrophes
from scenes.flight.callsign_bar import build_info_spans
from scenes.flight.custom_details import build_custom_spans
from scenes.flight.journey.full_label import build_journey_spans
from setup.configuration import Config
from utilities.flight import Flight

FONTS_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fonts"
)


def _font(name: str) -> BDFFont:
    return BDFFont(os.path.join(FONTS_DIR, name))


def _journey_cfg(**overrides) -> Config:
    cfg = Config.__new__(Config)
    cfg.data_store = {"airport_code_format": "iata", **overrides}
    return cfg


def _details_cfg(**_overrides) -> MagicMock:
    cfg = MagicMock()
    cfg.details_correct_casing = False
    return cfg


# ---------------------------------------------------------------------------
# Font contract
# ---------------------------------------------------------------------------


class TestCurlyGlyphFontContract:
    def test_5x8_faces_draw_the_curly_apostrophe(self):
        for name in ("5x8.bdf", "5x8-custom.bdf"):
            glyph = _font(name).get_glyph(ord("'"))
            assert glyph is not None, name
            assert glyph.dwidth == 5, name
            assert (glyph.bbx_w, glyph.bbx_h, glyph.bbx_xoff, glyph.bbx_yoff) == (
                2,
                3,
                2,
                3,
            ), name
            shape = [
                "".join("#" if bit == "1" else "." for bit in f"{row:08b}")[:2]
                for row in glyph.rows
            ]
            assert shape == ["##", ".#", "#."], name

    def test_reserved_slot_137_keeps_the_blank_stub(self):
        for name in ("5x8.bdf", "5x8-custom.bdf"):
            glyph = _font(name).get_glyph(0x89)
            assert glyph is not None, name
            assert glyph.dwidth == 1, name
            assert glyph.bbx_w == 0, name

    def test_faces_without_apostrophes_keep_the_straight_tick(self):
        # 4x6 and 6x12 draw codes, digits and labels; never quotes.
        for name in ("4x6.bdf", "6x12.bdf"):
            glyph = _font(name).get_glyph(ord("'"))
            assert glyph is not None, name
            assert glyph.bbx_w == 1 and glyph.bbx_h in (2, 3), name

    def test_scroller_width_unchanged_by_the_curl(self):
        # Same 5px advance as the old straight tick: no layout drift.
        for name in ("5x8.bdf", "5x8-custom.bdf"):
            font = _font(name)
            assert len(render_pixels(font, (255, 255, 255), "O'Hare")) == 30, name


# ---------------------------------------------------------------------------
# fold_curly_apostrophes
# ---------------------------------------------------------------------------


class TestFoldCurlyApostrophes:
    def test_provider_curly_quote_folds_onto_the_slot(self):
        assert fold_curly_apostrophes("O\u2019Hare") == "O'Hare"

    def test_straight_apostrophes_pass_through(self):
        assert fold_curly_apostrophes("O'Hare") == "O'Hare"
        assert fold_curly_apostrophes("") == ""
        assert fold_curly_apostrophes("Glasgow Airport") == "Glasgow Airport"

    def test_double_quotes_pass_through(self):
        # No glyph work for doubles; they never render in these faces.
        assert fold_curly_apostrophes('The "quiet" one') == 'The "quiet" one'
        assert (
            fold_curly_apostrophes("The \u201cquiet\u201d one")
            == "The \u201cquiet\u201d one"
        )

    def test_dashes_and_ellipsis_pass_through(self):
        assert fold_curly_apostrophes("A -- B ... C") == "A -- B ... C"


# ---------------------------------------------------------------------------
# Wired span builders
# ---------------------------------------------------------------------------


class TestJourneyNameWiring:
    def test_full_label_icon_mode(self):
        flight = Flight(
            origin="ORD",
            destination="DFW",
            origin_name="O'Hare Intl",
            destination_name="O\u2019Brien Field",
        )
        origin_spans, dest_spans = build_journey_spans(
            _journey_cfg(), flight, icon_required=True
        )
        # Straight quotes ride raw; the glyph makes them curl.
        assert origin_spans[-1].text == "O'Hare Intl"
        # A provider-sent curly quote folds to the same slot.
        assert dest_spans[-1].text == "O'Brien Field"

    def test_full_label_without_icon(self):
        flight = Flight(origin="ORD", origin_name="Hawai\u2019i")
        origin_spans, _ = build_journey_spans(
            _journey_cfg(), flight, icon_required=False
        )
        assert origin_spans[0].text == "Hawai'i"


class TestCustomScrollerWiring:
    def test_text_field_folds_provider_curly_quotes(self):
        flight = Flight(destination_name="O\u2019Hare", origin="ORD")
        spans = build_custom_spans("{destination_name}", flight, _details_cfg())
        assert spans[0].text == "O'Hare"

    def test_user_literal_copy_is_not_folded(self):
        flight = Flight(origin="ORD", destination="DFW")
        spans = build_custom_spans("it's here", flight, _details_cfg())
        assert spans[0].text == "it's here"


class TestCallsignBarWiring:
    def test_airline_name_folds_provider_curly_quotes(self):
        spans = build_info_spans(callsign="SUN3025", airline="O\u2019Hare Air")
        text = "".join(span.text for span in spans)
        assert text == "SUN3025 O'Hare Air"
