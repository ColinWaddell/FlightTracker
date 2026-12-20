# Changelog

All notable changes to FlightTracker are documented here.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [2.13.4]

- Cached look-ups record which data source supplied each part of the
  answer, and the cached data page shows that for every entry in the
  order the sources were asked
- The cached data page now also lists the Mode-S aircraft the look-up
  cache holds
- The cached data page gains a sidebar to jump between its sections
- The number of entries the log viewer keeps is now configurable in the
  Admin > Logging section (10-5,000, default still 200)
- Option to abbreviate airline names in the info bar: a trailing
  "Airlines", "Air Lines" or "Air" is dropped, so "Sun Country Airlines"
  reads as "Sun Country"
- The info bar's "Preserve Case" option is replaced by "Correct Casing"
  (still off by default). When enabled the aircraft make & model is shown
  in mixed case, corrected word-by-word against the bundled aircraft type
  table where the type is known: tar1090's all-caps "BOEING 737-800" reads
  "Boeing 737-800", and the table's wording never replaces the source's.
  The old setting does not transfer, so an upgraded install reads it as
  off until re-enabled
- Internal tidy-up: configuration accessors that nothing read have
  been removed (no change in behaviour)
- A left-empty or invalid "loading LED" GPIO pin no longer errors -
  it now behaves like "not configured"
- New distance unit choices for the plane details template: the value
  now picks its own unit. "imperial_auto" converts feet to yards and
  then miles, "metric_auto" converts metres to kilometres, each stepping
  up whenever the reading would exceed 1,000, so a near aircraft shows
  "760 ft" or "880 yd" while a receding one shows "1.2 mi". Yards can
  also be chosen directly with "yards" or "yd"
- The plane details template reference is now two tables - plain fields
  and telemetry fields - so the fields list no longer shows an empty
  "Units" column
- Distance unit choices for {distance_to_home} read more plainly, with a
  short note under the telemetry table explaining the automatic units
  and the bare-tag default
- The plane details template gains jinja2-style conditional sections:
  `{% if owner %}| {owner}{% endif %}` shows a separator and value only
  while the field has one, with `{% if not field %}` and an optional
  `{% else %}` for the opposite.  Conditions are read straight off the
  flight data by a small interpreter, so template text can only select
  content, never run code
- The plane details bar now shows its three modes - model, telemetry and
  custom template - at the same text size: the model and
  custom-template text moves from the "regular" font to "small",
  matching the telemetry row and the callsign bar, and the
  emergency-squawk prefix follows.  "Correct Casing" now only changes
  the spelling shown - the letters are pixel-identical across the small
  and small-symbol fonts, so the setting no longer swaps the typeface

## [2.13.3]

- Per-provider polling rates can be set
- ADSB.lol accepts an optional free API key that raises its request limits
- Updated callsign drawing routine
- Change to how sidebar sticks to web-interface page
- Route merging now prefers a provider that knows the whole journey
  over a higher ranked provider that only knows half of it
- The cached data page now shows flights' ICAO callsigns alongside
  their IATA flight numbers
- Updated look-up tables
- Filtering based on 2D projection rather than 3D
- `{distance_to_home}` better measures the map distance to the aircraft;
  the old slant-range reading stays available as the new
  `{distance_to_home_3d}` field
- Decimal values used for distance telemetry when flights are close
- Search-radius slider is now aware of the units being used

## [2.13.2]

- Custom colour themed
- Updated look-up tables
- More project details in the attribution page
- Additional spacing option for flight-numbers
- Better flight type resolving
- Distances now round after converting to the chosen unit with decimals
  used for shorted distanced
- Minor spacing tweaks to the forecast-theme
- Quota figures on the status page and all the counts on the API usage
  page now follow the configured "number separator" setting
- The timestamps on the status, live-data, cached-data and logs pages
  now follow the "24 hour clock" setting


## [2.13.1]

- Aircraft filter selections now survive the reboot
- FlyItalyADSB added as a route provider (beta)
- ADSDB.im route look-ups work again
- When providers refuse a request FlightTracker now logs the reason they gave.

## [2.13.0]

