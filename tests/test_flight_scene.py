"""Tests for scenes/flight/flight_scene.py - pure helper functions."""

import logging
from unittest.mock import MagicMock, patch

import pytest
from PIL import Image

from display.scroller import EASING_STEPS
from display.scroller import _tick_offset as tick_to_offset
from scenes.flight import airline_logo
from scenes.flight.airline_logo import (
    AirlineLogoWidget,
    NullWidget,
    airline_icao_from_flight,
)
from scenes.flight.callsign_bar import (
    CALLSIGN_ALNUM_BOUNDARY,
    CHAR_SHORT_SPACE_2PX,
    CHAR_SHORT_SPACE_3PX,
    AirlineNameBar,
    CallsignBar,
    abbreviate_airline,
    airline_name_from_flight,
    make_callsign_bar,
    spaced_callsign,
)
from scenes.flight.flight_scene import (
    callsigns_match,
    emergency_squawk_code,
    telemetry_changed,
)
from scenes.flight.journey import make_label
from scenes.flight.journey.full_label import FullNameLabel, abbreviate
from scenes.flight.journey.short_label import (
    _ARROW_TIP_OFFSET,
    _ARROW_WIDTH,
    _ARROW_WIDTH_SMALL,
    _DEST_OFFSET,
    ShortCodeLabel,
    _code_font,
    _display_code,
)
from utilities.flight import Flight

# ---------------------------------------------------------------------------
# callsigns_match
# ---------------------------------------------------------------------------


class TestCallsignsMatch:
    def test_identical_lists(self):
        a = [Flight(callsign="BAW123"), Flight(callsign="UAL456")]
        b = [Flight(callsign="BAW123"), Flight(callsign="UAL456")]
        assert callsigns_match(a, b) is True

    def test_different_order(self):
        a = [Flight(callsign="BAW123"), Flight(callsign="UAL456")]
        b = [Flight(callsign="UAL456"), Flight(callsign="BAW123")]
        assert callsigns_match(a, b) is True

    def test_different_sets(self):
        a = [Flight(callsign="BAW123"), Flight(callsign="UAL456")]
        b = [Flight(callsign="BAW123"), Flight(callsign="DAL789")]
        assert callsigns_match(a, b) is False

    def test_both_empty(self):
        assert callsigns_match([], []) is True

    def test_one_empty(self):
        assert callsigns_match([Flight(callsign="BAW123")], []) is False

    def test_duplicate_callsigns_different_length(self):
        a = [Flight(callsign="BAW123"), Flight(callsign="BAW123")]
        b = [Flight(callsign="BAW123")]
        # Different list lengths mean the flight set changed even when
        # the callsigns are identical, so on_data() must reset.
        assert callsigns_match(a, b) is False

    def test_duplicate_callsigns_same_length(self):
        a = [Flight(callsign="BAW123"), Flight(callsign="BAW123")]
        b = [Flight(callsign="BAW123"), Flight(callsign="BAW123")]
        assert callsigns_match(a, b) is True


# ---------------------------------------------------------------------------
# telemetry_changed
# ---------------------------------------------------------------------------


class TestTelemetryChanged:
    def test_no_change(self):
        old = [
            Flight(
                callsign="BAW123",
                altitude=35000,
                ground_speed=450,
                heading=90,
            )
        ]
        new = [
            Flight(
                callsign="BAW123",
                altitude=35000,
                ground_speed=450,
                heading=90,
            )
        ]
        assert telemetry_changed(old, new) is False

    def test_altitude_changed(self):
        old = [
            Flight(
                callsign="BAW123",
                altitude=35000,
                ground_speed=450,
                heading=90,
            )
        ]
        new = [
            Flight(
                callsign="BAW123",
                altitude=34000,
                ground_speed=450,
                heading=90,
            )
        ]
        assert telemetry_changed(old, new) is True

    def test_ground_speed_changed(self):
        old = [
            Flight(
                callsign="BAW123",
                altitude=35000,
                ground_speed=450,
                heading=90,
            )
        ]
        new = [
            Flight(
                callsign="BAW123",
                altitude=35000,
                ground_speed=460,
                heading=90,
            )
        ]
        assert telemetry_changed(old, new) is True

    def test_heading_changed(self):
        old = [
            Flight(
                callsign="BAW123",
                altitude=35000,
                ground_speed=450,
                heading=90,
            )
        ]
        new = [
            Flight(
                callsign="BAW123",
                altitude=35000,
                ground_speed=450,
                heading=120,
            )
        ]
        assert telemetry_changed(old, new) is True

    def test_new_flight_not_in_old(self):
        old = [Flight(callsign="BAW123", altitude=35000)]
        new = [Flight(callsign="UAL456", altitude=30000)]
        # New flight not in lookup - no comparison possible, so no change detected
        assert telemetry_changed(old, new) is False

    def test_empty_lists(self):
        assert telemetry_changed([], []) is False


# ---------------------------------------------------------------------------
# abbreviate
# ---------------------------------------------------------------------------


class TestAbbreviate:
    def test_international(self):
        assert "Intl" in abbreviate("Glasgow International Airport")

    def test_airport_removed(self):
        result = abbreviate("Heathrow Airport")
        assert "Airport" not in result

    def test_regional(self):
        result = abbreviate("Edinburgh Regional Airport")
        assert "Reg" in result
        assert "Regional" not in result

    def test_municipal(self):
        result = abbreviate("Bristol Municipal Airport")
        assert "Muni" in result
        assert "Municipal" not in result

    def test_multiple_replacements(self):
        result = abbreviate("London International Regional Municipal Airport")
        assert "Intl" in result
        assert "Reg" in result
        assert "Muni" in result
        assert "Airport" not in result
        assert "International" not in result
        assert "Regional" not in result
        assert "Municipal" not in result

    def test_no_replacements_needed(self):
        result = abbreviate("Glasgow")
        assert result == "Glasgow"

    def test_collapses_whitespace(self):
        result = abbreviate("Glasgow  International   Airport")
        # Extra spaces should be collapsed
        assert "  " not in result


# ---------------------------------------------------------------------------
# tick_to_offset
# ---------------------------------------------------------------------------


class TestTickToOffset:
    def test_all_easing_steps(self):
        for i, expected in enumerate(EASING_STEPS):
            assert tick_to_offset(i) == expected

    def test_beyond_easing_steps(self):
        assert tick_to_offset(len(EASING_STEPS)) == 1
        assert tick_to_offset(len(EASING_STEPS) + 5) == 1
        assert tick_to_offset(100) == 1


# ---------------------------------------------------------------------------
# airline_icao_from_flight
# ---------------------------------------------------------------------------


class TestAirlineIcaoFromFlight:
    def test_airline_icao_from_field(self):
        flight = Flight(airline_icao="BAW")
        assert airline_icao_from_flight(flight) == "BAW"

    def test_falls_back_to_callsign_prefix(self):
        flight = Flight(icao_callsign="UAL1583")
        assert airline_icao_from_flight(flight) == "UAL"

    def test_airline_icao_takes_priority_over_callsign(self):
        flight = Flight(airline_icao="ENY", icao_callsign="UAL1583")
        assert airline_icao_from_flight(flight) == "ENY"

    def test_empty_everything(self):
        assert airline_icao_from_flight(Flight()) == ""

    def test_short_callsign_no_airline_icao(self):
        assert airline_icao_from_flight(Flight(icao_callsign="A1")) == ""

    def test_non_alpha_callsign_prefix(self):
        assert airline_icao_from_flight(Flight(icao_callsign="1AB234")) == ""

    def test_strips_whitespace(self):
        flight = Flight(airline_icao="  baw  ")
        assert airline_icao_from_flight(flight) == "BAW"

    def test_callsign_fallback_rejected_non_airline(self):
        # GAF (German Air Force) is a valid 3-letter ICAO designator
        # but is a non-commercial operator - rejected by the blocklist.
        assert airline_icao_from_flight(Flight(icao_callsign="GAF123")) == ""

    def test_callsign_fallback_no_iata_passes_blocklist(self):
        # SHT (British Airways Shuttle) has no IATA mapping but is a
        # legitimate commercial airline - passes the blocklist.
        assert airline_icao_from_flight(Flight(icao_callsign="SHT7Z")) == "SHT"

    def test_callsign_fallback_with_override_passes_blocklist(self):
        # EAI (Aer Lingus Regional) -> override -> EIN (Aer Lingus),
        # which is a commercial airline - passes the blocklist.
        assert airline_icao_from_flight(Flight(icao_callsign="EAI123")) == "EIN"

    def test_api_airline_icao_not_gated_by_blocklist(self):
        # An API-provided airline_icao for a non-commercial operator (e.g.
        # a military code) is trusted as-is - the blocklist only applies to
        # the inferred paths.
        assert airline_icao_from_flight(Flight(airline_icao="GAF")) == "GAF"


