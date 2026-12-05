"""Tests for setup/themes.py - theme system integrity."""

import copy

from display.rgbpanel import Colour
from setup import colours
from setup.themes import (
    COLOUR_THEME_IDS,
    CUSTOM_THEME_ID,
    DEFAULT_THEME_ID,
    THEME_BG,
    THEME_COLOUR_INFO,
    THEME_DEFAULT,
    THEME_IDS,
    THEME_SQUAWK_EMERGENCY,
    THEMES,
    _description_with_equivalents,
    build_custom_theme,
    default_custom_colour_themes,
    hex_from_colour,
    parse_colour_hex,
    theme_colour,
    theme_colour_info_for_web,
    theme_count,
    theme_get,
    theme_set,
)


class TestThemeIds:
    def test_at_least_three_themes(self):
        # default, monochrome, pastel
        assert theme_count() >= 3

    def test_ids_align_with_theme_list(self):
        assert len(THEME_IDS) == len(THEMES)

    def test_default_and_custom_ids(self):
        assert DEFAULT_THEME_ID == "default"
        assert DEFAULT_THEME_ID in THEME_IDS
        assert CUSTOM_THEME_ID == "custom"
        assert CUSTOM_THEME_ID not in THEME_IDS

    def test_colour_theme_ids_cover_ids_plus_custom(self):
        assert set(COLOUR_THEME_IDS) == set(THEME_IDS) | {CUSTOM_THEME_ID}


class TestThemeGetSet:
    def test_roundtrip(self):
        original = theme_get()
        for theme_id in THEME_IDS:
            theme_set(theme_id)
            assert theme_get() == theme_id
        # Restore original
        theme_set(original)

    def test_custom_id_selects_custom(self):
        original = theme_get()
        try:
            # Without colours the custom theme falls back to Default colours,
            # but the id is still reported as custom.
            theme_set(CUSTOM_THEME_ID)
            assert theme_get() == CUSTOM_THEME_ID
            theme_set(CUSTOM_THEME_ID, {"text": "#112233"})
            assert theme_get() == CUSTOM_THEME_ID
            assert theme_colour("TEXT") == Colour(0x11, 0x22, 0x33)
        finally:
            theme_set(original)

    def test_unknown_id_falls_back_to_default(self):
        original = theme_get()
        try:
            theme_set("bogus")
            assert theme_get() == DEFAULT_THEME_ID
            # Legacy integer indexes (pre string-id configs) fall back too.
            theme_set(2)
            assert theme_get() == DEFAULT_THEME_ID
            theme_set(None)
            assert theme_get() == DEFAULT_THEME_ID
        finally:
            theme_set(original)


class TestThemeColours:
    def test_all_themes_have_valid_colours(self):
        """Every theme should return valid RGB colours for all colour keys."""
        original = theme_get()
        try:
            for index, theme_id in enumerate(THEME_IDS):
                theme_set(theme_id)
                for key, value in THEMES[index].items():
                    colour = theme_colour(key)
                    assert isinstance(colour, (Colour, tuple, list))
                    assert colour == value
        finally:
            theme_set(original)

    def test_unknown_key_falls_back_to_white(self):
        original = theme_get()
        try:
            theme_set(DEFAULT_THEME_ID)
            from setup import colours

            assert theme_colour("NOT_A_KEY") is not None
            assert theme_colour("NOT_A_KEY") == colours.WHITE
        finally:
            theme_set(original)


class TestThemeIdForIndex:
    def test_legacy_indexes_map_to_ids(self):
        from setup.themes import theme_id_for_index

        for index, theme_id in enumerate(THEME_IDS):
            assert theme_id_for_index(index) == theme_id

    def test_out_of_range_falls_back_to_default(self):
        from setup.themes import theme_id_for_index

        assert theme_id_for_index(99) == DEFAULT_THEME_ID
        assert theme_id_for_index(-1) == DEFAULT_THEME_ID


