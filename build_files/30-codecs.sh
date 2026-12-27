#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./00-common.sh
source "${SCRIPT_DIR}/00-common.sh"

KERNEL_EXCLUDE="--exclude=kernel,kernel-core,kernel-modules,kernel-modules-core,kernel-modules-extra,kernel-uki-virt"

FEDORA_VER="$(rpm -E %fedora)"
[[ "${FEDORA_VER}" =~ ^[0-9]+$ ]] || die "Failed to detect Fedora release version (got: ${FEDORA_VER})"

rpmfusion_rpms=()
if ! rpm -q rpmfusion-free-release >/dev/null 2>&1; then
    rpmfusion_rpms+=("https://mirrors.rpmfusion.org/free/fedora/rpmfusion-free-release-${FEDORA_VER}.noarch.rpm")
fi
if ! rpm -q rpmfusion-nonfree-release >/dev/null 2>&1; then
    rpmfusion_rpms+=("https://mirrors.rpmfusion.org/nonfree/fedora/rpmfusion-nonfree-release-${FEDORA_VER}.noarch.rpm")
fi

if (( ${#rpmfusion_rpms[@]} > 0 )); then
    log "Enabling RPM Fusion Free and Nonfree repositories for Fedora ${FEDORA_VER}"
    dnf5 -y install "${KERNEL_EXCLUDE}" "${rpmfusion_rpms[@]}"
else
    log "RPM Fusion Free and Nonfree release packages already installed"
fi

swap_or_install() {
    local from_pkg="$1"
    local to_pkg="$2"

    if rpm -q "${to_pkg}" >/dev/null 2>&1; then
        log "${to_pkg} already installed; skipping swap from ${from_pkg}"
        return 0
    fi

    if rpm -q "${from_pkg}" >/dev/null 2>&1; then
        log "Swapping ${from_pkg} -> ${to_pkg}"
        dnf5 -y swap "${KERNEL_EXCLUDE}" --allowerasing "${from_pkg}" "${to_pkg}"
    else
        log "Installing ${to_pkg} (${from_pkg} not installed)"
        dnf5 -y install "${KERNEL_EXCLUDE}" --allowerasing "${to_pkg}"
    fi
}

swap_or_install mesa-va-drivers mesa-va-drivers-freeworld
swap_or_install ffmpeg-free ffmpeg

if rpm -q mesa-vdpau-drivers-freeworld >/dev/null 2>&1; then
    log "mesa-vdpau-drivers-freeworld already installed; skipping optional swap"
elif rpm -q mesa-vdpau-drivers >/dev/null 2>&1; then
    log "Attempting optional swap: mesa-vdpau-drivers -> mesa-vdpau-drivers-freeworld"
    dnf5 -y swap "${KERNEL_EXCLUDE}" --allowerasing --skip-unavailable mesa-vdpau-drivers mesa-vdpau-drivers-freeworld \
        || log "Optional package mesa-vdpau-drivers-freeworld unavailable or swap skipped; keeping existing state"
else
    log "Attempting optional install: mesa-vdpau-drivers-freeworld"
    dnf5 -y install "${KERNEL_EXCLUDE}" --skip-unavailable mesa-vdpau-drivers-freeworld \
        || log "Optional package mesa-vdpau-drivers-freeworld unavailable; continuing"
fi

CODEC_PKGS=(
    gstreamer1-plugins-ugly
    gstreamer1-plugins-bad-freeworld
    gstreamer1-plugin-libav
)

log "Installing required multimedia codec packages"
dnf5 -y install "${KERNEL_EXCLUDE}" "${CODEC_PKGS[@]}"

OPTIONAL_CODEC_PKGS=(
    gstreamer1-vaapi
)

log "Installing optional multimedia codec packages if available"
dnf5 -y install "${KERNEL_EXCLUDE}" --skip-unavailable "${OPTIONAL_CODEC_PKGS[@]}" \
    || log "Optional codec package(s) unavailable (${OPTIONAL_CODEC_PKGS[*]}); continuing"

log "Verifying freeworld VA-API drivers and ffmpeg"
rpm -q mesa-va-drivers-freeworld ffmpeg

log "Non-free AMD codec setup complete"