class TestAirlineIcaoFromOperator:
    """The Mode S operator code sits between airline_icao and the callsign."""

    def test_operator_used_when_no_airline_icao(self):
        flight = Flight(operator_icao="BAW", icao_callsign="SHT7Z")
        assert airline_icao_from_flight(flight) == "BAW"

    def test_airline_icao_takes_priority_over_operator(self):
        flight = Flight(airline_icao="EIN", operator_icao="EAI")
        assert airline_icao_from_flight(flight) == "EIN"

    def test_operator_resolves_callsign_collision(self):
        # EAG is shared by Emerald Airlines UK and European Aeronautical
        # Group UK.  The callsign prefix alone cannot tell them apart; the
        # per-airframe operator code can.
        flight = Flight(operator_icao="EIN", icao_callsign="EAG56R")
        assert airline_icao_from_flight(flight) == "EIN"

    def test_operator_brand_override_applied(self):
        # Emerald Airlines (EAI) flies as Aer Lingus Regional -> EIN logo.
        flight = Flight(operator_icao="EAI", icao_callsign="EAG56R")
        assert airline_icao_from_flight(flight) == "EIN"

    def test_operator_rejected_when_non_airline(self):
        flight = Flight(operator_icao="GAF", icao_callsign="GAF123")
        assert airline_icao_from_flight(flight) == ""

    def test_unknown_operator_falls_through_to_callsign(self):
        # A code the airline database has never heard of would only produce
        # a missing-logo placeholder, so the callsign prefix gets a turn.
        flight = Flight(operator_icao="ZZZ", icao_callsign="BAW117")
        assert airline_icao_from_flight(flight) == "BAW"

    def test_malformed_operator_ignored(self):
        flight = Flight(operator_icao="G-ABCD", icao_callsign="BAW117")
        assert airline_icao_from_flight(flight) == "BAW"

    def test_operator_strips_whitespace_and_case(self):
        assert airline_icao_from_flight(Flight(operator_icao="  ein  ")) == "EIN"


# ---------------------------------------------------------------------------
# AirlineLogoWidget
# ---------------------------------------------------------------------------


def _make_panel_and_canvas():
    panel = MagicMock()
    canvas = MagicMock()
    return panel, canvas


class TestAirlineLogoWidget:
    def test_width_is_0_before_draw(self):
        panel, _ = _make_panel_and_canvas()
        widget = AirlineLogoWidget(panel)
        assert widget.width == 0
        assert widget.icon_drawn is False

    def test_width_is_16_after_icon_drawn(self):
        panel, canvas = _make_panel_and_canvas()
        widget = AirlineLogoWidget(panel)
        widget.draw(canvas, Flight(airline_icao="BCO"))
        assert widget.width == 16
        assert widget.icon_drawn is True

    def test_draw_blanks_then_draws_image(self):
        panel, canvas = _make_panel_and_canvas()
        widget = AirlineLogoWidget(panel)
        # BCO icon exists in assets/lookups/airline_logos_16/
        flight = Flight(airline_icao="BCO")
        widget.draw(canvas, flight)
        # Should have blanked the region (set_pixel calls) then drawn the image
        assert panel.set_pixel.called
        assert panel.draw_image.called

    def test_draw_once_skips_repaint(self):
        panel, canvas = _make_panel_and_canvas()
        widget = AirlineLogoWidget(panel)
        flight = Flight(airline_icao="BCO")
        widget.draw(canvas, flight)
        panel.reset_mock()
        # Second draw with same airline_icao - should skip
        widget.draw(canvas, flight)
        assert not panel.set_pixel.called
        assert not panel.draw_image.called

    def test_reset_forces_repaint(self):
        panel, canvas = _make_panel_and_canvas()
        widget = AirlineLogoWidget(panel)
        flight = Flight(airline_icao="BCO")
        widget.draw(canvas, flight)
        panel.reset_mock()
        widget.reset()
        widget.draw(canvas, flight)
        assert panel.set_pixel.called
        assert panel.draw_image.called

    def test_flight_change_repaints(self):
        panel, canvas = _make_panel_and_canvas()
        widget = AirlineLogoWidget(panel)
        widget.draw(canvas, Flight(airline_icao="BCO"))
        panel.reset_mock()
        widget.draw(canvas, Flight(airline_icao="AAL"))
        assert panel.set_pixel.called
        assert panel.draw_image.called

    def test_missing_icon_no_draw(self):
        panel, canvas = _make_panel_and_canvas()
        widget = AirlineLogoWidget(panel)
        # QQQ icon file does not exist - no outline, no image, width=0
        widget.draw(canvas, Flight(airline_icao="QQQ"))
        assert panel.set_pixel.called  # blanks the region
        assert not panel.draw_image.called
        assert not panel.draw_line.called
        assert widget.width == 0
        assert widget.icon_drawn is False

    def test_empty_airline_icao_no_draw(self):
        panel, canvas = _make_panel_and_canvas()
        widget = AirlineLogoWidget(panel)
        widget.draw(canvas, Flight())
        assert not panel.draw_image.called
        assert not panel.draw_line.called
        assert widget.width == 0
        assert widget.icon_drawn is False

    def test_callsign_fallback_missing_icon_no_draw(self):
        panel, canvas = _make_panel_and_canvas()
        widget = AirlineLogoWidget(panel)
        # No airline_icao, callsign prefix is alphabetic but has no matching icon
        widget.draw(canvas, Flight(icao_callsign="QQQ999"))
        assert not panel.draw_image.called
        assert not panel.draw_line.called
        assert widget.width == 0
        assert widget.icon_drawn is False

    def test_callsign_fallback_non_airline_no_draw(self):
        panel, canvas = _make_panel_and_canvas()
        widget = AirlineLogoWidget(panel)
        # GAF (German Air Force) is a non-commercial operator - rejected
        # by the blocklist, so no icon is drawn even if a logo file existed.
        widget.draw(canvas, Flight(icao_callsign="GAF123"))
        assert not panel.draw_image.called
        assert not panel.draw_line.called
        assert widget.width == 0
        assert widget.icon_drawn is False

    def test_repeat_draws_resolve_once(self, monkeypatch):
        # draw() is called on every panel frame by the draw loop, but the
        # resolver's diagnostics used to re-log per frame for flights with
        # no airline (issue #144).  While the flight fields the resolver
        # reads are unchanged, resolution must be skipped entirely.
        panel, canvas = _make_panel_and_canvas()
        widget = AirlineLogoWidget(panel)
        state = {"count": 0}

        def fake_resolve(flight):
            state["count"] += 1
            return ""

        monkeypatch.setattr(airline_logo, "airline_icao_from_flight", fake_resolve)
        flight = Flight(icao_callsign="N894AE")
        for _ in range(3):
            widget.draw(canvas, flight)
        assert state["count"] == 1

    def test_flight_data_change_reruns_resolution(self, monkeypatch):
        panel, canvas = _make_panel_and_canvas()
        widget = AirlineLogoWidget(panel)
        state = {"count": 0}

        def fake_resolve(flight):
            state["count"] += 1
            return ""

        monkeypatch.setattr(airline_logo, "airline_icao_from_flight", fake_resolve)
        widget.draw(canvas, Flight(icao_callsign="N894AE"))
        assert state["count"] == 1
        # An identical redraw skips resolution entirely.
        widget.draw(canvas, Flight(icao_callsign="N894AE"))
        assert state["count"] == 1
        # A changed callsign must re-run resolution...
        widget.draw(canvas, Flight(icao_callsign="N123AB"))
        assert state["count"] == 2
        # ...as must a changed operator code.
        widget.draw(canvas, Flight(operator_icao="EIN"))
        assert state["count"] == 3

    def test_reset_reruns_resolution(self, monkeypatch):
        panel, canvas = _make_panel_and_canvas()
        widget = AirlineLogoWidget(panel)
        state = {"count": 0}

        def fake_resolve(flight):
            state["count"] += 1
            return ""

        monkeypatch.setattr(airline_logo, "airline_icao_from_flight", fake_resolve)
        flight = Flight(icao_callsign="N894AE")
        widget.draw(canvas, flight)
        widget.reset()
        widget.draw(canvas, flight)
        assert state["count"] == 2


