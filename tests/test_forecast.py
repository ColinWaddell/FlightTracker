"""Tests for the forecast idle theme and weather icon helper."""

from datetime import datetime

from scenes.idle.themes.icons.weather.codes import code_to_icon, code_to_weather
from scenes.idle.themes.theme_utilities import (
    _parse_day,
    _parse_hourly,
    _parse_weather,
)

# ---------------------------------------------------------------------------
# code_to_icon / code_to_weather helpers
# ---------------------------------------------------------------------------


class TestCodeToIcon:
    def test_clear_day(self):
        icon, animation = code_to_icon(1000, False)
        assert icon == "sun"
        assert animation == "rays"

    def test_clear_night(self):
        icon, animation = code_to_icon(1000, True)
        assert icon == "moon"
        assert animation == "moon_rays"

    def test_partly_cloudy_day(self):
        icon, animation = code_to_icon(1003, False)
        assert icon == "cloud_sun"

    def test_partly_cloudy_night(self):
        icon, animation = code_to_icon(1003, True)
        assert icon == "cloud_moon"

    def test_rain(self):
        icon, animation = code_to_icon(1183, False)
        assert animation == "rain"

    def test_unknown_code_falls_back(self):
        icon, animation = code_to_icon(9999, True)
        assert icon is None
        assert animation is None


class TestCodeToWeather:
    def test_returns_icon_animation_intensity(self):
        icon, animation, intensity = code_to_weather(1000, False)
        assert icon == "sun"
        assert animation == "rays"
        assert intensity == 0

    def test_light_rain_intensity(self):
        _, _, intensity = code_to_weather(1063, False)
        assert intensity == 0

    def test_heavy_rain_intensity(self):
        _, _, intensity = code_to_weather(1192, False)
        assert intensity == 2

    def test_unknown_code_returns_defaults(self):
        icon, animation, intensity = code_to_weather(9999, False)
        assert icon is None
        assert animation is None
        assert intensity == 0


# ---------------------------------------------------------------------------
# _parse_hourly (condition codes)
# ---------------------------------------------------------------------------


class TestParseHourly:
    def _raw_hour(self, code=1000, temp=15.0, precip=0.0):
        return {
            "temp_c": temp,
            "precip_mm": precip,
            "condition": {"code": code},
        }

    def _raw_day(self, hours=24, code=1000):
        """Build a raw day with *hours* hours, all with the same code."""
        return {"hour": [self._raw_hour(code=code) for _ in range(hours)]}

    def test_returns_dicts(self):
        raw_days = [self._raw_day(hours=24)]
        result = _parse_hourly(raw_days)
        current_hour = datetime.now().hour
        assert len(result) == 24 - current_hour
        assert isinstance(result[0], dict)

    def test_includes_condition_code(self):
        raw_days = [self._raw_day(hours=24, code=1183)]
        result = _parse_hourly(raw_days)
        assert result[0]["condition_code"] == 1183

    def test_includes_temp_and_precip(self):
        raw_days = [
            {"hour": [self._raw_hour(temp=20.5, precip=1.2) for _ in range(24)]}
        ]
        result = _parse_hourly(raw_days)
        assert result[0]["temp_c"] == 20.5
        assert result[0]["precip_mm"] == 1.2

    def test_multiple_hours_across_days(self):
        raw_days = [
            {"hour": [self._raw_hour(code=1000) for _ in range(24)]},
            {"hour": [self._raw_hour(code=1003) for _ in range(24)]},
        ]
        result = _parse_hourly(raw_days)
        current_hour = datetime.now().hour
        assert len(result) == 48 - current_hour
        # First day's remaining hours should have code 1000
        assert result[0]["condition_code"] == 1000
        # Second day's first hour should have code 1003
        assert result[24 - current_hour]["condition_code"] == 1003

    def test_missing_condition_defaults_to_zero(self):
        raw_days = [{"hour": [{"temp_c": 10.0, "precip_mm": 0.0} for _ in range(24)]}]
        result = _parse_hourly(raw_days)
        assert result[0]["condition_code"] == 0

    def test_empty_input(self):
        assert _parse_hourly([]) == []

    def test_day_with_no_hours(self):
        assert _parse_hourly([{"hour": []}]) == []

    def test_drops_elapsed_hours(self):
        """Hours before the current hour should be discarded."""
        raw_days = [self._raw_day(hours=24)]
        result = _parse_hourly(raw_days)
        current_hour = datetime.now().hour
        assert len(result) == 24 - current_hour


# ---------------------------------------------------------------------------
# _parse_day (daytime high, issue 185)
# ---------------------------------------------------------------------------


