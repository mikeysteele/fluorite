#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./00-common.sh
source "${SCRIPT_DIR}/00-common.sh"

STOCK_KERNEL_PKGS=(
    kernel
    kernel-core
    kernel-modules
    kernel-modules-core
    kernel-modules-extra
    kernel-uki-virt
)

AKMODS_KERNEL_DIR="/tmp/akmods/kernel-rpms"
AKMODS_UBLUE_DIR="/tmp/akmods/rpms/ublue-os"
AKMODS_KMOD_DIRS=(
    /tmp/akmods/rpms/kmods
    /tmp/akmods-extra/rpms/kmods
)

KERNEL_INSTALL_DIR="/usr/lib/kernel/install.d"
SHIM_SCRIPTS=(
    05-rpmostree.install
    50-dracut.install
)
SHIMS_ACTIVE=0

restore_kernel_install_shims() {
    if (( SHIMS_ACTIVE == 0 )); then
        return 0
    fi
    local script
    for script in "${SHIM_SCRIPTS[@]}"; do
        local target="${KERNEL_INSTALL_DIR}/${script}"
        local backup="${target}.bak"
        if [[ -f "${backup}" ]]; then
            mv -f "${backup}" "${target}"
        else
            rm -f "${target}"
        fi
    done
    SHIMS_ACTIVE=0
}
trap restore_kernel_install_shims EXIT

log "Clearing inherited kernel versionlocks from base image"
dnf5 versionlock delete kernel kernel-core kernel-modules kernel-modules-core kernel-modules-extra >/dev/null 2>&1 || true

log "Removing stock kernel packages without cascading dependency removal"
installed_stock=()
for pkg in "${STOCK_KERNEL_PKGS[@]}"; do
    if rpm -q "${pkg}" >/dev/null 2>&1; then
        installed_stock+=("${pkg}")
    fi
done