class TestAirlineLogoBackground:
    """The white chip option flattens the transparent logo onto white.

    Both chips flatten: on the black chip a partially transparent stroke
    pixel must arrive coverage-weighted (dimmed), never at its raw stroke
    colour - the drivers that skip transparent pixels draw unblended, and
    hot anti-aliased pixels are what a passthrough would show them.
    """

    # ENY (the issue's Envoy thumb) has fully transparent background pixels,
    # so both settings have a visible effect on the drawn chip.
    CODE = "ENY"

    def _draw(self, background):
        """Draw the ENY flight once; return the image draw_image received."""
        panel, canvas = _make_panel_and_canvas()
        widget = AirlineLogoWidget(panel, background=background)
        widget.draw(canvas, Flight(airline_icao=self.CODE))
        assert widget.icon_drawn
        image = panel.draw_image.call_args.args[3]
        return image

    @staticmethod
    def _transparent_sample():
        """A (x, y) the raw ENY thumbnail covers with straight alpha zero."""
        from utilities.lookup_data import LOOKUPS_DIR

        with Image.open(
            LOOKUPS_DIR / "airline_logos_16" / f"{TestAirlineLogoBackground.CODE}.png"
        ) as raw:
            pixels = raw.convert("RGBA").load()
        for y in range(16):
            for x in range(16):
                if pixels[x, y][3] == 0:
                    return x, y
        raise AssertionError("expected a transparent pixel in the ENY thumb")

    def test_white_chip_is_opaque(self):
        image = self._draw("white")
        assert image.size == (16, 16)
        # Flattening: every pixel of the drawn chip is opaque...
        assert all(
            image.getpixel((x, y))[3] == 255 for x in range(16) for y in range(16)
        )
        # ...and where the original thumbnail is transparent the chip
        # shows white - the logo rides on a solid white square.
        assert any(
            image.getpixel((x, y)) == (255, 255, 255, 255)
            for x in range(16)
            for y in range(16)
        )

    def test_black_chip_is_opaque(self):
        # The black chip flattens too, so every driver - the two that skip
        # transparent pixels and the one that blends them - receives the
        # same opaque coverage-weighted image.
        image = self._draw("black")
        assert all(
            image.getpixel((x, y))[3] == 255 for x in range(16) for y in range(16)
        )

    def test_chips_follow_their_background(self):
        x, y = self._transparent_sample()
        black = self._draw("black")
        white = self._draw("white")
        # At the thumb's transparent pixels the chip colour shows through,
        # weighted by zero coverage: pure background on both chips.
        assert black.getpixel((x, y)) == (0, 0, 0, 255)
        assert white.getpixel((x, y)) == (255, 255, 255, 255)

    def test_unknown_background_behaves_like_black(self):
        image = self._draw("sepia")
        assert all(
            image.getpixel((x, y))[3] == 255 for x in range(16) for y in range(16)
        )


class TestNullWidget:
    def test_width_is_0(self):
        assert NullWidget().width == 0

    def test_draw_is_noop(self):
        panel, canvas = _make_panel_and_canvas()
        widget = NullWidget()
        widget.draw(canvas, Flight(airline_icao="BAW"))
        assert not panel.set_pixel.called
        assert not panel.draw_image.called

    def test_reset_is_noop(self):
        widget = NullWidget()
        widget.reset()  # should not raise


# ---------------------------------------------------------------------------
# make_label
# ---------------------------------------------------------------------------


class TestMakeLabel:
    def test_style_0_returns_short_code_label(self, monkeypatch):
        cfg = MagicMock()
        cfg.airport_display_style = 0
        panel, _ = _make_panel_and_canvas()
        label = make_label(cfg, panel)
        assert isinstance(label, ShortCodeLabel)

    def test_style_1_returns_full_name_label(self):
        cfg = MagicMock()
        cfg.airport_display_style = 1
        panel, _ = _make_panel_and_canvas()
        label = make_label(cfg, panel)
        assert isinstance(label, FullNameLabel)

    def test_style_4_returns_full_name_label(self):
        cfg = MagicMock()
        cfg.airport_display_style = 4
        panel, _ = _make_panel_and_canvas()
        label = make_label(cfg, panel)
        assert isinstance(label, FullNameLabel)


# ---------------------------------------------------------------------------
# ShortCodeLabel
# ---------------------------------------------------------------------------


class TestShortCodeLabel:
    def test_loop_completed_after_draw(self):
        panel, canvas = _make_panel_and_canvas()
        # draw_text returns advance width; mock it to return small ints
        panel.draw_text.side_effect = lambda *a, **k: 5
        label = ShortCodeLabel(panel)
        assert label.loop_completed is False
        flight = Flight(origin="GLA", destination="LHR")
        label.draw(canvas, flight, 1, 63)
        assert label.loop_completed is True

    def test_reset_clears_loop_completed(self):
        panel, canvas = _make_panel_and_canvas()
        panel.draw_text.side_effect = lambda *a, **k: 5
        label = ShortCodeLabel(panel)
        label.draw(canvas, Flight(origin="GLA", destination="LHR"), 1, 63)
        label.reset()
        assert label.loop_completed is False

    def test_text_origin_shifts_with_icon(self):
        panel, canvas = _make_panel_and_canvas()
        panel.draw_text.side_effect = lambda *a, **k: 5
        label = ShortCodeLabel(panel)
        label.draw(canvas, Flight(origin="GLA", destination="LHR"), 17, 47)
        # First draw_text call should be at x=17 (the text_x_origin)
        first_call_args = panel.draw_text.call_args_list[0]
        assert first_call_args[0][2] == 17  # x argument position


class TestShortCodeFontSelection:
    """4-char codes (ICAO / FAA local) drop to the compact font.

    Plan: 4-char airport codes - D3/D4 decisions.  If EITHER end of the
    journey is 4 characters, both ends render compact so the pair looks
    even.
    """

    base, base_bold, compact = object(), object(), object()

    def test_three_char_home_uses_bold(self):
        assert (
            _code_font(True, False, self.base, self.base_bold, self.compact)
            is self.base_bold
        )

    def test_three_char_non_home_uses_base(self):
        assert (
            _code_font(False, False, self.base, self.base_bold, self.compact)
            is self.base
        )

    def test_pair_compact_forces_compact(self):
        assert (
            _code_font(True, True, self.base, self.base_bold, self.compact)
            is self.compact
        )
        assert (
            _code_font(False, True, self.base, self.base_bold, self.compact)
            is self.compact
        )

    def test_display_code_keeps_three_and_four_chars(self):
        assert _display_code("GLA") == "GLA"
        assert _display_code("98KY") == "98KY"

    def test_display_code_truncates_longer_codes(self):
        # >4-char local codes are administrative numbering; truncate.
        assert _display_code("SP0002") == "SP00"

    def test_blank_filler_untouched(self):
        assert _display_code("???") == "???"

    def _draw(self, origin, destination, text_x_origin=1, icon_required=False):
        panel, canvas = _make_panel_and_canvas()
        panel.draw_text.side_effect = lambda *a, **k: 24
        label = ShortCodeLabel(panel)
        label.draw(
            canvas,
            Flight(origin=origin, destination=destination),
            text_x_origin,
            63 if text_x_origin == 1 else 47,
            icon_required=icon_required,
        )
        return [call.args[1] for call in panel.draw_text.call_args_list]

    def test_draw_font_matrix_no_logo(self):
        from setup import fonts

        # (origin, destination): if either is 4-char, both render compact.
        cases = {
            ("GLA", "LHR"): [fonts.large, fonts.large],
            ("GLA", "98KY"): [fonts.regular, fonts.regular],
            ("98KY", "LHR"): [fonts.regular, fonts.regular],
            ("98KY", "0I8"): [fonts.regular, fonts.regular],
        }
        for (origin, destination), expected in cases.items():
            assert self._draw(origin, destination) == expected, (
                f"{origin}->{destination}"
            )

    def test_draw_font_matrix_with_logo(self):
        from setup import fonts

        assert self._draw("GLA", "LHR", text_x_origin=17, icon_required=True) == [
            fonts.medium,
            fonts.medium,
        ]
        assert self._draw("98KY", "0I8", text_x_origin=17, icon_required=True) == [
            fonts.small,
            fonts.small,
        ]

    def _draw_with_cfg(
        self, origin, destination, data, text_x_origin=1, icon_required=False
    ):
        from setup.configuration import Config

        panel, canvas = _make_panel_and_canvas()
        panel.draw_text.side_effect = lambda *a, **k: 24
        test_cfg = Config.__new__(Config)
        test_cfg.data_store = data
        label = ShortCodeLabel(panel, test_cfg)
        label.draw(
            canvas,
            Flight(origin=origin, destination=destination),
            text_x_origin,
            63 if text_x_origin == 1 else 47,
            icon_required=icon_required,
        )
        return [(call.args[5], call.args[1]) for call in panel.draw_text.call_args_list]

    def test_icao_format_converts_codes(self):
        from setup import fonts

        # 4-char ICAO codes always render as the compact pair - the
        # same rule 4-char FAA/ICAO codes already followed in IATA mode.
        pairs = self._draw_with_cfg("GLA", "LHR", {"airport_code_format": "icao"})
        assert dict(pairs) == {"EGPF": fonts.regular, "EGLL": fonts.regular}

    def test_iata_format_keeps_codes(self):
        from setup import fonts

        pairs = self._draw_with_cfg("GLA", "LHR", {"airport_code_format": "iata"})
        assert dict(pairs) == {"GLA": fonts.large, "LHR": fonts.large}

    def test_icao_format_unknown_code_untouched(self):
        # FR24's QQQ filler is not in the reverse table; it renders as-is.
        from setup import fonts

        pairs = self._draw_with_cfg("QQQ", "GLA", {"airport_code_format": "icao"})
        assert dict(pairs) == {"QQQ": fonts.regular, "EGPF": fonts.regular}

    def test_iata_format_home_code_bold(self):
        # Home comparison happens on display codes; the default format
        # keeps bold-home working exactly as before.
        from setup import fonts

        pairs = self._draw_with_cfg(
            "GLA",
            "LHR",
            {"airport_code_format": "iata", "home_airport_code": "GLA"},
        )
        assert dict(pairs) == {"GLA": fonts.large_bold, "LHR": fonts.large}