- Flights can be filtered by aircraft type
- Added support for "regular" screen drivers, such as the Seengreat HAT
- Reorganised all our look-ups to make future updates easier
- A fix for getting better performance out of Adafruit HATs using quality-mode
- An opertion to not have the plane scroller forced into upper-case
- Attribution for other open-source projects

## [2.12.8]

- New Hardware option "Gamma Correction" (on by default) for images
  such as weather icons, airline logos and the loading screen.

## [2.12.7]

- New custom scroller field showing the bearing from the observer:
  `{bearing_from_home}` (degrees clockwise from north),
  `{bearing_from_home_direction}` (cardinal direction text) and
  `{bearing_from_home_arrow}` (arrow pointing where to look)
- The custom template's `{distance_to_home}` field now follows the
  Height and Distance unit preference (metres -> km, feet -> ft)
  instead of always showing kilometres

## [2.12.6]

- Plane direction arrow lookup fixed
- Wind direction config option for current-conditions scene

## [2.12.5]

- New "Plane Info Row" option to highlight an aircraft
  squawking an emergency: the squawk code (7500 hijack, 7600 radio failure,
  7700 general emergency)
- Added the aircraft's ICAO type code to the custom scroller fields as
  `{icao_type}` (e.g. `A20N` for an Airbus A320-251N).
- The airplanes.live card in the Data Source settings now explains that its
  API is contributor-only

## [v2.12.4] - 2026-10-16
- Added squawk codes to the custom scroller fields

## [v2.12.3] - 2026-10-15
- Added distance_to_home to the custom scroller fields

## [v2.12.2] - 2026-09-26
- Last patch broken the save mechanism in the settings. This fixes it.
- See this issue for more details on how to fix a broken system:
  - https://github.com/ColinWaddell/FlightTracker/issues/117

## [v2.12.1] - 2026-09-26
- Data-source was landing on each page

## [v2.12.0] - 2026-09-26

- New "Image Upload API": POST images to /api/image and the display shows
  them immediately, with options for animations and loops.
- New "Max Tracking Time" option: aircraft circling overhead can be
  dropped from the display after the configured time instead.

## [v2.11.3] - 2026-09-19

- New config option to set daily/monthly API call limits per provider

## [v2.11.2] - 2026-09-13

- New "Code Format" option: display airports by their ICAO (4-letter) codes
  (e.g. EGPF) instead of IATA (3-letter) codes (e.g. GLA), applied to the
  short-code display and the full-name code prefix
- Airports without a known ICAO code keep showing their existing code

## [v2.11.1] - 2026-09-12

- Tweaks to the extended list
- CLI tooling to help debug the chain of lookups 

## [v2.11.0] - 2026-09-05

- Interface for a more fine-tuned timing schedule
- An "extended" list of airport names, allowing for regional 4-character codes

## [v2.10.1] - 2026-09-02

- Tweaks to how flight data is collated to reduce API usage (hopefully)
- Fixed rainfall graph timing
- New config option for pixel ordering

## [v2.10.0] - 2026-09-01

- API usage interface
- Properly tested the commercial API providers and got them working
- Moved to SQLite for caching to reduce SD-card wear
- Some UI tweaks to the data provider interface
- TLE Manager handles not being able to grab a new TLE more gracefully
- Caching duration now user-configurable
- Consistent DEBUG logging across all lookup provider

## [v2.9.0] - 2026-08-29

- All-new provider system: pick your data sources from a list and set their priority
- Optional official **Flight Radar 24 (Paid)** API alongside the free one
- New Status page: provider health and fetch details, plus Pi temperature, memory, storage and uptime
- `python flight-tracker.py test flights` checks your provider setup from the command line

## [v2.8.0] - 2026-08-25
- Complete rewrite of the settings page to move everything over to Vue.js
- Trimmed the pipe character in the plane-scroller so it doesn't swipe away he pixels above the scroller
- Changing the height/distance units also updates how they're displayed in the settings page

## [v2.7.3] - 2026-08-21
- Found the bug that was causing blank index number when using a scrolling callsign

