"""
ForecastIdleTheme - weather forecast idle screen.

Displays weather icons for upcoming forecast periods.  The number and
spacing of icons depends on the ``theme.forecast.duration`` config setting:

  - ``3hour``  : now + next 2 hours
  - ``12hour`` : now + 4 h + 8 h
  - ``3day``   : today + next 2 days

Icons are drawn from the PNG files in ``icons/weather/`` using the
``code_to_weather`` mapping.  Day/night variants are selected via
``utilities.sun_times.is_daytime()``.

Above each icon a short label is shown: the day-of-week abbreviation
(3-day mode) or the hour (3-hour / 12-hour mode).  Below each icon a
temperature label is shown: min/max for 3-day mode, or the expected
temperature for hourly modes.  Temperature labels use
``temperature_to_colour`` for colouring and the 4x6 font.  In 3-day
mode the high is the API's 24-hour maximum, or the warmest daytime
hour when the ``theme.forecast.daytime_high`` setting is on (issue
185).

Redraw caching: the list of slot tuples actually rendered is stashed
in ``self.last_slots``; the canvas is only redrawn when the underlying
data changes, avoiding constant flicker.
"""

from __future__ import annotations

import datetime

from scenes.idle.idle_scene import BaseIdleScene
from scenes.idle.themes.icons.weather.codes import code_to_weather
from scenes.idle.themes.icons.weather.forecast_sprite import (
    SPRITE_WIDTH,
    blank_area,
    create_animation,
)
from scenes.idle.themes.theme_utilities import (
    ClockDateBar,
    font_text_width,
    temperature_to_colour,
)
from setup import fonts, frames
from setup.configuration import Config
from setup.themes import (
    TC,
    THEME_FORECAST_TIME,
    THEME_FORECAST_TOP_TEXT,
    THEME_PLANE_TLM_UNITS,
)
from utilities.sun_times import is_daytime

# ---------------------------------------------------------------------------
# Layout constants
# ---------------------------------------------------------------------------

LABEL_FONT = fonts.extrasmall  # 4x6
LABEL_FONT_HEIGHT = 5  # pixel height of 4x6 glyphs
CHAR_SHORT_SPACE_2PX = 158

ICON_POSITIONS_X = (3, 24, 45)  # x positions for 3 sprites on a 64px panel
# Sprite is 18px tall (12px icon + 6px animation).
# Layout: top label (~5px) + sprite (18px) + bottom label (~5px) = 28px
# within 32px panel -> 4px spare, split as 2px top margin + 2px bottom.
ICON_POSITIONS_Y = 12  # y position for sprite top-left
TOP_LABEL_Y = 12  # baseline for the label above the sprite
BOTTOM_LABEL_Y = 32  # baseline for the label below the sprite

_DAY_ABBREVS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


