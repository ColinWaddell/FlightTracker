"""Tests for the provider-facing web plumbing in web/app.py.

Covers:
- _parse_provider_form (priority list JSON payloads)
- _parse_provider_settings (providers.<pid>.<field> form keys + mask
  token semantics)
- parse_settings_form provider entries end-to-end
- /debug-config schema-driven redaction
- settings page data masking (secrets never sent to the browser)
"""

from __future__ import annotations

import json
from unittest.mock import MagicMock

import pytest


@pytest.fixture
def cfg():
    """A Config stand-in with provider plumbing."""
    from setup.configuration import Config

    cfg = Config.__new__(Config)
    cfg.data_store = {}
    return cfg


# ---------------------------------------------------------------------------
# _parse_provider_form
# ---------------------------------------------------------------------------


class TestParseProviderForm:
    def test_valid_json_becomes_provider_list(self):
        from web.app import _parse_provider_form

        form = {
            "flight_providers_json": json.dumps(
                [
                    {"provider": "tar1090", "enabled": True},
                    {"provider": "fr24", "enabled": False},
                ]
            )
        }
        out = _parse_provider_form(form, MagicMock())
        assert out["flight_providers"] == [
            {"provider": "tar1090", "enabled": True},
            {"provider": "fr24", "enabled": False},
        ]

    def test_route_payload_maps_to_route_providers_key(self):
        from web.app import _parse_provider_form

        form = {
            "route_providers_json": json.dumps([{"provider": "hexdb", "enabled": True}])
        }
        out = _parse_provider_form(form, MagicMock())
        assert out["route_providers"] == [{"provider": "hexdb", "enabled": True}]

    def test_unknown_provider_dropped_with_no_crash(self):
        from web.app import _parse_provider_form

        form = {
            "flight_providers_json": json.dumps([{"provider": "nope", "enabled": 1}])
        }
        out = _parse_provider_form(form, MagicMock())
        assert out == {}

    def test_malformed_json_ignored(self):
        from web.app import _parse_provider_form

        out = _parse_provider_form({"flight_providers_json": "{not json"}, MagicMock())
        assert out == {}

    def test_absent_payload_omits_key(self):
        from web.app import _parse_provider_form

        assert _parse_provider_form({}, MagicMock()) == {}


# ---------------------------------------------------------------------------
# _parse_provider_settings - mask semantics through the web path
# ---------------------------------------------------------------------------


