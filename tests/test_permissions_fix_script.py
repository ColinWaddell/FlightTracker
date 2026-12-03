"""Tripwires for platforms/pi/permissions_fix.sh.

The script runs as root on the user's Pi and cannot be exercised by the
test suite, so key details are pinned by inspection: an undefined shell
variable silently expands to empty (a real bug shipped a drop-in to
/etc/systemd/system/.d because of it), and systemctl reports capability
names lowercase, which a case-sensitive grep used to miss.
"""

from pathlib import Path

SCRIPT = Path(__file__).parent.parent / "platforms" / "pi" / "permissions_fix.sh"

SCRIPT_TEXT = SCRIPT.read_text()


class TestPermissionsFixScript:
    def test_defines_the_unit_name_constant_once(self):
        assert 'UNIT_NAME="FlightTracker.service"' in SCRIPT_TEXT

    def test_no_undefined_service_name_variable(self):
        """${SERVICE_NAME} never existed - it must never be reintroduced."""
        assert "${SERVICE_NAME}" not in SCRIPT_TEXT
        assert "SERVICE_NAME" not in SCRIPT_TEXT

    def test_dropin_uses_the_unit_name(self):
        assert '"/etc/systemd/system/${UNIT_NAME}.d"' in SCRIPT_TEXT
        # ... and nothing ever *writes* to the stray location an older
        # revision of this script expanded to:
        assert 'mkdir -p "/etc/systemd/system/.d"' not in SCRIPT_TEXT
        assert 'cat > "/etc/systemd/system/.d/' not in SCRIPT_TEXT

    def test_dropin_cleans_the_stray_location(self):
        assert 'rm -f "/etc/systemd/system/.d/60-quality-pwm.conf"' in SCRIPT_TEXT

    def test_capability_verify_is_case_insensitive(self):
        """systemctl emits "cap_sys_rawio" lowercase; grep must match that."""
        assert 'grep -qi "sys_rawio"' in SCRIPT_TEXT
        assert 'grep -q "SYS_RAWIO"' not in SCRIPT_TEXT

    def test_restart_can_be_deferred_for_the_installer(self):
        assert "--no-restart" in SCRIPT_TEXT
        assert "RESTART_SERVICE" in SCRIPT_TEXT

    def test_interpreter_file_caps_are_removed(self):
        """setcap'ed executables reset the inheritable set at exec, which
        strips ambient capabilities - the script must remove them and the
        verify must fail while they persist."""
        assert "setcap" in SCRIPT_TEXT
        assert '"$SETCAP_BIN" -r "$PYTHON_BIN"' in SCRIPT_TEXT
        assert '"$SETCAP_BIN" -v "$PYTHON_BIN" >/dev/null 2>&1' in SCRIPT_TEXT
