"""Tests for setup/configuration.py - migration, parsing, and utilities."""

import json
import types
from datetime import datetime, time

from setup.configuration import (
    _next_backup_path,
    migrate_config,
    migrate_legacy_json,
)
from utilities.sun_times import (
    approx_sunrise_sunset,
    is_daytime,
    mins_to_time,
    parse_time,
    time_in_window,
    time_to_mins,
)


def _t(hour: int, minute: int) -> time:
    """Shorthand for building time objects in schedule tests."""
    return time(hour=hour, minute=minute)


# ---------------------------------------------------------------------------
# _next_backup_path
# ---------------------------------------------------------------------------


class TestNextBackupPath:
    def test_no_existing_backup(self, tmp_path):
        src = tmp_path / "config.json"
        src.write_text("{}")
        result = _next_backup_path(src)
        assert result == tmp_path / "config.json.bak"

    def test_one_existing_backup(self, tmp_path):
        src = tmp_path / "config.json"
        src.write_text("{}")
        (tmp_path / "config.json.bak").write_text("{}")
        result = _next_backup_path(src)
        assert result == tmp_path / "config.json.bak.1"

    def test_multiple_existing_backups(self, tmp_path):
        src = tmp_path / "config.json"
        src.write_text("{}")
        (tmp_path / "config.json.bak").write_text("{}")
        (tmp_path / "config.json.bak.1").write_text("{}")
        (tmp_path / "config.json.bak.2").write_text("{}")
        result = _next_backup_path(src)
        assert result == tmp_path / "config.json.bak.3"


# ---------------------------------------------------------------------------
# migrate_legacy_json
# ---------------------------------------------------------------------------


class TestMigrateLegacyJson:
    def test_both_exist_backup_created(self, tmp_path):
        repo = tmp_path / "cache.json"
        platform = tmp_path / "platform" / "cache.json"
        repo.write_text('{"old": true}')
        platform.parent.mkdir(parents=True)
        platform.write_text('{"new": true}')

        result = migrate_legacy_json(repo, platform)
        assert result == platform
        # repo should have been renamed to .bak
        assert not repo.exists()
        assert (tmp_path / "cache.json.bak").exists()

    def test_only_repo_exists(self, tmp_path):
        repo = tmp_path / "cache.json"
        platform = tmp_path / "platform" / "cache.json"
        repo.write_text('{"old": true}')

        result = migrate_legacy_json(repo, platform)
        assert result == platform
        assert platform.exists()
        assert platform.read_text() == '{"old": true}'
        # repo should have been backed up
        assert not repo.exists()
        assert (tmp_path / "cache.json.bak").exists()

    def test_neither_exists(self, tmp_path):
        repo = tmp_path / "cache.json"
        platform = tmp_path / "platform" / "cache.json"

        result = migrate_legacy_json(repo, platform)
        assert result == platform
        assert not repo.exists()
        # platform dir should have been created
        assert platform.parent.exists()


# ---------------------------------------------------------------------------
# parse_time
# ---------------------------------------------------------------------------


class TestParseTime:
    def test_valid_time(self):
        assert parse_time("14:30") == time(14, 30)

    def test_valid_time_with_whitespace(self):
        assert parse_time("  09:15  ") == time(9, 15)

    def test_invalid_string(self):
        assert parse_time("not a time") == time(0, 0)

    def test_none_value(self):
        assert parse_time(None) == time(0, 0)

    def test_empty_string(self):
        assert parse_time("") == time(0, 0)

    def test_custom_default(self):
        assert parse_time("bad", default="12:00") == time(12, 0)

    def test_integer_input(self):
        # str(1234) -> "1234" which won't parse as HH:MM
        assert parse_time(1234) == time(0, 0)


# ---------------------------------------------------------------------------
# time_to_mins / mins_to_time
# ---------------------------------------------------------------------------


class TestTimeConversions:
    def test_time_to_mins(self):
        assert time_to_mins(time(0, 0)) == 0
        assert time_to_mins(time(12, 30)) == 750
        assert time_to_mins(time(23, 59)) == 1439

    def test_mins_to_time(self):
        assert mins_to_time(0) == time(0, 0)
        assert mins_to_time(750) == time(12, 30)
        assert mins_to_time(1439) == time(23, 59)

    def test_roundtrip(self):
        for mins in [0, 360, 720, 1080, 1439]:
            assert time_to_mins(mins_to_time(mins)) == mins


# ---------------------------------------------------------------------------
# time_in_window
# ---------------------------------------------------------------------------


class TestTimeInWindow:
    def test_none_inputs(self):
        assert time_in_window(None, None) is False

    def test_equal_start_end(self):
        # Equal start/end means "always in window"
        assert time_in_window(time(12, 0), time(12, 0)) is True

    def test_daytime_window(self):
        # Can't control "now" easily, but we can test the logic indirectly
        # by checking it returns a bool
        result = time_in_window(time(9, 0), time(17, 0))
        assert isinstance(result, bool)

    def test_overnight_window(self):
        result = time_in_window(time(22, 0), time(7, 0))
        assert isinstance(result, bool)


# ---------------------------------------------------------------------------
# approx_sunrise_sunset
# ---------------------------------------------------------------------------


class TestApproxSunriseSunset:
    def test_london_summer(self):
        # London ~51.5N, -0.12W, June 21 (longest day)
        sunrise, sunset = approx_sunrise_sunset(51.5, -0.12, datetime(2026, 6, 21))
        # Summer sunrise should be early (before 5:00 UTC), sunset late (after 20:00 UTC)
        assert sunrise.hour < 5, f"Expected sunrise before 5am UTC, got {sunrise}"
        assert sunset.hour >= 20, f"Expected sunset after 8pm UTC, got {sunset}"

    def test_london_winter(self):
        # London ~51.5N, -0.12W, Dec 21 (shortest day)
        sunrise, sunset = approx_sunrise_sunset(51.5, -0.12, datetime(2026, 12, 21))
        # Winter sunrise late (after 7:00 UTC), sunset early (before 17:00 UTC)
        assert sunrise.hour >= 7, f"Expected sunrise after 7am UTC, got {sunrise}"
        assert sunset.hour < 17, f"Expected sunset before 5pm UTC, got {sunset}"

    def test_polar_night(self):
        # North Pole area in December - sun never rises
        sunrise, sunset = approx_sunrise_sunset(80.0, 0.0, datetime(2026, 12, 21))
        # Should return solar noon for both (sun never rises)
        assert sunrise == sunset

    def test_midnight_sun(self):
        # North Pole area in June - sun never sets
        sunrise, sunset = approx_sunrise_sunset(80.0, 0.0, datetime(2026, 6, 21))
        # Should return solar noon for both (sun never sets)
        assert sunrise == sunset

    def test_returns_time_objects(self):
        sunrise, sunset = approx_sunrise_sunset(51.5, -0.12)
        assert isinstance(sunrise, time)
        assert isinstance(sunset, time)


