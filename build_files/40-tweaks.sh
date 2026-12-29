#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./00-common.sh
source "${SCRIPT_DIR}/00-common.sh"

command -v jq >/dev/null 2>&1 || die "jq is required by htpc-maintenance-reboot"

unit_exists() {
    local unit="$1"
    [[ -e "/usr/lib/systemd/system/${unit}" || -e "/etc/systemd/system/${unit}" ]]
}

log "Setting default TuneD profile to balanced-htpc (manual mode)"
mkdir -p /etc/tuned
printf 'balanced-htpc\n' > /etc/tuned/active_profile
printf 'manual\n' > /etc/tuned/profile_mode

for unit in \
    sshd.service \
    bluetooth.service \
    tuned.service \
    htpc-autologin-setup.service \
    htpc-flatpak-setup.service \
    htpc-maintenance-reboot.timer \
    htpc-flatpak-update.timer; do
    if unit_exists "${unit}"; then
        log "Enabling ${unit}"
        systemctl enable "${unit}"
    else
        log "Unit ${unit} not present; skipping enable"
    fi
done

if unit_exists "bootc-fetch-apply-updates.timer"; then
    log "Enabling bootc-fetch-apply-updates.timer"
    systemctl enable bootc-fetch-apply-updates.timer
    if unit_exists "rpm-ostreed-automatic.timer"; then
        log "Disabling rpm-ostreed-automatic.timer to avoid duplicate update fetchers"
        systemctl disable rpm-ostreed-automatic.timer
    fi
else
    log "Unit bootc-fetch-apply-updates.timer not present; skipping enable"
fi

log "Normalizing /usr/lib/os-release for Fluorite branding and bootc-image-builder compatibility"
update_os_release /usr/lib/os-release
if [[ -f /etc/os-release && ! -L /etc/os-release ]]; then
    update_os_release /etc/os-release
fi

log "Cleaning DNF caches"
dnf5 clean all