class TestParseProviderSettings:
    def test_sensitive_mask_token_keeps_stored_value(self):
        from web.app import _parse_provider_settings

        cfg = MagicMock()
        cfg.provider_settings.return_value = {
            "client_id": "my-id",
            "client_secret": "S3CR3T",
        }

        form = {
            "providers.opensky.client_id": "my-id",
            "providers.opensky.client_secret": "**********",  # untouched in UI
        }
        subtree = _parse_provider_settings(form, cfg)

        # Cleaned settings include the descriptor defaults (the shared
        # rate-limit and polling fields ride the flight descriptors now).
        assert subtree["opensky"] == {
            "client_id": "my-id",
            "client_secret": "S3CR3T",
            "api_limiting_enabled": False,
            "api_limit": 500,
            "polling_interval": 22,
        }

    def test_sensitive_empty_string_clears_value(self):
        from web.app import _parse_provider_settings

        cfg = MagicMock()
        cfg.provider_settings.return_value = {"client_secret": "S3CR3T"}

        form = {"providers.opensky.client_secret": ""}
        subtree = _parse_provider_settings(form, cfg)
        assert subtree["opensky"]["client_secret"] == ""

    def test_sensitive_new_value_replaces(self):
        from web.app import _parse_provider_settings

        cfg = MagicMock()
        cfg.provider_settings.return_value = {"client_secret": "OLD"}

        form = {"providers.opensky.client_secret": "NEW-KEY"}
        subtree = _parse_provider_settings(form, cfg)
        assert subtree["opensky"]["client_secret"] == "NEW-KEY"

    def test_unknown_provider_ignored(self):
        from web.app import _parse_provider_settings

        form = {"providers.nosuch.key": "x"}
        assert _parse_provider_settings(form, MagicMock()) == {}

    def test_only_touched_providers_returned(self):
        from web.app import _parse_provider_settings

        cfg = MagicMock()
        form = {"providers.fr24.nothing": ""}
        # "nothing" is not a fr24 field, so it is dropped and the cleaned
        # subtree is just the descriptor defaults.
        subtree = _parse_provider_settings(form, cfg)
        assert subtree["fr24"] == {
            "api_limiting_enabled": False,
            "api_limit": 500,
            "polling_interval": 30,
        }

    # Bool fields ride the hidden-false + checkbox pair the Vue page
    # submits (DOM order: hidden first, checkbox second) - the last
    # posted value wins.

    def test_bool_checkbox_checked_after_hidden_false(self):
        from werkzeug.datastructures import MultiDict

        from web.app import _parse_provider_settings

        cfg = MagicMock()
        cfg.provider_settings.return_value = {}
        form = MultiDict(
            [
                ("providers.adsbdb.api_limiting_enabled", "false"),
                ("providers.adsbdb.api_limiting_enabled", "on"),
            ]
        )
        subtree = _parse_provider_settings(form, cfg)
        assert subtree["adsbdb"]["api_limiting_enabled"] is True

    def test_bool_checkbox_unchecked_posts_hidden_false(self):
        from werkzeug.datastructures import MultiDict

        from web.app import _parse_provider_settings

        cfg = MagicMock()
        cfg.provider_settings.return_value = {"api_limiting_enabled": True}
        form = MultiDict([("providers.adsbdb.api_limiting_enabled", "false")])
        subtree = _parse_provider_settings(form, cfg)
        # Unticking must actually clear the stored True.
        assert subtree["adsbdb"]["api_limiting_enabled"] is False

    def test_bool_absent_keeps_stored_value(self):
        from web.app import _parse_provider_settings

        cfg = MagicMock()
        cfg.provider_settings.return_value = {"api_limiting_enabled": True}
        form = {"providers.adsbdb.api_limit": "900"}
        subtree = _parse_provider_settings(form, cfg)
        assert subtree["adsbdb"]["api_limiting_enabled"] is True
        assert subtree["adsbdb"]["api_limit"] == 900

    def test_api_limit_input_coerced_to_int(self):
        from web.app import _parse_provider_settings

        cfg = MagicMock()
        cfg.provider_settings.return_value = {}
        form = {"providers.adsbdb.api_limit": "1200"}
        subtree = _parse_provider_settings(form, cfg)
        assert subtree["adsbdb"]["api_limit"] == 1200

    # Polling rates self-heal at the door (0.5-300s band; 0/negative/typed
    # rubbish resolve to the shipped default) before anything is stored.

    def test_polling_rate_within_band_round_trips(self):
        from web.app import _parse_provider_settings

        cfg = MagicMock()
        cfg.provider_settings.return_value = {}
        form = {"providers.tar1090.polling_interval": "2"}
        subtree = _parse_provider_settings(form, cfg)
        assert subtree["tar1090"]["polling_interval"] == 2

    def test_polling_rate_accepts_decimals(self):
        from web.app import _parse_provider_settings

        cfg = MagicMock()
        cfg.provider_settings.return_value = {}
        for value, expected in (("0.5", 0.5), ("1.5", 1.5), ("2.25", 2.25)):
            form = {"providers.tar1090.polling_interval": value}
            subtree = _parse_provider_settings(form, cfg)
            assert subtree["tar1090"]["polling_interval"] == expected, value

    def test_polling_rate_clamps_to_ceiling(self):
        from web.app import _parse_provider_settings

        cfg = MagicMock()
        cfg.provider_settings.return_value = {}
        form = {"providers.tar1090.polling_interval": "900"}
        subtree = _parse_provider_settings(form, cfg)
        assert subtree["tar1090"]["polling_interval"] == 300

    def test_polling_rate_zero_or_garbled_resolves_to_shipped_default(self):
        from web.app import _parse_provider_settings

        cfg = MagicMock()
        cfg.provider_settings.return_value = {}
        for value in ("-5", "0", "abc"):
            form = {"providers.tar1090.polling_interval": value}
            subtree = _parse_provider_settings(form, cfg)
            assert subtree["tar1090"]["polling_interval"] == 10, value

    def test_polling_rate_absent_keeps_stored_value(self):
        from web.app import _parse_provider_settings

        cfg = MagicMock()
        cfg.provider_settings.return_value = {"polling_interval": 4}
        form = {"providers.tar1090.url": "http://receiver/tar1090"}
        subtree = _parse_provider_settings(form, cfg)
        assert subtree["tar1090"]["polling_interval"] == 4


# ---------------------------------------------------------------------------
def _default_custom_colour_themes() -> dict:
    """Shape of the cfg.custom_colour_themes attribute the form parser reads."""
    from setup.themes import default_custom_colour_themes

    return default_custom_colour_themes()


# parse_settings_form integration (provider-related keys)
# ---------------------------------------------------------------------------


