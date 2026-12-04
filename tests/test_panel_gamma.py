"""Tests for gamma encoding of panel draw colours (issues #138 and #152).

Raster images are corrected once at load time (``utilities.image_gamma``);
every colour handed to a panel draw operation (text, lines, shapes, bare
pixels) is encoded exactly once at the draw boundary instead, so text and
UI shapes share the same tone scale as the images.  The simulator driver
is the concrete driver under test - the piomatter/rgbmatrix hardware
drivers share the same ``encode_rgb`` choke point but can't be imported
off-Pi (see test_panel_colour_order).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from display.bdf_font import BDFFont
from display.rgbpanel import Colour
from display.rgbpanel_simulator import SimulatorCanvas, SimulatorPanel
from utilities.image_gamma import build_lut, encode_rgb

FONTS_DIR = Path(__file__).parents[1] / "fonts"

# The shipped default exponent (Adafruit's converter value).
DEFAULT_GAMMA = 2.6


def _store(cfg, *, enabled=True, gamma=DEFAULT_GAMMA):
    """Point the patched Config singleton at the requested gamma settings."""
    cfg.data_store.update({"gamma_correction": enabled, "image_gamma": gamma})
    return cfg


class TestEncodeRgb:
    def test_disabled_returns_input(self, fresh_config):
        _store(fresh_config, enabled=False)
        assert encode_rgb(128, 42, 200) == (128, 42, 200)

    def test_default_settings_encode(self, fresh_config):
        # An empty hermetic config: gamma correction defaults ON at 2.6,
        # so production colours are encoded without any explicit setting.
        assert fresh_config.data_store == {}
        assert encode_rgb(12, 115, 150) == (0, 32, 64)

    def test_encodes_through_the_image_lut(self, fresh_config):
        _store(fresh_config)
        lut = build_lut(DEFAULT_GAMMA)
        assert encode_rgb(12, 115, 150) == (lut[12], lut[115], lut[150])

    def test_endpoints_hold(self, fresh_config):
        _store(fresh_config)
        assert encode_rgb(0, 0, 0) == (0, 0, 0)
        assert encode_rgb(255, 255, 255) == (255, 255, 255)
        assert encode_rgb(255, 0, 0) == (255, 0, 0)

    def test_identity_at_gamma_one(self, fresh_config):
        _store(fresh_config, gamma=1.0)
        assert encode_rgb(128, 64, 200) == (128, 64, 200)


class TestEncodedColourHelper:
    """The drivers' unpack+encode helper accepts Colour objects and tuples."""

    def test_accepts_colour_and_tuple(self, fresh_config):
        _store(fresh_config)
        assert SimulatorPanel._encoded_colour(Colour(128, 128, 128)) == Colour(
            42, 42, 42
        )
        assert SimulatorPanel._encoded_colour((128, 128, 128)) == Colour(42, 42, 42)

    def test_passthrough_when_disabled(self, fresh_config):
        _store(fresh_config, enabled=False)
        assert SimulatorPanel._encoded_colour((128, 128, 128)) == Colour(128, 128, 128)


class TestSimulatorDriverDraw:
    """Draw operations encode colours through the shared curve."""

    WIDTH = 8

    @pytest.fixture
    def canvas(self):
        return SimulatorCanvas(self.WIDTH, 4)

    @staticmethod
    def lit(canvas):
        return [p for p in canvas.buf if p != (0, 0, 0)]

    def test_set_pixel_encoded(self, fresh_config, canvas):
        _store(fresh_config)
        panel = SimulatorPanel()
        panel.set_pixel(canvas, 1, 2, 12, 115, 150)
        assert canvas.buf[2 * self.WIDTH + 1] == (0, 32, 64)

    def test_set_pixel_raw_when_disabled(self, fresh_config, canvas):
        _store(fresh_config, enabled=False)
        panel = SimulatorPanel()
        panel.set_pixel(canvas, 1, 2, 12, 115, 150)
        assert canvas.buf[2 * self.WIDTH + 1] == (12, 115, 150)

    def test_fill_encoded(self, fresh_config, canvas):
        _store(fresh_config)
        panel = SimulatorPanel()
        panel.fill(canvas, 128, 128, 128)
        assert set(canvas.buf) == {(42, 42, 42)}

    def test_draw_line_encoded(self, fresh_config, canvas):
        _store(fresh_config)
        panel = SimulatorPanel()
        panel.draw_line(canvas, 0, 0, 7, 0, Colour(128, 128, 128))
        assert self.lit(canvas) == [(42, 42, 42)] * self.WIDTH

    def test_draw_square_encoded(self, fresh_config, canvas):
        _store(fresh_config)
        panel = SimulatorPanel()
        panel.draw_square(canvas, 0, 0, 4, 3, Colour(128, 128, 128))
        assert set(self.lit(canvas)) == {(42, 42, 42)}

    def test_draw_text_encoded(self, fresh_config):
        _store(fresh_config)
        panel = SimulatorPanel()
        canvas = SimulatorCanvas(16, 16)
        font = BDFFont(str(FONTS_DIR / "tom-thumb.bdf"))

        drawn = panel.draw_text(canvas, font, 0, 10, (255, 128, 128), "A")

        assert drawn > 0  # the glyph advanced the pen
        assert self.lit(canvas)  # the glyph drew pixels
        assert set(self.lit(canvas)) == {(255, 42, 42)}

    def test_draw_text_raw_when_disabled(self, fresh_config):
        _store(fresh_config, enabled=False)
        panel = SimulatorPanel()
        canvas = SimulatorCanvas(16, 16)
        font = BDFFont(str(FONTS_DIR / "tom-thumb.bdf"))
        panel.draw_text(canvas, font, 0, 10, (255, 128, 128), "A")
        assert set(self.lit(canvas)) == {(255, 128, 128)}

    def test_draw_image_passthrough(self, fresh_config):
        # Rasters are gamma-corrected at load time (issue #138); draw_image
        # must copy them through untouched (no double correction).
        _store(fresh_config)
        panel = SimulatorPanel()
        canvas = SimulatorCanvas(8, 8)
        img = Image.new("RGBA", (2, 1), (128, 128, 128, 255))

        panel.draw_image(canvas, 0, 0, img)

        assert canvas.buf[0] == (128, 128, 128)
