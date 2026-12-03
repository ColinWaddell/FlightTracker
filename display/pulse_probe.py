"""
Hardware pulse probe - preflight check deciding whether the rgbmatrix
driver may use hzeller's hardware pulse generator (the Pi's PWM hardware
driving the panel's OE line).

The library hard-exits - an uncatchable C-level ``exit(1)`` - when
hardware pulsing is requested but the BCM PWM/clock registers cannot be
mapped, so the decision must happen *before* :class:`RGBMatrix` is built
with pulsing enabled.  This module performs exactly the checks the C
code performs (open ``/dev/mem``, map the PWM/clock/timer ranges, no
``snd_bcm2835`` loaded) and never touches the library itself.

Everything here is conservative: any failure or uncertainty means
"unavailable", in which case the caller falls back to software pulses -
the pre-2.13 behaviour - and the web interface can tell the user how to
grant the missing access.

The probe result is cached for the process lifetime and exposed through
:func:`probe_state` so the web interface can render the Quality Mode
permission banner.
"""

from __future__ import annotations

import contextlib
import logging
import mmap
import os

logger = logging.getLogger(__name__)

DEVMEM_PATH = "/dev/mem"
MODULES_PATH = "/proc/modules"
CPUINFO_PATH = "/proc/cpuinfo"
REVISION_DTB_PATH = "/proc/device-tree/system/linux,revision"
SOUND_MODULE_NAME = "snd_bcm2835"

# hzeller maps a 4 KiB block per register range (REGISTER_BLOCK_SIZE).
REGISTER_BLOCK_SIZE = 4096

# Register offsets within the BCM peripheral block, mirroring
# rpi-rgb-led-matrix lib/gpio.cc (GPIO_PWM_BASE_OFFSET etc).  The 1 MHz
# system timer is included because the hardware pulser relies on it for
# its timing measurements.
_PWM_OFFSET = 0x20C000  # GPIO_REGISTER_OFFSET (0x200000) + 0xC000
_CLK_OFFSET = 0x101000
_TIMER_OFFSET = 0x3000

# Cache so the driver and the web banner share one consistent result.
# "not_run" | "available" | "blocked"
_state = "not_run"


def _parse_revision(text: str) -> int:
    """Extract the Pi revision code from /proc/cpuinfo content (0 if absent)."""
    for line in text.splitlines():
        if line.startswith("Revision"):
            _, _, value = line.partition(":")
            try:
                return int(value.strip(), 16)
            except ValueError:
                return 0
    return 0


def _read_revision() -> int:
    """The Pi revision code, mirroring gpio.cc's detection order."""
    # Mirrors gpio.cc: /proc/cpuinfo first, the device-tree revision as
    # fallback, 0 when neither is readable ("safe guess" upstream).
    try:
        with open(CPUINFO_PATH, encoding="utf-8", errors="replace") as handle:
            revision = _parse_revision(handle.read())
    except OSError:
        revision = 0
    if revision == 0:
        try:
            with open(REVISION_DTB_PATH, "rb") as handle:
                raw = handle.read(4)
                if len(raw) == 4:
                    revision = int.from_bytes(raw, byteorder="big")
        except OSError:
            revision = 0
    return revision


def _bcm_register_base(revision: int) -> int | None:
    """BCM peripheral base address for the Pi family, None on the Pi 5.

    Mirrors rpi-rgb-led-matrix lib/gpio.cc DetermineRaspberryModel():  the
    low nibble of the revision type code selects the family, and the Pi 5
    (RP1) has no BCM peripherals to map at all.
    """
    pi_type = (revision >> 4) & 0xFF
    if pi_type in (0x11, 0x13, 0x14, 0x15):
        return 0xFE000000  # Pi 4 family (incl. Pi 400 / CM4)
    if pi_type in (0x17, 0x18, 0x19, 0x1A):
        return None  # Pi 5 family (RP1)
    if pi_type in (0x00, 0x01, 0x02, 0x03, 0x05, 0x06, 0x09, 0x0C):
        return 0x20000000  # Pi 1 family (incl. Zero)
    # Pi 2 (0x04), the Pi 3 family and anything unknown share the
    # BCM2709-style mapping - gpio.cc's "safe fallback guess".
    return 0x3F000000