# ---------------------------------------------------------------------------
# migrate_config
# ---------------------------------------------------------------------------


class TestMigrateConfig:
    def _make_legacy_module(self, **kwargs):
        """Create a fake module with the given attributes."""
        mod = types.ModuleType("legacy_config")
        for k, v in kwargs.items():
            setattr(mod, k, v)
        return mod

    def test_location_home_takes_priority(self):
        mod = self._make_legacy_module(
            LOCATION_HOME=[55.8, -4.2, 50],
            ZONE_HOME={"tl_y": 56.0, "tl_x": -5.0, "br_y": 55.0, "br_x": -3.0},
        )
        data = migrate_config(mod)
        assert data["flight_lat"] == 55.8
        assert data["flight_lng"] == -4.2

    def test_zone_home_fallback(self):
        mod = self._make_legacy_module(
            ZONE_HOME={"tl_y": 56.0, "tl_x": -5.0, "br_y": 55.0, "br_x": -3.0},
        )
        data = migrate_config(mod)
        assert data["flight_lat"] == round((56.0 + 55.0) / 2, 7)
        assert data["flight_lng"] == round((-5.0 + -3.0) / 2, 7)
        # Radius should be derived from the larger half-width
        assert data["flight_radius"] > 0

    def test_brightness_migration(self):
        mod = self._make_legacy_module(BRIGHTNESS=80)
        data = migrate_config(mod)
        # 80 / 20 = 4, clamped to 1-5
        assert data["screen_brightness"] == 4

    def test_brightness_clamped_low(self):
        mod = self._make_legacy_module(BRIGHTNESS=10)
        data = migrate_config(mod)
        assert data["screen_brightness"] == 1

    def test_brightness_clamped_high(self):
        mod = self._make_legacy_module(BRIGHTNESS=120)
        data = migrate_config(mod)
        assert data["screen_brightness"] == 5

    def test_min_altitude_feet_to_metres(self):
        mod = self._make_legacy_module(MIN_ALTITUDE=1000)
        data = migrate_config(mod)
        assert data["flight_min_altitude"] == max(10.0, round(1000 * 0.3048, 1))

    def test_units_metric(self):
        mod = self._make_legacy_module(TEMPERATURE_UNITS="metric")
        data = migrate_config(mod)
        assert data["temperature_unit"] == "c"
        assert data["speed_unit"] == "kmh"
        assert data["height_unit"] == "m"

    def test_units_imperial(self):
        mod = self._make_legacy_module(TEMPERATURE_UNITS="imperial")
        data = migrate_config(mod)
        assert data["temperature_unit"] == "f"
        assert data["speed_unit"] == "mph"
        assert data["height_unit"] == "ft"

    def test_rainfall_enabled_sets_weather_mode(self):
        mod = self._make_legacy_module(RAINFALL_ENABLED=True)
        data = migrate_config(mod)
        assert data["weather_mode"] == 2

    def test_weather_location_sets_weather_mode(self):
        mod = self._make_legacy_module(WEATHER_LOCATION="Glasgow")
        data = migrate_config(mod)
        assert data["weather_mode"] == 1

    def test_tar1090_url_switches_data_source(self):
        mod = self._make_legacy_module(TAR1090_URL="http://localhost/tar1090")
        data = migrate_config(mod)
        assert data["data_source"] == "tar1090"
        assert data["tar1090_url"] == "http://localhost/tar1090"

    def test_journey_code_selected_to_home_airport(self):
        mod = self._make_legacy_module(JOURNEY_CODE_SELECTED="gli")
        data = migrate_config(mod)
        assert data["home_airport_code"] == "GLI"

    def test_journey_code_selected_keeps_four_char_codes(self):
        # FAA local codes (98KY) must survive the legacy migration
        mod = self._make_legacy_module(JOURNEY_CODE_SELECTED="98ky")
        data = migrate_config(mod)
        assert data["home_airport_code"] == "98KY"

    def test_simple_renames(self):
        mod = self._make_legacy_module(
            GPIO_SLOWDOWN=4,
            HAT_PWM_ENABLED=True,
            JOURNEY_BLANK_FILLER="-",
        )
        data = migrate_config(mod)
        assert data["gpio_slowdown"] == 4
        assert data["hat_pwm_enabled"] is True
        assert data["journey_blank_filler"] == "-"

    def test_hat_pwm_true_maps_to_adafruit_quality(self):
        mod = self._make_legacy_module(HAT_PWM_ENABLED=True)
        data = migrate_config(mod)
        assert data["hardware_mapping"] == "adafruit-hat-pwm"

    def test_hat_pwm_false_maps_to_adafruit_convenience(self):
        mod = self._make_legacy_module(HAT_PWM_ENABLED=False)
        data = migrate_config(mod)
        assert data["hardware_mapping"] == "adafruit-hat"

    def test_missing_hat_pwm_defaults_to_adafruit_quality(self):
        mod = self._make_legacy_module()
        data = migrate_config(mod)
        assert data["hardware_mapping"] == "adafruit-hat-pwm"

    def test_loading_led_migration_enabled(self):
        mod = self._make_legacy_module(
            LOADING_LED_ENABLED=True,
            LOADING_LED_GPIO_PIN=18,
        )
        data = migrate_config(mod)
        assert data["loading_indicator"] == "gpio"
        assert data["loading_led_gpio_pin"] == 18

    def test_loading_led_migration_disabled(self):
        mod = self._make_legacy_module(LOADING_LED_ENABLED=False)
        data = migrate_config(mod)
        assert data["loading_indicator"] == "pixel"

    def test_empty_legacy(self):
        mod = self._make_legacy_module()
        data = migrate_config(mod)
        # Should return defaults
        assert "flight_lat" in data
        assert "temperature_unit" in data
        assert "speed_unit" in data
        assert "height_unit" in data


# ---------------------------------------------------------------------------
# is_daytime (utilities.sun_times)
# ---------------------------------------------------------------------------


