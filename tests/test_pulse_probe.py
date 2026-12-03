"""Tests for display.pulse_probe (hardware-pulsing preflight) and the
web banner that offers the permission fix when the probe fails.

The probe must mirror hzeller's C-side gates exactly and stay
conservative: the library exit(1)s on a false "available", so every
failure mode resolves to "blocked".
"""

import pytest

from display import pulse_probe

BASE_PI3 = 0x3F000000


@pytest.fixture(autouse=True)
def _reset_probe():
    pulse_probe.reset_cache()
    yield
    pulse_probe.reset_cache()


class TestRevisionParsing:
    def test_cpuinfo_revision(self):
        text = "processor\t: 3\nHardware\t: BCM2835\nRevision\t: 9020e0\n"
        assert pulse_probe._parse_revision(text) == 0x9020E0

    def test_cpuinfo_without_revision(self):
        assert pulse_probe._parse_revision("processor\t: 0\n") == 0

    def test_garbage_revision_value_is_zero(self):
        assert pulse_probe._parse_revision("Revision : not-hex\n") == 0


class TestBcmRegisterBase:
    def test_pi3a_plus_revision_maps_to_2709_base(self):
        # 9020e0 = Pi 3 Model A+; type nibble falls into the default branch
        assert pulse_probe._bcm_register_base(0x9020E0) == BASE_PI3

    def test_pi2_and_zero2_share_2709_base(self):
        assert pulse_probe._bcm_register_base(0x04 << 4) == BASE_PI3
        assert pulse_probe._bcm_register_base(0x12 << 4) == BASE_PI3

    def test_pi1_family_maps_to_2708_base(self):
        for pi_type in (0x00, 0x01, 0x02, 0x03, 0x09, 0x0C):
            got = pulse_probe._bcm_register_base(pi_type << 4)
            assert got == 0x20000000, f"pi_type {pi_type:#x}"

    def test_pi4_family_maps_to_2711_base(self):
        for pi_type in (0x11, 0x13, 0x14, 0x15):
            got = pulse_probe._bcm_register_base(pi_type << 4)
            assert got == 0xFE000000, f"pi_type {pi_type:#x}"

    def test_pi5_family_has_no_bcm_base(self):
        for pi_type in (0x17, 0x18, 0x19, 0x1A):
            got = pulse_probe._bcm_register_base(pi_type << 4)
            assert got is None, f"pi_type {pi_type:#x}"


