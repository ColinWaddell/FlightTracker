"""Formatting helpers shared by the LED scenes and the web interface.

The clock_24hr setting describes how the user wants values displayed, so
the rule lives here once and both consumers call the same function.
"""

from __future__ import annotations

import datetime


def format_timestamp(timestamp, clock_24hr: bool, seconds: bool = True) -> str:
    """Format an epoch timestamp as ``YYYY-MM-DD HH:MM[:SS]``.

    In 12-hour mode the hour loses its leading zero and an AM/PM suffix is
    appended, matching the LED clock style: ``2026-12-04 2:03:07 PM``.

    Returns "" for None or unusable values - the same contract the status
    page's previous formatter kept.
    """
    if timestamp is None:
        return ""
    try:
        moment = datetime.datetime.fromtimestamp(timestamp)
        date_part = moment.strftime("%Y-%m-%d")
        if clock_24hr:
            time_part = moment.strftime("%H:%M:%S" if seconds else "%H:%M")
            return f"{date_part} {time_part}"
        # 12-hour: 0 -> 12 AM, 13 -> 1 PM (same rule as the LED themes).
        hour = moment.hour % 12 or 12
        suffix = "AM" if moment.hour < 12 else "PM"
        rest = moment.strftime("%M:%S" if seconds else "%M")
        return f"{date_part} {hour}:{rest} {suffix}"
    except (TypeError, ValueError, OSError):
        return ""