class TestParseDay:
    """The daytime high is the warmest hour weatherapi flags as daylight."""

    DAY = {
        "maxtemp_c": 17.0,
        "mintemp_c": 2.8,
        "condition": {"code": 1000},
    }

    @staticmethod
    def _hour(temp, is_day):
        return {"temp_c": temp, "is_day": is_day}

    def _hours(self, night=(), day=()):
        return [self._hour(t, 0) for t in night] + [self._hour(t, 1) for t in day]

    def test_picks_highest_daylight_hour(self):
        """A warm overnight value must not win over the afternoon peak."""
        hours = self._hours(night=(15.0, 16.0), day=(10.0, 12.0, 11.0))
        parsed = _parse_day(dict(self.DAY), hours)
        assert parsed["maxtemp_daytime_c"] == 12.0

    def test_midnight_peak_excluded(self):
        """Issue 185's day: 17 C just after midnight, 7 C by afternoon."""
        hours = self._hours(
            night=(17.0, 16.5, 15.7, 13.2, 10.8, 8.7, 6.8, 6.3),
            day=(5.9, 5.5, 5.9, 6.4, 6.6, 6.7, 6.8, 7.2, 7.1, 6.5),
        )
        parsed = _parse_day(dict(self.DAY), hours)
        assert parsed["maxtemp_c"] == 17.0
        assert parsed["maxtemp_daytime_c"] == 7.2

    def test_normal_afternoon_peak_matches_maxtemp(self):
        hours = self._hours(night=(5.0, 4.0), day=(10.0, 20.0, 19.0))
        parsed = _parse_day(dict(self.DAY), hours)
        assert parsed["maxtemp_daytime_c"] == 20.0

    def test_polar_night_falls_back(self):
        """No daylight hours at all - keep the API's own maximum."""
        hours = self._hours(night=(5.0, 4.0))
        parsed = _parse_day(dict(self.DAY), hours)
        assert parsed["maxtemp_daytime_c"] == 17.0

    def test_missing_hours_falls_back(self):
        assert _parse_day(dict(self.DAY))["maxtemp_daytime_c"] == 17.0
        assert _parse_day(dict(self.DAY), [])["maxtemp_daytime_c"] == 17.0

    def test_disagreeing_sources_fall_back(self):
        """If the daytime result would land below mintemp_c the API wins.

        The 24-hour low must never exceed the displayed high; this can
        only happen when the day block and hour array disagree.
        """
        day = {"maxtemp_c": 20.0, "mintemp_c": 15.0}
        hours = self._hours(night=(2.0, 1.0), day=(10.0, 9.0, 8.0))
        parsed = _parse_day(day, hours)
        assert parsed["maxtemp_daytime_c"] == 20.0

    def test_malformed_daylight_temps_skipped(self):
        hours = [
            self._hour("junk", 1),
            self._hour(None, 1),
            self._hour(22.5, 1),
        ]
        parsed = _parse_day(dict(self.DAY), hours)
        assert parsed["maxtemp_daytime_c"] == 22.5

    def test_all_malformed_falls_back(self):
        hours = [self._hour("junk", 1), self._hour(None, 1)]
        parsed = _parse_day(dict(self.DAY), hours)
        assert parsed["maxtemp_daytime_c"] == 17.0

    def test_existing_fields_unchanged(self):
        parsed = _parse_day(dict(self.DAY), self._hours(night=(1.0,), day=(2.0,)))
        assert parsed["maxtemp_c"] == 17.0
        assert parsed["mintemp_c"] == 2.8
        assert parsed["condition_code"] == 1000


class TestParseWeatherDaytimeHigh:
    """_parse_weather wires each day's hour list into _parse_day."""

    @staticmethod
    def _raw_weather():
        day = {
            "day": {"maxtemp_c": 17.0, "mintemp_c": 2.8},
            "astro": {"sunrise": "07:26 AM", "sunset": "05:25 PM"},
            "hour": [
                {"temp_c": 17.0, "is_day": 0},
                {"temp_c": 5.0, "is_day": 0},
                {"temp_c": 7.2, "is_day": 1},
                {"temp_c": 6.0, "is_day": 1},
                {"temp_c": 3.0, "is_day": 0},
            ],
        }
        return {"current": {"temp_c": 6.7}, "forecast": {"forecastday": [day]}}

    def test_daily_includes_daytime_high(self):
        parsed = _parse_weather(self._raw_weather())
        assert parsed["daily"][0]["maxtemp_daytime_c"] == 7.2
        assert parsed["daily"][0]["maxtemp_c"] == 17.0

    def test_astro_preserved(self):
        parsed = _parse_weather(self._raw_weather())
        assert parsed["astro"]["sunrise"] == "07:26 AM"