class TestParseSettingsFormProviders:
    def _cfg(self):
        """A cfg stand-in with the typed attributes parse_settings_form reads."""
        from types import SimpleNamespace

        return SimpleNamespace(
            flight_lat=55.9,
            flight_lng=-4.3,
            flight_radius=25.0,
            flight_min_altitude=100.0,
            flight_max_altitude=10000.0,
            flight_body_types="wnrtbghmu",
            flight_zone_tl_y=56.0,
            flight_zone_tl_x=-5.0,
            flight_zone_br_y=55.0,
            flight_zone_br_x=-3.0,
            flight_observer_lat=55.5,
            flight_observer_lng=-4.0,
            colour_theme="default",
            airline_logo_background="black",
            custom_colour_themes=_default_custom_colour_themes(),
            details_custom_template="",
            display_speed="default",
            log_level="INFO",
            log_buffer_size=200,
            weather_refresh_minutes=15,
            weatherapi_key="",
            web_port=8000,
            image_gamma=2.6,
            hardware_mapping="adafruit-hat-pwm",
            providers_subtree={},
            provider_settings=lambda pid: {},
            flight_providers=[{"provider": "fr24", "enabled": True}],
            route_providers=[{"provider": "hexdb", "enabled": True}],
        )

    def test_no_provider_keys_still_yields_max_flight_lookup(self):
        from web.app import parse_settings_form

        out = parse_settings_form({}, self._cfg())
        assert "flight_providers" not in out

    def test_log_buffer_size_parse_clamp_and_fallback(self):
        from web.app import parse_settings_form

        cfg = self._cfg()

        # A valid value is clamped into the Config property's range.
        out = parse_settings_form({"log_buffer_size": "1500"}, cfg)
        assert out["log_buffer_size"] == 1500
        assert (
            parse_settings_form({"log_buffer_size": "99999"}, cfg)["log_buffer_size"]
            == 5000
        )
        assert (
            parse_settings_form({"log_buffer_size": "0"}, cfg)["log_buffer_size"] == 10
        )

        # Garbage and absent keys keep the currently stored value.
        assert (
            parse_settings_form({"log_buffer_size": "junk"}, cfg)["log_buffer_size"]
            == 200
        )
        assert parse_settings_form({}, cfg)["log_buffer_size"] == 200

    def test_body_types_parse_sanitise_and_fallback(self):
        from web.app import parse_settings_form

        cfg = self._cfg()

        # Ticked subset arrives in canonical order; invalid chars drop.
        out = parse_settings_form({"flight_body_types": "utn9!"}, cfg)
        assert out["flight_body_types"] == "ntu"

        # A missing key (old client) keeps the currently stored value.
        out = parse_settings_form({}, cfg)
        assert out["flight_body_types"] == "wnrtbghmu"

        # Uncheck-everything is a deliberate choice; never reset to defaults.
        empty_cfg = self._cfg()
        empty_cfg.flight_body_types = ""
        out = parse_settings_form({"flight_body_types": ""}, empty_cfg)
        assert out["flight_body_types"] == ""

        # A submission with no valid tokens keeps the currently stored value
        # rather than silently flipping the panel back to show-everything.
        out = parse_settings_form({"flight_body_types": "12345!"}, empty_cfg)
        assert out["flight_body_types"] == ""

        # Valid letters hiding inside junk are gleaned, not lost ("bogus9z"
        # carries b, g and u).
        out = parse_settings_form({"flight_body_types": "bogus9z"}, self._cfg())
        assert out["flight_body_types"] == "bgu"
        assert out["providers"] == {}
        assert out["max_flight_lookup"] == 5  # int_val's documented default

    def test_provider_usage_logging_toggle_parse(self):
        from web.app import parse_settings_form

        cfg = self._cfg()
        out = parse_settings_form({"provider_usage_logging": "on"}, cfg)
        assert out["provider_usage_logging"] is True
        out = parse_settings_form({}, cfg)
        assert out["provider_usage_logging"] is False

    def test_show_emergency_squawk_toggle_parse(self):
        from web.app import parse_settings_form

        cfg = self._cfg()
        out = parse_settings_form({"show_emergency_squawk": "on"}, cfg)
        assert out["show_emergency_squawk"] is True
        out = parse_settings_form({}, cfg)
        assert out["show_emergency_squawk"] is False

    def test_details_correct_casing_toggle_parse(self):
        from web.app import parse_settings_form

        cfg = self._cfg()
        out = parse_settings_form({"details_correct_casing": "on"}, cfg)
        assert out["details_correct_casing"] is True
        out = parse_settings_form({}, cfg)
        assert out["details_correct_casing"] is False

    def test_gamma_correction_toggle_parse(self):
        from web.app import parse_settings_form

        cfg = self._cfg()
        out = parse_settings_form({"gamma_correction": "on"}, cfg)
        assert out["gamma_correction"] is True
        out = parse_settings_form({}, cfg)
        assert out["gamma_correction"] is False

    def test_callsign_space_toggle_parse(self):
        from web.app import parse_settings_form

        cfg = self._cfg()
        out = parse_settings_form({"callsign_space": "on"}, cfg)
        assert out["callsign_space"] is True
        out = parse_settings_form({}, cfg)
        assert out["callsign_space"] is False

    def test_airline_abbreviate_toggle_parse(self):
        from web.app import parse_settings_form

        cfg = self._cfg()
        out = parse_settings_form({"abbreviate_airline_name": "on"}, cfg)
        assert out["abbreviate_airline_name"] is True
        out = parse_settings_form({}, cfg)
        assert out["abbreviate_airline_name"] is False

    def test_image_gamma_clamped_and_defaulted(self):
        from web.app import parse_settings_form

        cfg = self._cfg()
        assert parse_settings_form({"image_gamma": "2.5"}, cfg)["image_gamma"] == 2.5
        # Out of range clamps to the 0.1-3.0 bounds.
        assert parse_settings_form({"image_gamma": "9"}, cfg)["image_gamma"] == 3.0
        assert parse_settings_form({"image_gamma": "0"}, cfg)["image_gamma"] == 0.1
        # Junk (or absent) falls back to the configured value.
        assert parse_settings_form({"image_gamma": "junk"}, cfg)["image_gamma"] == 2.6
        assert parse_settings_form({}, cfg)["image_gamma"] == 2.6

    def test_api_limit_mode_parse(self):
        from web.app import parse_settings_form

        cfg = self._cfg()
        assert (
            parse_settings_form({"api_limit_mode": "daily"}, cfg)["api_limit_mode"]
            == "daily"
        )
        assert (
            parse_settings_form({"api_limit_mode": "monthly"}, cfg)["api_limit_mode"]
            == "monthly"
        )
        assert (
            parse_settings_form({"api_limit_mode": "none"}, cfg)["api_limit_mode"]
            == "none"
        )
        # Invalid (or absent) falls back to "none".
        assert (
            parse_settings_form({"api_limit_mode": "hourly"}, cfg)["api_limit_mode"]
            == "none"
        )
        assert parse_settings_form({}, cfg)["api_limit_mode"] == "none"

    def test_airport_lookup_full_toggle_parse(self):
        from web.app import parse_settings_form

        cfg = self._cfg()
        out = parse_settings_form({"airport_lookup_full": "on"}, cfg)
        assert out["airport_lookup_full"] is True
        out = parse_settings_form({}, cfg)
        assert out["airport_lookup_full"] is False

    def test_airport_code_format_parse(self):
        from web.app import parse_settings_form

        cfg = self._cfg()
        out = parse_settings_form({"airport_code_format": "icao"}, cfg)
        assert out["airport_code_format"] == "icao"
        out = parse_settings_form({"airport_code_format": "bogus"}, cfg)
        assert out["airport_code_format"] == "iata"
        out = parse_settings_form({}, cfg)
        assert out["airport_code_format"] == "iata"

    def test_airline_logo_background_parse(self):
        from web.app import parse_settings_form

        cfg = self._cfg()
        out = parse_settings_form({"airline_logo_background": "white"}, cfg)
        assert out["airline_logo_background"] == "white"
        out = parse_settings_form({"airline_logo_background": "bogus"}, cfg)
        assert out["airline_logo_background"] == "black"

    def test_airline_logo_background_missing_or_junk_keeps_stored_value(self):
        from web.app import parse_settings_form

        cfg = self._cfg()
        cfg.airline_logo_background = "white"
        # Old posters that predate the option keep the stored value...
        out = parse_settings_form({}, cfg)
        assert out["airline_logo_background"] == "white"
        # ...as does junk (the property layer drops anything unrecognised).
        out = parse_settings_form({"airline_logo_background": "  WHITE "}, cfg)
        assert out["airline_logo_background"] == "white"

    def test_legacy_data_source_key_not_produced(self):
        from web.app import parse_settings_form

        out = parse_settings_form(
            {"data_source": "tar1090", "tar1090_url": "http://x"}, self._cfg()
        )
        assert "data_source" not in out
        assert "tar1090_url" not in out

    def test_panel_colour_order_valid_values_pass_through(self):
        from display.rgbpanel import PANEL_COLOUR_ORDERS
        from web.app import parse_settings_form

        for order in PANEL_COLOUR_ORDERS:
            out = parse_settings_form({"panel_colour_order": order}, self._cfg())
            assert out["panel_colour_order"] == order

    def test_panel_colour_order_invalid_falls_back(self):
        from web.app import parse_settings_form

        out = parse_settings_form({"panel_colour_order": "bogus"}, self._cfg())
        assert out["panel_colour_order"] == "RGB"

    def test_panel_colour_order_absent_defaults(self):
        from web.app import parse_settings_form

        out = parse_settings_form({}, self._cfg())
        assert out["panel_colour_order"] == "RGB"
        assert "osn_client_secret" not in out
        assert "aerodatabox_api_key" not in out

    def test_brightness_mode_parse(self):
        from web.app import parse_settings_form

        cfg = self._cfg()
        out = parse_settings_form({"brightness_mode": "advanced"}, cfg)
        assert out["brightness_mode"] == "advanced"
        out = parse_settings_form({"brightness_mode": "BOGUS"}, cfg)
        assert out["brightness_mode"] == "simple"
        out = parse_settings_form({}, cfg)
        assert out["brightness_mode"] == "simple"

    def test_hardware_mapping_valid_values_pass_through(self):
        from display.rgbpanel import HARDWARE_MAPPINGS
        from web.app import parse_settings_form

        for mapping in HARDWARE_MAPPINGS:
            out = parse_settings_form({"hardware_mapping": mapping}, self._cfg())
            assert out["hardware_mapping"] == mapping

    def test_hardware_mapping_invalid_falls_back(self):
        from web.app import parse_settings_form

        out = parse_settings_form({"hardware_mapping": "bogus"}, self._cfg())
        assert out["hardware_mapping"] == "adafruit-hat-pwm"

    def test_hardware_mapping_absent_keeps_current(self):
        """The adapter must never change on a submission that didn't send
        the field (Seengreat installs must survive partial posts)."""
        from web.app import parse_settings_form

        out = parse_settings_form({}, self._cfg())
        assert out["hardware_mapping"] == "adafruit-hat-pwm"

    def test_schedule_advanced_valid_payload(self):
        from web.app import parse_settings_form

        payload = json.dumps(
            [
                {"time": "17:00", "brightness": 5},
                {"time": "08:00", "brightness": 2},
                {"time": "08:00", "brightness": 1},
                {"time": "bogus", "brightness": 3},
            ]
        )
        out = parse_settings_form(
            {"screen_schedule_advanced_json": payload}, self._cfg()
        )
        assert out["screen_schedule_advanced"] == [
            {"time": "08:00", "brightness": 1},
            {"time": "17:00", "brightness": 5},
        ]

    def test_schedule_advanced_malformed_ignored(self):
        from web.app import parse_settings_form

        out = parse_settings_form(
            {"screen_schedule_advanced_json": "{not json"}, self._cfg()
        )
        assert "screen_schedule_advanced" not in out

    def test_schedule_advanced_absent_ignored(self):
        from web.app import parse_settings_form

        out = parse_settings_form({}, self._cfg())
        assert "screen_schedule_advanced" not in out

    def test_schedule_advanced_empty_list(self):
        from web.app import parse_settings_form

        out = parse_settings_form({"screen_schedule_advanced_json": "[]"}, self._cfg())
        assert out["screen_schedule_advanced"] == []


