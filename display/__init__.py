import sys
from time import perf_counter, sleep

# ---------------------------------------------------------------------------
# Lazy class construction - defers panel, font, and overhead imports
# until first access so the boot screen and web interface start cheaply.
# ---------------------------------------------------------------------------

DisplayClass = None
_overhead_instance = None


def _get_overhead_class():
    """The single Overhead facade over all configured lookup providers."""
    from utilities.overhead import Overhead

    return Overhead


def get_overhead_instance():
    global _overhead_instance
    if _overhead_instance is None:
        _overhead_instance = _get_overhead_class()()
    return _overhead_instance


def get_overhead_last_updated():
    overhead = get_overhead_instance()
    if hasattr(overhead, "last_updated"):
        return overhead.last_updated
    return None


def build_display_class():
    import logging

    from display.panel_factory import get_panel
    from scenes.flight.flight_scene import FlightScene
    from scenes.idle.idle_scene import IdleScene
    from scenes.image.image_scene import ImageScene
    from scenes.satellite.satellite_scene import SatelliteScene
    from setup import frames
    from setup.configuration import Config
    from setup.themes import CUSTOM_THEME_ID, theme_set
    from utilities.scene_manager import SceneManager
    from utilities.tle_manager import TLEManager

    cfg = Config.instance()
    # "custom" resolves the theme from the custom_colour_themes config
    # subtree (unknown/missing entries fall back to Default in
    # build_custom_theme); built-in ids ignore the extra argument.
    theme_set(
        cfg.colour_theme,
        cfg.custom_colour_themes.get(CUSTOM_THEME_ID, {}).get("colours", {}),
    )
    logger = logging.getLogger("display")

    from utilities.lookups.flights import refresh_interval, top_flight_provider

    REFRESH_INTERVAL = refresh_interval()
    _pid, source_name = top_flight_provider()
    logger.info(
        "Flight provider: %s, refresh every %ss",
        source_name or "<none configured>",
        f"{REFRESH_INTERVAL:g}",
    )

    if cfg.loading_indicator == "gpio":
        from scenes.loadingled import LoadingLEDIndicator as IndicatorClass
    elif cfg.loading_indicator == "none":
        from scenes.loadingnull import NullLoadingIndicator as IndicatorClass
    else:
        from scenes.loadingpulse import LoadingPulseIndicator as IndicatorClass

    class Display:
        def __init__(self, matrix=None, canvas=None):
            cfg = Config.instance()

            self._init_panel(matrix, canvas, cfg)

            overhead = get_overhead_instance()
            self._init_scenes(overhead, cfg)

            self.loading = IndicatorClass(self.canvas, self.panel, overhead)
            self._init_timing(cfg)

        def _init_panel(self, matrix, canvas, cfg):
            if matrix is not None:
                # Came from splash screen - reuse the already-initialised panel
                self.panel = get_panel()
                self.canvas = canvas
                self.pre_initialised = True
            else:
                self.panel = get_panel()
                self.panel.init_matrix(
                    width=64,
                    height=64 if cfg.display_scan_rate == 32 else 32,
                    brightness=cfg.brightness_percent,
                    rotation=180 if cfg.screen_rotate else 0,
                    hardware_mapping=cfg.hardware_mapping,
                    gpio_slowdown=cfg.gpio_slowdown,
                )
                self.canvas = self.panel.create_canvas()
                self.panel.clear(self.canvas)
                self.pre_initialised = False

        def _init_scenes(self, overhead, cfg):
            self.scene_manager = SceneManager()
            self.scene_manager.register(IdleScene(self.canvas, self.panel))
            self.scene_manager.register(
                FlightScene(self.canvas, self.panel, overhead, REFRESH_INTERVAL)
            )
            self.scene_manager.register(ImageScene(self.canvas, self.panel))
            logger.info("Registered scenes: Idle, Flight, Image")

            if cfg.satellite_tracking_enabled:
                tle_manager = TLEManager()
                tle_manager.start()
                self.scene_manager.register(
                    SatelliteScene(self.canvas, self.panel, tle_manager)
                )
                logger.info(
                    "Satellite tracking enabled - registered Satellite scene "
                    "(NORAD ids: %s)",
                    cfg.satellite_norad_ids,
                )
            else:
                logger.info("Satellite tracking disabled")

        def _init_timing(self, cfg):
            self.frames = frames
            self.frame_period = max(
                0.001, self.frames.PERIOD * cfg.display_speed_factor
            )
            self.brightness_update_interval = max(1, int(round(1 / self.frame_period)))

        def update_brightness(self):
            cfg = Config.instance()

            def brightness_schedule_simple():
                if cfg.is_in_brightness_schedule():
                    if self.panel.get_brightness() != cfg.schedule_brightness_percent:
                        self.panel.set_brightness(cfg.schedule_brightness_percent)
                        if cfg.schedule_brightness_percent == 0:
                            self.panel.clear(self.canvas)
                else:
                    if self.panel.get_brightness() != cfg.brightness_percent:
                        self.panel.set_brightness(cfg.brightness_percent)

            def brightness_schedule_advanced():
                percent = cfg.advanced_brightness_percent_at()
                if percent is None:
                    # No schedule entries - behave like "not in schedule".
                    if self.panel.get_brightness() != cfg.brightness_percent:
                        self.panel.set_brightness(cfg.brightness_percent)
                    return
                if self.panel.get_brightness() != percent:
                    self.panel.set_brightness(percent)
                    if percent == 0:
                        self.panel.clear(self.canvas)

            if cfg.brightness_mode == "advanced":
                brightness_schedule_advanced()
            else:
                brightness_schedule_simple()

        def run(self):
            print("Press CTRL-C to stop")

            if self.pre_initialised:
                self.panel.clear(self.canvas)
                self.panel.swap(self.canvas)

            self.panel.clear(self.canvas)

            frame = 0
            cfg = Config.instance()
            try:
                while True:
                    start = perf_counter()

                    if not (frame % self.brightness_update_interval):
                        self.update_brightness()

                    if not cfg.is_in_device_standby():
                        self.scene_manager.kick()
                        self.loading.tick(frame)

                    self.panel.swap(self.canvas)

                    frame += 1

                    elapsed = perf_counter() - start
                    sleep_time = self.frame_period - elapsed
                    if sleep_time < 0.001:
                        sleep_time = 0.001
                    sleep(sleep_time)

            except KeyboardInterrupt:
                print("Exiting\n")
                sys.exit(0)

    return Display


def get_display_class():
    global DisplayClass
    if DisplayClass is None:
        DisplayClass = build_display_class()
    return DisplayClass


def __getattr__(name):
    if name == "Display":
        return get_display_class()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