if (( ${#installed_stock[@]} > 0 )); then
    rpm --erase --nodeps "${installed_stock[@]}"
fi

if [[ -d /usr/lib/modules ]]; then
    log "Clearing leftover stock module directories under /usr/lib/modules"
    rm -rf /usr/lib/modules/*
fi

[[ -d "${AKMODS_KERNEL_DIR}" ]] || die "Missing OGC kernel RPM directory: ${AKMODS_KERNEL_DIR}"

shopt -s nullglob
kernel_rpms=()
for rpm_path in "${AKMODS_KERNEL_DIR}"/kernel-*.rpm; do
    base="$(basename -- "${rpm_path}")"
    case "${base}" in
        *-devel*|*-debug*)
            log "Skipping non-runtime kernel RPM: ${base}"
            continue
            ;;
    esac
    kernel_rpms+=("${rpm_path}")
done
shopt -u nullglob

(( ${#kernel_rpms[@]} > 0 )) || die "No OGC kernel RPMs found in ${AKMODS_KERNEL_DIR}"

install_rpms=("${kernel_rpms[@]}")

if [[ -d "${AKMODS_UBLUE_DIR}" ]]; then
    while IFS= read -r addon_rpm; do
        install_rpms+=("${addon_rpm}")
    done < <(find "${AKMODS_UBLUE_DIR}" -maxdepth 2 -type f -name 'ublue-os-akmods-addons*.rpm' | sort)
fi

if [[ -d "${KERNEL_INSTALL_DIR}" ]]; then
    log "Shimming kernel install.d triggers during OGC kernel installation"
    SHIMS_ACTIVE=1
    for script in "${SHIM_SCRIPTS[@]}"; do
        target="${KERNEL_INSTALL_DIR}/${script}"
        if [[ -e "${target}" ]]; then
            mv -f "${target}" "${target}.bak"
        fi
        printf '%s\n' '#!/bin/sh' 'exit 0' > "${target}"
        chmod +x "${target}"
    done
fi

log "Installing OGC kernel RPMs (${#install_rpms[@]} package(s))"
dnf5 -y install --setopt=install_weak_deps=False "${install_rpms[@]}"

restore_kernel_install_shims

lock_pkgs=()
for pkg in kernel kernel-core kernel-modules kernel-modules-core kernel-modules-extra; do
    if rpm -q "${pkg}" >/dev/null 2>&1; then
        lock_pkgs+=("${pkg}")
    fi
done
if (( ${#lock_pkgs[@]} > 0 )); then
    log "Versionlocking installed OGC kernel packages: ${lock_pkgs[*]}"
    dnf5 versionlock add "${lock_pkgs[@]}"
fi

kmod_rpms=()
for kmod_dir in "${AKMODS_KMOD_DIRS[@]}"; do
    [[ -d "${kmod_dir}" ]] || continue
    while IFS= read -r kmod_rpm; do
        kmod_rpms+=("${kmod_rpm}")
    done < <(find "${kmod_dir}" -maxdepth 3 -type f -name 'kmod-xone*.rpm' | sort)
done

if (( ${#kmod_rpms[@]} > 0 )); then
    log "Installing available controller kmods:"
    for kmod_rpm in "${kmod_rpms[@]}"; do
        log "  - ${kmod_rpm}"
    done
    dnf5 -y install --setopt=install_weak_deps=False "${kmod_rpms[@]}"
else
    log "No optional controller kmods (kmod-xone) found; continuing"
fi

mapfile -t kvers < <(rpm -q --qf '%{VERSION}-%{RELEASE}.%{ARCH}\n' kernel-core)
if (( ${#kvers[@]} != 1 )); then
    die "Expected exactly 1 installed kernel-core package, found ${#kvers[@]}: ${kvers[*]}"
fi

KVER="${kvers[0]}"
log "Verifying installed OGC kernel version: ${KVER}"
assert_kernel_ge_7_3 "${KVER}" || die "OGC kernel version gate failed for ${KVER}"

# Secure Boot readiness checks
MOK_CERT=""
for candidate in \
    /etc/pki/akmods/certs/akmods-ublue.der \
    /etc/pki/akmods/certs/public_key.der; do
    if [[ -f "${candidate}" ]]; then
        MOK_CERT="${candidate}"
        break
    fi
done

if [[ -n "${MOK_CERT}" ]]; then
    log "Found MOK certificate: ${MOK_CERT}"
else
    log "WARNING: No MOK certificate found under /etc/pki/akmods/certs/ (checked akmods-ublue.der, public_key.der)"
fi

VMLINUZ="/usr/lib/modules/${KVER}/vmlinuz"
[[ -f "${VMLINUZ}" ]] || die "Kernel image not found at ${VMLINUZ}"

if command -v sbverify >/dev/null 2>&1; then
    log "Inspecting vmlinuz signatures with sbverify"
    sb_out="$(sbverify --list "${VMLINUZ}" 2>&1)" || die "sbverify failed for ${VMLINUZ}: ${sb_out}"
    printf '%s\n' "${sb_out}"
    if [[ "${sb_out}" == *"No signature table present"* || "${sb_out}" != *"signature 1"* ]]; then
        die "Kernel image ${VMLINUZ} is unsigned (no signature 1 reported by sbverify)"
    fi
elif command -v pesign >/dev/null 2>&1; then
    log "Inspecting vmlinuz signature with pesign"
    pe_out="$(pesign -S -i "${VMLINUZ}" 2>&1)" || die "pesign failed for ${VMLINUZ}: ${pe_out}"
    printf '%s\n' "${pe_out}"
    pe_sig_re="(certificate address is|The signer's common name is)"
    if [[ "${pe_out}" == *"No signatures found"* || ! "${pe_out}" =~ ${pe_sig_re} ]]; then
        die "Kernel image ${VMLINUZ} is unsigned (no signature reported by pesign)"
    fi
else
    log "WARNING: Neither sbverify nor pesign installed; skipping vmlinuz signature inspection"
fi

# Verify installed out-of-tree controller kmods report a signer
installed_kmods=()
while IFS= read -r pkg; do
    [[ -n "${pkg}" ]] && installed_kmods+=("${pkg}")
done < <(rpm -qa 'kmod-xone*' | sort)

if (( ${#installed_kmods[@]} > 0 )) && command -v modinfo >/dev/null 2>&1; then
    for pkg in "${installed_kmods[@]}"; do
        while IFS= read -r ko_path; do
            [[ -f "${ko_path}" ]] || continue
            signer="$(modinfo -F signer "${ko_path}" 2>/dev/null || true)"
            if [[ -z "${signer}" ]]; then
                die "Out-of-tree module ${ko_path} (${pkg}) is unsigned (missing modinfo signer)"
            fi
            log "Verified module signature: ${ko_path} (signer: ${signer})"
        done < <(rpm -ql "${pkg}" | grep -E '\.ko(\.xz|\.zst|\.gz)?$' || true)
    done
fi

log "Running depmod and regenerating initramfs for ${KVER}"
depmod -a "${KVER}"
DRACUT_NO_XATTR=1 dracut --no-hostonly --kver "${KVER}" --reproducible -v --add ostree -f "/usr/lib/modules/${KVER}/initramfs.img"
chmod 0600 "/usr/lib/modules/${KVER}/initramfs.img"

log "OGC kernel setup complete for ${KVER}"