class TestParseCustomColourThemes:
    def _cfg(self):
        return TestParseSettingsFormProviders._cfg(self)

    def _payload(self, colours: dict) -> str:
        import json

        return json.dumps({"custom": {"colours": colours}})

    def test_valid_colours_normalised_and_saved(self):
        from setup.themes import CUSTOM_THEME_ID
        from web.app import parse_settings_form

        out = parse_settings_form(
            {
                "custom_colour_themes_json": self._payload(
                    {"bg": "#A1B2C3", "text": "445566"}
                )
            },
            self._cfg(),
        )
        colours = out["custom_colour_themes"][CUSTOM_THEME_ID]["colours"]
        assert colours["bg"] == "#a1b2c3"
        assert colours["text"] == "#445566"

    def test_unknown_keys_dropped(self):
        from setup.themes import CUSTOM_THEME_ID
        from web.app import parse_settings_form

        out = parse_settings_form(
            {
                "custom_colour_themes_json": self._payload(
                    {"bg": "#010203", "no_such": "#ffffff"}
                )
            },
            self._cfg(),
        )
        colours = out["custom_colour_themes"][CUSTOM_THEME_ID]["colours"]
        assert colours["bg"] == "#010203"
        assert "no_such" not in colours

    def test_invalid_hex_keeps_previously_stored_colour(self):
        from setup.themes import CUSTOM_THEME_ID
        from web.app import parse_settings_form

        cfg = self._cfg()
        cfg.custom_colour_themes[CUSTOM_THEME_ID]["colours"]["bg"] = "#112233"
        out = parse_settings_form(
            {
                "custom_colour_themes_json": self._payload(
                    {"bg": "junk", "text": "not-a-colour"}
                )
            },
            cfg,
        )
        colours = out["custom_colour_themes"][CUSTOM_THEME_ID]["colours"]
        assert colours["bg"] == "#112233"

    def test_title_and_sibling_theme_entries_preserved(self):
        from setup.themes import CUSTOM_THEME_ID
        from web.app import parse_settings_form

        cfg = self._cfg()
        cfg.custom_colour_themes[CUSTOM_THEME_ID]["title"] = "Night Ops"
        cfg.custom_colour_themes["sunset"] = {
            "title": "Sunset",
            "colours": {"bg": "#ff0000"},
        }
        out = parse_settings_form(
            {"custom_colour_themes_json": self._payload({"bg": "#112233"})},
            cfg,
        )
        subtree = out["custom_colour_themes"]
        assert subtree[CUSTOM_THEME_ID]["title"] == "Night Ops"
        assert subtree["sunset"]["colours"]["bg"] == "#ff0000"

    def test_missing_payload_leaves_subtree_alone(self):
        from web.app import parse_settings_form

        out = parse_settings_form({}, self._cfg())
        assert "custom_colour_themes" not in out

    def test_malformed_payload_ignored(self):
        from web.app import parse_settings_form

        out = parse_settings_form(
            {"custom_colour_themes_json": "{not json"}, self._cfg()
        )
        assert "custom_colour_themes" not in out

    def test_wrong_payload_shape_ignored(self):
        from web.app import parse_settings_form

        for payload in ["[]", "3", '"text"', '{"custom": "junk"}']:
            out = parse_settings_form(
                {"custom_colour_themes_json": payload}, self._cfg()
            )
            assert "custom_colour_themes" not in out, payload

    def test_result_subtree_is_complete(self):
        """The parsed subtree must be self-contained for Config.update()."""
        import json

        from setup.themes import CUSTOM_THEME_ID, THEME_DEFAULT
        from web.app import parse_settings_form

        submitted = {}
        for key in THEME_DEFAULT:
            submitted[key.lower()] = "#1a2b3c"
        out = parse_settings_form(
            {
                "colour_theme": "custom",
                "custom_colour_themes_json": json.dumps(
                    {"custom": {"colours": submitted}}
                ),
            },
            self._cfg(),
        )
        assert out["colour_theme"] == "custom"
        colours = out["custom_colour_themes"][CUSTOM_THEME_ID]["colours"]
        assert len(colours) == len(THEME_DEFAULT)
        assert colours["bg"] == "#1a2b3c"

    def test_unknown_colour_theme_value_keeps_current(self):
        from web.app import parse_settings_form

        out = parse_settings_form({"colour_theme": "bogus"}, self._cfg())
        assert out["colour_theme"] == "default"

    def test_colour_theme_id_accepted(self):
        from web.app import parse_settings_form

        out = parse_settings_form({"colour_theme": "CUSTOM"}, self._cfg())
        assert out["colour_theme"] == "custom"


