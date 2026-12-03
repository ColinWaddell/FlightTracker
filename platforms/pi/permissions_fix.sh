#!/bin/bash
#
# FlightTracker Quality-mode register access fix
#
# Grants the FlightTracker service user access to /dev/mem - the BCM
# PWM/clock registers hzeller's rpi-rgb-led-matrix needs for its
# hardware pulse generator (Quality Mode) - through two deliberately
# narrow pieces: a udev rule (kmem group, no file-permission capability)
# and one ambient capability on the unit, CAP_SYS_RAWIO, which the
# kernel checks whenever /dev/mem is opened.  No file-system powers are
# granted to the web-facing service.
#
# Usage (on the Pi, from the FlightTracker checkout):
#   sudo platforms/pi/permissions_fix.sh [--no-restart]
#
#   --no-restart  apply the grant without restarting the service
#                 (used by the installer, where the service's first
#                 start happens at the post-install reboot)

set -e

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
BOLD='\033[1m'
NC='\033[0m'

info()    { echo -e "${BLUE}[INFO]${NC} $*"; }
success() { echo -e "${GREEN}[OK]${NC} $*"; }
warn()    { echo -e "${YELLOW}[WARN]${NC} $*"; }
error()   { echo -e "${RED}[ERROR]${NC} $*"; }

UNIT_NAME="FlightTracker.service"
UNIT_FILE="/etc/systemd/system/${UNIT_NAME}"
UDEV_RULE="/etc/udev/rules.d/60-flighttracker-devmem.rules"
MEM_DEVICE="/dev/mem"
SOUND_MODULE="snd_bcm2835"

RESTART_SERVICE=1
if [ "${1:-}" = "--no-restart" ]; then
    RESTART_SERVICE=0
fi

# ============================================================================
# Preconditions
# ============================================================================

if [ "$(id -u)" -ne 0 ]; then
    error "This script must run as root.  Use: sudo $0"
    exit 1
fi

if [ ! -f /proc/device-tree/model ]; then
    error "This doesn't appear to be a Raspberry Pi."
    exit 1
fi

PI_MODEL=$(tr -d '\0' < /proc/device-tree/model)
if echo "$PI_MODEL" | grep -q "Raspberry Pi 5"; then
    error "This Pi is a ${PI_MODEL}."
    error "Quality Mode register access only applies to older Pis using the"
    error "rgbmatrix driver - nothing to fix here."
    exit 1
fi
info "Detected: ${PI_MODEL}"

if [ ! -f "$UNIT_FILE" ]; then
    error "Service unit not found at ${UNIT_FILE}."
    error "Install FlightTracker first (platforms/pi/install.sh)."
    exit 1
fi

SERVICE_USER=$(grep '^User=' "$UNIT_FILE" | cut -d= -f2 | head -1)
SERVICE_USER=${SERVICE_USER:-pi}
if ! id "$SERVICE_USER" >/dev/null 2>&1; then
    error "Service user '${SERVICE_USER}' (from ${UNIT_FILE}) does not exist."
    exit 1
fi

if ! getent group kmem >/dev/null 2>&1; then
    error "The 'kmem' group does not exist on this system (unexpected on"
    error "Raspberry Pi OS).  Nothing has been changed."
    exit 1
fi

# ============================================================================
# Apply the grant
# ============================================================================

info "Installing udev rule for ${MEM_DEVICE} (kmem group, mode 0660)..."
cat > "$UDEV_RULE" <<EOF
# FlightTracker: let the kmem group open /dev/mem so the RGB matrix
# pulse generator can use the BCM PWM/clock registers without the
# display service running as root (Quality Mode).
KERNEL=="mem", SUBSYSTEM=="mem", GROUP="kmem", MODE="0660"
EOF
udevadm control --reload >/dev/null 2>&1 || true
# Apply to the current node as well - the rule keeps it that way.
chmod 0660 "$MEM_DEVICE"
success "udev rule installed."

if id -nG "$SERVICE_USER" | tr ' ' '\n' | grep -qx 'kmem'; then
    info "Service user '${SERVICE_USER}' is already in the kmem group."
else
    info "Adding service user '${SERVICE_USER}' to the kmem group..."
    usermod -aG kmem "$SERVICE_USER"
    success "Group membership added."
fi

# The kernel refuses to open /dev/mem to any process without
# CAP_SYS_RAWIO (EPERM, independent of the node's permissions), so the
# unit carries that one capability - ambient on the service user, which
# is the narrowest possible grant (raw port I/O only; no file-system
# powers).  The drop-in replaces the base unit's capability lists, hence
# CAP_SYS_NICE is restated alongside it.
# Also clean up the stray drop-in location an earlier release of this
# script could have written to ("/etc/systemd/system/.d/"), then install
# the drop-in in the unit's real drop-in directory.
rm -f "/etc/systemd/system/.d/60-quality-pwm.conf"
rmdir "/etc/systemd/system/.d" 2>/dev/null || true

info "Granting the service ambient CAP_SYS_RAWIO (systemd drop-in)..."
mkdir -p "/etc/systemd/system/${UNIT_NAME}.d"
cat > "/etc/systemd/system/${UNIT_NAME}.d/60-quality-pwm.conf" <<'EOF'
# FlightTracker: required to open /dev/mem for the RGB matrix pulse
# generator (Quality Mode).  The kernel checks this capability when
# /dev/mem is opened, regardless of the device node's permissions.
[Service]
AmbientCapabilities=CAP_SYS_NICE CAP_SYS_RAWIO
CapabilityBoundingSet=CAP_SYS_NICE CAP_SYS_RAWIO
EOF
systemctl daemon-reload
success "Drop-in installed."

