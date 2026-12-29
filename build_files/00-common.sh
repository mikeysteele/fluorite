#!/usr/bin/env bash
# Shared logging and kernel version gate helpers for fluorite build scripts.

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

update_os_release() {
    local target="${1:-/usr/lib/os-release}"
    [[ -r "${target}" ]] || die "os-release file not found: ${target}"

    local version_id=""
    local line
    while IFS= read -r line || [[ -n "${line}" ]]; do
        if [[ "${line}" =~ ^VERSION_ID=(.*)$ ]]; then
            version_id="${BASH_REMATCH[1]}"
            version_id="${version_id%\"}"
            version_id="${version_id#\"}"
            version_id="${version_id%\'}"
            version_id="${version_id#\'}"
        fi
    done < "${target}"
    [[ -n "${version_id}" ]] || die "VERSION_ID missing in ${target}"

    local tmp
    tmp="$(mktemp "${target}.XXXXXX")"
    {
        while IFS= read -r line || [[ -n "${line}" ]]; do
            case "${line}" in
                ID=*|ID_LIKE=*|NAME=*|PRETTY_NAME=*|VARIANT=*|VARIANT_ID=*|DEFAULT_HOSTNAME=*)
                    continue
                    ;;
                *)
                    printf '%s\n' "${line}"
                    ;;
            esac
        done < "${target}"
        printf 'NAME="Fluorite"\n'
        printf 'ID=fedora\n'
        printf 'PRETTY_NAME="Fluorite %s"\n' "${version_id}"
        printf 'VARIANT="Fluorite"\n'
        printf 'VARIANT_ID=fluorite\n'
        printf 'DEFAULT_HOSTNAME="fluorite"\n'
    } > "${tmp}"
    chmod 0644 "${tmp}"
    mv -f "${tmp}" "${target}"
}
