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
        strips ambient capabilities - the script must detect (via getcap)
        and remove the file capability, and the verify must fail while
        they persist."""
        assert (
            "SETCAP_BIN=$(which setcap 2>/dev/null || echo /usr/sbin/setcap)"
            in SCRIPT_TEXT
        )
        assert 'GETCAP_BIN=$(dirname "$SETCAP_BIN")/getcap' in SCRIPT_TEXT
        assert '"$SETCAP_BIN" -r "$PYTHON_BIN"' in SCRIPT_TEXT
        assert '"$GETCAP_BIN" "$PYTHON_BIN" 2>/dev/null | grep -q .' in SCRIPT_TEXT

    def test_setcap_verify_mode_is_not_used(self):
        """setcap -v without a caps argument is a usage error (rc=1, the
        device showed "Invalid argument"), so verification must not use
        it - getcap is the existence probe."""
        assert "setcap -v" not in SCRIPT_TEXT
        assert '"$SETCAP_BIN" -v' not in SCRIPT_TEXT