class TestProbeGates:
    """Each gate failure must resolve to blocked - never to 'available'."""

    @staticmethod
    def _patch(
        monkeypatch,
        *,
        base=BASE_PI3,
        devmem_fd=3,
        mapped=True,
        sound=False,
    ):
        probes = []

        def fake_open():
            if devmem_fd is None:
                return None
            return devmem_fd

        def fake_map(fd, base_arg):
            probes.append((fd, base_arg))
            return mapped

        monkeypatch.setattr(pulse_probe, "_open_devmem", fake_open)
        monkeypatch.setattr(pulse_probe, "_map_registers", fake_map)
        monkeypatch.setattr(pulse_probe, "_sound_module_loaded", lambda: sound)
        monkeypatch.setattr(pulse_probe, "_bcm_register_base", lambda rev: base)
        monkeypatch.setattr(pulse_probe, "_read_revision", lambda: 0x9020E0)
        # The fake fd is not a real descriptor - don't close anything.
        monkeypatch.setattr(pulse_probe, "_close_devmem", lambda fd: None)
        return probes

    def test_all_gates_pass(self, monkeypatch):
        self._patch(monkeypatch)
        available, reason = pulse_probe._probe()
        assert available is True
        assert reason == ""

    def test_devmem_open_failure_is_blocked(self, monkeypatch, tmp_path):
        """Real open path: a missing/unopenable /dev/mem resolves to blocked."""
        monkeypatch.setattr(pulse_probe, "DEVMEM_PATH", str(tmp_path / "no-devmem"))
        available, reason = pulse_probe._probe()
        assert available is False
        assert "not accessible" in reason

    def test_open_devmem_swallows_errors(self, monkeypatch, tmp_path):
        monkeypatch.setattr(pulse_probe, "DEVMEM_PATH", str(tmp_path / "no-devmem"))
        assert pulse_probe._open_devmem() is None

    def test_mmap_failure_is_blocked(self, monkeypatch):
        self._patch(monkeypatch, mapped=False)
        available, reason = pulse_probe._probe()
        assert available is False
        assert "not mappable" in reason

    def test_probe_never_raises_on_garbage_helpers(self, monkeypatch):
        """A probe that blows up halfway must resolve to blocked, not raise."""

        def explode(fd, base):
            raise ValueError("bad offset")

        monkeypatch.setattr(pulse_probe, "_bcm_register_base", lambda rev: BASE_PI3)
        monkeypatch.setattr(pulse_probe, "_read_revision", lambda: 0x9020E0)
        monkeypatch.setattr(pulse_probe, "_open_devmem", lambda: 3)
        monkeypatch.setattr(pulse_probe, "_close_devmem", lambda fd: None)
        monkeypatch.setattr(pulse_probe, "_map_registers", explode)

        available, reason = pulse_probe._probe()
        assert available is False
        assert "probe error" in reason

    def test_loaded_sound_module_is_blocked(self, monkeypatch):
        self._patch(monkeypatch, sound=True)
        available, reason = pulse_probe._probe()
        assert available is False
        assert "snd_bcm2835" in reason

    def test_pi5_family_is_blocked(self, monkeypatch):
        self._patch(monkeypatch, base=None)
        available, _ = pulse_probe._probe()
        assert available is False

    def test_probe_passes_base_to_register_mapper(self, monkeypatch):
        probes = self._patch(monkeypatch)
        pulse_probe._probe()
        # One map request with the detected BCM base; the offset loop
        # lives inside _map_registers (next test).
        assert probes == [(3, BASE_PI3)]

    def test_map_registers_maps_pwm_clk_and_timer(self, monkeypatch):
        """The PWM, CLK and 1 MHz timer offsets - the ranges hzeller's
        pulser depends on - are all mapped from the detected BCM base."""
        calls = []

        class FakeView:
            def close(self):
                pass

        monkeypatch.setattr(
            pulse_probe.mmap,
            "mmap",
            lambda fd, length, offset=0: calls.append(offset) or FakeView(),
        )
        assert pulse_probe._map_registers(3, BASE_PI3) is True
        assert calls == [
            BASE_PI3 + pulse_probe._PWM_OFFSET,
            BASE_PI3 + pulse_probe._CLK_OFFSET,
            BASE_PI3 + pulse_probe._TIMER_OFFSET,
        ]

    def test_sound_module_loaded_helper(self, tmp_path, monkeypatch):
        modules = tmp_path / "modules"
        modules.write_text("snd_bcm2835 0 0 - Live 0x0\nfoo 1 0 - Live 0x0\n")
        monkeypatch.setattr(pulse_probe, "MODULES_PATH", str(modules))
        assert pulse_probe._sound_module_loaded() is True

    def test_sound_module_absent_helper(self, tmp_path, monkeypatch):
        modules = tmp_path / "modules"
        modules.write_text("some_other_module 1 0 - Live 0x0\n")
        monkeypatch.setattr(pulse_probe, "MODULES_PATH", str(modules))
        assert pulse_probe._sound_module_loaded() is False

    def test_unreadable_proc_modules_treated_as_not_loaded(self, tmp_path, monkeypatch):
        monkeypatch.setattr(pulse_probe, "MODULES_PATH", str(tmp_path / "missing"))
        assert pulse_probe._sound_module_loaded() is False