class TestShortCodeGeometry:
    """Real font metrics: 4-char codes must clear arrow and panel edge.

    Panel is 64px wide; no-icon text starts at x=1 (origin x1, arrow
    columns x29-x32, destination x40); icon-mode text starts at x=17
    (origin x17, arrow x39-x41, destination x44).
    """

    def test_four_char_no_icon_clears_arrow_and_panel(self):
        from setup import fonts

        w = fonts.regular.text_width("98KY")
        assert w == 24  # identical footprint to 3 x 8px
        assert 1 + w <= 1 + _ARROW_TIP_OFFSET - _ARROW_WIDTH
        assert 1 + _DEST_OFFSET + w <= 64

    def test_three_char_no_icon_unchanged(self):
        from setup import fonts

        w = fonts.large.text_width("GLA")
        assert w == 24
        assert 1 + _DEST_OFFSET + w <= 64

    def test_four_char_icon_clears_arrow_and_panel(self):
        from setup import fonts

        w = fonts.small.text_width("98KY")
        assert w == 20  # identical footprint to 3 x 7px
        assert 17 + w <= 17 + 25 - _ARROW_WIDTH_SMALL
        assert 17 + 27 + w <= 64

    def test_mixed_pair_compact_sizes_fit(self):
        # In a mixed pair the 3-char side also renders compact, so it is
        # strictly narrower than the 4-char worst case already covered.
        from setup import fonts

        assert fonts.regular.text_width("GLA") <= fonts.regular.text_width("98KY")
        assert fonts.small.text_width("GLA") <= fonts.small.text_width("98KY")


# ---------------------------------------------------------------------------
# CallsignBar / AirlineNameBar / make_callsign_bar
# ---------------------------------------------------------------------------


class TestAirlineNameFromFlight:
    def test_known_airline(self):
        # BAW -> British Airways in airlines.json
        flight = Flight(airline_icao="BAW")
        assert airline_name_from_flight(flight) == "British Airways"

    def test_unknown_airline(self):
        flight = Flight(airline_icao="PPP")
        assert airline_name_from_flight(flight) == ""

    def test_empty_icao(self):
        flight = Flight()
        assert airline_name_from_flight(flight) == ""

    def test_abbreviation_default_off(self):
        flight = Flight(airline_icao="SCX")
        assert airline_name_from_flight(flight) == "Sun Country Airlines"

    def test_abbreviation_shortens_table_name(self):
        flight = Flight(airline_icao="SCX")
        assert airline_name_from_flight(flight, True) == "Sun Country"


class TestMakeCallsignBar:
    def test_callsign_mode_returns_callsign_bar(self):
        cfg = MagicMock()
        cfg.info_bar_mode = "callsign"
        panel, _ = _make_panel_and_canvas()
        bar = make_callsign_bar(cfg, panel)
        assert isinstance(bar, CallsignBar)

    def test_airline_mode_returns_airline_name_bar(self):
        cfg = MagicMock()
        cfg.info_bar_mode = "airline"
        panel, _ = _make_panel_and_canvas()
        bar = make_callsign_bar(cfg, panel)
        assert isinstance(bar, AirlineNameBar)


class TestCallsignBar:
    def test_draw_callsign_text(self):
        panel, canvas = _make_panel_and_canvas()
        panel.draw_text.side_effect = lambda *a, **k: 5
        bar = CallsignBar(panel)
        flights = [Flight(callsign="BAW123")]
        bar.draw(canvas, flights, 0)
        assert panel.draw_text.called
        assert panel.draw_square.called  # background blank

    def test_cached_redraw_skips(self):
        panel, canvas = _make_panel_and_canvas()
        panel.draw_text.side_effect = lambda *a, **k: 5
        bar = CallsignBar(panel)
        flights = [Flight(callsign="BAW123")]
        bar.draw(canvas, flights, 0)
        panel.reset_mock()
        bar.draw(canvas, flights, 0)
        assert not panel.draw_text.called
        assert not panel.draw_square.called

    def test_reset_clears_cache(self):
        panel, canvas = _make_panel_and_canvas()
        panel.draw_text.side_effect = lambda *a, **k: 5
        bar = CallsignBar(panel)
        flights = [Flight(callsign="BAW123")]
        bar.draw(canvas, flights, 0)
        panel.reset_mock()
        bar.reset()
        bar.draw(canvas, flights, 0)
        assert panel.draw_text.called

    def test_draws_index_for_multiple_flights(self):
        panel, canvas = _make_panel_and_canvas()
        panel.draw_text.side_effect = lambda *a, **k: 5
        bar = CallsignBar(panel)
        flights = [Flight(callsign="BAW123"), Flight(callsign="UAL456")]
        bar.draw(canvas, flights, 0)
        # The last draw_text call should be the N/M index
        last_call = panel.draw_text.call_args_list[-1]
        assert "1/2" in last_call[0]


class TestAirlineNameBar:
    def test_creates_scroller_on_first_draw(self):
        panel, canvas = _make_panel_and_canvas()
        panel.draw_text.side_effect = lambda *a, **k: 5
        bar = AirlineNameBar(panel)
        flights = [Flight(airline_icao="BAW")]
        bar.draw(canvas, flights, 0)
        assert bar.scroller is not None
        assert panel.draw_square.called  # background blank

    def test_rebuilds_scroller_on_flight_change(self):
        panel, canvas = _make_panel_and_canvas()
        panel.draw_text.side_effect = lambda *a, **k: 5
        bar = AirlineNameBar(panel)
        flights = [
            Flight(icao_callsign="BAW123", airline_icao="BAW"),
            Flight(icao_callsign="UAL456", airline_icao="UAL"),
        ]
        bar.draw(canvas, flights, 0)
        first_scroller = bar.scroller
        bar.draw(canvas, flights, 1)
        assert bar.scroller is not first_scroller

    def test_reset_clears_scroller(self):
        panel, canvas = _make_panel_and_canvas()
        panel.draw_text.side_effect = lambda *a, **k: 5
        bar = AirlineNameBar(panel)
        flights = [Flight(airline_icao="BAW")]
        bar.draw(canvas, flights, 0)
        bar.reset()
        assert bar.scroller is None

    def test_unknown_airline_falls_back_to_callsign(self):
        panel, canvas = _make_panel_and_canvas()
        panel.draw_text.side_effect = lambda *a, **k: 5
        cfg = MagicMock()
        cfg.info_bar_mode = "callsign"
        cfg.callsign_space = False
        bar = AirlineNameBar(panel, cfg)
        # PPP is not in airlines.json; falls back to the display callsign
        flights = [Flight(airline_icao="PPP", callsign="PPP123")]
        bar.draw(canvas, flights, 0)
        assert bar.scroller is not None
        # The spans should reconstruct the callsign (split by colour)
        assert "".join(s.text for s in bar.spans) == "PPP123"

    def test_rebuilds_scroller_when_flight_count_changes(self):
        """The scroller width depends on flight_count (index area reserved
        when >1 flight).  Dropping to a single flight must rebuild the
        scroller at full width even when the displayed flight_id is
        unchanged - otherwise the bar keeps its narrow width and leaves
        a blank gap where the N/M index used to be.
        """
        panel, canvas = _make_panel_and_canvas()
        panel.draw_text.side_effect = lambda *a, **k: 5
        bar = AirlineNameBar(panel)
        # Two flights sharing the same flight_id (e.g. duplicate feed
        # entries) - callsigns_match sees the set change only via length.
        flights_two = [
            Flight(icao_callsign="BAW123", airline_icao="BAW"),
            Flight(icao_callsign="BAW123", airline_icao="BAW"),
        ]
        bar.draw(canvas, flights_two, 0)
        narrow_scroller = bar.scroller
        assert narrow_scroller is not None
        narrow_width = narrow_scroller.width

        # Rescan drops to a single flight with the same flight_id.
        flights_one = [Flight(icao_callsign="BAW123", airline_icao="BAW")]
        bar.draw(canvas, flights_one, 0)
        assert bar.scroller is not narrow_scroller
        assert bar.scroller.width > narrow_width