class TestParseForecastTheme:
    def _cfg(self):
        return TestParseSettingsFormProviders._cfg(self)

    def test_daytime_high_checked(self):
        from web.app import parse_settings_form

        out = parse_settings_form({"theme_forecast_daytime_high": "on"}, self._cfg())
        assert out["theme"]["forecast"]["daytime_high"] is True

    def test_daytime_high_absent_means_off(self):
        """An unmounted/unchecked checkbox posts nothing."""
        from web.app import parse_settings_form

        out = parse_settings_form({}, self._cfg())
        assert out["theme"]["forecast"]["daytime_high"] is False

    def test_duration_and_daytime_high_coexist(self):
        from web.app import parse_settings_form

        out = parse_settings_form(
            {
                "theme_forecast_duration": "3day",
                "theme_forecast_daytime_high": "on",
            },
            self._cfg(),
        )
        assert out["theme"]["forecast"]["duration"] == "3day"
        assert out["theme"]["forecast"]["daytime_high"] is True


# ---------------------------------------------------------------------------
# /debug-config redaction
# ---------------------------------------------------------------------------


class TestDebugConfigRedaction:
    def test_top_level_sensitive_keys_redacted(self):
        from web.app import _redact_for_debug

        safe = _redact_for_debug(
            {
                "weatherapi_key": "wkey",
                "web_password_hash": "pbkdf2:...",
                "flight_lat": 55.9,
            }
        )
        assert safe["weatherapi_key"] == "***REDACTED***"
        assert safe["web_password_hash"] == "***REDACTED***"
        assert safe["flight_lat"] == 55.9

    def test_provider_secrets_redacted_schema_driven(self):
        from web.app import _redact_for_debug

        safe = _redact_for_debug(
            {
                "providers": {
                    "opensky": {"client_id": "cid", "client_secret": "S3CR3T"},
                    "hexdb": {},  # no fields at all
                }
            }
        )
        assert safe["providers"]["opensky"]["client_id"] == "cid"
        assert safe["providers"]["opensky"]["client_secret"] == "***REDACTED***"
        assert safe["providers"]["hexdb"] == {}

    def test_empty_secret_not_marked(self):
        from web.app import _redact_for_debug

        safe = _redact_for_debug({"weatherapi_key": ""})
        assert safe["weatherapi_key"] == ""