def _open_devmem() -> int | None:
    """Open /dev/mem read-write; None when the permission gate fails."""
    try:
        return os.open(DEVMEM_PATH, os.O_RDWR | os.O_SYNC)
    except OSError as exc:
        logger.info(
            "Hardware pulse probe: cannot open %s (%s) - run "
            "platforms/pi/permissions_fix.sh to grant access",
            DEVMEM_PATH,
            exc,
        )
        return None


def _map_registers(fd: int, base: int) -> bool:
    """True when the PWM, clock and timer ranges all map from /dev/mem."""
    mapped: list[mmap.mmap] = []
    try:
        for offset in (_PWM_OFFSET, _CLK_OFFSET, _TIMER_OFFSET):
            mapped.append(mmap.mmap(fd, REGISTER_BLOCK_SIZE, offset=base + offset))
        return True
    except OSError as exc:
        logger.info("Hardware pulse probe: register mmap failed (%s)", exc)
        return False
    finally:
        for view in mapped:
            with contextlib.suppress(OSError, ValueError):
                view.close()


def _sound_module_loaded() -> bool:
    """True when snd_bcm2835 is loaded (it fights the pulse generator).

    An unreadable /proc/modules is treated as "not loaded", mirroring the
    C helper's don't-care behaviour for the same condition.
    """
    try:
        with open(MODULES_PATH, encoding="utf-8", errors="replace") as handle:
            for line in handle:
                if line.split()[0].startswith("snd_bcm2835"):
                    return True
    except (OSError, IndexError):
        return False
    return False


def _probe() -> tuple[bool, str]:
    """Run the gate checks.  Returns (available, failure reason).

    Never raises: the caller decides engine behaviour from this result,
    so any unexpected error resolves to "blocked" (conservative).
    """
    try:
        base = _bcm_register_base(_read_revision())
        if base is None:
            return False, "Pi 5 family has no BCM register block"
        fd = _open_devmem()
        if fd is None:
            return False, f"{DEVMEM_PATH} not accessible for this user"
        try:
            if not _map_registers(fd, base):
                return False, "PWM/clock registers not mappable"
        finally:
            _close_devmem(fd)
        if _sound_module_loaded():
            return False, f"{SOUND_MODULE_NAME} is loaded"
        return True, ""
    except Exception as exc:  # noqa: BLE001 - fail closed on anything
        return False, f"probe error: {exc}"


def _close_devmem(fd: int) -> None:
    os.close(fd)


def reset_cache() -> None:
    """Forget the cached result (used by tests)."""
    global _state
    _state = "not_run"


def probe_state() -> str:
    """The cached probe outcome: "not_run" / "available" / "blocked".

    A pure reader - it never runs the probe.  Only the rgbmatrix driver's
    init path (via :func:`hardware_pulsing_available`) may trigger it, so
    the web banner can only ever appear when the real driver actually
    evaluated and failed the preflight.
    """
    return _state


def hardware_pulsing_available() -> bool:
    """Whether hardware pulsing may be requested this process."""
    _ensure_probed()
    return _state == "available"


def disable_hardware_pulsing(hardware_mapping: str) -> bool:
    """The RGBMatrixOptions.disable_hardware_pulsing value to use.

    Only the Adafruit Quality mapping (OE wired to GPIO18) can drive the
    PWM hardware at all; every other mapping - and Quality when the
    preflight fails - runs software pulses exactly as before.
    """
    if hardware_mapping != "adafruit-hat-pwm":
        return True
    return not hardware_pulsing_available()


def _ensure_probed() -> None:
    global _state
    if _state != "not_run":
        return
    available, reason = _probe()
    _state = "available" if available else "blocked"
    if available:
        logger.info("Hardware PWM pulsing: available")
    else:
        logger.info("Hardware PWM pulsing unavailable: %s", reason)
