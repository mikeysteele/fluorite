#!/usr/bin/env bash
# Shared logging and kernel version gate helpers for kinote-bigscreen build scripts.

log() {
    printf '[%s] %s\n' "$(date -u +'%Y-%m-%dT%H:%M:%SZ')" "$*"
}

die() {
    printf '[%s] ERROR: %s\n' "$(date -u +'%Y-%m-%dT%H:%M:%SZ')" "$*" >&2
    exit 1
}

assert_kernel_ge_7_3() {
    local kver="${1:-}"
    if [[ ! "${kver}" =~ ^([0-9]+)\.([0-9]+) ]]; then
        printf 'ERROR: Malformed kernel version string: %q (expected Linux >= 7.3)\n' "${kver}" >&2
        return 1
    fi

    local major=$((10#${BASH_REMATCH[1]}))
    local minor=$((10#${BASH_REMATCH[2]}))

    if (( major > 7 || (major == 7 && minor >= 3) )); then
        return 0
    fi

    printf 'ERROR: Kernel version %s is older than required minimum 7.3 (OGC kernel gate)\n' "${kver}" >&2
    return 1
}
