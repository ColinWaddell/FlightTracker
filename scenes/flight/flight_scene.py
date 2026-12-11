"""
FlightScene - callsign bar, origin->destination journey, scrolling telemetry.

Shown when flight data is available.  Priority 1 (beats IdleScene).

Merges the three former mixin scenes:
    FlightDetailsScene -> draw_callsign()
    JourneyScene       -> draw_journey()
    PlaneDetailsScene  -> draw_plane_details()

Owns its own flight data.  Call on_data(new_flights) whenever the overhead
source produces a fresh result; the scene decides internally whether that
warrants a full reset (callsigns changed) or a silent telemetry swap.

Screen layout:
    rows  0-15  JourneyWidget (origin -> destination)
    rows 16-24  Callsign bar + optional N/M index
    rows 23-31  Scrolling plane details (make/model or telemetry)
"""

from __future__ import annotations

import logging
import time

from display.scroller import Scroller, spans_width
from display.spans import Span, Spans
from scenes.flight.airline_logo import AirlineLogoWidget, NullWidget
from scenes.flight.callsign_bar import make_callsign_bar
from scenes.flight.custom_details import build_custom_spans
from scenes.flight.journey import make_label
from setup import colours, fonts, screen
from setup.configuration import Config
from setup.themes import (
    TC,
    THEME_BG,
    THEME_PLANE,
    THEME_PLANE_TLM,
    THEME_PLANE_TLM_UNITS,
    THEME_SQUAWK_EMERGENCY,
)
from utilities.aircraft_names import normalise_case
from utilities.display_format import format_number
from utilities.flight import EMERGENCY_SQUAWKS, TELEMETRY_FIELDS

logger = logging.getLogger(__name__)

PRIORITY = 1

# Seconds to wait before retrying after a failed overhead fetch.
# Prevents log spam and rapid reconnection attempts when the data
# source is unreachable.
ERROR_BACKOFF_S = 60

# ---------------------------------------------------------------------------
# Data update helpers
# ---------------------------------------------------------------------------


def callsigns_match(a: list, b: list) -> bool:
    if len(a) != len(b):
        return False
    return {f.flight_id for f in a} == {f.flight_id for f in b}


def telemetry_changed(old: list, new: list) -> bool:
    lookup = {f.flight_id: f for f in old}
    for flight in new:
        prev = lookup.get(flight.flight_id)
        if prev and any(
            getattr(flight, k) != getattr(prev, k) for k in TELEMETRY_FIELDS
        ):
            return True
    return False


# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# Callsign bar - delegated to a widget built once at construction via
# make_callsign_bar() in scenes/flight/callsign_bar.py.
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Plane details (scrolling bar)
# ---------------------------------------------------------------------------

PLANE_DETAILS_Y = 30
PLANE_DETAILS_HEIGHT = 8

# Emergency-squawk prefix blink: seconds per colour phase, and how bright
# the darker phase is expressed as a fraction of the theme colour (no
# second theme key - the theme colour is darkened at render time).
SQUAWK_BLINK_PERIOD_S = 1.0
SQUAWK_BLINK_DARKEN = 0.85


def emergency_squawk_code(flight, cfg) -> str:
    """Return the flight's squawk when it signals an emergency, else "".

    The code is only reported when the feature is enabled
    (``cfg.show_emergency_squawk``) and the transponder Mode-A code matches
    one of the internationally agreed emergency codes (7500 hijack,
    7600 radio failure, 7700 general emergency - see ``EMERGENCY_SQUAWKS``).
    """
    if not cfg.show_emergency_squawk:
        return ""
    squawk = (flight.squawk or "").strip()
    return squawk if squawk in EMERGENCY_SQUAWKS else ""