class TestIsDaytime:
    def test_london_midday_summer(self):
        # London ~51.5N, -0.12W, June 21 at 12:00 - should be daytime
        assert is_daytime(51.5, -0.12, datetime(2026, 6, 21, 12, 0)) is True

    def test_london_midnight_summer(self):
        # London ~51.5N, -0.12W, June 21 at 00:00 - should be night
        assert is_daytime(51.5, -0.12, datetime(2026, 6, 21, 0, 0)) is False

    def test_london_midday_winter(self):
        # London ~51.5N, -0.12W, Dec 21 at 12:00 - should be daytime
        assert is_daytime(51.5, -0.12, datetime(2026, 12, 21, 12, 0)) is True

    def test_london_midnight_winter(self):
        # London ~51.5N, -0.12W, Dec 21 at 00:00 - should be night
        assert is_daytime(51.5, -0.12, datetime(2026, 12, 21, 0, 0)) is False

    def test_polar_night(self):
        # North Pole area in December - sun never rises
        assert is_daytime(80.0, 0.0, datetime(2026, 12, 21, 12, 0)) is False

    def test_midnight_sun(self):
        # North Pole area in June - sun never sets
        assert is_daytime(80.0, 0.0, datetime(2026, 6, 21, 0, 0)) is True

    def test_returns_bool(self):
        result = is_daytime(51.5, -0.12)
        assert isinstance(result, bool)


# ---------------------------------------------------------------------------
# theme_forecast / colour_theme properties
# ---------------------------------------------------------------------------


class TestThemeForecast:
    def test_default_duration(self):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {}
        assert cfg.theme_forecast["duration"] == "3hour"

    def test_valid_durations(self):
        from setup.configuration import Config

        for duration in ("3hour", "12hour", "3day"):
            cfg = Config.__new__(Config)
            cfg.data_store = {"theme": {"forecast": {"duration": duration}}}
            assert cfg.theme_forecast["duration"] == duration

    def test_invalid_duration_falls_back(self):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {"theme": {"forecast": {"duration": "bogus"}}}
        assert cfg.theme_forecast["duration"] == "3hour"

    def test_missing_forecast_key(self):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {"theme": {}}
        assert cfg.theme_forecast["duration"] == "3hour"

    def test_non_dict_theme(self):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {"theme": "not a dict"}
        assert cfg.theme_forecast["duration"] == "3hour"

    def test_default_daytime_high(self):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {}
        assert cfg.theme_forecast["daytime_high"] is False

    def test_stored_daytime_high_respected(self):
        from setup.configuration import Config

        for stored in (True, False):
            cfg = Config.__new__(Config)
            cfg.data_store = {"theme": {"forecast": {"daytime_high": stored}}}
            assert cfg.theme_forecast["daytime_high"] is stored

    def test_daytime_high_coerced_to_bool(self):
        from setup.configuration import Config

        for stored, expected in ((1, True), (0, False)):
            cfg = Config.__new__(Config)
            cfg.data_store = {"theme": {"forecast": {"daytime_high": stored}}}
            assert cfg.theme_forecast["daytime_high"] is expected


class TestThemeConditions:
    def test_default_disable_scroll(self):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {}
        assert cfg.theme_conditions["disable_description_scroll"] is False

    def test_disable_scroll_true(self):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {"theme": {"conditions": {"disable_description_scroll": True}}}
        assert cfg.theme_conditions["disable_description_scroll"] is True

    def test_disable_scroll_coerced_to_bool(self):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {
            "theme": {"conditions": {"disable_description_scroll": "yes"}}
        }
        assert cfg.theme_conditions["disable_description_scroll"] is True

    def test_missing_conditions_key(self):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {"theme": {}}
        assert cfg.theme_conditions["disable_description_scroll"] is False

    def test_non_dict_conditions(self):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {"theme": {"conditions": "not a dict"}}
        assert cfg.theme_conditions["disable_description_scroll"] is False

    def test_non_dict_theme(self):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {"theme": "not a dict"}
        assert cfg.theme_conditions["disable_description_scroll"] is False

    def test_default_wind_arrow_mode(self):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {}
        assert cfg.theme_conditions["wind_arrow_mode"] == "from"

    def test_valid_wind_arrow_modes(self):
        from setup.configuration import Config

        for mode in ("from", "to"):
            cfg = Config.__new__(Config)
            cfg.data_store = {"theme": {"conditions": {"wind_arrow_mode": mode}}}
            assert cfg.theme_conditions["wind_arrow_mode"] == mode

    def test_invalid_wind_arrow_mode_falls_back(self):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {"theme": {"conditions": {"wind_arrow_mode": "bogus"}}}
        assert cfg.theme_conditions["wind_arrow_mode"] == "from"

    def test_missing_wind_arrow_mode_key(self):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {"theme": {}}
        assert cfg.theme_conditions["wind_arrow_mode"] == "from"


class TestColourTheme:
    def test_default_value(self):
        from setup.configuration import DEFAULT_COLOUR_THEME, Config
        from setup.themes import DEFAULT_THEME_ID

        cfg = Config.__new__(Config)
        cfg.data_store = {}
        assert DEFAULT_COLOUR_THEME == DEFAULT_THEME_ID == "default"
        assert cfg.colour_theme == "default"

    def test_stored_value(self):
        from setup.configuration import Config

        for theme_id in ("monochrome", "pastel", "classic", "custom"):
            cfg = Config.__new__(Config)
            cfg.data_store = {"colour_theme": theme_id}
            assert cfg.colour_theme == theme_id

    def test_unknown_and_non_string_fall_back(self):
        from setup.configuration import Config

        for junk in ("bogus", 2, None, True, ["default"]):
            cfg = Config.__new__(Config)
            cfg.data_store = {"colour_theme": junk}
            assert cfg.colour_theme == "default"


class TestColourThemeMigration:
    """Pre string-id configs store the theme as an int list index; load()
    migrates those to the stable theme id."""

    @staticmethod
    def _load(tmp_path, monkeypatch, config_data):
        from setup.configuration import Config

        config_path = tmp_path / "config.json"
        config_path.write_text(json.dumps(config_data))
        monkeypatch.setattr("setup.configuration.CONFIG_PATH", config_path)
        monkeypatch.setattr(
            "setup.configuration.LEGACY_PATH", tmp_path / "does-not-exist.py"
        )
        return Config.reload()

    def test_legacy_int_migrates_to_id(self, tmp_path, monkeypatch):
        cfg = self._load(tmp_path, monkeypatch, {"colour_theme": 1})
        assert cfg.colour_theme == "monochrome"

    def test_out_of_range_int_migrates_to_default(self, tmp_path, monkeypatch):
        cfg = self._load(tmp_path, monkeypatch, {"colour_theme": 99})
        assert cfg.colour_theme == "default"

    def test_string_ids_pass_through(self, tmp_path, monkeypatch):
        cfg = self._load(tmp_path, monkeypatch, {"colour_theme": "pastel"})
        assert cfg.colour_theme == "pastel"
        # The stored file keeps the id string - no re-migration.
        assert (
            json.loads((tmp_path / "config.json").read_text())["colour_theme"]
            == "pastel"
        )

    def test_flat_legacy_theme_int_migrates_to_id(self, tmp_path, monkeypatch):
        # Pre-nested configs stored the display theme under flat "theme".
        cfg = self._load(tmp_path, monkeypatch, {"theme": 2})
        assert cfg.colour_theme == "pastel"
        assert cfg.theme_forecast["duration"] == "3hour"


