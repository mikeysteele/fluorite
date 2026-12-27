#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./00-common.sh
source "${SCRIPT_DIR}/00-common.sh"

KERNEL_EXCLUDE="--exclude=kernel,kernel-core,kernel-modules,kernel-modules-core,kernel-modules-extra,kernel-uki-virt"

PROTECTED_PKGS="systemd,dnf5,sudo,kernel,kernel-core,kernel-modules,kernel-modules-core,kernel-modules-extra,plasma-bigscreen,plasma-bigscreen-wayland,plasma-remotecontrollers,plasma-workspace,kwin-wayland,konsole,openssh-server"

hide_desktop_entries() {
    local apps_dir="${1:?apps_dir is required}"
    shift

    local name file tmp
    for name in "$@"; do
        # Never hide Konsole or traverse outside apps_dir.
        if [[ "${name}" == "org.kde.konsole.desktop" || "${name}" == */* ]]; then
            continue
        fi

        file="${apps_dir}/${name}"
        [[ -f "${file}" ]] || continue

        tmp="$(mktemp "${apps_dir}/.hide.XXXXXX")"
        if awk '
            NR == FNR {
                if ($0 == "[Desktop Entry]") {
                    in_entry = 1
                    has_entry = 1
                    next
                }
                if ($0 ~ /^\[/) {
                    in_entry = 0
                }
                if (in_entry && $0 ~ /^NoDisplay=/) {
                    has_nodisplay = 1
                }
                next
            }
            FNR == 1 {
                in_entry = 0
            }
            {
                if ($0 == "[Desktop Entry]") {
                    print
                    in_entry = 1
                    seen_nodisplay = 0
                    if (has_entry && !has_nodisplay) {
                        print "NoDisplay=true"
                    }
                    next
                }
                if ($0 ~ /^\[/) {
                    in_entry = 0
                }
                if (in_entry && $0 ~ /^NoDisplay=/) {
                    if (!seen_nodisplay) {
                        print "NoDisplay=true"
                        seen_nodisplay = 1
                    }
                    next
                }
                print
            }
        ' "${file}" "${file}" > "${tmp}"; then
            if cmp -s "${file}" "${tmp}"; then
                rm -f "${tmp}"
            else
                chmod --reference="${file}" "${tmp}"
                mv "${tmp}" "${file}"
            fi
        else
            rm -f "${tmp}"
            return 1
        fi
    done
}

if [[ "${BIGSCREEN_LIB_ONLY:-0}" != "1" ]]; then
    REQUIRED_PKGS=(
        plasma-bigscreen
        plasma-bigscreen-wayland
        konsole
        openssh-server
        v4l-utils
        tuned
    )

    log "Installing Plasma Bigscreen Wayland and core HTPC packages"
    dnf5 -y install "${KERNEL_EXCLUDE}" --setopt=install_weak_deps=False "${REQUIRED_PKGS[@]}"

    # Not packaged in every Fedora release; Bigscreen still works without them.
    OPTIONAL_PKGS=(
        plasma-remotecontrollers
        game-devices-udev
    )

    log "Installing optional input packages if available: ${OPTIONAL_PKGS[*]}"
    dnf5 -y install "${KERNEL_EXCLUDE}" --skip-unavailable --setopt=install_weak_deps=False "${OPTIONAL_PKGS[@]}"

    PRUNE_PKGS=(
        dolphin
        kate
        kwrite
        gwenview
        okular
        ark
        spectacle
        kcalc
        kcharselect
        kfind
        krfb
        krdc
        kwalletmanager5
        skanpage
        plasma-discover
        plasma-discover-notifier
        plasma-discover-flatpak
        elisa-player
        dragon
        firefox
        khelpcenter
        kinfocenter
        kjournald
        kde-connect
        filelight
        kmouth
        kamoso
        neochat
        tokodon
        kmail
        kontact
        korganizer
        kaddressbook
        akregator
    )

    log "Pruning unneeded desktop KDE applications"
    for pkg in "${PRUNE_PKGS[@]}"; do
        if ! rpm -q "${pkg}" >/dev/null 2>&1; then
            continue
        fi

        dry_out="$(dnf5 remove --assumeno --no-autoremove --setopt=protected_packages="${PROTECTED_PKGS}" "${pkg}" 2>&1 || true)"
        if grep -Eq '^[[:space:]]*(plasma-bigscreen|kwin|plasma-workspace)[^[:space:]]*[[:space:]]+(x86_64|noarch|i686|src)[[:space:]]' <<< "${dry_out}"; then
            log "Keeping ${pkg}: removal would touch plasma-bigscreen/kwin/plasma-workspace"
            continue
        fi

        log "Removing desktop package: ${pkg}"
        dnf5 -y remove --no-autoremove --setopt=protected_packages="${PROTECTED_PKGS}" "${pkg}" \
            || log "Keeping ${pkg}: protected by installed dependencies"
    done

    HIDE_DESKTOP_FILES=(
        org.kde.discover.desktop
        org.kde.khelpcenter.desktop
        org.kde.kinfocenter.desktop
        org.kde.dolphin.desktop
        org.kde.kwalletmanager5.desktop
        nvtop.desktop
        htop.desktop
    )

    log "Hiding surviving desktop launcher entries"
    hide_desktop_entries /usr/share/applications "${HIDE_DESKTOP_FILES[@]}"

    SESSION_FILE="/usr/share/wayland-sessions/plasma-bigscreen-wayland.desktop"
    [[ -f "${SESSION_FILE}" ]] || die "Missing Wayland session file: ${SESSION_FILE}"

    log "Verifying required packages remain installed"
    rpm -q plasma-bigscreen plasma-bigscreen-wayland konsole openssh-server

    log "Plasma Bigscreen setup and launcher hygiene complete"
fi
