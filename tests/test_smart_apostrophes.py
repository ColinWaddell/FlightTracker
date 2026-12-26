"""Smart apostrophe folding in strings from outside sources.

Airport, airline and owner names arrive from providers with the ASCII
apostrophe (``O'Hare``) and occasionally a real curly quote (U+2019).
The bundled 5x8/5x8-custom faces carry a curly glyph for these at
codepoint 137; the span builders fold outside-source text onto it.
These tests pin the glyph's shape in the fonts, the fold at every
wired site, and the blank stub the other faces still hold.

A missing-glyph hole matters: the project renderer eats a blank column
for a character the font lacks, and the rgbmatrix C++ path glues the
word shut, so a broken pin fails loudly rather than silently.
"""

from __future__ import annotations

import os
from unittest.mock import MagicMock

from display.bdf_font import BDFFont, render_pixels
from display.spans import CURLY_APOSTROPHE, smart_apostrophes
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
    def test_5x8_faces_carry_the_curly_glyph(self):
        for name in ("5x8.bdf", "5x8-custom.bdf"):
            glyph = _font(name).get_glyph(ord(CURLY_APOSTROPHE))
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

    def test_faces_without_the_glyph_keep_the_blank_stub(self):
        for name in ("4x6.bdf", "6x12.bdf"):
            glyph = _font(name).get_glyph(ord(CURLY_APOSTROPHE))
            assert glyph is not None, name
            assert glyph.dwidth == 1, name
            assert glyph.bbx_w == 0, name

    def test_fold_does_not_change_the_scroller_width(self):
        for name in ("5x8.bdf", "5x8-custom.bdf"):
            font = _font(name)
            straight = render_pixels(font, (255, 255, 255), "O'Hare")
            folded = render_pixels(
                font, (255, 255, 255), "O" + CURLY_APOSTROPHE + "Hare"
            )
            assert len(folded) == len(straight), name


# ---------------------------------------------------------------------------
# smart_apostrophes
# ---------------------------------------------------------------------------


class TestSmartApostrophes:
    def test_straight_apostrophe_folds(self):
        assert smart_apostrophes("O'Hare") == "O" + CURLY_APOSTROPHE + "Hare"

    def test_provider_curly_quote_folds_too(self):
        assert smart_apostrophes("O\u2019Hare") == "O" + CURLY_APOSTROPHE + "Hare"

    def test_multiple_apostrophes_folding(self):
        assert (
            smart_apostrophes("O'Leary's")
            == "O" + CURLY_APOSTROPHE + "Leary" + CURLY_APOSTROPHE + "s"
        )

    def test_plain_names_pass_through(self):
        assert smart_apostrophes("Glasgow Airport") == "Glasgow Airport"
        assert smart_apostrophes("") == ""

    def test_double_quotes_pass_through(self):
        # No glyph slot for curly doubles yet; quotes must not vanish.
        assert smart_apostrophes('The "quiet" one') == 'The "quiet" one'
        assert (
            smart_apostrophes("The \u201cquiet\u201d one")
            == "The \u201cquiet\u201d one"
        )

    def test_dashes_and_ellipsis_pass_through(self):
        assert smart_apostrophes("A -- B ... C") == "A -- B ... C"


# ---------------------------------------------------------------------------
# Wired span builders
# ---------------------------------------------------------------------------


class TestJourneyNameWiring:
    def test_full_label_icon_mode(self):
        flight = Flight(
            origin="ORD",
            destination="DFW",
            origin_name="O'Hare Intl",
            destination_name="Dallas Fort Worth",
        )
        origin_spans, dest_spans = build_journey_spans(
            _journey_cfg(), flight, icon_required=True
        )
        name_span = origin_spans[-1]
        assert name_span.text == "O" + CURLY_APOSTROPHE + "Hare Intl"
        # Destination carries no apostrophe: byte-for-byte unchanged.
        assert dest_spans[-1].text == "Dallas Fort Worth"

    def test_full_label_without_icon(self):
        flight = Flight(origin="ORD", origin_name="O'\u2019Hare")
        origin_spans, _ = build_journey_spans(
            _journey_cfg(), flight, icon_required=False
        )
        assert origin_spans[0].text == "O" + CURLY_APOSTROPHE * 2 + "Hare"


class TestCustomScrollerWiring:
    def test_text_field_folds(self):
        flight = Flight(destination_name="O'Hare", origin="ORD")
        spans = build_custom_spans("{destination_name}", flight, _details_cfg())
        assert spans[0].text == "O" + CURLY_APOSTROPHE + "Hare"

    def test_owner_field_folds(self):
        flight = Flight(owner="O'Brien Aviation")
        spans = build_custom_spans("{owner}", flight, _details_cfg())
        assert spans[0].text == "O" + CURLY_APOSTROPHE + "Brien Aviation"

    def test_user_literal_copy_is_not_folded(self):
        flight = Flight(origin="ORD", destination="DFW")
        spans = build_custom_spans("it's here", flight, _details_cfg())
        assert spans[0].text == "it's here"


class TestCallsignBarWiring:
    def test_airline_name_folds(self):
        spans = build_info_spans(callsign="SUN3025", airline="O'Hare Air")
        text = "".join(span.text for span in spans)
        assert text == "SUN3025 O" + CURLY_APOSTROPHE + "Hare Air"