# ---------------------------------------------------------------------------
# Settings page data masking
# ---------------------------------------------------------------------------


class TestSettingsPageDataMasking:
    def test_provider_secrets_masked_for_browser(self, monkeypatch):
        """provider_settings_view masks sensitive fields in FT_CONFIG."""
        from utilities.lookups.config import MASK, provider_settings_view
        from utilities.lookups.providers.opensky.config import PROVIDER as OPENSKY

        view = provider_settings_view(
            OPENSKY, {"client_id": "cid", "client_secret": "S3CR3T"}
        )
        assert view["client_id"] == "cid"
        assert view["client_secret"] == MASK
        assert "S3CR3T" not in str(view)

    def test_mask_token_semantics_through_apply(self):
        from utilities.lookups.config import MASK, apply_submitted_settings
        from utilities.lookups.providers.opensky.config import PROVIDER as OPENSKY

        stored = {"client_id": "cid", "client_secret": "KEEPME"}
        clean, changed = apply_submitted_settings(
            OPENSKY, stored, {"client_secret": MASK}
        )
        assert clean["client_secret"] == "KEEPME"
        assert changed is False

        clean, changed = apply_submitted_settings(
            OPENSKY, stored, {"client_secret": ""}
        )
        assert clean["client_secret"] == ""
        assert changed is True


# ---------------------------------------------------------------------------
# Per-provider guidance (registration links) on the settings page
# ---------------------------------------------------------------------------


class TestProviderGuidance:
    def test_settings_page_carries_registration_links(self):
        """The lost-on-refactor signup guidance renders with its links."""
        from web.app import app

        client = app.test_client()
        with client.session_transaction() as sess:
            sess["authenticated"] = True

        html = client.get("/settings").get_data(as_text=True)
        assert "https://rapidapi.com/aedbx-aedbx/api/aerodatabox" in html
        assert "https://opensky-network.org/login" in html
        assert "adsb.im" in html
        assert (
            "register with AeroDataBox directly" in html
        )  # ' is \\u0027-escaped in the JSON blob
        assert "30-second polling" in html


# ---------------------------------------------------------------------------
# /cached-data page (SQLite-backed route cache listing)
# ---------------------------------------------------------------------------


@pytest.fixture
def isolated_cache(tmp_path, monkeypatch):
    """Point lookups.cache at a temp database for the request under test."""
    import utilities.lookups.cache as rc

    monkeypatch.setattr(rc, "DB_PATH", tmp_path / "cache.sqlite3")
    monkeypatch.setattr(rc, "LEGACY_JSON_PATH", tmp_path / "routes_cache.json")
    monkeypatch.setattr(rc, "_conn", None)
    yield rc
    if rc._conn is not None:
        rc._conn.close()
        rc._conn = None