class ForecastIdleTheme(BaseIdleScene):
    """Forecast idle layout - weather icons for upcoming periods."""

    # ------------------------------------------------------------------
    # Theme-specific state
    # ------------------------------------------------------------------

    def theme_init(self) -> None:
        self.bar = ClockDateBar(self.panel, self.canvas, THEME_FORECAST_TIME)
        self.last_slots: list[tuple] | None = None
        self.animations: list = []
        self._anim_positions: list[tuple[int, int]] = []

    def theme_reset(self) -> None:
        self._destroy_animations()
        self.last_slots = None
        self.bar.reset()

    # ------------------------------------------------------------------
    # draw() - overridden for per-frame animation
    # ------------------------------------------------------------------
    #
    # The base class throttles draw_content() to ~1 fps.  The forecast
    # theme needs per-frame animation (~12.5 fps) but only per-second
    # data evaluation.  We override draw() to:
    #   - tick sprite animations every frame
    #   - call draw_content() (clock/date/day + forecast evaluation)
    #     once per second

    def draw(self) -> None:
        self.frame += 1

        # Tick animations every frame
        for anim in self.animations:
            anim.tick()

        # Throttle data evaluation to ~1 fps
        if self.frame % int(frames.PER_SECOND):
            return

        count = self.frame // int(frames.PER_SECOND)
        self.draw_content(count)

    # ------------------------------------------------------------------
    # draw_content - called once per second by draw()
    # ------------------------------------------------------------------

    def draw_content(self, count: int) -> None:
        self.bar.draw()

        weather = self.weather.get()
        if weather is None:
            return

        cfg = Config.instance()
        duration = cfg.theme_forecast.get("duration", "3hour")
        lat = cfg.observer_lat
        lng = cfg.observer_lng

        slots = self._compute_slots(weather, duration, lat, lng)
        if slots is None:
            return

        # Skip redraw if nothing changed
        if slots == self.last_slots:
            return

        # Destroy old animations and clear canvas for full redraw
        self._destroy_animations()
        self.panel.clear(self.canvas)

        # Re-draw clock/date after clear (they were drawn above but
        # the clear wiped them)
        self.bar.reset()
        self.bar.draw()

        # Create new animations and draw labels
        for i, slot in enumerate(slots):
            condition_code, is_day, top_label, bottom_label, temp_c = slot
            x = ICON_POSITIONS_X[i]

            icon_name, animation_name, intensity = code_to_weather(
                condition_code, not is_day
            )

            anim = create_animation(
                panel=self.panel,
                canvas=self.canvas,
                x=x,
                y=ICON_POSITIONS_Y,
                icon_name=icon_name,
                animation_name=animation_name,
                intensity=intensity,
            )
            if anim is not None:
                self.animations.append(anim)
                self._anim_positions.append((x, ICON_POSITIONS_Y))

            # Draw top label (day name or hour)
            if top_label:
                label_width = font_text_width(LABEL_FONT, top_label)
                label_x = x + round((SPRITE_WIDTH - label_width) / 2)
                self.panel.draw_text(
                    self.canvas,
                    LABEL_FONT,
                    label_x,
                    TOP_LABEL_Y,
                    TC(THEME_FORECAST_TOP_TEXT),
                    top_label,
                )

            # Draw bottom label (temperature)
            if bottom_label:
                # bottom_label is a list of (text, colour) segments
                total_width = sum(
                    font_text_width(LABEL_FONT, seg[0]) for seg in bottom_label
                )
                seg_x = x + round((SPRITE_WIDTH - total_width) / 2)
                if chr(CHAR_SHORT_SPACE_2PX) in (
                    bottom_label[0][0] + bottom_label[-1][0]
                ):
                    seg_x += 1  # fudge for short space character
                for seg_text, seg_colour in bottom_label:
                    self.panel.draw_text(
                        self.canvas,
                        LABEL_FONT,
                        seg_x,
                        BOTTOM_LABEL_Y,
                        seg_colour,
                        seg_text,
                    )
                    seg_x += font_text_width(LABEL_FONT, seg_text)

        self.last_slots = slots

    def _destroy_animations(self) -> None:
        """Blank each animation's area and clear the list."""
        for x, y in self._anim_positions:
            blank_area(self.panel, self.canvas, x, y)
        self.animations = []
        self._anim_positions = []

    # ------------------------------------------------------------------
    # Forecast slot selection
    # ------------------------------------------------------------------

    def _compute_slots(
        self,
        weather: dict,
        duration: str,
        lat: float,
        lng: float,
    ) -> list[tuple] | None:
        """Return a list of slot tuples for the 3 forecast periods.

        Each tuple is:
            (condition_code, is_day, top_label, bottom_label, temp_c)

        ``bottom_label`` is a list of (text, colour) segments for
        multi-colour rendering (e.g. min/max in different colours).
        """
        now = datetime.datetime.now()

        if duration == "3day":
            return self._daily_slots(weather, now, lat, lng)

        # 3hour and 12hour use hourly data
        hourly = weather.get("hourly", [])
        if not hourly:
            return None

        indices = [0, 4, 8] if duration == "12hour" else [0, 1, 2]

        slots = []
        for idx in indices:
            if idx >= len(hourly):
                return None
            hour = hourly[idx]
            condition_code = hour.get("condition_code", 0)
            temp_c = hour.get("temp_c", 0.0)
            slot_time = now + datetime.timedelta(hours=idx)
            day = is_daytime(lat, lng, slot_time)
            top_label = self._format_hour(slot_time)
            bottom_label = self._format_temp(temp_c)
            slots.append((condition_code, day, top_label, bottom_label, temp_c))

        return slots

    def _daily_slots(
        self, weather: dict, now: datetime.datetime, lat, lng
    ) -> list[tuple] | None:
        """Return 3 daily forecast slots (today + next 2 days).

        Daily forecasts always use the day icon variant.  The bottom
        label shows min/max temperature with light blue for min and
        warm yellow for max.
        """
        daily = weather.get("daily", [])
        if len(daily) < 3:
            return None

        # Issue 185 option: with "daytime high" on, the displayed high
        # is the warmest daylight hour rather than the API's 24-hour
        # maximum (whose peak can land just after midnight).  The
        # parser always provides both, so stale data still renders.
        daytime_high = Config.instance().theme_forecast.get("daytime_high", False)

        slots = []
        for day_offset in range(3):
            if day_offset == 0:
                now = datetime.datetime.now()
                is_day = is_daytime(lat, lng, now)
            else:
                is_day = True

            day_data = daily[day_offset]
            condition_code = day_data.get("condition_code", 0)
            temp_min = day_data.get("mintemp_c", 0.0)
            if daytime_high:
                temp_max = day_data.get(
                    "maxtemp_daytime_c", day_data.get("maxtemp_c", 0.0)
                )
            else:
                temp_max = day_data.get("maxtemp_c", 0.0)
            day_date = now + datetime.timedelta(days=day_offset)
            top_label = _DAY_ABBREVS[day_date.weekday()]
            min_str = self._format_temp_value(temp_min, units=False)
            max_str = self._format_temp_value(temp_max, units=False)
            if len(min_str[0][0]) + len(max_str[0][0]) < 6:
                min_str = [
                    (min_str[0][0] + chr(CHAR_SHORT_SPACE_2PX), min_str[0][1])
                ]  # space between min and max if they fit
            bottom_label = min_str + max_str
            # Use the average temperature for colouring
            temp_avg = (temp_min + temp_max) / 2
            slots.append((condition_code, is_day, top_label, bottom_label, temp_avg))

        return slots

    # ------------------------------------------------------------------
    # Temperature formatting
    # ------------------------------------------------------------------

    @staticmethod
    def _convert_temp(temp_c: float) -> float:
        """Convert Celsius to the configured unit."""
        cfg = Config.instance()
        if cfg.temperature_unit == "f":
            return temp_c * 9.0 / 5.0 + 32
        if cfg.temperature_unit == "k":
            return temp_c + 273.15
        return temp_c

    @staticmethod
    def _unit_char() -> str:
        """Return the unit suffix for the configured temperature unit."""
        cfg = Config.instance()
        if cfg.temperature_unit == "f":
            return "°F"
        if cfg.temperature_unit == "k":
            return "K"
        return "°C"

    def _format_temp_value(
        self, temp_c: float, units: bool = True
    ) -> list[tuple[str, object]]:
        """Format a temperature as label segments, respecting units.

        Returns a list of (text, colour) segments.  The unit suffix is
        only appended when the value is two characters wide (i.e.
        -9..99); longer values omit it so they still fit the display.
        When present the unit suffix is coloured with
        ``THEME_PLANE_TLM_UNITS``.
        """
        rounded = round(self._convert_temp(temp_c))
        if units and (-10 < rounded < 100):
            return [
                (str(rounded), temperature_to_colour(temp_c)),
                (self._unit_char(), TC(THEME_PLANE_TLM_UNITS)),
            ]
        return [(str(rounded), temperature_to_colour(temp_c))]

    def _format_temp(self, temp_c: float) -> list[tuple[str, object]]:
        """Format a temperature for the hourly label, respecting units.

        Returns a list of (text, colour) segments.  The unit suffix is
        only appended when the value is two characters wide (i.e.
        -9..99); longer values omit it so they still fit the display.
        When present the unit suffix is coloured with
        ``THEME_PLANE_TLM_UNITS``.
        """
        rounded = round(self._convert_temp(temp_c))
        if -10 < rounded < 100:
            return [
                (str(rounded), temperature_to_colour(temp_c)),
                (self._unit_char(), TC(THEME_PLANE_TLM_UNITS)),
            ]
        return [(str(rounded), temperature_to_colour(temp_c))]

    @staticmethod
    def _format_hour(slot_time: datetime.datetime) -> str:
        """Format the hour respecting the 12/24h clock setting."""
        cfg = Config.instance()
        if cfg.clock_24hr:
            return str(slot_time.hour) + "00"
        # 12-hour format: 1-12 with no leading zero, plus AM/PM suffix
        hour = slot_time.hour % 12
        if hour == 0:
            hour = 12
        ampm = "AM" if slot_time.hour < 12 else "PM"
        return f"{hour}{ampm}"