class TestHexColours:
    def test_hex_from_colour_roundtrip(self):
        colour = Colour(0x1A, 0x2B, 0xFF)
        assert parse_colour_hex(hex_from_colour(colour)) == colour

    def test_parse_colour_hex(self):
        assert parse_colour_hex("#1a2b3c") == Colour(0x1A, 0x2B, 0x3C)
        assert parse_colour_hex("#FF00FF") == Colour(255, 0, 255)
        assert parse_colour_hex("1a2b3c") == Colour(0x1A, 0x2B, 0x3C)  # no '#'
        assert parse_colour_hex(" #1a2b3c ") == Colour(0x1A, 0x2B, 0x3C)

    def test_parse_colour_hex_rejects_bad_values(self):
        assert parse_colour_hex(None) is None
        assert parse_colour_hex(123) is None
        assert parse_colour_hex("") is None
        assert parse_colour_hex("#12345") is None  # too short
        assert parse_colour_hex("#1234567") is None  # too long
        assert parse_colour_hex("#12345g") is None  # not hex
        assert parse_colour_hex("#12") is None


class TestThemeColoursToHex:
    def test_lowercase_six_digit_output(self):
        for colour in (
            Colour(0, 0, 0),
            Colour(255, 255, 255),
            Colour(0x1A, 0x2B, 0x3C),
        ):
            hex_value = hex_from_colour(colour)
            assert len(hex_value) == 7
            assert hex_value == hex_value.lower()
            assert hex_value.startswith("#")
            assert parse_colour_hex(hex_value) == colour


class TestBuildCustomTheme:
    def test_overrides_configured_keys(self):
        theme = build_custom_theme(
            {"text": "#040506", "plane": "#070809", "airline": "#0a0b0c"}
        )
        assert theme["TEXT"] == Colour(4, 5, 6)
        assert theme["PLANE"] == Colour(7, 8, 9)
        assert theme["AIRLINE"] == Colour(10, 11, 12)

    def test_background_is_pinned_black(self):
        """The custom theme's panel background is not user-editable."""
        for colour_map in ({"bg": "#112233"}, {"bg": "not a colour"}, None):
            theme = build_custom_theme(colour_map)
            assert theme["BG"] == colours.BLACK

    def test_partial_map_falls_back_to_default_theme(self):
        theme = build_custom_theme({"text": "#040506"})
        assert theme["BG"] == colours.BLACK
        for key, value in THEME_DEFAULT.items():
            if key not in ("BG", "TEXT"):
                assert theme[key] == value

    def test_unknown_and_malformed_entries_use_defaults(self):
        theme = build_custom_theme(
            {
                "bg": "not a colour",
                "no_such_key": "#ffffff",
                "text": "#aabbcc",
                "plane": None,
                4: "#ffffff",
            }
        )
        assert theme["BG"] == colours.BLACK
        assert theme["PLANE"] == THEME_DEFAULT["PLANE"]
        assert theme["TEXT"] == Colour(0xAA, 0xBB, 0xCC)
        assert "NO_SUCH_KEY" not in theme
        assert "4" not in theme

    def test_empty_and_none_map_equals_full_default(self):
        for colour_map in (None, {}, {"   ": "#ffffff"}):
            theme = build_custom_theme(colour_map)
            assert set(theme) == set(THEME_DEFAULT)
            for key, value in THEME_DEFAULT.items():
                assert theme[key] == value


class TestDefaultCustomColourThemes:
    def test_shape(self):
        defaults = default_custom_colour_themes()
        assert set(defaults) == {CUSTOM_THEME_ID}
        theme = defaults[CUSTOM_THEME_ID]
        assert theme["title"] == "Custom"
        assert set(theme) == {"title", "colours"}

    def test_colours_cover_the_default_theme(self):
        colours_map = default_custom_colour_themes()[CUSTOM_THEME_ID]["colours"]
        assert len(colours_map) == len(THEME_DEFAULT)
        for key, value in colours_map.items():
            assert key == key.lower()
            assert parse_colour_hex(value) is not None
            assert parse_colour_hex(value) == THEME_DEFAULT[key.upper()]

    def test_returned_value_is_a_private_copy(self):
        first = default_custom_colour_themes()
        first[CUSTOM_THEME_ID]["colours"]["bg"] = "#112233"
        second = default_custom_colour_themes()
        assert second[CUSTOM_THEME_ID]["colours"]["bg"] != "#112233"