## [v2.7.2] - 2026-08-17
- Merged in updates to flight-route and airline lookup code
- Clearer messaging about the 1:32 scan-rate change

## [v2.7.1] - 2026-08-17
- Another fix for 1:32 panels

## [v2.7.0] - 2026-08-16
- Config backup import/export added to settings
- Experimental support for 1:32 panels
- Move "Help" into its own card

## [v2.6.3] - 2026-08-10
 - Date/Time formatting fixes
 - Numeric seperator adding to config options
 - Plane details scroller is now the correct width

## [v2.6.2] - 2026-08-10
- Better TAR1090 support 
- New `{heading_direction}` tag for custom plane details scroller
- Spelling fixes

## [v2.6.1] - 2026-08-05
- Fix for PioMatter driver that prevent scroller from working

## [v2.6.0] - 2026-08-05
- Custom plane-details scroller
- Cached data can be selectively deleted

## [v2.5.0] - 2026-08-04
- Routing information now has a proper fall-back system
- Returned AeroDataBox as a source of routing info
- Returned asdb.db as a source of routing info
- Web interfaces to see cached and live data

## [v2.4.0] - 2026-08-03
- Airline logos available for flight scenes
- Static origin/destination short-codes for full journey view (when there's no icon)
- Completely rewritten scroller engine

## [v2.3.3] - 2026-08-03
- Airport short-code lookup working in html

## [v2.3.2] - 2026-08-01
- Clear-cache now works as expected from the interface
- Fixed some installation instructions

## [v2.3.1] - 2026-07-30
- Finer grained approach to default units
- Slight tweaks to flight-lookup fallback code

## [v2.3.0] - 2026-07-28
- Added a screen-test to the CLI
- PWM choice should flow from setup script into first config

## [v2.2.5] - 2026-07-27
- Add some CLI options to make the system easier to reset

## [v2.2.4] - 2026-07-26
- Add UV index to conditions screen

## [v2.2.3] - 2026-07-25
- Updated the small-custom font to have the full character set

## [v2.2.2] - 2026-07-25
- Idle conditions was bouncing too fast

### Fixed

## [v2.2.1] - 2026-07-25

### Fixed
- **Map longitude wrapping bug** - the Leaflet maps in settings allowed zooming out to see multiple Earth copies. Clicking on a repeated copy could produce longitudes > 180 or < -180, which were stored verbatim. Fixed with three layers of defence:
  - `worldCopyJump: true` on both maps so Leaflet snaps click coordinates to the primary world copy
  - `maxBounds` + `maxBoundsViscosity` to prevent panning/zooming beyond a single Earth
  - `noWrap: true` on tile layers to stop repeated tile rendering
  - `wrapLng()` normalisation on every click, drag, double-click, and manual input handler in settings.js
- **Config longitude normalisation on load** - `Config.load()` now wraps all stored longitude fields (`flight_lng`, `flight_observer_lng`, `flight_zone_tl_x`, `flight_zone_br_x`) to [-180, 180) on startup, automatically fixing any bad data from the map bug
- **Form submission longitude normalisation** - `parse_settings_form()` in `web/app.py` now wraps longitudes before saving, as a backend safety net

## [v2.2.0] - 2026-07-24

### Added
- **Idle theme system** - the idle screen is now themeable, with a pluggable architecture making it easy to introduce new idle themes
- **Conditions idle theme** - new theme showing current weather conditions with animated weather sprites, wind direction, sunrise/sunset times, moon phase, and temperature
- **Forecast idle theme** - new theme displaying the weather forecast with min/max temperature colouring, sun rays, moon phase icons, and bouncy text descriptions
- **Classic idle theme** - the previous idle screen layout, preserved as a selectable theme
- **Animated weather sprites** - a sprite-based animation engine with animations for rain, snow, blowing snow, fog, mist, dust, sleet, thunder, moon rays, and sun rays, mapped to weather codes from all supported data sources
- **Moon phase display** - moon phase calculation with custom-drawn icons (new, waxing crescent, first quarter, waxing gibbous, full, waning gibbous, last quarter, waning crescent)
- **Wind direction icons** - compass direction icons (N, NE, E, SE, S, SW, W, NW) for weather display
- **Sunrise/sunset icons** - dedicated sunrise and sunset icons in the conditions theme
- **Sun times utility** - new `sun_times.py` module for sunrise/sunset lookups, cached locally as they are queried frequently
- **FR24 fallback for route lookups** - when hexdb.io returns no origin/destination for a callsign, the lookup now falls back to FlightRadar24, improving route coverage while keeping FR24 usage minimal (only on hexdb misses)
- **Release notes inline on update page** - the web UI update page now fetches and displays release notes from GitHub directly, with a lightweight markdown renderer
- **Theme selection in web UI** - theme picker added to settings, with a warning when selecting a new theme
- **Optional mist effect** - mist animation can be toggled off
- **Optional blinker** - the loading blinker LED is now optional (configurable)
- 26 new route lookup tests covering hexdb success/failure, FR24 fallback, and the public `get_route` interface
- New test suites for animations (290 tests), weather codes (113 tests), forecast (129 tests), and forecast sprites (182 tests)

### Changed
- **Idle scene refactored** - the monolithic idle scene has been split into a theme system under `scenes/idle/themes/`, with shared utilities in `theme_utilities.py`
- **Weather data expanded** - the conditions theme pulls in more weather data including wind direction and current conditions
- **Forecast trimmed to future-only** - forecast data is now trimmed to only include future time periods
- **Time display customised** - time font size bumped up and given more character in the idle themes
- **Temperature-based colour** - forecast min/max temperatures now drive the colour of the display text
- **Theme-aware loading blinker** - the blinker position now adjusts based on the active theme
- **Airport name fixes** - airport display names corrected; having no blinker is now an option
- **de421.bsp** - added to `.gitignore` and removed from git tracking
- **Animation engine rewritten** - the animation engine was rewritten for the new sprite-based system

### Fixed
- **Frame stall on TLE fetch** - `SatelliteScene.poll()` was blocking for 5 seconds when Celestrak was down because `recompute_passes()` called `tle_manager.get(timeout=5.0)`. Added a non-blocking `try_get()` variant to `TLEManager` so the display loop is no longer stalled
- **Celestrak failures no longer slow everything down** - TLE lookup failures are now handled gracefully with back-off
- **TLE lookup back-off** - added back-off logic to prevent hammering Celestrak on repeated failures
- **None guard** - added guard against `None` values in theme display
- **File handle leak** - file now properly closed after use in moon phase calculation
- **Update save error message** - improved error message when saving settings fails

### Removed
- **Astro theme** - the astronomy-themed idle screen has been removed (superseded by the new theme system)

## [v2.1.7] - 2026-07-19

### Fixed
- Simulator draws text at correct location now
- Scheduled brightness at 0 should be proper dark now

### Added
- Can override airport info when generating airport cache json
- When brightness is 0 at scheduled hours we no longer poll data sources
- Things for GitHub (PR template, etc)
- Proper info about the PWM generation enabled option


## [v2.1.6] - 2026-07-18

### Fixed
- Scroller has came down one pixel to avoid parenthesis bug

## [v2.1.5] - 2026-07-14

### Added
- Classic (v1) theme that mimics the original FlightTracker look

### Changed
- Font tweaks: aligned 0s and s characters to fit font widths
- Adjusted .service template for easier default Pi user installation

## [v2.1.4] - 2026-07-11

### Changed
- Loading screen tests to ensure data sources are working
- Moved to hexdb.io for flight lookups
- Can delete cache from web UI

### Fixed
- Logic around when to jog onto the next flight's details have been tweaked

## [v2.1.3] - 2026-07-12

### Changed
- Settings UI refactored: categories now split into separate pages using Vue Router (hash mode), with a persistent sidebar and a Save button always visible at the bottom.
- All CSS across the web templates consolidated into a shared `style.css` file.
- All settings page JavaScript extracted into a dedicated `settings.js` file.

## [v2.1.2] - 2026-07-11

### Changed
- OSN now polls at maximum rate the free API will allow

## [v2.1.1] - 2026-07-11

### Changed
- Minor UI updates for the data-sources network.

### Fixed
- Cache is now cleared on update so stale entries never survive a version change.

## [v2.1.0] - 2026-07-11

### Added
- **OpenSky Network data source** - use OSN as an alternative to FlightRadar24, authenticated via OAuth2 client credentials (Client ID + Client Secret obtained from your OSN account). Configured from the web UI under Data Source.
- **adsbdb.com unified lookup** - route origin/destination and aircraft type are now both resolved via [adsbdb.com](https://api.adsbdb.com) for tar1090 and OpenSky Network data sources, replacing the previous mix of adsb.im (routes) and hexdb.io (aircraft type). Route and aircraft lookups are now independent, each cached under their own key with a 24-hour TTL.
- `python flight-tracker.py cache clear` CLI command to wipe all on-disk cache files (routes and TLE).
- Cache is automatically cleared on a successful OTA update so stale entries never survive a version change.

### Changed
- `data_source` config key now accepts `"osn"` in addition to `"fr24"` and `"tar1090"`.
- `route_lookup.py` rewritten to use two separate adsbdb endpoints (`/v0/callsign/{callsign}` for routes, `/v0/aircraft/{mode_s}` for aircraft type) rather than the combined endpoint, which silently omitted route data when adsbdb could not verify the callsign-airframe association.
- Stale cache entries with empty origin and destination are now treated as cache misses and re-queried, fixing cases where old backend data blocked fresh lookups.

### Fixed
- Origin and destination showing blank for flights whose routes were known to adsbdb via the callsign endpoint but not resolvable via the combined aircraft endpoint (e.g. KLM933 -> AMS-DUB).
- Python 3.13 dummy-thread GC noise (`TypeError: 'NoneType' object does not support the context manager protocol`) eliminated by using persistent `requests.Session` objects in `route_lookup`, `overhead_tar1090`, and `overhead_osn`.

## [v2.0.7] - 2026-07-11

### Added
- Pytest test suite with 141 tests across 8 modules covering configuration migration, route caching, flight scene helpers, overhead data handling, CLI dispatch, satellite math, scene manager, and theme system
- `pyproject.toml` now includes `dev` optional dependencies (`pytest`, `pytest-cov`) and `[tool.pytest.ini_options]` configuration
- CI workflow expanded with a `test` job that installs dependencies and runs the full pytest suite
- GitHub issue templates (bug report with debug config export guidance, feature request linking to CONTRIBUTING.md)
- `SECURITY.md` with responsible disclosure guidance
- Ko-fi funding link in `.github/FUNDING.yml` and floating button on the gh-pages site
- `CHANGELOG.md` (Keep a Changelog format, covering v2.0.0 onward)

### Fixed
- Plane cache retrieval bugs where flights were not pulling out of cache correctly
- README license link corrected from `LICENSE` to `LICENSE.md`
- Ruff lint issues (42 auto-fixed, 11 manually fixed) across the codebase

### Changed
- LICENSE copyright year updated to 2026
- `.gitignore` updated with `node_modules/`, `_site/`, `.dev/`

## [v2.0.6] - 2026-07-11

### Changed
- Airport display options expanded from a simple full-name toggle to five styles: short code, full name, abbreviated name, municipality, and municipality + country
- Replaced `full_airport_name` and `abbreviate_name` config keys with a single `airport_display_style` setting (0-4)
- Bundled airports database significantly expanded (45,000+ entries) with richer metadata (name, municipality, country)
- Airport lookup now returns full airport info dict instead of just the name string, for both FR24 and tar1090 data sources

## [v2.0.5] - 2026-07-11

### Fixed
- Updater no longer blocked by untracked files (e.g. `.bak` files from config migration) - `git status` now uses `--untracked-files=no`

## [v2.0.4] - 2026-07-11

### Added
- Advanced flight zone mode: draw a bounding box on a map to define the search area instead of using a centre + radius
- Observer position setting (advanced mode) for weather, sunrise/sunset, satellite passes, and flight distance sorting
- Interactive map selector in the web UI for choosing between simple and advanced zone definitions

### Changed
- `flight_location_mode` config key added (`"simple"` or `"advanced"`)
- Web settings page reworked with map-based zone picker

## [v2.0.3] - 2026-07-11

### Added
- Satellite pass timeout: optionally limit how long the satellite scene is shown per pass, yielding back to flight tracking after a configurable number of seconds from acquisition of signal (AOS)
- `satellite_timeout_enabled` and `satellite_timeout_seconds` config keys
- Satellite timeout controls in the web UI

### Fixed
- Restored polling route for web UI status updates

## [v2.0.2] - 2026-07-09

Bundled the complete v2 overhaul (see [v2.0.0](#v200---2026-07-09)) along with several post-merge refinements.

### Added
- Password enforcement on first run
- CLI utilities (`config`, `data`, `reset-password`, `interface enable/disable`)
- Auto-update status reporting
- Documentation and README rewrite for the v2 branch structure

### Removed
- Old v1 scene files (`clock.py`, `date.py`, `day.py`, `flightdetails.py`, `journey.py`, `planedetails.py`, `weather.py`)
- `animator.py` (replaced by scene manager)
- Taps-aff weather service (replaced by WeatherAPI)

## [v2.0.1] - 2026-07-08

### Added
- Initial auto-update test release - verified the update mechanism works end-to-end from the web UI

## [v2.0.0] - 2026-07-09 - Overhaul released

Complete ground-up rewrite of FlightTracker, developed across `release/v2` and numerous feature/hotfix branches. Not separately tagged, but merged into `main` on 9 July 2026 and first released as v2.0.1.

### Added
- **Complete codebase rewrite** from the ground up, reorganised into `scenes/`, `display/`, `utilities/`, `setup/`, and `web/` packages
- **Scene manager architecture** (C++-style) with `on_enter`/`on_exit` lifecycle, making it straightforward to add new display scenes
- **Web configuration UI** with login page, password protection, settings editor, update page, and log viewer
- **Satellite tracking** - plot satellite passes with NORAD ID configuration, azimuth/elevation ring, and trajectory arcs
- **Idle screen** showing time, weather (temperature + optional 24-hour rainfall chart), date, and day
- **Splash screen** with custom bitmap logo and QR code for web UI access
- **Raspberry Pi 5 support** with dedicated installer, requirements, and `rgbpanel_piomatter` display driver
- **Desktop simulator** platform with `rgbpanel_simulator` for development without hardware
- **One-line install scripts** for Pi 3/4/Zero and Pi 5 with hardware detection, progress output, and systemd service setup
- **Auto-update system** - update from the web UI or CLI, with git pull, pip install, and service restart
- **CLI tools** - `config`, `data`, `reset-password`, `interface enable/disable`, `--version`
- **Structured logging** with configurable verbosity, accessible from the web UI
- **Brightness scheduling** based on sunrise/sunset, with configurable time windows and brightness levels
- **Themes** - default, monochrome, and pastel colour palettes
- **tar1090 / local ADS-B receiver support** as an alternative to FlightRadar24
- **adsbdb.com integration** for origin/destination airport lookups when using tar1090
- **Routes caching** to reduce repeated API calls
- **Loading LED** - optional GPIO LED that blinks while fetching flight data
- **Configurable airport display** - short code, full name, or abbreviated
- **Home airport highlighting** - emphasise your local IATA code on the display
- **Animation speed presets** - `default`, `slower`, `faster`
- **Callsign format selector** - ICAO callsign (e.g. BAW123) or IATA flight number (e.g. BA123), FR24 only
- **Rain sensitivity** setting for the rainfall chart
- **Imperial/metric units** toggle
- **24-hour/12-hour clock** and date format options
- **Screen rotation** (180°) and **brightness** controls (1-5)
- **Bundled airports database** (`airports.json`) with Python helper script to keep it updated

### Removed
- Old v1 scene files (`clock.py`, `date.py`, `day.py`, `flightdetails.py`, `journey.py`, `planedetails.py`, `weather.py`)
- `animator.py` (replaced by scene manager)
- Taps-aff weather service (replaced by WeatherAPI)

---

## v1

The original Python flight tracker for Raspberry Pi. Lives on the `master` branch.