class TestSpacedCallsign:
    """Optional short space at every letter/number boundary in a callsign."""

    SHORT_SPACE = chr(CHAR_SHORT_SPACE_2PX)

    def test_spaces_every_letter_digit_boundary(self):
        assert spaced_callsign("AS12RF34", True) == (
            f"AS{self.SHORT_SPACE}12{self.SHORT_SPACE}RF{self.SHORT_SPACE}34"
        )

    def test_spaces_simple_callsigns(self):
        assert spaced_callsign("BAW123", True) == f"BAW{self.SHORT_SPACE}123"
        assert spaced_callsign("BA123", True) == f"BA{self.SHORT_SPACE}123"

    def test_spaces_digit_letter_boundaries(self):
        # Registrations and alphanumeric tails space each way:
        # N24PA -> "N 24 PA"
        assert (
            spaced_callsign("N24PA", True)
            == f"N{self.SHORT_SPACE}24{self.SHORT_SPACE}PA"
        )
        assert (
            spaced_callsign("RYR46DB", True)
            == f"RYR{self.SHORT_SPACE}46{self.SHORT_SPACE}DB"
        )
        assert (
            spaced_callsign("BAW7FB", True)
            == f"BAW{self.SHORT_SPACE}7{self.SHORT_SPACE}FB"
        )

    def test_disabled_leaves_callsign_untouched(self):
        assert spaced_callsign("BAW123", False) == "BAW123"
        assert spaced_callsign("AS12RF34", False) == "AS12RF34"

    def test_no_boundaries_left_untouched(self):
        # All letters, all digits, punctuation-separated codes, empty string.
        for callsign in ("7700", "BAW", "123", "N/A", "G-ABCD", ""):
            assert spaced_callsign(callsign, True) == callsign

    def test_callsign_bar_draws_space_when_enabled(self):
        panel, canvas = _make_panel_and_canvas()
        panel.draw_text.side_effect = lambda *a, **k: 5
        cfg = MagicMock()
        cfg.callsign_space = True
        bar = CallsignBar(panel, cfg)
        bar.draw(canvas, [Flight(callsign="BAW123")], 0)
        drawn = "".join(str(call.args[5]) for call in panel.draw_text.call_args_list)
        assert self.SHORT_SPACE in drawn

    def test_callsign_bar_without_space_keeps_flat_text(self):
        panel, canvas = _make_panel_and_canvas()
        panel.draw_text.side_effect = lambda *a, **k: 5
        cfg = MagicMock()
        cfg.callsign_space = False
        bar = CallsignBar(panel, cfg)
        bar.draw(canvas, [Flight(callsign="BAW123")], 0)
        drawn = "".join(str(call.args[5]) for call in panel.draw_text.call_args_list)
        assert "BAW123" in drawn
        assert self.SHORT_SPACE not in drawn

    def test_callsign_airline_mode_spans_carry_space(self):
        panel, canvas = _make_panel_and_canvas()
        panel.draw_text.side_effect = lambda *a, **k: 5
        cfg = MagicMock()
        cfg.info_bar_mode = "callsign_airline"
        cfg.callsign_space = True
        bar = AirlineNameBar(panel, cfg)
        # PPP is not in airlines.json, so the callsign is displayed alone
        bar.draw(canvas, [Flight(airline_icao="PPP", callsign="AS12RF34")], 0)
        assert "".join(s.text for s in bar.spans) == (
            f"AS{self.SHORT_SPACE}12{self.SHORT_SPACE}RF{self.SHORT_SPACE}34"
        )


class TestWideSpaceAfterY:
    """Boundaries after an upper-case "Y" take the 3px blank.

    The Y glyph fills its whole advance with no trailing blank column, so
    without the wider blank the letters/numbers gap after a "Y" is one
    column narrower than after any other letter (issue #165).  Every code
    below is invented - the point is every position a "Y" can sit in, not
    any real airline.
    """

    SHORT_SPACE = chr(CHAR_SHORT_SPACE_2PX)
    WIDE_SPACE = chr(CHAR_SHORT_SPACE_3PX)

    def test_boundary_after_other_letters_keeps_the_narrow_space(self):
        assert spaced_callsign("QX123", True) == f"QX{self.SHORT_SPACE}123"
        assert spaced_callsign("XQ123", True) == f"XQ{self.SHORT_SPACE}123"

    def test_boundary_after_uppercase_y_takes_the_wide_space(self):
        assert spaced_callsign("QY123", True) == f"QY{self.WIDE_SPACE}123"
        assert spaced_callsign("XY3028", True) == f"XY{self.WIDE_SPACE}3028"

    def test_position_matrix(self):
        """Every Y position: start, middle, end, repeated, and absent."""
        cases = [
            # Y flush against digits: the wide blank carries the whole gap.
            ("Y123", f"Y{self.WIDE_SPACE}123"),
            # Digits flowing into a Y keep the narrow blank, and nothing is
            # appended after the trailing Y - the string just ends there.
            ("123Y", f"123{self.SHORT_SPACE}Y"),
            ("ABC123Y", f"ABC{self.SHORT_SPACE}123{self.SHORT_SPACE}Y"),
            # Y between two digit runs: narrow inbound, wide outbound.
            ("12Y34", f"12{self.SHORT_SPACE}Y{self.WIDE_SPACE}34"),
            # Ys at every other position: wide out of each one, narrow
            # back in between the digits and the next Y.
            (
                "Y1Y2Y3",
                (
                    f"Y{self.WIDE_SPACE}1{self.SHORT_SPACE}"
                    f"Y{self.WIDE_SPACE}2{self.SHORT_SPACE}"
                    f"Y{self.WIDE_SPACE}3"
                ),
            ),
            # Repeated Ys are one letter run: the Ys sit unspaced against
            # each other and only the boundary out of the last one widens.
            ("YY123", f"YY{self.WIDE_SPACE}123"),
            (
                "YYY12YY34",
                (f"YYY{self.WIDE_SPACE}12{self.SHORT_SPACE}YY{self.WIDE_SPACE}34"),
            ),
            # A Y followed by letters is not a boundary at all.
            ("YABC", "YABC"),
            ("123YABC456", f"123{self.SHORT_SPACE}YABC{self.SHORT_SPACE}456"),
            # Punctuation blocks boundary detection on both sides.
            ("Y-123", "Y-123"),
            # One of everything: narrow each way except out of the Y.
            (
                "A1Y2B3",
                (
                    f"A{self.SHORT_SPACE}1{self.SHORT_SPACE}Y"
                    f"{self.WIDE_SPACE}2{self.SHORT_SPACE}B{self.SHORT_SPACE}3"
                ),
            ),
            # The reported shape in invented letters: wide out of every Y,
            # narrow everywhere else.
            (
                "Y12Y34Y56Y78",
                (
                    f"Y{self.WIDE_SPACE}12{self.SHORT_SPACE}Y"
                    f"{self.WIDE_SPACE}34{self.SHORT_SPACE}Y"
                    f"{self.WIDE_SPACE}56{self.SHORT_SPACE}Y{self.WIDE_SPACE}78"
                ),
            ),
        ]
        for callsign, expected in cases:
            assert spaced_callsign(callsign, True) == expected, callsign

    def test_lowercase_y_keeps_the_narrow_space(self):
        # Only the upper-case Y glyph fills its advance width, and the
        # callsign bar draws upper-case text, so lower-case keeps 2px.
        assert spaced_callsign("qy123", True) == f"qy{self.SHORT_SPACE}123"
        assert spaced_callsign("Qy123", True) == f"Qy{self.SHORT_SPACE}123"

    def test_blank_count_matches_boundary_count(self):
        """Exactly one blank per letter/number edge, never two or zero."""
        for code in (
            "Y1",
            "YY12",
            "9Y8Y7Y6",
            "1Y2Y3YY456",
            "XY12Z3Y4",
            "QY1RY2S3Y4",
        ):
            blanks = [
                c
                for c in spaced_callsign(code, True)
                if c in (self.SHORT_SPACE, self.WIDE_SPACE)
            ]
            expected = len(CALLSIGN_ALNUM_BOUNDARY.findall(code))
            assert len(blanks) == expected, (code, blanks)

    def test_wide_blank_only_ever_follows_a_y(self):
        for code in (
            "Y1",
            "YY12",
            "9Y8Y7Y6",
            "1Y2Y3YY456",
            "XY12Z3Y4",
            "QY1RY2S3Y4",
            "Y12Y34Y56Y78",
        ):
            result = spaced_callsign(code, True)
            for i, ch in enumerate(result):
                if ch == self.WIDE_SPACE:
                    assert result[i - 1] == "Y", (code, result)

    def test_disabled_leaves_y_codes_untouched(self):
        for code in ("Y1", "YY12", "Y1Y2Y3", "123Y456"):
            assert spaced_callsign(code, False) == code

    def test_no_blank_after_a_trailing_y(self):
        result = spaced_callsign("AB12Y", True)
        assert result == f"AB{self.SHORT_SPACE}12{self.SHORT_SPACE}Y"
        assert result[-1] == "Y"

    def test_callsign_bar_draws_the_wide_blank_after_y(self):
        panel, canvas = _make_panel_and_canvas()
        panel.draw_text.side_effect = lambda *a, **k: 5
        cfg = MagicMock()
        cfg.callsign_space = True
        bar = CallsignBar(panel, cfg)
        bar.draw(canvas, [Flight(callsign="QY123")], 0)
        drawn = "".join(str(call.args[5]) for call in panel.draw_text.call_args_list)
        assert self.WIDE_SPACE in drawn
        assert self.SHORT_SPACE not in drawn

    def test_callsign_bar_draws_the_narrow_blank_without_y(self):
        panel, canvas = _make_panel_and_canvas()
        panel.draw_text.side_effect = lambda *a, **k: 5
        cfg = MagicMock()
        cfg.callsign_space = True
        bar = CallsignBar(panel, cfg)
        bar.draw(canvas, [Flight(callsign="QX123")], 0)
        drawn = "".join(str(call.args[5]) for call in panel.draw_text.call_args_list)
        assert self.SHORT_SPACE in drawn
        assert self.WIDE_SPACE not in drawn