class TestCustomColourThemes:
    def test_default_has_custom_entry(self):
        from setup.configuration import Config
        from setup.themes import CUSTOM_THEME_ID

        cfg = Config.__new__(Config)
        cfg.data_store = {}
        subtree = cfg.custom_colour_themes
        assert set(subtree) == {CUSTOM_THEME_ID}
        theme = subtree[CUSTOM_THEME_ID]
        assert theme["title"] == "Custom"

    def test_default_colours_match_the_default_theme(self):
        from setup.configuration import Config
        from setup.themes import (
            CUSTOM_THEME_ID,
            THEME_DEFAULT,
            default_custom_colour_themes,
        )

        cfg = Config.__new__(Config)
        cfg.data_store = {}
        colours_map = cfg.custom_colour_themes[CUSTOM_THEME_ID]["colours"]
        assert colours_map == default_custom_colour_themes()[CUSTOM_THEME_ID]["colours"]
        for key, value in colours_map.items():
            assert key == key.lower()
            assert value.lower().startswith("#")
            assert value == _themes_hex(THEME_DEFAULT[key.upper()])

    def test_stored_title_preserved(self):
        from setup.configuration import Config
        from setup.themes import CUSTOM_THEME_ID

        cfg = Config.__new__(Config)
        cfg.data_store = {
            "custom_colour_themes": {"custom": {"title": "Night Ops", "colours": {}}}
        }
        assert cfg.custom_colour_themes[CUSTOM_THEME_ID]["title"] == "Night Ops"

    def test_stored_colours_override_defaults(self):
        from setup.configuration import Config
        from setup.themes import CUSTOM_THEME_ID, parse_colour_hex

        cfg = Config.__new__(Config)
        cfg.data_store = {
            "custom_colour_themes": {
                "custom": {"colours": {"bg": "#123456", "nope": "#ffffff"}}
            }
        }
        colours_map = cfg.custom_colour_themes[CUSTOM_THEME_ID]["colours"]
        assert colours_map["bg"] == "#123456"
        # Unknown keys survive (forward compatibility)...
        assert colours_map["nope"] == "#ffffff"
        # ...and every default colour is still present.
        assert len(colours_map) >= 40
        assert parse_colour_hex(colours_map["text"]) is not None

    def test_future_theme_ids_preserved(self):
        from setup.configuration import Config
        from setup.themes import CUSTOM_THEME_ID

        cfg = Config.__new__(Config)
        cfg.data_store = {
            "custom_colour_themes": {
                "sunset": {"title": "Sunset", "colours": {"bg": "#ff0000"}},
            }
        }
        subtree = cfg.custom_colour_themes
        assert subtree["sunset"]["title"] == "Sunset"
        assert subtree["sunset"]["colours"]["bg"] == "#ff0000"
        assert CUSTOM_THEME_ID in subtree

    def test_non_dict_entry_skipped_but_default_intact(self):
        from setup.configuration import Config
        from setup.themes import CUSTOM_THEME_ID

        cfg = Config.__new__(Config)
        cfg.data_store = {"custom_colour_themes": {"custom": "junk"}}
        subtree = cfg.custom_colour_themes
        assert subtree[CUSTOM_THEME_ID]["title"] == "Custom"
        assert subtree[CUSTOM_THEME_ID]["colours"]

    def test_non_dict_subtree_falls_back_to_default(self):
        from setup.configuration import Config
        from setup.themes import CUSTOM_THEME_ID

        cfg = Config.__new__(Config)
        cfg.data_store = {"custom_colour_themes": "junk"}
        assert CUSTOM_THEME_ID in cfg.custom_colour_themes

    def test_result_is_a_copy(self):
        from setup.configuration import Config
        from setup.themes import CUSTOM_THEME_ID

        cfg = Config.__new__(Config)
        cfg.data_store = {}
        first = cfg.custom_colour_themes
        first[CUSTOM_THEME_ID]["colours"]["bg"] = "#112233"
        assert cfg.custom_colour_themes[CUSTOM_THEME_ID]["colours"]["bg"] != "#112233"


def _themes_hex(colour) -> str:
    from setup.themes import hex_from_colour

    return hex_from_colour(colour)


class TestBrightnessMode:
    def test_default_value(self):
        from setup.configuration import DEFAULT_BRIGHTNESS_MODE, Config

        cfg = Config.__new__(Config)
        cfg.data_store = {}
        assert cfg.brightness_mode == DEFAULT_BRIGHTNESS_MODE

    def test_valid_modes(self):
        from setup.configuration import Config

        for mode in ("simple", "advanced"):
            cfg = Config.__new__(Config)
            cfg.data_store = {"brightness_mode": mode}
            assert cfg.brightness_mode == mode

    def test_invalid_falls_back(self):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {"brightness_mode": "bogus"}
        assert cfg.brightness_mode == "simple"

    def test_case_insensitive(self):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {"brightness_mode": "ADVANCED"}
        assert cfg.brightness_mode == "advanced"

    def test_default_in_defaults(self):
        from setup.configuration import DEFAULT_BRIGHTNESS_MODE, DEFAULTS

        assert DEFAULTS["brightness_mode"] == DEFAULT_BRIGHTNESS_MODE


# ---------------------------------------------------------------------------
# flight_body_types property
# ---------------------------------------------------------------------------


class TestFlightBodyTypes:
    def _cfg(self, stored=None):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {} if stored is None else stored
        return cfg

    def test_default_when_key_absent(self):
        assert self._cfg().flight_body_types == "wnrtbghmu"

    def test_no_op_default_is_everything(self):
        assert self._cfg({"flight_body_types": "wnrtbghmu"}).flight_body_types == (
            "wnrtbghmu"
        )

    def test_subset_kept_canonical_order(self):
        assert self._cfg({"flight_body_types": "ut"}).flight_body_types == "tu"

    def test_duplicates_dedupe(self):
        assert self._cfg({"flight_body_types": "tt t"}).flight_body_types == "t"

    def test_invalid_chars_dropped(self):
        assert self._cfg({"flight_body_types": "tx!9"}).flight_body_types == "t"

    def test_all_invalid_falls_back_to_default(self):
        assert self._cfg({"flight_body_types": "xyz"}).flight_body_types == (
            "wnrtbghmu"
        )

    def test_empty_string_is_a_legal_show_nothing(self):
        assert self._cfg({"flight_body_types": ""}).flight_body_types == ""

    def test_default_seeded_in_defaults(self):
        from setup.configuration import DEFAULTS

        assert DEFAULTS["flight_body_types"] == "wnrtbghmu"