# The installer's file capability on the interpreter (cap_sys_nice for
# realtime scheduling) defeats the ambient grant: file capabilities
# reset the inheritable set across execve, and ambient caps survive
# execve only while they sit in both permitted and inheritable - so as
# long as the file cap exists, the unit's ambient set can never reach
# the service.  The unit already carries CAP_SYS_NICE too, so the
# service keeps realtime scheduling without it.
PYTHON_BIN=$(grep '^ExecStart=' "$UNIT_FILE" | head -1 | cut -d= -f2 | cut -d' ' -f1)
PYTHON_BIN=$(readlink -f "$PYTHON_BIN" 2>/dev/null || true)
SETCAP_BIN=$(which setcap 2>/dev/null || echo /usr/sbin/setcap)
GETCAP_BIN=$(dirname "$SETCAP_BIN")/getcap
_has_file_caps() {
    "$GETCAP_BIN" "$PYTHON_BIN" 2>/dev/null | grep -q .
}
if [ -x "$SETCAP_BIN" ] && [ -x "$GETCAP_BIN" ] && [ -n "$PYTHON_BIN" ] && [ -x "$PYTHON_BIN" ]; then
    if _has_file_caps; then
        info "Removing interpreter file capabilities (${PYTHON_BIN})..."
        "$SETCAP_BIN" -r "$PYTHON_BIN"
        success "Interpreter file capabilities removed - the unit's ambient"
        success "grant covers the service from here on."
    else
        info "No interpreter file capabilities present."
    fi
else
    warn "Could not resolve the service interpreter (${PYTHON_BIN:-unset})."
    warn "If the ambient CAP_SYS_RAWIO grant still fails, remove any file"
    warn "capabilities on the service's python binary (setcap -r <binary>)."
fi

# The pulse generator and the onboard audio cannot share the sound
# hardware; Quality Mode installs already disabled it, make sure that
# stays true for anyone running this script directly.
if grep -q "^${SOUND_MODULE}" /proc/modules; then
    warn "${SOUND_MODULE} is loaded - the pulse generator cannot share"
    warn "the sound hardware.  Attempting to unload it..."
    if modprobe -r "$SOUND_MODULE" 2>/dev/null; then
        success "${SOUND_MODULE} unloaded."
    else
        warn "Could not unload ${SOUND_MODULE} - writing the blacklist."
        echo "blacklist ${SOUND_MODULE}" > /etc/modprobe.d/blacklist-rgb-matrix.conf
        warn "A reboot is needed for the module to go away."
    fi
elif [ ! -f /etc/modprobe.d/blacklist-rgb-matrix.conf ]; then
    # Not loaded now but nothing prevents it loading at the next boot -
    # that would re-break Quality Mode, so pin the installer's usual
    # audio-off behaviour.
    warn "${SOUND_MODULE} is not loaded but not blacklisted - writing the"
    warn "blacklist so Quality Mode survives the next reboot."
    echo "blacklist ${SOUND_MODULE}" > /etc/modprobe.d/blacklist-rgb-matrix.conf
fi

# ============================================================================
# Verify what can be verified here, then restart
# ============================================================================

VERIFY_OK=1

if sudo -u "$SERVICE_USER" test -w "$MEM_DEVICE"; then
    success "Service user '${SERVICE_USER}' can access ${MEM_DEVICE}."
else
    error "Service user '${SERVICE_USER}' still cannot access ${MEM_DEVICE}."
    error "Check the udev rule and group membership, then re-run this script."
    VERIFY_OK=0
fi

if systemctl show "$UNIT_NAME" --property AmbientCapabilities 2>/dev/null \
    | grep -qi "sys_rawio"; then
    success "Service carries the ambient CAP_SYS_RAWIO grant."
else
    error "The service unit did not pick up CAP_SYS_RAWIO."
    error "Check the drop-in in /etc/systemd/system/${UNIT_NAME}.d/."
    VERIFY_OK=0
fi

if [ -n "$PYTHON_BIN" ] && [ -x "$PYTHON_BIN" ] && [ -x "$GETCAP_BIN" ]; then
    if _has_file_caps; then
        error "Interpreter ${PYTHON_BIN} still carries file capabilities -"
        error "they strip the ambient grant at exec.  Re-run this script."
        VERIFY_OK=0
    else
        success "Interpreter file capabilities are gone."
    fi
fi

if [ "$VERIFY_OK" -ne 1 ]; then
    exit 1
fi

if [ "$RESTART_SERVICE" -eq 1 ]; then
    info "Restarting ${UNIT_NAME}..."
    systemctl restart "$UNIT_NAME"
    success "Service restarted - the Quality Mode notice in the web"
    success "interface will disappear if the grant is complete."
else
    success "Grant applied (service start deferred)."
fi

info "If the web interface still shows the Quality Mode notice after a"
info "restart, the kernel denied register access - send us the output of"
info "  journalctl -u ${UNIT_NAME} -n 50 --no-pager"