class TestProbeCache:
    def test_result_cached_across_calls(self, monkeypatch):
        calls = []
        monkeypatch.setattr(
            pulse_probe, "_probe", lambda: calls.append(1) or (True, "")
        )
        assert pulse_probe.hardware_pulsing_available() is True
        assert pulse_probe.hardware_pulsing_available() is True
        assert len(calls) == 1
        assert pulse_probe.probe_state() == "available"

    def test_reset_cache_allows_reprobe(self, monkeypatch):
        monkeypatch.setattr(pulse_probe, "_probe", lambda: (False, "x"))
        assert pulse_probe.hardware_pulsing_available() is False
        assert pulse_probe.probe_state() == "blocked"
        pulse_probe.reset_cache()
        monkeypatch.setattr(pulse_probe, "_probe", lambda: (True, ""))
        assert pulse_probe.hardware_pulsing_available() is True
        assert pulse_probe.probe_state() == "available"


class TestDisableHardwarePulsingDecision:
    def test_quality_mapping_with_access_pulses(self, monkeypatch):
        monkeypatch.setattr(pulse_probe, "_probe", lambda: (True, ""))
        pulse_probe.reset_cache()
        assert pulse_probe.disable_hardware_pulsing("adafruit-hat-pwm") is False

    def test_quality_mapping_without_access_falls_back(self, monkeypatch):
        monkeypatch.setattr(pulse_probe, "_probe", lambda: (False, "x"))
        pulse_probe.reset_cache()
        assert pulse_probe.disable_hardware_pulsing("adafruit-hat-pwm") is True
        assert pulse_probe.probe_state() == "blocked"

    def test_convenience_mapping_never_pulses(self, monkeypatch):
        monkeypatch.setattr(pulse_probe, "_probe", lambda: (True, ""))
        pulse_probe.reset_cache()
        assert pulse_probe.disable_hardware_pulsing("adafruit-hat") is True

    def test_seengreat_mapping_never_pulses(self, monkeypatch):
        monkeypatch.setattr(pulse_probe, "_probe", lambda: (True, ""))
        pulse_probe.reset_cache()
        assert pulse_probe.disable_hardware_pulsing("regular") is True

    def test_invalid_mapping_never_pulses(self, monkeypatch):
        monkeypatch.setattr(pulse_probe, "_probe", lambda: (True, ""))
        pulse_probe.reset_cache()
        assert pulse_probe.disable_hardware_pulsing("bogus") is True


class TestQualityPwmBanner:
    @staticmethod
    def _cfg(mapping):
        from types import SimpleNamespace

        return SimpleNamespace(hardware_mapping=mapping)

    def test_not_shown_on_other_mappings(self, monkeypatch):
        monkeypatch.setattr(pulse_probe, "_state", "blocked")
        from web.app import _quality_pwm_banner

        for mapping in ("adafruit-hat", "regular", "bogus"):
            banner = _quality_pwm_banner(self._cfg(mapping))
            assert banner["show"] is False, mapping

    def test_shown_when_quality_and_probe_blocked(self, monkeypatch):
        monkeypatch.setattr(pulse_probe, "_state", "blocked")
        from web.app import _quality_pwm_banner

        banner = _quality_pwm_banner(self._cfg("adafruit-hat-pwm"))
        assert banner["show"] is True
        assert banner["scriptPath"] and banner["scriptPath"].endswith(
            "platforms/pi/permissions_fix.sh"
        )

    def test_not_shown_when_probe_available(self, monkeypatch):
        monkeypatch.setattr(pulse_probe, "_state", "available")
        from web.app import _quality_pwm_banner

        banner = _quality_pwm_banner(self._cfg("adafruit-hat-pwm"))
        assert banner["show"] is False

    def test_not_shown_when_probe_never_ran(self, monkeypatch):
        """The simulator/Pi 5 paths never reach the rgbmatrix probe."""
        monkeypatch.setattr(pulse_probe, "_state", "not_run")
        from web.app import _quality_pwm_banner

        banner = _quality_pwm_banner(self._cfg("adafruit-hat-pwm"))
        assert banner["show"] is False

    def test_missing_script_reports_null_path(self, monkeypatch, tmp_path):
        monkeypatch.setattr(pulse_probe, "_state", "blocked")
        from web import app as web_app

        monkeypatch.setattr(web_app, "ROOT_PATH", tmp_path)
        banner = web_app._quality_pwm_banner(self._cfg("adafruit-hat-pwm"))
        assert banner["show"] is True
        assert banner["scriptPath"] is None