def squawk_blink_colour(colour, dark: bool):
    """Emergency-squawk prefix colour for the current blink phase.

    The dark phase is a proportionally dimmed copy of the theme colour so
    the code pulses between its theme shade and a slightly darker one.
    """
    if not dark:
        return colour
    return colours.Colour(
        int(colour.red * SQUAWK_BLINK_DARKEN),
        int(colour.green * SQUAWK_BLINK_DARKEN),
        int(colour.blue * SQUAWK_BLINK_DARKEN),
    )


# ---------------------------------------------------------------------------
# Journey widget
# ---------------------------------------------------------------------------
# The journey rendering (short-code vs full-name) is delegated to a label
# widget built once at construction via make_label().  The airline icon
# widget (AirlineLogoWidget or NullWidget) is also built once.  Both live
# in scenes/flight/journey/ and scenes/flight/airline_logo.py.
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# FlightScene
# ---------------------------------------------------------------------------


class FlightScene:
    """
    Priority-1 scene.  Draws the full flight display when flights are present.

    Args:
        canvas : panel canvas
        panel  : RGBPanel instance for drawing operations
    """

    priority = PRIORITY

    def __init__(self, canvas, panel, overhead, refresh_interval: float):
        """
        Args:
            canvas           : panel canvas
            panel            : RGBPanel instance
            overhead         : Overhead instance (FR24 or tar1090)
            refresh_interval : seconds between data fetches
        """
        self.canvas = canvas
        self.panel = panel
        self.overhead = overhead
        self.refresh_interval = refresh_interval

        # Kick the first fetch immediately
        self.overhead.grab_data()
        self.last_grab_time = time.time()

        # Internal flight state - owned entirely by this scene
        self.flights: list = []
        self.flight_index: int = 0
        self.all_looped_flag: bool = False
        self.frame: int = 0

        # Airline icon + journey label - built once from current config.
        # Settings changes force a restart, so selection at construction is
        # safe and avoids per-frame config branching.
        cfg = Config.instance()
        self.airline_logo = (
            AirlineLogoWidget(panel) if cfg.show_airline_icon else NullWidget()
        )
        self.journey_label = make_label(cfg, panel)
        self.callsign_bar = make_callsign_bar(cfg, panel)
        # Track route changes so the label can reset its scrollers.
        self.last_origin: str | None = None
        self.last_dest: str | None = None
        self.last_code_format: str | None = None

        # Plane details state
        self.details_scroller: Scroller | None = None
        self.details_spans: Spans | None = None
        self.last_details_mode: int | None = None
        # Fixed emergency-squawk prefix at the left of the details bar.
        self.squawk_scroller: Scroller | None = None
        # (squawk, details mode) the prefix was built for - mode can swap
        # the prefix font.
        self.last_squawk_state: tuple[str, int] | None = None
        # (x, width) of the details scroller viewport.
        self.details_viewport: tuple[int, int] | None = None
        # Prefix blink state: current phase and when the next flip is due.
        self.squawk_blink_dark: bool = False
        self.squawk_blink_at: float = 0.0

        # Error backoff - log once, hold off before retrying
        self.error_logged: bool = False
        self.retry_at: float = 0.0

        # Deferred background clear.  reset() sets this flag instead of
        # drawing immediately so the clear only happens on the next draw()
        # call - i.e. when this scene is actually the active scene.  This
        # prevents reset() (triggered from poll() -> on_data()) from
        # blacking out another scene's canvas while it is displayed.
        self._needs_bg_clear: bool = False

    # ------------------------------------------------------------------
    # Data ownership
    # ------------------------------------------------------------------

    def poll(self) -> None:
        """
        Called every frame by SceneManager.kick().
        Consumes new overhead data and triggers fresh fetches on interval.
        Errors are logged once and suppressed until the backoff expires.
        """
        now = time.time()

        if self.overhead.error is not None:
            if not self.error_logged:
                logger.warning(
                    "Overhead fetch failed: %s - retrying in %ds",
                    self.overhead.error,
                    ERROR_BACKOFF_S,
                )
                self.error_logged = True
                self.retry_at = now + ERROR_BACKOFF_S
            if now >= self.retry_at:
                # Backoff expired - clear state and kick a fresh grab.
                # grab_data() resets the error flag internally.
                self.error_logged = False
                self.overhead.grab_data()
                self.last_grab_time = now
            return

        # Successful state - clear any lingering backoff flags.
        self.error_logged = False
        self.retry_at = 0.0

        if self.overhead.new_data:
            self.on_data(self.overhead.data)  # accessing .data clears new_data flag

        if (
            now - self.last_grab_time >= self.refresh_interval
            and not self.overhead.processing
            and not self.overhead.new_data
            and self.all_looped
        ):
            self.overhead.grab_data()
            self.last_grab_time = now

    def on_data(self, new_flights: list) -> None:
        """
        Called by Display.run() when the overhead source has fresh data.
        Decides whether to fully reset (callsigns changed) or silently
        swap telemetry values without interrupting the scroll.
        """
        old_flights = self.flights
        there_is_data = len(old_flights) > 0

        if not callsigns_match(old_flights, new_flights):
            self.flight_index = 0
            self.all_looped_flag = False
            self.flights = new_flights
            if there_is_data:
                self.reset()
        else:
            # Same flights - always pick up the latest data so that
            # route info, plane model, or airport names that were
            # incomplete on a previous fetch (or filled in from the
            # route cache) are reflected.  No reset needed; the
            # scroller continues uninterrupted.
            self.flights = new_flights

    @property
    def all_looped(self) -> bool:
        """True when the scene has cycled through all flights at least once,
        or when there are 0-1 flights (no meaningful looping to wait for)."""
        return self.all_looped_flag or len(self.flights) <= 1

    # ------------------------------------------------------------------
    # Scene protocol
    # ------------------------------------------------------------------

    def has_data(self) -> bool:
        return len(self.flights) > 0

    def active(self) -> bool:
        return len(self.flights) > 0

    def on_enter(self) -> None:
        """Called by SceneManager on scene transition. Clears canvas then resets."""
        self.panel.clear(self.canvas)
        self.reset()

    def reset(self) -> None:
        self.frame = 0

        # Defer the top-half blank (journey band + icon area, rows 0-15)
        # to the next draw() call.  reset() can be invoked from poll() ->
        # on_data() while a different scene (e.g. SatelliteScene) is the
        # active scene; drawing here would clobber that scene's canvas.
        # The flag is consumed at the top of draw(), which only runs when
        # this scene is the one being displayed.
        self._needs_bg_clear = True

        self.airline_logo.reset()
        self.journey_label.reset()
        self.callsign_bar.reset()
        self.last_origin = None
        self.last_dest = None
        self.last_code_format = None

        if self.details_scroller is not None:
            self.details_scroller.clear()
        self.details_scroller = None
        self.details_spans = None
        self.last_details_mode = None
        if self.squawk_scroller is not None:
            self.squawk_scroller.clear()
        self.squawk_scroller = None
        self.last_squawk_state = None
        self.details_viewport = None
        self.squawk_blink_dark = False
        self.squawk_blink_at = 0.0

    def draw(self) -> None:
        # Consume the deferred background clear from reset().  This only
        # runs when this scene is the active scene, so it never clobbers
        # another scene's canvas.
        if self._needs_bg_clear:
            self.panel.draw_square(
                self.canvas, 0, 0, screen.WIDTH - 1, 15, TC(THEME_BG)
            )
            self._needs_bg_clear = False

        self.frame += 1
        self.airline_logo.draw(self.canvas, self.flights[self.flight_index])
        self.draw_callsign()
        self.draw_journey()
        self.draw_plane_details()

    # ------------------------------------------------------------------
    # Callsign bar
    # ------------------------------------------------------------------

    def draw_callsign(self) -> None:
        self.callsign_bar.draw(self.canvas, self.flights, self.flight_index)

    # ------------------------------------------------------------------
    # Journey widget
    # ------------------------------------------------------------------

    def draw_journey(self) -> None:
        flight = self.flights[self.flight_index]
        origin = flight.origin
        destination = flight.destination
        cfg = Config.instance()

        code_format = cfg.airport_code_format
        route_changed = (
            origin != self.last_origin
            or destination != self.last_dest
            or code_format != self.last_code_format
        )
        if route_changed:
            self.journey_label.reset()
            self.last_origin = origin
            self.last_dest = destination
            self.last_code_format = code_format
        elif cfg.airport_display_style == 0:
            # No need to redraw journey when the route hasn't changed
            return

        # Journey text starts after the icon (1px gap) when an icon was
        # drawn; otherwise starts at x=1 (the original margin).
        icon_width = self.airline_logo.width
        if icon_width:
            # Icon mode: start at x=16 (no gap) and extend 1px wider.
            journey_x = icon_width + 1
            journey_width = screen.WIDTH - journey_x
        else:
            journey_x = 1
            journey_width = screen.WIDTH - journey_x
        icon_required = icon_width > 0

        self.journey_label.draw(
            self.canvas, flight, journey_x, journey_width, icon_required
        )

    # ------------------------------------------------------------------
    # Plane details (scrolling bar)
    # ------------------------------------------------------------------

    def build_spans(self, cfg) -> Spans:
        if cfg.details == 1:
            return self.telemetry_spans(cfg)
        if cfg.details == 2:
            return build_custom_spans(
                cfg.details_custom_template,
                self.flights[self.flight_index],
                cfg,
            )
        return self.model_spans(cfg)

    def model_spans(self, cfg) -> Spans:
        flight = self.flights[self.flight_index]
        # Lower-case glyphs come from the bundled type table where the type
        # is known (tar1090's desc is published in block capitals); the
        # wording always stays the source's.  Upper-cased by default to
        # match the historical look; the "correct casing" setting keeps the
        # mixed-case render.  It also picks the smaller symbol font,
        # matching what custom templates do with the same setting.
        text = normalise_case(flight.plane, flight.icao_type)
        if not cfg.details_correct_casing:
            text = text.upper()
        font = fonts.small_symbols if cfg.details_correct_casing else fonts.regular
        return [Span(TC(THEME_PLANE), font, text)]

    def telemetry_spans(self, cfg) -> Spans:
        flight = self.flights[self.flight_index]
        altitude_ft = flight.altitude or 0
        ground_speed_kts = flight.ground_speed or 0
        heading = flight.heading or 0
        sep = cfg.number_separator

        if cfg.height_unit == "ft":
            alt_val = format_number(int(altitude_ft), sep)
            alt_unit = "ft"
        else:
            alt_val = format_number(int(altitude_ft * 0.3048), sep)
            alt_unit = "m"

        if cfg.speed_unit == "kts":
            speed_val = format_number(int(ground_speed_kts), sep)
            speed_unit = "kts"
        elif cfg.speed_unit == "mph":
            speed_val = format_number(int(ground_speed_kts * 1.15078), sep)
            speed_unit = "mph"
        else:
            speed_val = format_number(int(ground_speed_kts * 1.852), sep)
            speed_unit = "kmh"

        f = fonts.small_symbols
        val = TC(THEME_PLANE_TLM)
        ico = TC(THEME_PLANE_TLM_UNITS)

        return [
            Span(ico, f, "^"),
            Span(val, f, alt_val),
            Span(ico, f, alt_unit),
            Span(val, f, " "),
            Span(ico, f, "~"),
            Span(val, f, speed_val),
            Span(ico, f, speed_unit),
            Span(val, f, " "),
            Span(ico, f, "}"),
            Span(val, f, format_number(int(heading), sep)),
            Span(ico, f, "*"),
        ]

    def _squawk_span(self, squawk: str, cfg, dark: bool) -> Span:
        """Prefix span for the given blink phase, in the bar's font.

        The font matches the details scroller: telemetry always uses the
        small symbol font; plane details and custom templates only do so
        when "correct casing" is on.
        """
        small = cfg.details == 1 or cfg.details_correct_casing
        return Span(
            squawk_blink_colour(TC(THEME_SQUAWK_EMERGENCY), dark),
            fonts.small_symbols if small else fonts.regular,
            squawk,
        )

    def _make_squawk_scroller(self, squawk: str, cfg, dark: bool) -> Scroller | None:
        """Build the fixed emergency-squawk prefix, or None when absent.

        The prefix is a bounce Scroller whose viewport width exactly equals
        its content width: scroll_max stays 0 so it renders statically,
        while clear() blanks precisely the pixels it drew (a rectangle
        wipe would eat into the callsign bar above).
        """
        if not squawk:
            return None
        spans: Spans = [self._squawk_span(squawk, cfg, dark)]
        return Scroller(
            self.panel,
            self.canvas,
            0,
            PLANE_DETAILS_Y,
            spans_width(spans),
            spans,
            bounce=True,
        )

    def draw_plane_details(self) -> None:
        cfg = Config.instance()
        current_mode = cfg.details
        flight = self.flights[self.flight_index]
        spans = self.build_spans(cfg)

        # Emergency squawk prefix: rebuild when the code or mode changed.
        squawk = emergency_squawk_code(flight, cfg)
        squawk_state = (squawk, current_mode)
        if squawk_state != self.last_squawk_state:
            if self.squawk_scroller is not None:
                self.squawk_scroller.clear()
            self.squawk_scroller = self._make_squawk_scroller(
                squawk, cfg, self.squawk_blink_dark
            )
            self.last_squawk_state = squawk_state
            # Fresh appearance: hold the bright phase for a full period.
            self.squawk_blink_at = time.time() + SQUAWK_BLINK_PERIOD_S

        # Blink: swap the prefix colour between the theme shade and a
        # darkened copy.  update() keeps the static scroll position and
        # only repaints the glyphs whose pixels changed.
        if self.squawk_scroller is not None and time.time() >= self.squawk_blink_at:
            self.squawk_blink_dark = not self.squawk_blink_dark
            self.squawk_blink_at = time.time() + SQUAWK_BLINK_PERIOD_S
            self.squawk_scroller.update(
                [self._squawk_span(squawk, cfg, self.squawk_blink_dark)]
            )

        # The details viewport starts immediately after the fixed prefix
        # and runs to the right edge of the display.
        prefix_width = (
            self.squawk_scroller.content_width
            if self.squawk_scroller is not None
            else 0
        )
        details_x = prefix_width
        details_width = max(1, screen.WIDTH - details_x)
        viewport = (details_x, details_width)

        if (
            self.details_scroller is None
            or current_mode != self.last_details_mode
            or viewport != self.details_viewport
        ):
            if self.details_scroller is not None:
                self.details_scroller.clear()

            self.details_scroller = Scroller(
                self.panel,
                self.canvas,
                details_x,
                PLANE_DETAILS_Y,
                details_width,
                spans,
                bounce=False,
            )
            self.details_spans = spans
            self.last_details_mode = current_mode
            self.details_viewport = viewport

        elif spans != self.details_spans:
            # Telemetry/model changes retain the current scroll position.
            self.details_scroller.update(spans)
            self.details_spans = spans

        previous_loop_count = self.details_scroller.loop_count
        self.details_scroller.draw()
        if self.squawk_scroller is not None:
            self.squawk_scroller.draw()

        if (
            self.details_scroller.loop_count > previous_loop_count
            and len(self.flights) > 1
            and self.journey_label.loop_completed
            and self.callsign_bar.loop_completed
        ):
            self.flight_index = (self.flight_index + 1) % len(self.flights)
            self.all_looped_flag = (not self.flight_index) or self.all_looped_flag
            self.reset()