# ---------------------------------------------------------------------------
# hardware_mapping property
# ---------------------------------------------------------------------------


class TestHardwareMapping:
    @staticmethod
    def _cfg(data):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = data
        return cfg

    def test_default_value(self):
        from setup.configuration import DEFAULT_HARDWARE_MAPPING

        assert self._cfg({}).hardware_mapping == DEFAULT_HARDWARE_MAPPING

    def test_default_in_defaults(self):
        from setup.configuration import DEFAULT_HARDWARE_MAPPING, DEFAULTS

        assert DEFAULTS["hardware_mapping"] == DEFAULT_HARDWARE_MAPPING

    def test_valid_values_pass_through(self):
        for mapping in ("adafruit-hat-pwm", "adafruit-hat", "regular"):
            assert self._cfg({"hardware_mapping": mapping}).hardware_mapping == mapping

    def test_case_insensitive(self):
        assert self._cfg({"hardware_mapping": "REGULAR"}).hardware_mapping == "regular"

    def test_invalid_falls_back_to_default(self):
        from setup.configuration import DEFAULT_HARDWARE_MAPPING

        for bad in ("bogus", "adafruit", 123, None):
            assert (
                self._cfg({"hardware_mapping": bad}).hardware_mapping
                == DEFAULT_HARDWARE_MAPPING
            ), f"{bad!r} should fall back to {DEFAULT_HARDWARE_MAPPING!r}"

    def test_legacy_hat_pwm_true_derives_quality(self):
        """Pre-upgrade installs only have the hat_pwm_enabled bool."""
        assert (
            self._cfg({"hat_pwm_enabled": True}).hardware_mapping == "adafruit-hat-pwm"
        )

    def test_legacy_hat_pwm_false_derives_convenience(self):
        assert self._cfg({"hat_pwm_enabled": False}).hardware_mapping == "adafruit-hat"

    def test_legacy_default_derives_quality(self):
        assert self._cfg({}).hardware_mapping == "adafruit-hat-pwm"

    def test_explicit_mapping_wins_over_legacy(self):
        """A stored mapping is authoritative - the legacy bool must not
        clobber e.g. a Seengreat install."""
        assert (
            self._cfg(
                {"hardware_mapping": "regular", "hat_pwm_enabled": False}
            ).hardware_mapping
            == "regular"
        )


# ---------------------------------------------------------------------------
# hardware_mapping load() migration
# ---------------------------------------------------------------------------


class TestHardwareMappingMigration:
    """Upgrades keep existing Adafruit settings: config.json files stored
    before hardware_mapping existed get derived from hat_pwm_enabled."""

    @staticmethod
    def _load(tmp_path, monkeypatch, config_data):
        from setup.configuration import Config

        config_path = tmp_path / "config.json"
        config_path.write_text(json.dumps(config_data))
        monkeypatch.setattr("setup.configuration.CONFIG_PATH", config_path)
        monkeypatch.setattr(
            "setup.configuration.LEGACY_PATH", tmp_path / "does-not-exist.py"
        )
        cfg = Config.reload()
        return cfg, config_path

    def test_no_legacy_key_gets_default_mapping(self, tmp_path, monkeypatch):
        cfg, config_path = self._load(tmp_path, monkeypatch, {})
        assert cfg.hardware_mapping == "adafruit-hat-pwm"
        assert json.loads(config_path.read_text())["hardware_mapping"] == (
            "adafruit-hat-pwm"
        )

    def test_convenience_install_upgrades_to_adafruit_hat(self, tmp_path, monkeypatch):
        cfg, _ = self._load(tmp_path, monkeypatch, {"hat_pwm_enabled": False})
        assert cfg.hardware_mapping == "adafruit-hat"

    def test_quality_install_upgrades_to_adafruit_hat_pwm(self, tmp_path, monkeypatch):
        cfg, _ = self._load(tmp_path, monkeypatch, {"hat_pwm_enabled": True})
        assert cfg.hardware_mapping == "adafruit-hat-pwm"

    def test_explicit_mapping_not_overwritten(self, tmp_path, monkeypatch):
        """A Seengreat install keeps "regular" even when the legacy bool is
        still present from before."""
        cfg, config_path = self._load(
            tmp_path,
            monkeypatch,
            {"hardware_mapping": "regular", "hat_pwm_enabled": True},
        )
        assert cfg.hardware_mapping == "regular"
        assert json.loads(config_path.read_text())["hardware_mapping"] == "regular"

    def test_existing_mapping_not_rewritten_in_file(self, tmp_path, monkeypatch):
        stored = {"hardware_mapping": "adafruit-hat", "hat_pwm_enabled": True}
        cfg, config_path = self._load(tmp_path, monkeypatch, stored)
        assert cfg.hardware_mapping == "adafruit-hat"
        # The migration must not flip a valid stored mapping
        assert json.loads(config_path.read_text())["hardware_mapping"] == (
            "adafruit-hat"
        )


# ---------------------------------------------------------------------------
# loading_indicator property
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Longitude normalisation
# ---------------------------------------------------------------------------


class TestNormaliseLongitude:
    def test_positive_wrap(self):
        from setup.configuration import _normalise_longitude

        assert _normalise_longitude(366.0) == 6.0

    def test_negative_wrap(self):
        from setup.configuration import _normalise_longitude

        assert _normalise_longitude(-366.0) == -6.0

    def test_already_in_range(self):
        from setup.configuration import _normalise_longitude

        assert _normalise_longitude(0.0) == 0.0
        assert _normalise_longitude(180.0) == -180.0
        assert _normalise_longitude(-180.0) == -180.0
        assert _normalise_longitude(90.0) == 90.0
        assert _normalise_longitude(-90.0) == -90.0

    def test_large_positive(self):
        from setup.configuration import _normalise_longitude

        assert _normalise_longitude(720.0) == 0.0
        assert _normalise_longitude(540.0) == -180.0

    def test_large_negative(self):
        from setup.configuration import _normalise_longitude

        assert _normalise_longitude(-720.0) == 0.0
        assert _normalise_longitude(-540.0) == -180.0