class TestCachedDataPage:
    def test_route_rows_render_from_sqlite(self, isolated_cache):
        rc = isolated_cache
        rc.put(
            "BAW123",
            {"plane": "A320", "origin": "LHR", "destination": "GLA"},
            kind=rc.KIND_ROUTE,
        )
        rc.put("ZZZ999", {"miss": True}, ttl=rc.CACHE_TTL_MISS, kind=rc.KIND_ROUTE)

        from web.app import app

        client = app.test_client()
        with client.session_transaction() as sess:
            sess["authenticated"] = True

        html = client.get("/cached-data").get_data(as_text=True)
        assert "BAW123" in html
        assert "A320" in html
        assert "BA123" in html  # IATA column is derived (BAW123 -> BA123)
        assert "ZZZ999" in html  # miss entries are listed too
        # ZZZ999 has no airline mapping, so it renders as a dash rather
        # than the ICAO callsign in the IATA column.
        assert "&#8212;" in html

    def test_cached_at_honours_clock_setting(self, isolated_cache, fresh_config):
        """12-hour clock setting reaches the cached-data timestamps (#153)."""
        import datetime as dt

        rc = isolated_cache
        fresh_config.data_store["clock_24hr"] = False
        rc.put(
            "BAW123",
            {"plane": "A320", "origin": "LHR", "destination": "GLA"},
            kind=rc.KIND_ROUTE,
            ts=dt.datetime(2026, 12, 4, 14, 3).timestamp(),
        )

        from web.app import app

        client = app.test_client()
        with client.session_transaction() as sess:
            sess["authenticated"] = True

        html = client.get("/cached-data").get_data(as_text=True)
        assert "2026-12-04 2:03 PM" in html

    def test_cached_at_stays_24hr_by_default(self, isolated_cache, fresh_config):
        import datetime as dt

        rc = isolated_cache
        fresh_config.data_store["clock_24hr"] = True
        rc.put(
            "BAW123",
            {"plane": "A320", "origin": "LHR", "destination": "GLA"},
            kind=rc.KIND_ROUTE,
            ts=dt.datetime(2026, 12, 4, 14, 3).timestamp(),
        )

        from web.app import app

        client = app.test_client()
        with client.session_transaction() as sess:
            sess["authenticated"] = True

        html = client.get("/cached-data").get_data(as_text=True)
        assert "2026-12-04 14:03" in html

    def test_routes_delete_removes_entries(self, isolated_cache):
        rc = isolated_cache
        rc.put("BAW123", {"origin": "LHR", "destination": "GLA"}, kind=rc.KIND_ROUTE)
        rc.put("400f5a", {"plane": "A320"}, kind=rc.KIND_AIRCRAFT)

        from web.app import app

        client = app.test_client()
        with client.session_transaction() as sess:
            sess["authenticated"] = True
            sess["csrf_token"] = "tok"

        resp = client.post(
            "/cached-data/routes/delete",
            data={"keys": "BAW123", "csrf_token": "tok"},
        )
        assert resp.status_code == 302
        assert rc.get("BAW123", rc.KIND_ROUTE) is None
        # kind-scoped delete: the airframe entry (400f5a) survives
        assert rc.get("400f5a", rc.KIND_AIRCRAFT) is not None


# ---------------------------------------------------------------------------
# /api - provider usage page + JSON API
# ---------------------------------------------------------------------------


@pytest.fixture
def isolated_usage(tmp_path, monkeypatch):
    """Point the usage tally at a temp db with fresh in-memory state."""
    import utilities.lookups.usage as ru

    monkeypatch.setattr(ru, "DB_PATH", tmp_path / "usage.sqlite3")
    monkeypatch.setattr(ru, "_conn", None)
    monkeypatch.setattr(ru, "_providers_dirty", {})
    monkeypatch.setattr(ru, "_cache_dirty", {})
    monkeypatch.setattr(ru, "_last_flush", 0.0)
    yield ru
    if ru._conn is not None:
        ru._conn.close()
        ru._conn = None


def _authenticated_client():
    from web.app import app

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["authenticated"] = True
        sess["csrf_token"] = "tok"
    return client


