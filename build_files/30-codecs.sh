#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./00-common.sh
source "${SCRIPT_DIR}/00-common.sh"

KERNEL_EXCLUDE="--exclude=kernel,kernel-core,kernel-modules,kernel-modules-core,kernel-modules-extra,kernel-uki-virt"

dnf5 repolist --enabled | grep -q fedora-multimedia \
    || die "Expected fedora-multimedia (Negativo17) repo to be enabled in base image"

CORE_MEDIA_PKGS=(
    ffmpeg
    ffmpeg-libs
    mesa-va-drivers
    libva-utils
)

missing_core=()
for pkg in "${CORE_MEDIA_PKGS[@]}"; do
    if ! rpm -q "${pkg}" >/dev/null 2>&1; then
        missing_core+=("${pkg}")
    fi
done

if (( ${#missing_core[@]} > 0 )); then
    log "Installing missing core non-free multimedia packages: ${missing_core[*]}"
    dnf5 -y install "${KERNEL_EXCLUDE}" --allowerasing "${missing_core[@]}"
else
    log "Core non-free multimedia packages already installed (${CORE_MEDIA_PKGS[*]})"
fi

CODEC_PKGS=(
    gstreamer1-plugins-ugly
    gstreamer1-plugins-bad
    gstreamer1-libav
)

log "Installing required GStreamer multimedia codec packages"
dnf5 -y install "${KERNEL_EXCLUDE}" --allowerasing "${CODEC_PKGS[@]}"

OPTIONAL_CODEC_PKGS=(
    gstreamer1-vaapi
    mesa-vdpau-drivers
)

log "Installing optional multimedia codec packages if available"
dnf5 -y install "${KERNEL_EXCLUDE}" --skip-unavailable "${OPTIONAL_CODEC_PKGS[@]}"

log "Verifying full ffmpeg and AMD VA-API multimedia stack"
if rpm -q ffmpeg-free >/dev/null 2>&1; then
    die "Conflicting ffmpeg-free is installed instead of full ffmpeg"
fi
rpm -q mesa-va-drivers ffmpeg ffmpeg-libs

log "Non-free AMD codec setup complete"