class TestNormaliseLongitudes:
    def test_fixes_bad_longitudes(self):
        from setup.configuration import _normalise_longitudes

        data = {
            "flight_lng": 366.0,
            "flight_observer_lng": -190.0,
            "flight_zone_tl_x": 400.0,
            "flight_zone_br_x": -200.0,
        }
        changed = _normalise_longitudes(data)
        assert changed is True
        assert data["flight_lng"] == 6.0
        assert data["flight_observer_lng"] == 170.0
        assert data["flight_zone_tl_x"] == 40.0
        assert data["flight_zone_br_x"] == 160.0

    def test_no_change_when_already_valid(self):
        from setup.configuration import _normalise_longitudes

        data = {
            "flight_lng": -4.25,
            "flight_observer_lng": -4.25,
            "flight_zone_tl_x": -4.57,
            "flight_zone_br_x": -3.93,
        }
        changed = _normalise_longitudes(data)
        assert changed is False
        assert data["flight_lng"] == -4.25
        assert data["flight_observer_lng"] == -4.25

    def test_missing_keys_no_error(self):
        from setup.configuration import _normalise_longitudes

        data = {"flight_lat": 55.87}
        changed = _normalise_longitudes(data)
        assert changed is False

    def test_non_numeric_no_error(self):
        from setup.configuration import _normalise_longitudes

        data = {"flight_lng": "not a number"}
        changed = _normalise_longitudes(data)
        assert changed is False

    def test_web_wrap_lng_matches_config(self):
        """The web app wrap_lng should produce the same results as the config normaliser."""
        from setup.configuration import _normalise_longitude

        # We can't import web.app easily (Flask), so re-test the algorithm
        for lng in [366, -366, 0, 180, -180, 720, -720, 540, -540, 6.5, -4.25]:
            expected = ((lng + 180) % 360 + 360) % 360 - 180
            assert _normalise_longitude(lng) == expected


class TestLoadingIndicator:
    def test_default_value(self):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {}
        assert cfg.loading_indicator == "pixel"

    def test_valid_modes(self):
        from setup.configuration import Config

        for mode in ("none", "pixel", "gpio"):
            cfg = Config.__new__(Config)
            cfg.data_store = {"loading_indicator": mode}
            assert cfg.loading_indicator == mode

    def test_invalid_falls_back(self):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {"loading_indicator": "bogus"}
        assert cfg.loading_indicator == "pixel"

    def test_case_insensitive(self):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {"loading_indicator": "GPIO"}
        assert cfg.loading_indicator == "gpio"


class TestLoadingLedGpioPin:
    """The shipped default is "", so the getter must not crash on it."""

    def _pin(self, stored) -> int:
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = stored
        return cfg.loading_led_gpio_pin

    def test_default_empty_string_is_zero(self):
        assert self._pin({}) == 0

    def test_empty_string_value_is_zero(self):
        assert self._pin({"loading_led_gpio_pin": ""}) == 0

    def test_integer_passes_through(self):
        assert self._pin({"loading_led_gpio_pin": 25}) == 25

    def test_numeric_string_coerced(self):
        assert self._pin({"loading_led_gpio_pin": "17"}) == 17

    def test_invalid_value_is_zero(self):
        assert self._pin({"loading_led_gpio_pin": "bogus"}) == 0

    def test_none_is_zero(self):
        assert self._pin({"loading_led_gpio_pin": None}) == 0


class TestWeatherRefreshMinutes:
    """Tests for the configurable weather refresh interval."""

    def test_default_value(self):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {}
        assert cfg.weather_refresh_minutes == 5

    def test_clamps_below_minimum(self):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {"weather_refresh_minutes": 0}
        assert cfg.weather_refresh_minutes == 1

    def test_clamps_above_maximum(self):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {"weather_refresh_minutes": 121}
        assert cfg.weather_refresh_minutes == 120

    def test_valid_value_passes_through(self):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {"weather_refresh_minutes": 30}
        assert cfg.weather_refresh_minutes == 30

    def test_non_numeric_falls_back(self):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {"weather_refresh_minutes": "soon"}
        assert cfg.weather_refresh_minutes == 5

    def test_none_falls_back(self):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {"weather_refresh_minutes": None}
        assert cfg.weather_refresh_minutes == 5

    def test_seconds_is_minutes_times_sixty(self):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {"weather_refresh_minutes": 10}
        assert cfg.weather_refresh_seconds == 600

    def test_seconds_reflects_clamping(self):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {"weather_refresh_minutes": 0}
        assert cfg.weather_refresh_seconds == 60


# ---------------------------------------------------------------------------
# details / details_custom_template properties
# ---------------------------------------------------------------------------


class TestDetails:
    def test_default_value(self):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {}
        assert cfg.details == 0

    def test_stored_value(self):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {"details": 2}
        assert cfg.details == 2


class TestDetailsCustomTemplate:
    def test_default_value(self):
        from setup.configuration import DEFAULT_DETAILS_CUSTOM_TEMPLATE, Config

        cfg = Config.__new__(Config)
        cfg.data_store = {}
        assert cfg.details_custom_template == DEFAULT_DETAILS_CUSTOM_TEMPLATE

    def test_stored_value(self):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        custom = "{plane} ({registration})"
        cfg.data_store = {"details_custom_template": custom}
        assert cfg.details_custom_template == custom

    def test_default_template_in_defaults(self):
        from setup.configuration import DEFAULT_DETAILS_CUSTOM_TEMPLATE, DEFAULTS

        assert DEFAULTS["details_custom_template"] == DEFAULT_DETAILS_CUSTOM_TEMPLATE


class TestShowEmergencySquawk:
    def test_default_value(self):
        from setup.configuration import DEFAULT_SHOW_EMERGENCY_SQUAWK, Config

        cfg = Config.__new__(Config)
        cfg.data_store = {}
        assert cfg.show_emergency_squawk == DEFAULT_SHOW_EMERGENCY_SQUAWK
        assert cfg.show_emergency_squawk is False  # shipped default is off

    def test_stored_value(self):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {"show_emergency_squawk": True}
        assert cfg.show_emergency_squawk is True

    def test_default_in_defaults_dict(self):
        from setup.configuration import DEFAULT_SHOW_EMERGENCY_SQUAWK, DEFAULTS

        assert DEFAULTS["show_emergency_squawk"] == DEFAULT_SHOW_EMERGENCY_SQUAWK

    def test_key_present_after_defaults_merge(self):
        """A config.json written before this option existed still exposes
        the key: load() merges DEFAULTS under the stored values."""
        import copy

        from setup.configuration import DEFAULTS, Config

        cfg = Config.__new__(Config)
        cfg.data_store = copy.deepcopy(DEFAULTS)  # mimics load()'s merge
        assert "show_emergency_squawk" in cfg.as_dict()


