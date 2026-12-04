"""Tests for utilities/display_format.py.

The shared formatting helpers behind the number_separator and
clock_24hr settings - consumed by the LED scenes and the web pages.
"""

from __future__ import annotations

import datetime

from utilities.display_format import format_number, format_timestamp


def _ts(*args) -> float:
    """Epoch for a local wall-clock time, round-tripped via fromtimestamp."""
    return datetime.datetime(*args).timestamp()


class TestFormatNumber:
    def test_none(self):
        assert format_number(10000, "none") == "10000"

    def test_comma(self):
        assert format_number(10000, "comma") == "10,000"

    def test_period(self):
        assert format_number(10000, "period") == "10.000"

    def test_small_numbers_have_no_separator(self):
        assert format_number(500, "comma") == "500"

    def test_negative(self):
        assert format_number(-1200, "comma") == "-1,200"


class TestFormatTimestamp:
    def test_24hr_with_seconds(self):
        assert (
            format_timestamp(_ts(2026, 12, 4, 14, 3, 7), True) == "2026-12-04 14:03:07"
        )

    def test_24hr_without_seconds(self):
        assert (
            format_timestamp(_ts(2026, 12, 4, 14, 3), True, seconds=False)
            == "2026-12-04 14:03"
        )

    def test_12hr_afternoon_drops_leading_zero(self):
        assert (
            format_timestamp(_ts(2026, 12, 4, 14, 3, 7), False)
            == "2026-12-04 2:03:07 PM"
        )

    def test_12hr_morning(self):
        assert format_timestamp(_ts(2026, 12, 4, 1, 5), False, seconds=False) == (
            "2026-12-04 1:05 AM"
        )

    def test_12hr_midnight_is_12_am(self):
        assert format_timestamp(_ts(2026, 12, 4, 0, 0, 5), False) == (
            "2026-12-04 12:00:05 AM"
        )

    def test_12hr_noon_is_12_pm(self):
        assert format_timestamp(_ts(2026, 12, 4, 12, 30), False, seconds=False) == (
            "2026-12-04 12:30 PM"
        )

    def test_12hr_late_night(self):
        assert format_timestamp(_ts(2026, 12, 4, 23, 59, 59), False) == (
            "2026-12-04 11:59:59 PM"
        )

    def test_none_renders_empty(self):
        assert format_timestamp(None, True) == ""

    def test_unusable_timestamp_renders_empty(self):
        assert format_timestamp("not-a-timestamp", True) == ""
