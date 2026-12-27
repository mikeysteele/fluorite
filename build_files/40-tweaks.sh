#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./00-common.sh
source "${SCRIPT_DIR}/00-common.sh"

unit_exists() {
    local unit="$1"
    [[ -e "/usr/lib/systemd/system/${unit}" || -e "/etc/systemd/system/${unit}" ]]
}

enable_unit_if_present() {
    local unit="$1"
    if unit_exists "${unit}"; then
        log "Enabling ${unit}"
        systemctl enable "${unit}"
        return 0
    else
        log "Unit ${unit} not present; skipping enable"
        return 1
    fi
}

log "Setting default TuneD profile to balanced-htpc"
mkdir -p /etc/tuned
printf 'balanced-htpc\n' > /etc/tuned/active_profile

for unit in \
    sshd.service \
    bluetooth.service \
    tuned.service \
    htpc-autologin-setup.service \
    htpc-flatpak-setup.service \
    htpc-maintenance-reboot.timer \
    htpc-flatpak-update.timer; do
    enable_unit_if_present "${unit}" || true
done

if enable_unit_if_present "bootc-fetch-apply-updates.timer"; then
    if unit_exists "rpm-ostreed-automatic.timer"; then
        log "Disabling rpm-ostreed-automatic.timer to avoid duplicate update fetchers"
        systemctl disable rpm-ostreed-automatic.timer
    fi
fi

log "Cleaning DNF caches"
dnf5 clean all