# ---------------------------------------------------------------------------
# build_spans - mode selection (0=model, 1=telemetry, 2=custom)
# ---------------------------------------------------------------------------


class TestBuildSpans:
    """Verify build_spans() dispatches to the correct span builder."""

    def _make_scene(self, flights):
        """Build a minimal FlightScene with mocked panel/canvas."""
        from scenes.flight.flight_scene import FlightScene

        panel, canvas = _make_panel_and_canvas()
        panel.draw_text.side_effect = lambda *a, **k: 5
        overhead = MagicMock()
        overhead.error = None
        overhead.new_data = False
        overhead.data = []
        overhead.processing = False
        scene = FlightScene(canvas, panel, overhead, refresh_interval=60)
        scene.flights = flights
        return scene

    def test_mode_0_returns_model_spans(self):
        from setup import fonts

        scene = self._make_scene([Flight(plane="Boeing 787")])
        cfg = MagicMock()
        cfg.details = 0
        cfg.details_correct_casing = False
        spans = scene.build_spans(cfg)
        assert len(spans) == 1
        assert spans[0].text == "BOEING 787"
        # The legacy all-caps look draws in the tall 6x12 regular font,
        # the way the early editions did.
        assert spans[0].font is fonts.regular

    def test_mode_0_mixed_case_when_enabled(self):
        from setup import fonts

        scene = self._make_scene([Flight(plane="Boeing 787")])
        cfg = MagicMock()
        cfg.details = 0
        cfg.details_correct_casing = True
        spans = scene.build_spans(cfg)
        assert len(spans) == 1
        # Already mixed case: the spelling passes through unchanged.
        assert spans[0].text == "Boeing 787"
        # Correct casing changes the casing only, not the font.
        assert spans[0].font is fonts.small

    def test_mode_0_corrects_block_capital_name(self):
        from setup import fonts

        scene = self._make_scene([Flight(plane="BOEING 737-800", icao_type="B738")])
        cfg = MagicMock()
        cfg.details = 0
        cfg.details_correct_casing = True
        spans = scene.build_spans(cfg)
        assert spans[0].text == "Boeing 737-800"
        assert spans[0].font is fonts.small

    def test_mode_0_mixed_case_leaves_short_initialisms_alone(self):
        scene = self._make_scene([Flight(plane="BOEING 737-800 BCF", icao_type="B738")])
        cfg = MagicMock()
        cfg.details = 0
        cfg.details_correct_casing = True
        spans = scene.build_spans(cfg)
        # Caps words re-case; the three-letter status code stays exactly
        # as supplied.
        assert spans[0].text == "Boeing 737-800 BCF"

    def test_mode_1_returns_telemetry_spans(self):
        from setup import fonts

        scene = self._make_scene(
            [Flight(altitude=38000, ground_speed=480, heading=270)]
        )
        cfg = MagicMock()
        cfg.details = 1
        cfg.details_correct_casing = False
        cfg.height_unit = "ft"
        cfg.speed_unit = "kts"
        spans = scene.build_spans(cfg)
        texts = [s.text for s in spans]
        assert "38000" in texts
        assert "480" in texts
        assert "270" in texts
        # Telemetry always uses the small symbol font, whatever the flag.
        assert all(s.font is fonts.small_symbols for s in spans)

    def test_mode_2_returns_custom_spans(self):
        scene = self._make_scene([Flight(plane="Boeing 787", callsign="BAW123")])
        cfg = MagicMock()
        cfg.details = 2
        cfg.details_correct_casing = False
        cfg.details_custom_template = "{callsign} | {plane}"
        cfg.height_unit = "ft"
        cfg.speed_unit = "kts"
        spans = scene.build_spans(cfg)
        texts = [s.text for s in spans if s.text]
        assert "BAW123" in texts
        assert "BOEING 787" in texts

    def test_mode_2_empty_template_returns_warning(self):
        from scenes.flight.custom_details import NOT_DEFINED_TEXT

        scene = self._make_scene([Flight(plane="Boeing 787")])
        cfg = MagicMock()
        cfg.details = 2
        cfg.details_correct_casing = False
        cfg.details_custom_template = ""
        cfg.height_unit = "ft"
        cfg.speed_unit = "kts"
        spans = scene.build_spans(cfg)
        assert len(spans) == 1
        assert spans[0].text == NOT_DEFINED_TEXT


class TestRegistrationCallsigns:
    """A bare aircraft registration must never resolve to an airline.

    General aviation aircraft broadcast their registration in the callsign
    field.  Stripped of its dash by the feed, G-BSFE arrives as ``GBSFE`` -
    and its first 3 characters collide with a real ICAO designator (GBS =
    Global Air Services Nigeria).
    """

    def test_uk_registration_rejected(self):
        assert airline_icao_from_flight(Flight(icao_callsign="GBSFE")) == ""

    def test_german_registration_rejected(self):
        assert airline_icao_from_flight(Flight(icao_callsign="DAIZY")) == ""

    def test_irish_registration_rejected(self):
        assert airline_icao_from_flight(Flight(icao_callsign="EIDEA")) == ""

    def test_canadian_registration_rejected(self):
        assert airline_icao_from_flight(Flight(icao_callsign="CGABC")) == ""

    def test_us_registration_rejected(self):
        # N512SP fails the alphabetic-prefix test rather than the digit test.
        assert airline_icao_from_flight(Flight(icao_callsign="N512SP")) == ""

    def test_three_letter_callsign_with_no_flight_number_rejected(self):
        assert airline_icao_from_flight(Flight(icao_callsign="GBS")) == ""

    def test_airline_callsigns_still_resolve(self):
        for callsign, expected in [
            ("BAW117", "BAW"),
            ("UAL1583", "UAL"),
            ("SHT7Z", "SHT"),
            ("EAG56R", "EAG"),
            ("EAI123", "EIN"),
        ]:
            assert airline_icao_from_flight(Flight(icao_callsign=callsign)) == expected

    def test_api_airline_icao_still_wins_for_registration_callsign(self):
        # If a provider positively identified the carrier, the registration
        # shape of the callsign is irrelevant.
        flight = Flight(airline_icao="EIN", icao_callsign="GBSFE")
        assert airline_icao_from_flight(flight) == "EIN"


class TestResolutionLogging:
    """Resolver diagnostics must not repeat per frame (issue #144).

    The draw loop calls ``AirlineLogoWidget.draw()`` on every panel frame.
    Each call used to run ``airline_icao_from_flight``, whose debug
    diagnostics re-logged for the same flight dozens of times a second -
    with a general-aviation aircraft on screen that filled the web log's
    200-entry ring in seconds.  The widget now skips resolution while the
    flight data it reads is unchanged, and the resolver's diagnostics are
    logged once per distinct callsign / operator code.
    """

    _LOGGER = "scenes.flight.airline_logo"

    @pytest.fixture(autouse=True)
    def _clear_debug_once(self):
        airline_logo._debug_once_keys.clear()
        yield
        airline_logo._debug_once_keys.clear()

    def test_registration_callsign_logged_once(self, caplog):
        flight = Flight(icao_callsign="N894AE")
        with caplog.at_level(logging.DEBUG, logger=self._LOGGER):
            airline_icao_from_flight(flight)
            airline_icao_from_flight(flight)
            airline_icao_from_flight(flight)
        assert caplog.text.count("not an airline flight identification") == 1

    def test_distinct_callsigns_log_individually(self, caplog):
        with caplog.at_level(logging.DEBUG, logger=self._LOGGER):
            airline_icao_from_flight(Flight(icao_callsign="N894AE"))
            airline_icao_from_flight(Flight(icao_callsign="GBSFE"))
        assert caplog.text.count("not an airline flight identification") == 2

    def test_widget_repeat_draws_log_once(self, caplog):
        panel, canvas = _make_panel_and_canvas()
        widget = AirlineLogoWidget(panel)
        flight = Flight(icao_callsign="N894AE")
        with caplog.at_level(logging.DEBUG, logger=self._LOGGER):
            for _ in range(50):  # ~3 seconds of a 16 fps draw loop
                widget.draw(canvas, flight)
        assert caplog.text.count("not an airline flight identification") == 1

    def test_debug_once_memo_is_bounded(self, monkeypatch, caplog):
        monkeypatch.setattr(airline_logo, "_DEBUG_ONCE_MAX", 1)
        with caplog.at_level(logging.DEBUG, logger=self._LOGGER):
            for callsign in ("N111AA", "N222BB", "N333CC"):
                airline_icao_from_flight(Flight(icao_callsign=callsign))
        assert len(airline_logo._debug_once_keys) == 1