# ---------------------------------------------------------------------------
# screen_schedule_advanced property + normalisation
# ---------------------------------------------------------------------------


class TestScreenScheduleAdvanced:
    def test_default_value(self):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {}
        assert cfg.screen_schedule_advanced == []

    def test_valid_entries_sorted(self):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {
            "screen_schedule_advanced": [
                {"time": "17:00", "brightness": 5},
                {"time": "08:00", "brightness": 2},
            ]
        }
        assert cfg.screen_schedule_advanced == [
            {"time": "08:00", "brightness": 2},
            {"time": "17:00", "brightness": 5},
        ]

    def test_invalid_entries_dropped(self):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {
            "screen_schedule_advanced": [
                {"time": "08:00", "brightness": 2},
                {"time": "bogus", "brightness": 3},
                {"time": "", "brightness": 3},
                {"time": None, "brightness": 3},
                "junk",
                {"time": "09:00", "brightness": "nope"},
                {"brightness": 4},
            ]
        }
        assert cfg.screen_schedule_advanced == [{"time": "08:00", "brightness": 2}]

    def test_brightness_clamped(self):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {
            "screen_schedule_advanced": [
                {"time": "08:00", "brightness": 99},
                {"time": "09:00", "brightness": -3},
            ]
        }
        assert cfg.screen_schedule_advanced == [
            {"time": "08:00", "brightness": 5},
            {"time": "09:00", "brightness": 0},
        ]

    def test_duplicate_times_last_wins(self):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {
            "screen_schedule_advanced": [
                {"time": "08:00", "brightness": 2},
                {"time": "08:00", "brightness": 4},
            ]
        }
        assert cfg.screen_schedule_advanced == [{"time": "08:00", "brightness": 4}]

    def test_non_list_falls_back(self):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {"screen_schedule_advanced": "not a list"}
        assert cfg.screen_schedule_advanced == []

    def test_default_in_defaults(self):
        from setup.configuration import DEFAULT_SCREEN_SCHEDULE_ADVANCED, DEFAULTS

        assert DEFAULTS["screen_schedule_advanced"] == DEFAULT_SCREEN_SCHEDULE_ADVANCED

    def test_normalise_sorts_and_dedupes(self):
        from setup.configuration import _normalise_advanced_schedule

        data = {
            "screen_schedule_advanced": [
                {"time": "17:00", "brightness": 5},
                {"time": "8:00", "brightness": 2},
                {"time": "13:00", "brightness": 3},
                {"time": "13:00", "brightness": 1},
                {"time": "bogus", "brightness": 4},
            ]
        }
        assert _normalise_advanced_schedule(data) is True
        assert data["screen_schedule_advanced"] == [
            {"time": "08:00", "brightness": 2},
            {"time": "13:00", "brightness": 1},
            {"time": "17:00", "brightness": 5},
        ]

    def test_normalise_idempotent(self):
        from setup.configuration import _normalise_advanced_schedule

        data = {"screen_schedule_advanced": [{"time": "07:00", "brightness": 5}]}
        assert _normalise_advanced_schedule(data) is False
        assert _normalise_advanced_schedule(data) is False

    def test_normalise_non_list(self):
        from setup.configuration import _normalise_advanced_schedule

        data = {"screen_schedule_advanced": "nope"}
        assert _normalise_advanced_schedule(data) is True
        assert data["screen_schedule_advanced"] == []

    def test_normalise_absent_key_no_change(self):
        from setup.configuration import _normalise_advanced_schedule

        data = {}
        assert _normalise_advanced_schedule(data) is False
        assert "screen_schedule_advanced" not in data

    def test_parse_schedule_time(self):
        from setup.configuration import _parse_schedule_time

        assert _parse_schedule_time("08:30").strftime("%H:%M") == "08:30"
        assert _parse_schedule_time(" 22:05 ").strftime("%H:%M") == "22:05"
        assert _parse_schedule_time("bogus") is None
        assert _parse_schedule_time("") is None
        assert _parse_schedule_time(None) is None
        assert _parse_schedule_time(25) is None


class TestAdvancedBrightnessPercentAt:
    """Tests for the advanced schedule's active-entry lookup."""

    ENTRIES = [
        {"time": "08:00", "brightness": 2},
        {"time": "13:00", "brightness": 5},
        {"time": "22:00", "brightness": 0},
    ]

    def _cfg(self, entries, mode="advanced"):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {
            "brightness_mode": mode,
            "screen_schedule_advanced": entries,
        }
        return cfg

    def test_empty_schedule_returns_none(self):
        cfg = self._cfg([])
        assert cfg.advanced_brightness_percent_at(_t(10, 0)) is None
        assert cfg.active_advanced_entry(_t(10, 0)) is None

    def test_before_first_entry_wraps_to_last(self):
        cfg = self._cfg(self.ENTRIES)
        # 07:59 is before 08:00, so the last entry (22:00) still holds.
        assert cfg.advanced_brightness_percent_at(_t(7, 59)) == 0
        assert cfg.active_advanced_entry(_t(7, 59)) == {
            "time": "22:00",
            "brightness": 0,
        }

    def test_boundary_is_start_inclusive(self):
        cfg = self._cfg(self.ENTRIES)
        assert cfg.advanced_brightness_percent_at(_t(8, 0)) == 40
        assert cfg.advanced_brightness_percent_at(_t(13, 0)) == 100
        assert cfg.advanced_brightness_percent_at(_t(22, 0)) == 0

    def test_between_entries(self):
        cfg = self._cfg(self.ENTRIES)
        assert cfg.advanced_brightness_percent_at(_t(12, 59)) == 40
        assert cfg.advanced_brightness_percent_at(_t(21, 59)) == 100

    def test_midnight_uses_last_entry(self):
        cfg = self._cfg(self.ENTRIES)
        assert cfg.advanced_brightness_percent_at(_t(0, 0)) == 0
        assert cfg.advanced_brightness_percent_at(_t(23, 59)) == 0

    def test_single_entry_always_active(self):
        cfg = self._cfg([{"time": "12:00", "brightness": 3}])
        assert cfg.advanced_brightness_percent_at(_t(0, 0)) == 60
        assert cfg.advanced_brightness_percent_at(_t(23, 59)) == 60

    def test_defaults_to_now(self):
        cfg = self._cfg(self.ENTRIES)
        # No injected time - must not raise and must return a percent.
        assert cfg.advanced_brightness_percent_at() in (0, 20, 40, 60, 80, 100)