class TestThemeColourInfo:
    def test_covers_every_editor_editable_key(self):
        """THEME_COLOUR_INFO lists the user-editable colours: every theme
        key except the hardcoded-black background, which stays defined on
        the theme dicts themselves."""
        info_keys = {info["key"] for info in THEME_COLOUR_INFO}
        for theme in THEMES:
            assert set(theme) - {THEME_BG} == info_keys
            assert THEME_BG in theme

    def test_every_entry_has_a_description(self):
        for info in THEME_COLOUR_INFO:
            assert isinstance(info["desc"], str) and info["desc"]

    def test_web_rows_are_lowercase_with_defaults(self):
        rows = theme_colour_info_for_web()
        assert len(rows) == len(THEME_COLOUR_INFO)
        for row, info in zip(rows, THEME_COLOUR_INFO):
            assert row["key"] == info["key"].lower()
            assert row["desc"] == _description_with_equivalents(info, "c")
            assert parse_colour_hex(row["default"]) == THEME_DEFAULT[info["key"]]

    def test_celsius_rows_have_no_equivalent(self):
        rows = theme_colour_info_for_web("c")
        descriptions = [row["desc"] for row in rows]
        assert "Temperature graph: 0 °C and colder" in descriptions
        assert "Temperature graph: 35 °C and warmer" in descriptions
        assert "Temperature graph: 1 °C" in descriptions
        assert not any("K)" in desc or "F)" in desc for desc in descriptions)

    def test_kelvin_equivalents_appended(self):
        rows = theme_colour_info_for_web("k")
        descriptions = [
            row["desc"] for row in rows if row["key"].startswith("weather_")
        ]
        assert "Temperature graph: 1 °C (274 K)" in descriptions
        assert "Temperature graph: 0 °C (273 K) and colder" in descriptions
        assert "Temperature graph: 25 °C (298 K)" in descriptions
        assert "Temperature graph: 35 °C (308 K) and warmer" in descriptions

    def test_fahrenheit_equivalents_appended(self):
        rows = theme_colour_info_for_web("f")
        descriptions = [
            row["desc"] for row in rows if row["key"].startswith("weather_")
        ]
        assert "Temperature graph: 1 °C (34 °F)" in descriptions
        assert "Temperature graph: 0 °C (32 °F) and colder" in descriptions
        assert "Temperature graph: 25 °C (77 °F)" in descriptions
        assert "Temperature graph: 35 °C (95 °F) and warmer" in descriptions

    def test_unknown_temperature_unit_treated_as_celsius(self):
        for unit in ("", "bogus", None):
            rows = theme_colour_info_for_web(unit)
            descriptions = [row["desc"] for row in rows if row["key"] == "weather_01c"]
            assert descriptions == ["Temperature graph: 1 °C"]


class TestSquawkEmergencyColour:
    """Every theme must define an emergency squawk (7500/7600/7700) colour."""

    def test_all_themes_define_key(self):
        for theme in THEMES:
            assert THEME_SQUAWK_EMERGENCY in theme

    def test_per_theme_colour_choices(self):
        from setup import colours
        from setup.themes import (
            THEME_CLASSIC,
            THEME_MONOCHROME,
            THEME_PASTEL,
        )

        assert THEME_DEFAULT[THEME_SQUAWK_EMERGENCY] == colours.ORANGE
        assert THEME_MONOCHROME[THEME_SQUAWK_EMERGENCY] == colours.WHITE
        assert THEME_PASTEL[THEME_SQUAWK_EMERGENCY] == colours.PEACH_RED
        assert THEME_CLASSIC[THEME_SQUAWK_EMERGENCY] == colours.ORANGE_RED


class TestThemeSetIsolation:
    """Setting/switching themes must not mutate the theme definitions."""

    def test_switching_themes_preserves_definitions(self):
        snapshot = copy.deepcopy(THEMES)
        original = theme_get()
        try:
            for theme_id in COLOUR_THEME_IDS:
                if theme_id == CUSTOM_THEME_ID:
                    theme_set(theme_id, {"bg": "#112233"})
                else:
                    theme_set(theme_id)
            assert snapshot == THEMES
        finally:
            theme_set(original)