class TestAirlineNameOwnerFallback:
    def test_owner_used_when_no_airline(self):
        flight = Flight(icao_callsign="GBSFE", owner="Leading Edge Flight Training")
        assert airline_name_from_flight(flight) == "Leading Edge Flight Training"

    def test_airline_name_preferred_over_owner(self):
        flight = Flight(icao_callsign="BAW117", owner="Some Leasing Co")
        assert airline_name_from_flight(flight) == "British Airways"

    def test_owner_used_when_code_not_in_database(self):
        # ZZZ resolves to no airline name -> owner fills the bar instead.
        flight = Flight(airline_icao="ZZZ", owner="Private Owner")
        assert airline_name_from_flight(flight) == "Private Owner"

    def test_empty_when_neither_known(self):
        assert airline_name_from_flight(Flight(icao_callsign="GBSFE")) == ""

    def test_owner_fallback_abbreviated(self):
        flight = Flight(icao_callsign="GBSFE", owner="Bering Air")
        assert airline_name_from_flight(flight, True) == "Bering"

    def test_owner_without_suffix_unchanged_when_abbreviating(self):
        flight = Flight(icao_callsign="GBSFE", owner="Leading Edge Flight Training")
        assert airline_name_from_flight(flight, True) == "Leading Edge Flight Training"


class TestAbbreviateAirline:
    """abbreviate_airline - colloquial short airline names (issue #173)."""

    def test_drops_trailing_airlines(self):
        assert abbreviate_airline("Sun Country Airlines") == "Sun Country"
        assert abbreviate_airline("United Airlines") == "United"

    def test_drops_trailing_air_lines(self):
        assert abbreviate_airline("Delta Air Lines") == "Delta"

    def test_drops_trailing_air(self):
        assert abbreviate_airline("Atlas Air") == "Atlas"

    def test_leading_air_unchanged(self):
        # The trim matches a trailing word only, so a leading "Air" survives.
        assert abbreviate_airline("Air France") == "Air France"
        assert abbreviate_airline("Air Canada") == "Air Canada"

    def test_one_word_brands_unchanged(self):
        # No whitespace before the suffix, so the words are never matched.
        assert abbreviate_airline("Ryanair") == "Ryanair"
        assert abbreviate_airline("Icelandair") == "Icelandair"

    def test_airways_unchanged(self):
        assert abbreviate_airline("British Airways") == "British Airways"

    def test_case_insensitive(self):
        assert abbreviate_airline("ONE AIR") == "ONE"
        assert abbreviate_airline("VietJet Air") == "VietJet"

    def test_short_remainder_kept_whole(self):
        # A trim leaving fewer than three characters stays untrimmed.
        assert abbreviate_airline("9 Air") == "9 Air"
        assert abbreviate_airline("F AIR") == "F AIR"
        assert abbreviate_airline("MD Air") == "MD Air"
        assert abbreviate_airline("EVA Air") == "EVA"  # three chars: allowed

    def test_group_suffix_untouched(self):
        # Beyond the reported trim, "Group"/"Holdings" stay: the suffix rule
        # only covers Airlines / Air Lines / Air.
        assert abbreviate_airline("Gemini Air Group") == "Gemini Air Group"

    def test_empty_name(self):
        assert abbreviate_airline("") == ""


class TestAirlineNameBarAbbreviate:
    """The cfg.abbreviate_airline_name flag reaches the drawn info bar."""

    @staticmethod
    def _bar(cfg_flag):
        cfg = MagicMock()
        cfg.info_bar_mode = "airline"
        cfg.abbreviate_airline_name = cfg_flag
        panel, canvas = _make_panel_and_canvas()
        bar = make_callsign_bar(cfg, panel)
        bar.draw(canvas, [Flight(airline_icao="SCX")], 0)
        return bar

    def test_spans_when_enabled(self):
        bar = self._bar(True)
        assert "".join(span.text for span in bar.spans) == "Sun Country"

    def test_spans_when_disabled(self):
        bar = self._bar(False)
        assert "".join(span.text for span in bar.spans) == "Sun Country Airlines"


# ---------------------------------------------------------------------------
# ICAO journey-code display (airport_code_format)
# ---------------------------------------------------------------------------


class TestJourneyCodeDisplay:
    def _cfg(self, **overrides):
        from setup.configuration import Config

        c = Config.__new__(Config)
        c.data_store = {"airport_code_format": "iata", **overrides}
        return c

    # -- full-name label prefix spans --

    def test_full_label_spans_convert_prefix(self):
        from scenes.flight.journey.full_label import build_journey_spans

        cfg = self._cfg(airport_code_format="icao")
        flight = Flight(
            origin="GLA",
            destination="LHR",
            origin_name="Glasgow Airport",
            destination_name="Heathrow Airport",
        )
        origin_spans, dest_spans = build_journey_spans(cfg, flight, icon_required=True)
        assert origin_spans[0].text == "EGPF"
        assert dest_spans[0].text == "EGLL"

    def test_full_label_spans_iata_unchanged(self):
        from scenes.flight.journey.full_label import build_journey_spans

        cfg = self._cfg()
        flight = Flight(origin="GLA", destination="LHR")
        origin_spans, dest_spans = build_journey_spans(cfg, flight, icon_required=True)
        assert origin_spans[0].text == "GLA"
        assert dest_spans[0].text == "LHR"

    # -- scene redraw key: flipping the format must reset the label --

    def _scene_with_spy_label(self):
        from scenes.flight.flight_scene import FlightScene
        from setup.configuration import Config

        panel, canvas = _make_panel_and_canvas()
        panel.draw_text.side_effect = lambda *a, **k: 5
        overhead = MagicMock()
        overhead.error = None
        overhead.new_data = False
        overhead.data = []
        overhead.processing = False
        scene = FlightScene(canvas, panel, overhead, refresh_interval=60)
        scene.journey_label = MagicMock()
        scene.flights = [Flight(origin="GLA", destination="LHR")]
        scene.flight_index = 0
        return scene, Config

    def test_code_format_flip_resets_journey_label(self):
        scene, Config = self._scene_with_spy_label()
        cfg = self._cfg(airport_display_style=0)

        with patch.object(Config, "instance", return_value=cfg):
            scene.draw_journey()
            assert scene.journey_label.reset.call_count == 1  # first draw

            cfg.data_store["airport_code_format"] = "icao"
            scene.draw_journey()
            assert scene.journey_label.reset.call_count == 2  # format flip

            scene.draw_journey()
            assert scene.journey_label.reset.call_count == 2  # unchanged

    def test_same_format_no_extra_reset(self):
        scene, Config = self._scene_with_spy_label()
        cfg = self._cfg(airport_display_style=0)

        with patch.object(Config, "instance", return_value=cfg):
            scene.draw_journey()
            scene.draw_journey()
            assert scene.journey_label.reset.call_count == 1


# ---------------------------------------------------------------------------
# Emergency squawk prefix (7500 / 7600 / 7700)
# ---------------------------------------------------------------------------


class TestEmergencySquawkCode:
    """Pure detection: which squawks count as an emergency."""

    def _cfg(self, show=True):
        from setup.configuration import Config

        c = Config.__new__(Config)
        c.data_store = {"show_emergency_squawk": show}
        return c

    def test_emergency_codes_detected(self):
        cfg = self._cfg()
        for code in ("7500", "7600", "7700"):
            assert emergency_squawk_code(Flight(squawk=code), cfg) == code

    def test_non_emergency_squawk_ignored(self):
        assert emergency_squawk_code(Flight(squawk="1000"), self._cfg()) == ""

    def test_empty_squawk_ignored(self):
        assert emergency_squawk_code(Flight(), self._cfg()) == ""

    def test_disabled_by_config(self):
        cfg = self._cfg(show=False)
        assert emergency_squawk_code(Flight(squawk="7700"), cfg) == ""

    def test_whitespace_stripped(self):
        assert emergency_squawk_code(Flight(squawk=" 7700 "), self._cfg()) == "7700"


