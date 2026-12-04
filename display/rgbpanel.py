"""
RGBPanel - abstract base class for LED matrix panel drivers.

Provides a unified interface so the rest of the codebase doesn't need
to know whether it's running on a Pi 3/4 (rgbmatrix) or a Pi 5 (piomatter).

Subclasses must implement all abstract methods.

The panel framebuffer is linearly driven, so every colour an application
passes to a draw operation (text, lines, shapes, bare pixels) is gamma-
encoded by the driver at the draw boundary - the same curve and settings
as the raster-image correction in ``utilities/image_gamma``.  Raster
images are corrected at load time instead, so ``draw_image`` receives
already-corrected pixels and must not encode again.
"""

from abc import ABC, abstractmethod
from collections import namedtuple

# Colour type used across all panel drivers.
# This matches the rgbmatrix graphics.Color interface (.red, .green, .blue).
Colour = namedtuple("Colour", ["red", "green", "blue"])

# Valid HUB75 panel colour orders - every permutation of "RGB".  A colour
# order names the logical channel (R, G or B) that each of the panel's three
# physical data channels carries; most panels are "RGB", some are "RBG" or
# "BGR".
PANEL_COLOUR_ORDERS = ("RGB", "RBG", "BGR", "BRG", "GBR", "GRB")

# Valid HUB75 gpio mappings accepted by hzeller's rpi-rgb-led-matrix.
# "regular" is the library's default pinout (used by e.g. the Seengreat RGB
# Matrix Adapter Board); the two adafruit-* values are the Adafruit
# HAT/Bonnet pinout in Quality mode ("adafruit-hat-pwm" - OE driven from
# GPIO18, needing the solder bridge) and Convenience mode ("adafruit-hat").
HARDWARE_MAPPINGS = ("adafruit-hat-pwm", "adafruit-hat", "regular")


def channel_permutation(colour_order: str) -> tuple[int, int, int] | None:
    """Map a panel colour order to a framebuffer channel permutation.

    Returns the indices that remap an (..., 3) RGB framebuffer so each
    physical output channel receives the logical value it should display,
    or ``None`` for the identity ("RGB") so callers can skip the work.

    This mirrors the semantics of rgbmatrix's ``led_rgb_sequence``: the
    n-th character of the order names the logical channel carried by the
    n-th physical channel (e.g. "RBG" means channel 2 drives blue).

    Raises ValueError for anything that isn't a permutation of "RGB".
    """
    order = (colour_order or "RGB").upper()
    if sorted(order) != ["B", "G", "R"]:
        raise ValueError(f"Invalid panel colour order: {colour_order!r}")
    if order == "RGB":
        return None
    return tuple("RGB".index(c) for c in order)


class RGBPanel(ABC):
    """Abstract LED matrix panel driver."""

    @abstractmethod
    def init_matrix(
        self,
        width=64,
        height=32,
        brightness=50,
        rotation=0,
        hardware_mapping="adafruit-hat-pwm",
        gpio_slowdown=1,
        colour_order="RGB",
    ):
        """Initialise the matrix hardware. Called once at startup.

        ``hardware_mapping`` names the HUB75 gpio mapping the driver uses
        (one of :data:`HARDWARE_MAPPINGS`) so signals reach the correct
        GPIO pins on wired adapters: the Adafruit HAT/Bonnet uses one of
        the adafruit-* mappings, boards following the library's default
        pinout (e.g. the Seengreat adapter) use "regular".

        ``colour_order`` names the panel LED wiring order (a permutation
        of "RGB") so logical red/green/blue reach the correct physical
        LEDs on panels wired in a non-RGB order.
        """
        raise NotImplementedError

    @abstractmethod
    def create_canvas(self):
        """Create and return a fresh canvas (framebuffer) for drawing."""
        raise NotImplementedError

    @abstractmethod
    def load_font(self, path):
        """Load a BDF font file and return a font object."""
        raise NotImplementedError

    @abstractmethod
    def draw_text(self, canvas, font, x, y, colour, text):
        """Draw text at (x, y) with baseline at y. Returns advance width."""
        raise NotImplementedError

    @abstractmethod
    def draw_line(self, canvas, x0, y0, x1, y1, colour):
        """Draw a line from (x0, y0) to (x1, y1)."""
        raise NotImplementedError

    @abstractmethod
    def draw_circle(self, canvas, cx, cy, radius, colour):
        """Draw a circle outline centred at (cx, cy) with given radius."""
        raise NotImplementedError

    @abstractmethod
    def set_pixel(self, canvas, x, y, r, g, b):
        """Set a single pixel to (r, g, b)."""
        raise NotImplementedError

    @abstractmethod
    def fill(self, canvas, r, g, b):
        """Fill the entire canvas with (r, g, b)."""
        raise NotImplementedError

    @abstractmethod
    def clear(self, canvas):
        """Clear the canvas to black."""
        raise NotImplementedError

    @abstractmethod
    def swap(self, canvas):
        """Push the canvas to the display (VSync / show)."""
        raise NotImplementedError

    @abstractmethod
    def set_brightness(self, percent):
        """Set matrix brightness (0-100)."""
        raise NotImplementedError

    @abstractmethod
    def get_brightness(self):
        """Get matrix brightness (0-100)."""
        raise NotImplementedError

    @abstractmethod
    def draw_square(self, canvas, x0, y0, x1, y1, colour):
        """Draw a filled rectangle from (x0, y0) to (x1, y1)."""
        raise NotImplementedError

    @abstractmethod
    def draw_image(self, canvas, x, y, image):
        """Draw a PIL Image at (x, y), respecting alpha transparency.

        ``image`` should be a PIL Image (RGBA preferred so transparent
        pixels are skipped rather than drawn as black).
        """
        raise NotImplementedError

    def make_colour(self, r, g, b):
        """Create a Colour object."""
        return Colour(r, g, b)

    @property
    @abstractmethod
    def is_pi5(self):
        """Return True if this is a Pi 5 driver."""
        raise NotImplementedError