class TestIsInDeviceStandbyAdvanced:
    """Standby semantics for the advanced brightness schedule."""

    def _cfg(self, entries, mode="advanced"):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {
            "brightness_mode": mode,
            "screen_schedule_advanced": entries,
        }
        return cfg

    def test_zero_entry_is_standby(self):
        cfg = self._cfg([{"time": "22:00", "brightness": 0}])
        assert cfg.is_in_device_standby() is True

    def test_nonzero_entry_not_standby(self):
        cfg = self._cfg([{"time": "22:00", "brightness": 3}])
        assert cfg.is_in_device_standby() is False

    def test_empty_schedule_not_standby(self):
        cfg = self._cfg([])
        assert cfg.is_in_device_standby() is False

    def test_simple_mode_unchanged(self):
        cfg = self._cfg([], mode="simple")
        cfg.data_store["screen_schedule_enabled"] = False
        assert cfg.is_in_device_standby() is False

        cfg.data_store["screen_schedule_enabled"] = True
        cfg.data_store["screen_schedule_start"] = "00:00"
        cfg.data_store["screen_schedule_end"] = "00:00"
        cfg.data_store["screen_schedule_brightness"] = 0
        assert cfg.is_in_device_standby() is True


# ---------------------------------------------------------------------------
# airport_code_format
# ---------------------------------------------------------------------------


class TestAirportCodeFormat:
    def _cfg(self, value):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {} if value is None else {"airport_code_format": value}
        return cfg

    def test_default_is_iata(self):
        from setup.configuration import DEFAULT_AIRPORT_CODE_FORMAT

        assert DEFAULT_AIRPORT_CODE_FORMAT == "iata"
        assert self._cfg(None).airport_code_format == "iata"

    def test_valid_values(self):
        assert self._cfg("icao").airport_code_format == "icao"
        assert self._cfg("iata").airport_code_format == "iata"

    def test_normalised(self):
        assert self._cfg(" ICAO ").airport_code_format == "icao"

    def test_invalid_falls_back_to_default(self):
        assert self._cfg("4char").airport_code_format == "iata"
        assert self._cfg("123").airport_code_format == "iata"


class TestAirlineLogoBackground:
    def _cfg(self, value):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {} if value is None else {"airline_logo_background": value}
        return cfg

    def test_default_is_black(self):
        from setup.configuration import DEFAULT_AIRLINE_LOGO_BACKGROUND

        assert DEFAULT_AIRLINE_LOGO_BACKGROUND == "black"
        assert self._cfg(None).airline_logo_background == "black"

    def test_valid_values(self):
        assert self._cfg("black").airline_logo_background == "black"
        assert self._cfg("white").airline_logo_background == "white"

    def test_normalised(self):
        assert self._cfg(" WHITE ").airline_logo_background == "white"

    def test_invalid_falls_back_to_default(self):
        assert self._cfg("sepia").airline_logo_background == "black"
        assert self._cfg("").airline_logo_background == "black"


class TestApiLimitMode:
    """Config.api_limit_mode - the global per-provider limiting switch."""

    @staticmethod
    def _cfg(value=None):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = {} if value is None else {"api_limit_mode": value}
        return cfg

    def test_default_is_none(self):
        cfg = self._cfg()
        assert cfg.api_limit_mode == "none"

    def test_valid_values_pass_through(self):
        assert self._cfg("daily").api_limit_mode == "daily"
        assert self._cfg("monthly").api_limit_mode == "monthly"

    def test_invalid_values_fall_back_to_none(self):
        assert self._cfg("hourly").api_limit_mode == "none"
        assert self._cfg(42).api_limit_mode == "none"
        assert self._cfg(None).api_limit_mode == "none"

    def test_default_declared_in_defaults(self):
        from setup.configuration import DEFAULT_API_LIMIT_MODE, DEFAULTS

        assert DEFAULTS["api_limit_mode"] == DEFAULT_API_LIMIT_MODE
        assert DEFAULT_API_LIMIT_MODE == "none"


class TestGammaCorrection:
    """Config.gamma_correction / Config.image_gamma (see image_gamma.py)."""

    @staticmethod
    def _cfg(store=None):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = store or {}
        return cfg

    def test_defaults_on_with_adafruit_exponent(self):
        from setup.configuration import DEFAULTS

        assert self._cfg().gamma_correction is True
        assert self._cfg().image_gamma == 2.6
        assert DEFAULTS["gamma_correction"] is True
        assert DEFAULTS["image_gamma"] == 2.6

    def test_toggle_off(self):
        assert self._cfg({"gamma_correction": False}).gamma_correction is False

    def test_exponent_clamped(self):
        assert self._cfg({"image_gamma": 9.0}).image_gamma == 3.0
        assert self._cfg({"image_gamma": -1}).image_gamma == 0.1

    def test_exponent_declared_in_defaults(self):
        from setup.configuration import DEFAULT_IMAGE_GAMMA

        assert DEFAULT_IMAGE_GAMMA == 2.6


class TestCallsignSpace:
    """Config.callsign_space - optional callsign letter/number gap."""

    @staticmethod
    def _cfg(store=None):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = store or {}
        return cfg

    def test_default_off(self):
        from setup.configuration import DEFAULTS

        assert self._cfg().callsign_space is False
        assert DEFAULTS["callsign_space"] is False

    def test_toggle_on(self):
        assert self._cfg({"callsign_space": True}).callsign_space is True

    def test_coerced_to_bool(self):
        assert self._cfg({"callsign_space": "yes"}).callsign_space is True
        assert self._cfg({"callsign_space": ""}).callsign_space is False


class TestAbbreviateAirlineName:
    """Config.abbreviate_airline_name - colloquial info-bar airline names."""

    @staticmethod
    def _cfg(store=None):
        from setup.configuration import Config

        cfg = Config.__new__(Config)
        cfg.data_store = store or {}
        return cfg

    def test_default_off(self):
        from setup.configuration import DEFAULTS

        assert self._cfg().abbreviate_airline_name is False
        assert DEFAULTS["abbreviate_airline_name"] is False

    def test_toggle_on(self):
        assert (
            self._cfg({"abbreviate_airline_name": True}).abbreviate_airline_name is True
        )

    def test_coerced_to_bool(self):
        assert (
            self._cfg({"abbreviate_airline_name": "yes"}).abbreviate_airline_name
            is True
        )
        assert (
            self._cfg({"abbreviate_airline_name": ""}).abbreviate_airline_name is False
        )