class TestEmergencySquawkPrefix:
    """draw_plane_details() pins the code to the left of the scroller."""

    # The prefix draws in fonts.small - 5px digits, the size every mode
    # of the details bar uses.
    SMALL_DIGIT_WIDTH = 5

    def _make_scene(self, flights):
        from scenes.flight.flight_scene import FlightScene

        panel, canvas = _make_panel_and_canvas()
        overhead = MagicMock()
        overhead.error = None
        overhead.new_data = False
        overhead.data = []
        overhead.processing = False
        scene = FlightScene(canvas, panel, overhead, refresh_interval=60)
        scene.flights = flights
        return scene

    def _cfg(self, **overrides):
        from setup.configuration import Config

        c = Config.__new__(Config)
        c.data_store = {"show_emergency_squawk": True, **overrides}
        return c

    def _draw(self, scene, cfg):
        from setup.configuration import Config

        with patch.object(Config, "instance", return_value=cfg):
            scene.draw_plane_details()

    def test_prefix_scroller_and_narrowed_viewport(self):
        from setup import fonts

        squawk = "7700"
        prefix = len(squawk) * self.SMALL_DIGIT_WIDTH
        scene = self._make_scene([Flight(plane="Boeing 787", squawk=squawk)])

        self._draw(scene, self._cfg(details=0))

        assert scene.squawk_scroller is not None
        assert scene.squawk_scroller.x == 0
        assert scene.squawk_scroller.content_width == prefix
        # The prefix has its viewport equal to its content width and the
        # scrolling viewport starts flush after it (no gap column).
        assert scene.squawk_scroller.width == prefix
        assert scene.details_scroller.x == prefix
        assert scene.details_scroller.width == 64 - prefix
        # The prefix shares the small font the details scroller uses.
        assert scene.squawk_scroller._spans[0].font is fonts.small
        assert scene.squawk_scroller._spans[0].text == squawk

    def test_prefix_font_matches_every_mode(self):
        from setup import fonts

        # Digits are pixel-identical across the small and small-symbol
        # faces, so the prefix draws in fonts.small whatever the mode and
        # the "correct casing" setting are.
        for details, casing in (0, False), (1, False), (2, False), (2, True):
            scene = self._make_scene([Flight(squawk="7700")])
            self._draw(
                scene,
                self._cfg(details=details, details_correct_casing=casing),
            )
            span = scene.squawk_scroller._spans[0]
            assert span.font is fonts.small, (details, casing)
            assert span.text == "7700"
            assert scene.squawk_scroller.content_width == 4 * self.SMALL_DIGIT_WIDTH, (
                details,
                casing,
            )

    def test_prefix_uses_emergency_theme_colour(self):
        from setup.themes import TC, THEME_SQUAWK_EMERGENCY

        scene = self._make_scene([Flight(squawk="7600")])
        self._draw(scene, self._cfg(details=0))

        assert scene.squawk_scroller._spans[0].colour == TC(THEME_SQUAWK_EMERGENCY)

    def test_feature_off_keeps_full_width_viewport(self):
        scene = self._make_scene([Flight(plane="Boeing 787", squawk="7700")])

        self._draw(scene, self._cfg(show_emergency_squawk=False, details=0))

        assert scene.squawk_scroller is None
        assert scene.details_scroller.x == 0
        assert scene.details_scroller.width == 64

    def test_transition_to_non_emergency_restores_viewport(self):
        scene = self._make_scene([Flight(squawk="7700")])
        cfg = self._cfg(details=0)
        self._draw(scene, cfg)
        assert scene.squawk_scroller is not None
        assert scene.details_scroller.x > 0

        scene.flights = [Flight(squawk="1000")]
        self._draw(scene, cfg)

        assert scene.squawk_scroller is None
        assert scene.details_scroller.x == 0
        assert scene.details_scroller.width == 64

    def test_mode_switch_rebuilds_prefix(self):
        from setup import fonts

        squawk = "7700"
        scene = self._make_scene([Flight(squawk=squawk)])
        cfg = self._cfg(details=0)
        self._draw(scene, cfg)
        assert scene.squawk_scroller._spans[0].font is fonts.small
        assert (
            scene.squawk_scroller.content_width == len(squawk) * self.SMALL_DIGIT_WIDTH
        )

        cfg.data_store["details"] = 1
        self._draw(scene, cfg)

        assert scene.squawk_scroller._spans[0].font is fonts.small
        prefix = len(squawk) * self.SMALL_DIGIT_WIDTH
        assert scene.squawk_scroller.content_width == prefix
        assert scene.details_scroller.x == prefix

    def test_prefix_steady_state_does_not_rebuild(self):
        scene = self._make_scene([Flight(squawk="7700")])
        cfg = self._cfg(details=0)
        self._draw(scene, cfg)
        prefix, details = scene.squawk_scroller, scene.details_scroller

        self._draw(scene, cfg)

        assert scene.squawk_scroller is prefix
        assert scene.details_scroller is details

    def test_telemetry_mode_draws_prefix_before_scrolling(self):
        # Smoke: telemetry mode (small_symbols font) draws without error.
        scene = self._make_scene([Flight(squawk="7700")])
        self._draw(scene, self._cfg(details=1))

        assert scene.squawk_scroller is not None
        assert scene.squawk_scroller.content_width == 4 * self.SMALL_DIGIT_WIDTH


class TestEmergencySquawkBlink:
    """The prefix pulses between the theme colour and a darkened copy."""

    def _make_scene(self, flights):
        from scenes.flight.flight_scene import FlightScene

        panel, canvas = _make_panel_and_canvas()
        overhead = MagicMock()
        overhead.error = None
        overhead.new_data = False
        overhead.data = []
        overhead.processing = False
        scene = FlightScene(canvas, panel, overhead, refresh_interval=60)
        scene.flights = flights
        return scene

    def _cfg(self, **overrides):
        from setup.configuration import Config

        c = Config.__new__(Config)
        c.data_store = {"show_emergency_squawk": True, **overrides}
        return c

    def _draw(self, scene, cfg):
        from setup.configuration import Config

        with patch.object(Config, "instance", return_value=cfg):
            scene.draw_plane_details()

    def test_appearance_holds_bright_phase(self):
        import time

        from setup.themes import TC, THEME_SQUAWK_EMERGENCY

        scene = self._make_scene([Flight(squawk="7700")])
        self._draw(scene, self._cfg(details=0))

        assert scene.squawk_blink_dark is False
        assert scene.squawk_blink_at > time.time()
        assert scene.squawk_scroller._spans[0].colour == TC(THEME_SQUAWK_EMERGENCY)

    def test_blink_flips_to_darkened_copy(self):
        import time

        from scenes.flight.flight_scene import SQUAWK_BLINK_DARKEN

        scene = self._make_scene([Flight(squawk="7700")])
        cfg = self._cfg(details=0)
        self._draw(scene, cfg)
        bright = scene.squawk_scroller._spans[0].colour

        scene.squawk_blink_at = 0.0  # phase due now
        self._draw(scene, cfg)

        dark = scene.squawk_scroller._spans[0].colour
        assert scene.squawk_blink_dark is True
        assert dark.red == int(bright.red * SQUAWK_BLINK_DARKEN)
        assert dark.green == int(bright.green * SQUAWK_BLINK_DARKEN)
        assert dark.blue == int(bright.blue * SQUAWK_BLINK_DARKEN)
        assert dark != bright
        assert scene.squawk_blink_at > time.time()

    def test_blink_flips_back_to_theme_colour(self):
        from setup.themes import TC, THEME_SQUAWK_EMERGENCY

        scene = self._make_scene([Flight(squawk="7700")])
        cfg = self._cfg(details=0)
        self._draw(scene, cfg)
        scene.squawk_blink_at = 0.0
        self._draw(scene, cfg)  # -> dark
        scene.squawk_blink_at = 0.0
        self._draw(scene, cfg)  # -> bright again

        assert scene.squawk_blink_dark is False
        assert scene.squawk_scroller._spans[0].colour == TC(THEME_SQUAWK_EMERGENCY)

    def test_colour_does_not_flip_within_period(self):
        scene = self._make_scene([Flight(squawk="7700")])
        cfg = self._cfg(details=0)
        self._draw(scene, cfg)
        colour = scene.squawk_scroller._spans[0].colour

        self._draw(scene, cfg)

        assert scene.squawk_blink_dark is False
        assert scene.squawk_scroller._spans[0].colour == colour

    def test_blink_colour_darkens_any_theme_shade(self):
        from display.rgbpanel import Colour
        from scenes.flight.flight_scene import SQUAWK_BLINK_DARKEN, squawk_blink_colour

        colour = Colour(200, 100, 50)
        dark = squawk_blink_colour(colour, True)
        assert (dark.red, dark.green, dark.blue) == (
            int(colour.red * SQUAWK_BLINK_DARKEN),
            int(colour.green * SQUAWK_BLINK_DARKEN),
            int(colour.blue * SQUAWK_BLINK_DARKEN),
        )
        assert dark != colour
        assert squawk_blink_colour(colour, False) is colour