class TestStatusApi:
    def test_page_renders_totals_and_link_tile_exists(self, isolated_usage):
        ru = isolated_usage
        ru.record("routes", "hexdb", "attempt", 5)
        ru.record("routes", "hexdb", "no_result", 2)
        ru.record_cache("aircraft", "hit")
        ru.record("flights", "tar1090", "api_call")
        ru.record("flights", "tar1090", "aircraft", 7)

        html = _authenticated_client().get("/api").get_data(as_text=True)
        assert "API Usage" in html
        assert "hexdb" in html
        assert "tar1090" in html
        assert '/api"' in html

    def test_counts_use_thousands_separator(self, isolated_usage, fresh_config):
        """A comma separator setting shows in the usage tables (#154)."""
        ru = isolated_usage
        fresh_config.data_store["number_separator"] = "comma"
        ru.record("routes", "hexdb", "attempt", 1234)
        ru.record("flights", "tar1090", "aircraft", 1042)

        html = _authenticated_client().get("/api").get_data(as_text=True)
        assert "1,234" in html
        assert "1,042" in html

    def test_counts_stay_plain_without_separator(self, isolated_usage, fresh_config):
        ru = isolated_usage
        fresh_config.data_store["number_separator"] = "none"
        ru.record("routes", "hexdb", "attempt", 1234)

        html = _authenticated_client().get("/api").get_data(as_text=True)
        assert "1234" in html
        assert "1,234" not in html

    def test_status_page_links_to_usage(self):
        html = _authenticated_client().get("/status").get_data(as_text=True)
        assert '/api"' in html

    def test_json_shape_matches_summary(self, isolated_usage):
        ru = isolated_usage
        ru.record("routes", "hexdb", "attempt", 5)
        ru.record("flights", "tar1090", "api_call")
        ru.record("flights", "tar1090", "aircraft", 7)
        ru.record_cache("routes", "miss")

        resp = _authenticated_client().get("/api/json")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["cache"]["routes"] == {"hits": 0, "misses": 1}
        assert data["providers"]["routes"]["hexdb"] == {"attempts": 5, "no_results": 0}
        assert data["providers"]["flights"]["tar1090"] == {
            "api_calls": 1,
            "aircraft": 7,
        }
        assert data["range"] == {"start": None, "end": None}

    def test_range_url_filters_totals(self, isolated_usage, monkeypatch):
        ru = isolated_usage
        monkeypatch.setattr(ru, "_today", lambda: "2026-08-01")
        ru.record("routes", "hexdb", "attempt", 10)
        monkeypatch.setattr(ru, "_today", lambda: "2026-08-20")
        ru.record("routes", "hexdb", "attempt", 4)
        ru.flush()

        data = _authenticated_client().get("/api/2026-08-01/2026-08-01/json").get_json()
        assert data["providers"]["routes"]["hexdb"]["attempts"] == 10
        assert data["range"] == {"start": "2026-08-01", "end": "2026-08-01"}

    def test_malformed_dates_return_400(self, isolated_usage):
        client = _authenticated_client()
        assert client.get("/api/foo/bar/json").status_code == 400
        assert client.get("/api/foo/bar").status_code == 400

    def test_reversed_range_is_swapped(self, isolated_usage, monkeypatch):
        ru = isolated_usage
        monkeypatch.setattr(ru, "_today", lambda: "2026-08-20")
        ru.record("routes", "hexdb", "attempt")
        ru.flush()

        data = _authenticated_client().get("/api/2026-08-31/2026-08-01/json").get_json()
        assert data["range"]["start"] == "2026-08-01"
        assert data["providers"]["routes"]["hexdb"]["attempts"] == 1

    def test_login_required(self, isolated_usage, monkeypatch):
        # remove the existing isolation fixture patches for a clean look? no -
        # just bypass the authenticated session
        from web.app import app

        client = app.test_client()
        resp = client.get("/api")
        assert resp.status_code == 302  # redirected to login

    def test_clear_empties_tallies(self, isolated_usage):
        ru = isolated_usage
        ru.record("routes", "hexdb", "attempt", 9)
        ru.flush()

        client = _authenticated_client()
        with client.session_transaction() as sess:
            sess["csrf_token"] = "tok"

        resp = client.post("/api/clear", data={"csrf_token": "tok"})
        assert resp.status_code == 302
        assert ru.summary()["providers"]["routes"] == {}

    def test_clear_rejects_bad_csrf(self, isolated_usage):
        client = _authenticated_client()
        resp = client.post("/api/clear", data={"csrf_token": "wrong"})
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# Quality Mode permission banner (display pulse probe)
# ---------------------------------------------------------------------------


class TestQualityPwmBannerRendering:
    """Every page shows the Quality Mode fix alert above the page
    container while the Quality mapping is selected and the pulse
    preflight failed — display.pulse_probe.probe_state() is a pure
    reader, so pages served by the simulator or a Pi 5 (probe never run)
    stay clean."""

    MARKER = "This system needs a permissions fix to make Quality Mode work as expected"

    def _settings(
        self, fresh_config=None, state="not_run", mapping=None, monkeypatch=None
    ):
        from display import pulse_probe

        if fresh_config is not None:
            if mapping is None:
                mapping = "adafruit-hat-pwm"
            fresh_config.data_store["hardware_mapping"] = mapping
        if monkeypatch is not None:
            monkeypatch.setattr(pulse_probe, "_state", state)
        return _authenticated_client().get("/settings").get_data(as_text=True)

    def test_alert_hidden_when_probe_never_ran(self, fresh_config, monkeypatch):
        html = self._settings(fresh_config, state="not_run", monkeypatch=monkeypatch)
        assert self.MARKER not in html

    def test_alert_shown_when_probe_blocked(self, fresh_config, monkeypatch):
        html = self._settings(fresh_config, state="blocked", monkeypatch=monkeypatch)
        assert self.MARKER in html
        # The link opens the modal; the modal carries the sudo command and
        # the copy button.
        assert 'data-bs-target="#qualityPwmModal"' in html
        assert "sudo " in html
        assert "permissions_fix.sh" in html
        assert "qualityPwmCopyBtn" in html

    def test_alert_sits_above_the_page_container(self, fresh_config, monkeypatch):
        html = self._settings(fresh_config, state="blocked", monkeypatch=monkeypatch)
        # The page's content container (the navbar's inner container and
        # the Vue mount come first); the alert must land above it.
        assert html.index(self.MARKER) < html.index('class="container-fluid pb-4"')

    def test_alert_absent_for_non_quality_mapping(self, fresh_config, monkeypatch):
        from display import pulse_probe

        for mapping in ("adafruit-hat", "regular"):
            pulse_probe.reset_cache()
            html = self._settings(
                fresh_config, state="blocked", mapping=mapping, monkeypatch=monkeypatch
            )
            assert self.MARKER not in html, mapping

    def test_alert_shown_on_other_pages_too(self, fresh_config, monkeypatch):
        """The fix is a system-level notice - status page shows it as well."""
        from display import pulse_probe

        fresh_config.data_store["hardware_mapping"] = "adafruit-hat-pwm"
        monkeypatch.setattr(pulse_probe, "_state", "blocked")

        html = _authenticated_client().get("/status").get_data(as_text=True)

        assert self.MARKER in html
