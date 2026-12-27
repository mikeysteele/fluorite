# Kinoite Bigscreen HTPC Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a reproducible, signed Fedora 45 Kinoite `bootc` OCI image repository tailored for an AMD Kaveri HTPC running KDE Plasma Bigscreen with Linux ≥ 7.3 OGC kernel, full non-free AMD/software codecs, Bazzite HTPC performance tweaks, autologin, bundled media Flatpaks, Secure Boot MOK support, and scheduled maintenance window updates.

**Architecture:** A multi-stage `Containerfile` starts from `ghcr.io/ublue-os/kinoite-main:45`, copies the Open Gaming Collective (`ogc`) Linux ≥ 7.3 kernel, MOK cert, and matching controller kmods from `ghcr.io/ublue-os/akmods:ogc-45` (and `akmods-extra:ogc-45`), layers static configs from `system_files/`, and executes modular numbered scripts under `build_files/` before validating with `bootc container lint`. All runtime scripts (`htpc-autologin-setup`, `htpc-flatpak-setup`, `htpc-maintenance-reboot`, `htpc-enroll-mok`) and build helpers (`assert_kernel_ge_7_3`, `hide_desktop_entries`, `50-signing.sh`) support dependency-injected paths/binaries via environment variables so they are thoroughly unit-tested offline using Python's stdlib `unittest` prior to OCI image builds.

**Architecture Diagram:**

```mermaid
graph TD
    subgraph "Upstream OCI Layers"
        KINOITE["ghcr.io/ublue-os/kinoite-main:45"]
        AKMODS["ghcr.io/ublue-os/akmods:ogc-45"]
        AKMODS_EX["ghcr.io/ublue-os/akmods-extra:ogc-45"]
    end

    subgraph "Containerfile Build Pipeline"
        SF["system_files/ overlay"]
        B10["build_files/10-kernel.sh (OGC >= 7.3 + dracut + MOK)"]
        B20["build_files/20-bigscreen.sh (Bigscreen + KDE pruning)"]
        B30["build_files/30-codecs.sh (AMD VA-API/VDPAU + ffmpeg)"]
        B40["build_files/40-tweaks.sh (TuneD/ZRAM/sysctl/timers)"]
        B50["build_files/50-signing.sh (policy.json + cosign.pub)"]
        LINT["bootc container lint"]
    end

    subgraph "Runtime HTPC Appliance"
        AUTO["htpc-autologin-setup -> SDDM Bigscreen"]
        FP["htpc-flatpak-setup -> VacuumTube/Kodi/Jellyfin"]
        UPD["bootc stage-only -> 04:00 AM maintenance reboot"]
    end

    KINOITE --> B10
    AKMODS --> B10
    AKMODS_EX --> B10
    SF --> B10
    B10 --> B20 --> B30 --> B40 --> B50 --> LINT
    LINT --> AUTO
    LINT --> FP
    LINT --> UPD
```

**Tech Stack:** Fedora 45 Atomic (`bootc` / `rpm-ostree`), Universal Blue (`kinoite-main:45`, `akmods:ogc-45`), Podman / `Containerfile`, Bash, systemd, SDDM, Flatpak (Flathub), `cosign`, GitHub Actions, `bootc-image-builder`, Python 3 `unittest` (host-side test suite).

**Spec:** [2026-12-27-kinoite-bigscreen-design.md](file:///home/michael/gits/kinote-bigscreen/docs/superpowers/specs/2026-12-27-kinoite-bigscreen-design.md)

## Global Constraints

- Base image MUST be `ghcr.io/ublue-os/kinoite-main:45` (`x86_64`, single AMD/Mesa variant — no NVIDIA).
- Kernel MUST be Bazzite's Open Gaming Collective (`ogc`) kernel from `ghcr.io/ublue-os/akmods:ogc-45` at Linux **`>= 7.3`**; builds with kernel `< 7.3` MUST fail fast with no silent fallback to non-OGC kernels.
- AMD Kaveri (GFX7/CIK) kernel args MUST be shipped via `/usr/lib/bootc/kargs.d/10-amd-kaveri.toml` (`radeon.cik_support=0`, `amdgpu.cik_support=1`, `amdgpu.dc=1`).
- Secure Boot MUST remain usable via Universal Blue's signed OGC kernel/akmods MOK certificate (`mokutil --import` helper + README steps).
- Plasma Bigscreen Wayland (`plasma-bigscreen`, `plasma-bigscreen-wayland`, `plasma-remotecontrollers`) MUST be the default and autologin session (`Session=plasma-bigscreen-wayland`, `Relogin=false`).
- Unneeded desktop KDE apps MUST be removed (and any RPM-pinned desktop `.desktop` entries hidden via `NoDisplay=true`), while keeping `konsole` and `openssh-server` (`sshd.service` enabled with Fedora default auth).
- HDMI-CEC tools/configs and Bazzite's gaming stack (Steam, Lutris, Heroic, Gamescope, Waydroid, Sunshine, Decky, `hhd`, Brew) MUST NOT be included.
- Flathub MUST be configured and `rocks.shy.VacuumTube`, `tv.kodi.Kodi`, and `org.jellyfin.JellyfinDesktop` installed automatically on first boot.
- Automatic OS updates MUST stage in the background without mid-playback reboots and apply via a scheduled maintenance reboot window (default 04:00 AM daily, rebooting only if a deployment is staged), plus weekly Flatpak updates.
- Public GHCR images MUST be signed via static `cosign` keypair (`cosign.pub` + `SIGNING_SECRET`) with host verification wired via `/etc/containers/policy.json` and `/etc/containers/registries.d/`.
- All host unit tests MUST run cleanly with zero external dependencies via `python3 -m unittest discover -s tests -v`, and all shell scripts MUST pass `bash -n`.

## Review Focus

1. **Kernel version comparison edge cases:** `7.10.0-ogc1.fc45.x86_64` must pass `>= 7.3` (lexicographical compare would fail), while `7.2.99-ogc1.fc45.x86_64`, `6.19.10`, empty strings, and non-numeric strings must fail fast. *(Pinned in Task 1: `tests/test_kernel_gate.py`)*
2. **Pre-existing SDDM autologin config or absent regular users:** `htpc-autologin-setup` must never overwrite an admin's existing `/etc/sddm.conf.d/10-autologin.conf`, must ignore system users (`UID < 1000`) and `nobody` (`UID 65534`), and must exit 0 cleanly without writing a broken config when no regular user exists yet. *(Pinned in Task 3: `tests/test_autologin.py`)*
3. **Offline or partial-failure first boot for Flatpaks:** If Flathub is unreachable or any of the three Flatpak installs fails, `htpc-flatpak-setup` must NOT write the completion stamp file so the next boot retries cleanly, while a completed stamp short-circuits immediately. *(Pinned in Task 4: `tests/test_flatpak_setup.py`)*
4. **Spurious reboot on maintenance window check:** `htpc-maintenance-reboot` must call `systemctl reboot` ONLY when `bootc status --format=json` (or `rpm-ostree status --json` fallback) confirms a staged deployment exists; null staged deployment or malformed JSON must exit 0 without rebooting. *(Pinned in Task 5: `tests/test_maintenance_reboot.py`)*
5. **Clobbering upstream `/etc/containers/policy.json` or breaking unsigned local dev builds:** `50-signing.sh` must merge the custom repo's `sigstoreSigned` rule into existing `policy.json` without dropping upstream Fedora/Universal Blue trust entries, and must fail fast when `REQUIRE_SIGNING_KEY=1` with a missing/placeholder `cosign.pub` while skipping policy injection cleanly during unsigned local dev builds (`REQUIRE_SIGNING_KEY=0`). *(Pinned in Task 6: `tests/test_signing_and_configs.py`)*

---

### Task 1: Kernel Version Gate, OGC Kernel Swap & Secure Boot Helpers

**Files:**
- Create: `build_files/00-common.sh`
- Create: `build_files/10-kernel.sh`
- Create: `system_files/usr/lib/bootc/kargs.d/10-amd-kaveri.toml`
- Create: `system_files/usr/libexec/htpc-enroll-mok`
- Test: `tests/test_kernel_gate.py`

**Interfaces:**
- Consumes: Multi-stage copies `/tmp/akmods/kernel-rpms`, `/tmp/akmods/rpms`, and optional `/tmp/akmods-extra/rpms` (provided by `Containerfile` in Task 6).
- Produces:
  - `build_files/00-common.sh`: `log()`, `die()`, `assert_kernel_ge_7_3 <kver>` (returns 0 iff `<kver>` parses to major.minor `>= 7.3`, else non-zero with diagnostic to stderr).
  - `build_files/10-kernel.sh`: executable bash script removing stock kernel, installing OGC kernel + `ublue-os-akmods-addons` + available controller kmods (`xone`, `xpadneo`), calling `assert_kernel_ge_7_3`, verifying kernel/kmod signatures, and running `dracut` to write `/usr/lib/modules/<kver>/initramfs.img`.
  - `system_files/usr/lib/bootc/kargs.d/10-amd-kaveri.toml`: TOML `kargs = ["radeon.cik_support=0", "amdgpu.cik_support=1", "amdgpu.dc=1"]`.
  - `system_files/usr/libexec/htpc-enroll-mok`: executable bash helper accepting env overrides `MOK_CERT_PATH` (default auto-detecting `/etc/pki/akmods/certs/akmods-ublue.der` then `/etc/pki/akmods/certs/public_key.der`) and `MOKUTIL_BIN` (default `mokutil`).

- [ ] **Step 1: Write failing tests in `tests/test_kernel_gate.py`**

```python
import pathlib
import subprocess
import tempfile
import tomllib
import unittest

REPO = pathlib.Path(__file__).resolve().parent.parent


class TestKernelGateAndKaveri(unittest.TestCase):
    def _run_gate(self, version: str) -> subprocess.CompletedProcess:
        cmd = f'source "{REPO / "build_files/00-common.sh"}" && assert_kernel_ge_7_3 "{version}"'
        return subprocess.run(["bash", "-c", cmd], capture_output=True, text=True)

    def test_accepts_7_3_and_newer(self):
        for ver in ("7.3.0", "7.3.4-ogc9.1.fc45.x86_64", "7.10.0-ogc1.fc45.x86_64", "8.0.1-ogc1.fc45.x86_64"):
            with self.subTest(ver=ver):
                res = self._run_gate(ver)
                self.assertEqual(res.returncode, 0, res.stderr)

    def test_rejects_below_7_3_and_malformed(self):
        for ver in ("7.2.99-ogc1.fc45.x86_64", "7.0.9-ogc3.2.fc45.x86_64", "6.19.10-200.fc44.x86_64", "", "not-a-version"):
            with self.subTest(ver=ver):
                res = self._run_gate(ver)
                self.assertNotEqual(res.returncode, 0, f"expected failure for {ver!r}")

    def test_kaveri_kargs_toml_contains_required_flags(self):
        data = tomllib.loads((REPO / "system_files/usr/lib/bootc/kargs.d/10-amd-kaveri.toml").read_text())
        self.assertEqual(
            data["kargs"],
            ["radeon.cik_support=0", "amdgpu.cik_support=1", "amdgpu.dc=1"],
        )

    def test_enroll_mok_invokes_mokutil_with_cert(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = pathlib.Path(tmp)
            cert = tmp_path / "akmods-ublue.der"
            cert.write_bytes(b"DER-CERT")
            log_file = tmp_path / "mokutil.log"
            fake_mokutil = tmp_path / "mokutil"
            fake_mokutil.write_text(f'#!/usr/bin/env bash\necho "$@" >> "{log_file}"\n')
            fake_mokutil.chmod(0o755)
            res = subprocess.run(
                [str(REPO / "system_files/usr/libexec/htpc-enroll-mok")],
                env={"MOK_CERT_PATH": str(cert), "MOKUTIL_BIN": str(fake_mokutil), "PATH": "/usr/bin:/bin"},
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            lines = log_file.read_text().splitlines()
            self.assertEqual(lines, ["--timeout -1", f"--import {cert}"])

    def test_scripts_pass_bash_syntax_check(self):
        for rel in ("build_files/00-common.sh", "build_files/10-kernel.sh", "system_files/usr/libexec/htpc-enroll-mok"):
            res = subprocess.run(["bash", "-n", str(REPO / rel)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, f"{rel}: {res.stderr}")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m unittest tests.test_kernel_gate -v`
Expected: FAIL (missing `build_files/00-common.sh`, `10-amd-kaveri.toml`, `htpc-enroll-mok`, `10-kernel.sh`).

- [ ] **Step 3: Implement `build_files/00-common.sh`, `build_files/10-kernel.sh`, `10-amd-kaveri.toml`, and `htpc-enroll-mok`**

- `build_files/00-common.sh`: define `log()`, `die()`, and `assert_kernel_ge_7_3()` validating `^([0-9]+)\.([0-9]+)` and comparing `major > 7 || (major == 7 && minor >= 3)` (using pure integer arithmetic so `7.10` > `7.3` works reliably regardless of locale).
- `build_files/10-kernel.sh` (`chmod +x`, `set -euo pipefail`):
  - Source `00-common.sh`.
  - Remove stock `kernel`, `kernel-core`, `kernel-modules`, `kernel-modules-core`, `kernel-modules-extra`, `kernel-uki-virt` via `dnf5 -y remove` (or `rpm --erase --nodeps` for stock kernel packages as in `ublue-os/bazzite` so `kernel-core` removal doesn't cascade-remove `dracut`/firmware) and clear `/usr/lib/modules/*` for removed stock kernels.
  - Install OGC kernel RPMs from `/tmp/akmods/kernel-rpms/` (matching `kernel-*.rpm` excluding `*-devel*` and `*-debug*` unless required) and `ublue-os-akmods-addons` from `/tmp/akmods/rpms/ublue-os/` if present.
  - Install available controller kmods (`kmod-xone*.rpm`, `kmod-xpadneo*.rpm`) from `/tmp/akmods/rpms/kmods/` and `/tmp/akmods-extra/rpms/kmods/` if present (non-fatal if an optional kmod isn't published for `ogc-45`, but log clearly what was installed).
  - Detect installed `KVER` from `rpm -q --qf '%{VERSION}-%{RELEASE}.%{ARCH}\n' kernel-core` (single kernel assertion) and call `assert_kernel_ge_7_3 "${KVER}"`.
  - Verify Secure Boot readiness: confirm MOK cert exists under `/etc/pki/akmods/certs/` (log warning or fail if missing), check `vmlinuz` signature if `sbverify` or `pesign` is installed, and verify installed out-of-tree kmods report a signer via `modinfo -F signer`.
  - Run `depmod -a "${KVER}"` and regenerate initramfs: `dracut --no-hostonly --kver "${KVER}" --reproducible -v --add ostree -f "/usr/lib/modules/${KVER}/initramfs.img"` and `chmod 0600 "/usr/lib/modules/${KVER}/initramfs.img"`.
- `system_files/usr/lib/bootc/kargs.d/10-amd-kaveri.toml`: exact TOML `kargs = ["radeon.cik_support=0", "amdgpu.cik_support=1", "amdgpu.dc=1"]`.
- `system_files/usr/libexec/htpc-enroll-mok` (`chmod +x`, `set -euo pipefail`): resolve cert from `${MOK_CERT_PATH:-}` or fallback search `/etc/pki/akmods/certs/akmods-ublue.der` then `/etc/pki/akmods/certs/public_key.der`, exit non-zero with clear error if not found, then run `"${MOKUTIL_BIN:-mokutil}" --timeout -1` and `"${MOKUTIL_BIN:-mokutil}" --import "${CERT}"`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -m unittest tests.test_kernel_gate -v`
Expected: PASS (all 5 test methods OK).

- [ ] **Step 5: Commit**

```bash
git add build_files/00-common.sh build_files/10-kernel.sh system_files/usr/lib/bootc/kargs.d/10-amd-kaveri.toml system_files/usr/libexec/htpc-enroll-mok tests/test_kernel_gate.py
git commit -m "feat: add OGC >= 7.3 kernel swap, Kaveri kargs, and MOK helper"
```

---

### Task 2: Plasma Bigscreen, KDE Pruning, Codecs & Launcher Hygiene

**Files:**
- Create: `build_files/20-bigscreen.sh`
- Create: `build_files/30-codecs.sh`
- Test: `tests/test_desktop_hygiene.py`

**Interfaces:**
- Consumes: `build_files/00-common.sh` (`log`, `die`).
- Produces:
  - `build_files/20-bigscreen.sh`: sourceable when `BIGSCREEN_LIB_ONLY=1` exposing `hide_desktop_entries <apps_dir> <desktop_basename...>` (idempotently sets `NoDisplay=true` under `[Desktop Entry]` on each existing `.desktop` file in `<apps_dir>`, never touching `org.kde.konsole.desktop` or unlisted entries). When executed directly, installs `plasma-bigscreen`, `plasma-bigscreen-wayland`, `plasma-remotecontrollers`, `konsole`, `openssh-server`, `v4l-utils`, `tuned`, `game-devices-udev` (skipping unavailable optional packages safely), removes unneeded desktop KDE apps one-by-one only when removal does not touch `plasma-bigscreen*`/`kwin*`/`plasma-workspace*`, hides any remaining unwanted `.desktop` files, and asserts `/usr/share/wayland-sessions/plasma-bigscreen-wayland.desktop` exists.
  - `build_files/30-codecs.sh`: enables RPM Fusion Free & Nonfree for Fedora 45 if not already installed, swaps/installs `mesa-va-drivers-freeworld`, `mesa-vdpau-drivers-freeworld`, `ffmpeg` (swapping `ffmpeg-free`), `libavcodec-freeworld`, `gstreamer1-plugins-ugly`, `gstreamer1-plugins-bad-freeworld`, `gstreamer1-plugin-libav`, and `gstreamer1-vaapi`.

- [ ] **Step 1: Write failing tests in `tests/test_desktop_hygiene.py`**

```python
import pathlib
import subprocess
import tempfile
import unittest

REPO = pathlib.Path(__file__).resolve().parent.parent


class TestDesktopHygieneAndCodecs(unittest.TestCase):
    def _run_hide(self, apps_dir: pathlib.Path, *names: str) -> subprocess.CompletedProcess:
        quoted = " ".join(f'"{n}"' for n in names)
        cmd = f'BIGSCREEN_LIB_ONLY=1 source "{REPO / "build_files/20-bigscreen.sh"}" && hide_desktop_entries "{apps_dir}" {quoted}'
        return subprocess.run(["bash", "-c", cmd], capture_output=True, text=True)

    def test_hides_desktop_entries_and_updates_existing_nodisplay_false(self):
        with tempfile.TemporaryDirectory() as tmp:
            apps = pathlib.Path(tmp)
            (apps / "org.kde.dolphin.desktop").write_text("[Desktop Entry]\nName=Dolphin\nExec=dolphin\n")
            (apps / "org.kde.discover.desktop").write_text("[Desktop Entry]\nName=Discover\nNoDisplay=false\n")
            (apps / "org.kde.konsole.desktop").write_text("[Desktop Entry]\nName=Konsole\nExec=konsole\n")

            res = self._run_hide(apps, "org.kde.dolphin.desktop", "org.kde.discover.desktop", "missing.desktop")
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn("NoDisplay=true", (apps / "org.kde.dolphin.desktop").read_text())
            discover = (apps / "org.kde.discover.desktop").read_text()
            self.assertIn("NoDisplay=true", discover)
            self.assertNotIn("NoDisplay=false", discover)
            self.assertNotIn("NoDisplay=true", (apps / "org.kde.konsole.desktop").read_text())

            # Idempotent second run does not duplicate NoDisplay=true
            res2 = self._run_hide(apps, "org.kde.dolphin.desktop")
            self.assertEqual(res2.returncode, 0, res2.stderr)
            self.assertEqual((apps / "org.kde.dolphin.desktop").read_text().count("NoDisplay=true"), 1)

    def test_scripts_pass_bash_syntax_and_no_gaming_or_cec_bloat(self):
        for rel in ("build_files/20-bigscreen.sh", "build_files/30-codecs.sh"):
            path = REPO / rel
            res = subprocess.run(["bash", "-n", str(path)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, f"{rel}: {res.stderr}")
            text = path.read_text()
            for forbidden in ("steam", "lutris", "gamescope", "libcec", "cec-utils"):
                self.assertNotIn(forbidden, text.lower(), f"{rel} should not install {forbidden}")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m unittest tests.test_desktop_hygiene -v`
Expected: FAIL (missing `build_files/20-bigscreen.sh` and `build_files/30-codecs.sh`).

- [ ] **Step 3: Implement `build_files/20-bigscreen.sh` and `build_files/30-codecs.sh`**

- `build_files/20-bigscreen.sh` (`chmod +x`, `set -euo pipefail`):
  - Implement `hide_desktop_entries()` operating cleanly on `[Desktop Entry]` (replacing `NoDisplay=.*` if present, or inserting `NoDisplay=true` right after `[Desktop Entry]`), guarding execution of main body with `if [[ "${BIGSCREEN_LIB_ONLY:-0}" != "1" ]]; then ... fi`.
  - In main body:
    - Install `plasma-bigscreen`, `plasma-bigscreen-wayland`, `plasma-remotecontrollers`, `konsole`, `openssh-server`, `v4l-utils`, `tuned`; attempt `game-devices-udev` with `--skip-unavailable`.
    - Prune desktop KDE apps from a curated array (`dolphin`, `kate`, `kwrite`, `gwenview`, `okular`, `ark`, `spectacle`, `kcalc`, `kcharselect`, `kfind`, `krfb`, `krdc`, `kwalletmanager5`, `skanpage`, `plasma-discover`, `plasma-discover-notifier`, `plasma-discover-flatpak`, `elisa-player`, `dragon`, `firefox`, `khelpcenter`, `kinfocenter`, `kjournald`, `kde-connect`, `filelight`, `kmouth`, `kamoso`, `neochat`, `tokodon`, `kmail`, `kontact`, `korganizer`, `kaddressbook`, `akregator`). For each installed package, check with `dnf5 -y remove --setopt=protected_packages=plasma-bigscreen,plasma-bigscreen-wayland,konsole,openssh-server "$pkg"` (non-fatal if pinned by a protected package) so `plasma-bigscreen` and `konsole` are strictly protected against cascade removal.
    - Call `hide_desktop_entries /usr/share/applications` on desktop `.desktop` names for any apps that survived due to hard RPM dependencies (e.g., `org.kde.discover.desktop`, `org.kde.khelpcenter.desktop`, `org.kde.kinfocenter.desktop`, `org.kde.dolphin.desktop`, `org.kde.kwalletmanager5.desktop`, `nvtop.desktop`, `htop.desktop`).
    - Assert `/usr/share/wayland-sessions/plasma-bigscreen-wayland.desktop` exists and `rpm -q plasma-bigscreen plasma-bigscreen-wayland konsole openssh-server` succeeds.
- `build_files/30-codecs.sh` (`chmod +x`, `set -euo pipefail`):
  - Source `00-common.sh`.
  - Detect Fedora version via `rpm -E %fedora`.
  - Install `rpmfusion-free-release` and `rpmfusion-nonfree-release` RPMs if not already installed.
  - Swap `mesa-va-drivers` -> `mesa-va-drivers-freeworld` and `mesa-vdpau-drivers` -> `mesa-vdpau-drivers-freeworld` (if not already swapped by `kinoite-main:45`), swap `ffmpeg-free` -> `ffmpeg` (`--allowerasing`), and install `libavcodec-freeworld`, `gstreamer1-plugins-ugly`, `gstreamer1-plugins-bad-freeworld`, `gstreamer1-plugin-libav`, `gstreamer1-vaapi`.
  - Assert `rpm -q mesa-va-drivers-freeworld ffmpeg` succeeds.

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -m unittest tests.test_desktop_hygiene -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add build_files/20-bigscreen.sh build_files/30-codecs.sh tests/test_desktop_hygiene.py
git commit -m "feat: add Plasma Bigscreen setup, KDE pruning, and non-free AMD codecs"
```

---

### Task 3: Appliance Autologin & SDDM Configuration

**Files:**
- Create: `system_files/usr/lib/sddm/sddm.conf.d/10-bigscreen.conf`
- Create: `system_files/usr/libexec/htpc-autologin-setup`
- Create: `system_files/usr/lib/systemd/system/htpc-autologin-setup.service`
- Test: `tests/test_autologin.py`

**Interfaces:**
- Consumes: `/usr/share/wayland-sessions/plasma-bigscreen-wayland.desktop` (verified by Task 2).
- Produces:
  - `system_files/usr/lib/sddm/sddm.conf.d/10-bigscreen.conf`: SDDM default session config (`Session=plasma-bigscreen-wayland`).
  - `system_files/usr/libexec/htpc-autologin-setup`: executable bash script supporting env vars `PASSWD_FILE` (default `/etc/passwd`) and `SDDM_AUTOLOGIN_CONF` (default `/etc/sddm.conf.d/10-autologin.conf`).
  - `system_files/usr/lib/systemd/system/htpc-autologin-setup.service`: `Type=oneshot`, `Before=display-manager.service`, `WantedBy=graphical.target`.

- [ ] **Step 1: Write failing tests in `tests/test_autologin.py`**

```python
import configparser
import pathlib
import subprocess
import tempfile
import unittest

REPO = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = REPO / "system_files/usr/libexec/htpc-autologin-setup"


class TestAutologinSetup(unittest.TestCase):
    def _run(self, passwd_content: str, existing_conf: str | None = None):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = pathlib.Path(tmp)
            passwd = tmp_path / "passwd"
            passwd.write_text(passwd_content)
            conf = tmp_path / "sddm.conf.d/10-autologin.conf"
            if existing_conf is not None:
                conf.parent.mkdir(parents=True, exist_ok=True)
                conf.write_text(existing_conf)
            res = subprocess.run(
                [str(SCRIPT)],
                env={"PASSWD_FILE": str(passwd), "SDDM_AUTOLOGIN_CONF": str(conf), "PATH": "/usr/bin:/bin"},
                capture_output=True,
                text=True,
            )
            return res, conf.read_text() if conf.exists() else None

    def test_detects_first_regular_user_skipping_system_and_nobody(self):
        passwd = (
            "root:x:0:0:root:/root:/bin/bash\n"
            "sddm:x:988:988:SDDM:/var/lib/sddm:/sbin/nologin\n"
            "nobody:x:65534:65534:Nobody:/:/sbin/nologin\n"
            "htpc:x:1000:1000:HTPC:/home/htpc:/bin/bash\n"
            "second:x:1001:1001:Second:/home/second:/bin/bash\n"
        )
        res, conf_text = self._run(passwd)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIsNotNone(conf_text)
        cp = configparser.ConfigParser()
        cp.read_string(conf_text)
        self.assertEqual(cp["Autologin"]["User"], "htpc")
        self.assertEqual(cp["Autologin"]["Session"], "plasma-bigscreen-wayland")
        self.assertEqual(cp["Autologin"]["Relogin"], "false")

    def test_preserves_existing_admin_autologin_config(self):
        existing = "[Autologin]\nUser=customuser\nSession=plasma-bigscreen-wayland\nRelogin=true\n"
        res, conf_text = self._run("htpc:x:1000:1000::/home/htpc:/bin/bash\n", existing_conf=existing)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(conf_text, existing)

    def test_exits_cleanly_when_no_regular_user_exists(self):
        passwd = "root:x:0:0::/root:/bin/bash\nnobody:x:65534:65534::/:/sbin/nologin\n"
        res, conf_text = self._run(passwd)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIsNone(conf_text)

    def test_default_sddm_conf_and_service_ordering(self):
        sddm = configparser.ConfigParser()
        sddm.read(REPO / "system_files/usr/lib/sddm/sddm.conf.d/10-bigscreen.conf")
        self.assertEqual(sddm["Autologin"]["Session"], "plasma-bigscreen-wayland")

        unit = configparser.ConfigParser(strict=False)
        unit.read(REPO / "system_files/usr/lib/systemd/system/htpc-autologin-setup.service")
        self.assertIn("display-manager.service", unit["Unit"]["Before"])
        self.assertEqual(unit["Service"]["Type"], "oneshot")
        self.assertEqual(unit["Service"]["ExecStart"], "/usr/libexec/htpc-autologin-setup")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m unittest tests.test_autologin -v`
Expected: FAIL (missing `htpc-autologin-setup`, `10-bigscreen.conf`, `htpc-autologin-setup.service`).

- [ ] **Step 3: Implement SDDM default config, `htpc-autologin-setup`, and its systemd service**

- `system_files/usr/lib/sddm/sddm.conf.d/10-bigscreen.conf`: `[Autologin]` with `Session=plasma-bigscreen-wayland` and `Relogin=false`.
- `system_files/usr/libexec/htpc-autologin-setup` (`chmod +x`, `set -euo pipefail`):
  - If `${SDDM_AUTOLOGIN_CONF:-/etc/sddm.conf.d/10-autologin.conf}` already exists, exit 0 immediately.
  - Parse `${PASSWD_FILE:-/etc/passwd}` via `awk -F: '$3 >= 1000 && $3 < 65534 && $1 != "nobody" { print $1; exit }'` to pick the first regular local user.
  - If empty, exit 0 without creating the file.
  - Otherwise `mkdir -p "$(dirname "$CONF")"` and atomically write `[Autologin]\nUser=${USER_NAME}\nSession=plasma-bigscreen-wayland\nRelogin=false\n`.
- `system_files/usr/lib/systemd/system/htpc-autologin-setup.service`: `Before=display-manager.service`, `ConditionPathExists=!/etc/sddm.conf.d/10-autologin.conf`, `Type=oneshot`, `ExecStart=/usr/libexec/htpc-autologin-setup`, `WantedBy=graphical.target`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -m unittest tests.test_autologin -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add system_files/usr/lib/sddm/sddm.conf.d/10-bigscreen.conf system_files/usr/libexec/htpc-autologin-setup system_files/usr/lib/systemd/system/htpc-autologin-setup.service tests/test_autologin.py
git commit -m "feat: add SDDM Plasma Bigscreen default and first-boot autologin setup"
```

---

### Task 4: First-Boot Flatpak Bundling & Weekly Updates

**Files:**
- Create: `system_files/usr/libexec/htpc-flatpak-setup`
- Create: `system_files/usr/lib/systemd/system/htpc-flatpak-setup.service`
- Create: `system_files/usr/lib/systemd/system/htpc-flatpak-update.service`
- Create: `system_files/usr/lib/systemd/system/htpc-flatpak-update.timer`
- Test: `tests/test_flatpak_setup.py`

**Interfaces:**
- Consumes: Flathub remote (`https://dl.flathub.org/repo/flathub.flatpakrepo`).
- Produces:
  - `system_files/usr/libexec/htpc-flatpak-setup`: executable bash script supporting env vars `FLATPAK_BIN` (default `flatpak`) and `STAMP_FILE` (default `/var/lib/htpc-bigscreen/flatpaks-installed`).
  - `system_files/usr/lib/systemd/system/htpc-flatpak-setup.service`: `After=network-online.target`, `Wants=network-online.target`, `ConditionPathExists=!/var/lib/htpc-bigscreen/flatpaks-installed`.
  - `system_files/usr/lib/systemd/system/htpc-flatpak-update.service` + `.timer`: weekly non-interactive `flatpak update --system -y --noninteractive`.

- [ ] **Step 1: Write failing tests in `tests/test_flatpak_setup.py`**

```python
import configparser
import pathlib
import subprocess
import tempfile
import unittest

REPO = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = REPO / "system_files/usr/libexec/htpc-flatpak-setup"
EXPECTED_APPS = [
    "rocks.shy.VacuumTube",
    "tv.kodi.Kodi",
    "org.jellyfin.JellyfinDesktop",
]


class TestFlatpakSetup(unittest.TestCase):
    def test_installs_all_three_apps_and_writes_stamp(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = pathlib.Path(tmp)
            log = tmp_path / "flatpak.log"
            stamp = tmp_path / "state/flatpaks-installed"
            fake = tmp_path / "flatpak"
            fake.write_text(f'#!/usr/bin/env bash\necho "$@" >> "{log}"\n')
            fake.chmod(0o755)

            res = subprocess.run(
                [str(SCRIPT)],
                env={"FLATPAK_BIN": str(fake), "STAMP_FILE": str(stamp), "PATH": "/usr/bin:/bin"},
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertTrue(stamp.exists())
            calls = log.read_text()
            self.assertIn("remote-add --if-not-exists --system flathub https://dl.flathub.org/repo/flathub.flatpakrepo", calls)
            for app in EXPECTED_APPS:
                self.assertIn(app, calls)

            # Second run short-circuits immediately without invoking flatpak
            log.unlink()
            res2 = subprocess.run(
                [str(SCRIPT)],
                env={"FLATPAK_BIN": str(fake), "STAMP_FILE": str(stamp), "PATH": "/usr/bin:/bin"},
                capture_output=True,
                text=True,
            )
            self.assertEqual(res2.returncode, 0, res2.stderr)
            self.assertFalse(log.exists())

    def test_partial_failure_does_not_write_stamp(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = pathlib.Path(tmp)
            stamp = tmp_path / "state/flatpaks-installed"
            fake = tmp_path / "flatpak"
            fake.write_text(
                '#!/usr/bin/env bash\n'
                'if [[ "$*" == *"tv.kodi.Kodi"* ]]; then exit 1; fi\n'
                'exit 0\n'
            )
            fake.chmod(0o755)

            res = subprocess.run(
                [str(SCRIPT)],
                env={"FLATPAK_BIN": str(fake), "STAMP_FILE": str(stamp), "PATH": "/usr/bin:/bin"},
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(res.returncode, 0)
            self.assertFalse(stamp.exists())

    def test_systemd_units_configured_for_network_and_weekly_updates(self):
        setup = configparser.ConfigParser(strict=False)
        setup.read(REPO / "system_files/usr/lib/systemd/system/htpc-flatpak-setup.service")
        self.assertIn("network-online.target", setup["Unit"]["After"])
        self.assertIn("network-online.target", setup["Unit"]["Wants"])

        timer = configparser.ConfigParser(strict=False)
        timer.read(REPO / "system_files/usr/lib/systemd/system/htpc-flatpak-update.timer")
        self.assertEqual(timer["Timer"]["OnCalendar"], "weekly")
        self.assertEqual(timer["Timer"]["Persistent"], "true")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m unittest tests.test_flatpak_setup -v`
Expected: FAIL (missing `htpc-flatpak-setup` and systemd units).

- [ ] **Step 3: Implement `htpc-flatpak-setup`, its service, and weekly Flatpak update timer/service**

- `system_files/usr/libexec/htpc-flatpak-setup` (`chmod +x`, `set -euo pipefail`):
  - Return 0 immediately if `${STAMP_FILE:-/var/lib/htpc-bigscreen/flatpaks-installed}` exists.
  - Ensure Flathub system remote via `"${FLATPAK_BIN:-flatpak}" remote-add --if-not-exists --system flathub https://dl.flathub.org/repo/flathub.flatpakrepo`.
  - Loop over `rocks.shy.VacuumTube`, `tv.kodi.Kodi`, `org.jellyfin.JellyfinDesktop`, running `"${FLATPAK_BIN:-flatpak}" install --system --or-update -y --noninteractive flathub "$app"`; track failures so a single offline failure doesn't stop attempting others, and exit 1 without writing the stamp if any failed.
  - Only when all 3 succeed, `mkdir -p "$(dirname "$STAMP")"` and write ISO-8601 timestamp to `$STAMP`.
- `system_files/usr/lib/systemd/system/htpc-flatpak-setup.service`: `After=network-online.target`, `Wants=network-online.target`, `ConditionPathExists=!/var/lib/htpc-bigscreen/flatpaks-installed`, `Type=oneshot`, `ExecStart=/usr/libexec/htpc-flatpak-setup`, `WantedBy=multi-user.target`.
- `system_files/usr/lib/systemd/system/htpc-flatpak-update.service`: `Type=oneshot`, `ExecStart=/usr/bin/flatpak update --system -y --noninteractive`.
- `system_files/usr/lib/systemd/system/htpc-flatpak-update.timer`: `OnCalendar=weekly`, `RandomizedDelaySec=1h`, `Persistent=true`, `WantedBy=timers.target`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -m unittest tests.test_flatpak_setup -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add system_files/usr/libexec/htpc-flatpak-setup system_files/usr/lib/systemd/system/htpc-flatpak-setup.service system_files/usr/lib/systemd/system/htpc-flatpak-update.service system_files/usr/lib/systemd/system/htpc-flatpak-update.timer tests/test_flatpak_setup.py
git commit -m "feat: add first-boot Flathub app installer and weekly Flatpak updates"
```

---

### Task 5: Bazzite Performance Tweaks & Scheduled Maintenance Window Updates

**Files:**
- Create: `system_files/usr/lib/tuned/profiles/balanced-htpc/tuned.conf`
- Create: `system_files/usr/lib/systemd/zram-generator.conf`
- Create: `system_files/usr/lib/sysctl.d/99-htpc-performance.conf`
- Create: `system_files/usr/lib/systemd/system/bootc-fetch-apply-updates.service.d/10-stage-only.conf`
- Create: `system_files/usr/libexec/htpc-maintenance-reboot`
- Create: `system_files/usr/lib/systemd/system/htpc-maintenance-reboot.service`
- Create: `system_files/usr/lib/systemd/system/htpc-maintenance-reboot.timer`
- Create: `build_files/40-tweaks.sh`
- Test: `tests/test_maintenance_reboot.py`

**Interfaces:**
- Consumes: `build_files/00-common.sh`, systemd units from Tasks 3 and 4.
- Produces:
  - `system_files/usr/libexec/htpc-maintenance-reboot`: executable bash script supporting env vars `BOOTC_BIN` (default `bootc`), `RPM_OSTREE_BIN` (default `rpm-ostree`), `SYSTEMCTL_BIN` (default `systemctl`). Reboots iff a staged deployment is present.
  - `system_files/usr/lib/systemd/system/htpc-maintenance-reboot.timer`: `OnCalendar=*-*-* 04:00:00`, `RandomizedDelaySec=10m`, `WantedBy=timers.target`.
  - `system_files/usr/lib/systemd/system/bootc-fetch-apply-updates.service.d/10-stage-only.conf`: clears `ExecStart=` and sets `ExecStart=/usr/bin/bootc upgrade --quiet`.
  - `build_files/40-tweaks.sh`: sets default TuneD profile to `balanced-htpc`, enables `sshd.service`, `bluetooth.service`, `tuned.service`, `htpc-autologin-setup.service`, `htpc-flatpak-setup.service`, `htpc-maintenance-reboot.timer`, `htpc-flatpak-update.timer`, and `bootc-fetch-apply-updates.timer`, and cleans DNF caches.

- [ ] **Step 1: Write failing tests in `tests/test_maintenance_reboot.py`**

```python
import configparser
import pathlib
import subprocess
import tempfile
import unittest

REPO = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = REPO / "system_files/usr/libexec/htpc-maintenance-reboot"


class TestMaintenanceRebootAndTweaks(unittest.TestCase):
    def _run_reboot_check(self, bootc_stdout: str | None, rpm_ostree_stdout: str | None = None):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = pathlib.Path(tmp)
            reboot_log = tmp_path / "reboot.log"
            fake_systemctl = tmp_path / "systemctl"
            fake_systemctl.write_text(f'#!/usr/bin/env bash\necho "$@" >> "{reboot_log}"\n')
            fake_systemctl.chmod(0o755)

            env = {"SYSTEMCTL_BIN": str(fake_systemctl), "PATH": "/usr/bin:/bin"}
            if bootc_stdout is not None:
                fake_bootc = tmp_path / "bootc"
                fake_bootc.write_text(f"#!/usr/bin/env bash\ncat <<'EOF'\n{bootc_stdout}\nEOF\n")
                fake_bootc.chmod(0o755)
                env["BOOTC_BIN"] = str(fake_bootc)
            else:
                env["BOOTC_BIN"] = str(tmp_path / "missing-bootc")

            if rpm_ostree_stdout is not None:
                fake_ro = tmp_path / "rpm-ostree"
                fake_ro.write_text(f"#!/usr/bin/env bash\ncat <<'EOF'\n{rpm_ostree_stdout}\nEOF\n")
                fake_ro.chmod(0o755)
                env["RPM_OSTREE_BIN"] = str(fake_ro)
            else:
                env["RPM_OSTREE_BIN"] = str(tmp_path / "missing-rpm-ostree")

            res = subprocess.run([str(SCRIPT)], env=env, capture_output=True, text=True)
            return res, (reboot_log.read_text().strip() if reboot_log.exists() else "")

    def test_reboots_when_bootc_staged_deployment_exists(self):
        res, called = self._run_reboot_check('{"status":{"staged":{"image":{"image":"ghcr.io/x/y:latest"}}}}')
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(called, "reboot")

    def test_does_not_reboot_when_no_bootc_staged_deployment(self):
        res, called = self._run_reboot_check('{"status":{"staged":null}}')
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(called, "")

    def test_does_not_reboot_on_malformed_json(self):
        res, called = self._run_reboot_check("not-json-output")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(called, "")

    def test_falls_back_to_rpm_ostree_staged_check(self):
        res, called = self._run_reboot_check(None, '{"deployments":[{"staged":true},{"booted":true}]}')
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(called, "reboot")

    def test_stage_only_dropin_and_maintenance_timer_and_tuning_files(self):
        dropin = (REPO / "system_files/usr/lib/systemd/system/bootc-fetch-apply-updates.service.d/10-stage-only.conf").read_text()
        self.assertIn("ExecStart=\nExecStart=/usr/bin/bootc upgrade --quiet", dropin)
        self.assertNotIn("--apply", dropin)

        timer = configparser.ConfigParser(strict=False)
        timer.read(REPO / "system_files/usr/lib/systemd/system/htpc-maintenance-reboot.timer")
        self.assertEqual(timer["Timer"]["OnCalendar"], "*-*-* 04:00:00")

        zram = configparser.ConfigParser(strict=False)
        zram.read(REPO / "system_files/usr/lib/systemd/zram-generator.conf")
        self.assertEqual(zram["zram0"]["compression-algorithm"], "zstd")

        sysctl = (REPO / "system_files/usr/lib/sysctl.d/99-htpc-performance.conf").read_text()
        self.assertIn("net.core.default_qdisc = fq", sysctl)
        self.assertIn("net.ipv4.tcp_congestion_control = bbr", sysctl)

        res = subprocess.run(["bash", "-n", str(REPO / "build_files/40-tweaks.sh")], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m unittest tests.test_maintenance_reboot -v`
Expected: FAIL (missing maintenance reboot script, drop-in, timer, tuning configs, and `40-tweaks.sh`).

- [ ] **Step 3: Implement Bazzite HTPC tuning files, stage-only drop-in, maintenance reboot service/timer, and `build_files/40-tweaks.sh`**

- `system_files/usr/lib/tuned/profiles/balanced-htpc/tuned.conf`: `include=balanced` with Bazzite-aligned desktop/HTPC responsiveness parameters (`vm.dirty_ratio`, `vm.dirty_background_ratio`, `kernel.sched_autogroup_enabled=1`).
- `system_files/usr/lib/systemd/zram-generator.conf`: `[zram0]` with `zram-size = min(ram, 8192)`, `compression-algorithm = zstd`, `swap-priority = 100`.
- `system_files/usr/lib/sysctl.d/99-htpc-performance.conf`: Bazzite-inspired HTPC responsiveness (`vm.swappiness = 100` for zram, `vm.vfs_cache_pressure = 50`, `vm.max_map_count = 1048576`, `vm.page-cluster = 0`, `net.core.default_qdisc = fq`, `net.ipv4.tcp_congestion_control = bbr`).
- `system_files/usr/lib/systemd/system/bootc-fetch-apply-updates.service.d/10-stage-only.conf`: clears upstream `ExecStart=` and sets `ExecStart=/usr/bin/bootc upgrade --quiet`.
- `system_files/usr/libexec/htpc-maintenance-reboot` (`chmod +x`, `set -euo pipefail`):
  - If `${BOOTC_BIN:-bootc}` is executable, parse `"${BOOTC_BIN:-bootc}" status --format=json` with `jq -e '.status.staged != null' >/dev/null 2>&1` (falling back to non-reboot on malformed JSON).
  - Else if `${RPM_OSTREE_BIN:-rpm-ostree}` is executable, parse `"${RPM_OSTREE_BIN:-rpm-ostree}" status --json` with `jq -e '[.deployments[]? | select(.staged == true)] | length > 0' >/dev/null 2>&1`.
  - If staged, invoke `"${SYSTEMCTL_BIN:-systemctl}" reboot`; otherwise exit 0 cleanly.
- `system_files/usr/lib/systemd/system/htpc-maintenance-reboot.service` + `.timer`: `OnCalendar=*-*-* 04:00:00`, `RandomizedDelaySec=10m`, `WantedBy=timers.target`.
- `build_files/40-tweaks.sh` (`chmod +x`, `set -euo pipefail`): set `/etc/tuned/active_profile` to `balanced-htpc`, enable `sshd.service`, `bluetooth.service`, `tuned.service`, `htpc-autologin-setup.service`, `htpc-flatpak-setup.service`, `htpc-maintenance-reboot.timer`, `htpc-flatpak-update.timer`, and `bootc-fetch-apply-updates.timer` (guarded with unit existence check), disable `rpm-ostreed-automatic.timer` if `bootc-fetch-apply-updates.timer` is enabled to avoid duplicate fetchers, and run `dnf5 clean all`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -m unittest tests.test_maintenance_reboot -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add system_files/usr/lib/tuned/profiles/balanced-htpc/tuned.conf system_files/usr/lib/systemd/zram-generator.conf system_files/usr/lib/sysctl.d/99-htpc-performance.conf system_files/usr/lib/systemd/system/bootc-fetch-apply-updates.service.d/10-stage-only.conf system_files/usr/libexec/htpc-maintenance-reboot system_files/usr/lib/systemd/system/htpc-maintenance-reboot.service system_files/usr/lib/systemd/system/htpc-maintenance-reboot.timer build_files/40-tweaks.sh tests/test_maintenance_reboot.py
git commit -m "feat: add Bazzite HTPC performance tweaks and 04:00 AM maintenance reboot window"
```

---

### Task 6: Container Signing Policy, Multi-Stage `Containerfile` & `Justfile`

**Files:**
- Create: `build_files/50-signing.sh`
- Create: `system_files/etc/containers/registries.d/kinote-bigscreen.yaml`
- Create: `Containerfile`
- Create: `Justfile`
- Test: `tests/test_signing_and_configs.py`

**Interfaces:**
- Consumes: `build_files/00-common.sh`, `10-kernel.sh`, `20-bigscreen.sh`, `30-codecs.sh`, `40-tweaks.sh`, `system_files/`, optional `cosign.pub` at repo root.
- Produces:
  - `build_files/50-signing.sh`: executable bash script supporting env vars `IMAGE_REGISTRY` (default `ghcr.io`), `IMAGE_OWNER` (default `local`), `IMAGE_NAME` (default `kinote-bigscreen`), `COSIGN_PUB_SRC` (default `/ctx/cosign.pub`), `COSIGN_PUB_DST` (default `/etc/pki/containers/kinote-bigscreen.pub`), `POLICY_JSON` (default `/etc/containers/policy.json`), `REGISTRIES_D_FILE` (default `/etc/containers/registries.d/kinote-bigscreen.yaml`), and `REQUIRE_SIGNING_KEY` (default `0`; CI release builds pass `1`).
  - `Containerfile`: multi-stage build pulling `ghcr.io/ublue-os/kinoite-main:45`, `ghcr.io/ublue-os/akmods:ogc-45`, and `ghcr.io/ublue-os/akmods-extra:ogc-45`, copying `system_files/` into `/`, executing `10`→`50`, cleaning `/tmp`, and running `bootc container lint`.
  - `Justfile`: `build`, `test`, `lint`, `build-iso` recipes using `podman` and `python3`.

- [ ] **Step 1: Write failing tests in `tests/test_signing_and_configs.py`**

```python
import json
import pathlib
import subprocess
import tempfile
import unittest

REPO = pathlib.Path(__file__).resolve().parent.parent
SIGNING_SCRIPT = REPO / "build_files/50-signing.sh"


class TestSigningAndContainerfile(unittest.TestCase):
    def _run_signing(self, tmp_path: pathlib.Path, pub_text: str | None, require_key: str = "1"):
        policy = tmp_path / "policy.json"
        policy.write_text(json.dumps({
            "default": [{"type": "reject"}],
            "transports": {
                "docker": {
                    "ghcr.io/ublue-os": [{"type": "sigstoreSigned", "keyPath": "/etc/pki/containers/ublue-os.pub"}]
                }
            },
        }))
        reg_file = tmp_path / "registries.d/kinote-bigscreen.yaml"
        reg_file.parent.mkdir(parents=True, exist_ok=True)
        pub_src = tmp_path / "cosign.pub"
        if pub_text is not None:
            pub_src.write_text(pub_text)
        pub_dst = tmp_path / "pki/kinote-bigscreen.pub"
        env = {
            "IMAGE_REGISTRY": "ghcr.io",
            "IMAGE_OWNER": "alice",
            "IMAGE_NAME": "kinote-bigscreen",
            "COSIGN_PUB_SRC": str(pub_src),
            "COSIGN_PUB_DST": str(pub_dst),
            "POLICY_JSON": str(policy),
            "REGISTRIES_D_FILE": str(reg_file),
            "REQUIRE_SIGNING_KEY": require_key,
            "PATH": "/usr/bin:/bin",
        }
        res = subprocess.run([str(SIGNING_SCRIPT)], env=env, capture_output=True, text=True)
        return res, json.loads(policy.read_text()), pub_dst, reg_file

    def test_merges_policy_preserving_upstream_entries_and_writes_registry_yaml(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = pathlib.Path(tmp)
            pub = "-----BEGIN PUBLIC KEY-----\nMFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEtest\n-----END PUBLIC KEY-----\n"
            res, policy, pub_dst, reg_file = self._run_signing(tmp_path, pub, require_key="1")
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn("ghcr.io/ublue-os", policy["transports"]["docker"])
            custom = policy["transports"]["docker"]["ghcr.io/alice/kinote-bigscreen"]
            self.assertEqual(custom[0]["type"], "sigstoreSigned")
            self.assertEqual(custom[0]["keyPath"], str(pub_dst))
            self.assertTrue(pub_dst.exists())
            self.assertIn("ghcr.io/alice/kinote-bigscreen:", reg_file.read_text())
            self.assertIn("use-sigstore-attachments: true", reg_file.read_text())

    def test_fails_when_key_required_but_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            res, _, _, _ = self._run_signing(pathlib.Path(tmp), None, require_key="1")
            self.assertNotEqual(res.returncode, 0)

    def test_skips_cleanly_on_local_dev_build_without_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            res, policy, pub_dst, _ = self._run_signing(pathlib.Path(tmp), None, require_key="0")
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertNotIn("ghcr.io/alice/kinote-bigscreen", policy["transports"]["docker"])
            self.assertFalse(pub_dst.exists())

    def test_containerfile_stages_and_bootc_lint(self):
        cf = (REPO / "Containerfile").read_text()
        self.assertIn("ghcr.io/ublue-os/kinoite-main:${FEDORA_VERSION}", cf)
        self.assertIn("ghcr.io/ublue-os/akmods:ogc-${FEDORA_VERSION}", cf)
        self.assertIn("bootc container lint", cf)
        for script in ("10-kernel.sh", "20-bigscreen.sh", "30-codecs.sh", "40-tweaks.sh", "50-signing.sh"):
            self.assertIn(script, cf)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m unittest tests.test_signing_and_configs -v`
Expected: FAIL (missing `50-signing.sh`, `Containerfile`, `Justfile`, `registries.d/kinote-bigscreen.yaml`).

- [ ] **Step 3: Implement `build_files/50-signing.sh`, `registries.d/kinote-bigscreen.yaml`, `Containerfile`, and `Justfile`**

- `build_files/50-signing.sh` (`chmod +x`, `set -euo pipefail`):
  - Validate `${COSIGN_PUB_SRC}` exists and contains `-----BEGIN PUBLIC KEY-----`.
  - If invalid/missing: if `REQUIRE_SIGNING_KEY == 1`, fail with clear error; if `0`, log notice and exit 0 without modifying `policy.json`.
  - Otherwise copy key to `${COSIGN_PUB_DST}` (`chmod 0644`), write `${REGISTRIES_D_FILE}` with `docker:\n  <registry>/<owner>/<name>:\n    use-sigstore-attachments: true\n`, and merge the `sigstoreSigned` entry into `${POLICY_JSON}` via `jq` (`signedIdentity: {type: "matchRepository"}`) using a temp file + atomic `mv`, preserving all existing entries.
- `system_files/etc/containers/registries.d/kinote-bigscreen.yaml`: default template placeholder overwritten cleanly by `50-signing.sh` with the target owner/name.
- `Containerfile`:
  - `ARG FEDORA_VERSION=45`, `ARG IMAGE_REGISTRY=ghcr.io`, `ARG IMAGE_OWNER=local`, `ARG IMAGE_NAME=kinote-bigscreen`, `ARG REQUIRE_SIGNING_KEY=0`.
  - `FROM ghcr.io/ublue-os/akmods:ogc-${FEDORA_VERSION} AS akmods`
  - `FROM ghcr.io/ublue-os/akmods-extra:ogc-${FEDORA_VERSION} AS akmods-extra`
  - `FROM ghcr.io/ublue-os/kinoite-main:${FEDORA_VERSION}`
  - Copy `system_files/` to `/` and mount `build_files/` + repo root (for `cosign.pub`) + `akmods`/`akmods-extra` via `--mount=type=bind` into `/tmp/...`, run `10-kernel.sh` through `50-signing.sh`, run `ostree container commit` (if available) and `bootc container lint`.
  - Include OCI labels (`org.opencontainers.image.title`, `description`, `base.name`).
- `Justfile`: recipes `test`, `build`, `lint`, `build-iso`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -m unittest tests.test_signing_and_configs -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add build_files/50-signing.sh system_files/etc/containers/registries.d/kinote-bigscreen.yaml Containerfile Justfile tests/test_signing_and_configs.py
git commit -m "feat: add cosign policy merger, multi-stage Containerfile, and Justfile"
```

---

### Task 7: GitHub Actions CI, Optional ISO Workflow, README & Full Verification

**Files:**
- Create: `.github/workflows/build.yml`
- Create: `.github/workflows/build-iso.yml`
- Create: `disk_config/iso.toml`
- Create: `README.md`
- Test: `tests/test_workflows.py`

**Interfaces:**
- Consumes: `Containerfile`, `Justfile`, `tests/`, `system_files/usr/libexec/htpc-enroll-mok`, `system_files/usr/lib/bootc/kargs.d/10-amd-kaveri.toml`, `build_files/50-signing.sh`.
- Produces:
  - `.github/workflows/build.yml`: runs unit tests (`python3 -m unittest discover -s tests -v`), builds `Containerfile`, pushes `:latest` and `:45` to `ghcr.io/${{ github.repository_owner }}/kinote-bigscreen` on `main` / weekly cron / manual dispatch, signs published digest with `cosign` using `secrets.SIGNING_SECRET` (passing `REQUIRE_SIGNING_KEY=1` on push/schedule when `cosign.pub` is present, build-only on PRs).
  - `.github/workflows/build-iso.yml` + `disk_config/iso.toml`: `workflow_dispatch` workflow using `quay.io/centos-bootc/bootc-image-builder:latest` to produce an installable ISO preserving Fedora's signed `shim` Secure Boot chain, uploading the ISO as a release/artifact.
  - `README.md`: documents `cosign` keypair setup, rebasing (`sudo bootc switch` / `sudo rpm-ostree rebase ostree-image-signed:`), Kaveri `rpm-ostree kargs` one-liner for existing installs, Secure Boot MOK enrollment (`sudo /usr/libexec/htpc-enroll-mok`), local `podman build` & `just` commands, customizing the 04:00 AM maintenance window via `systemctl edit htpc-maintenance-reboot.timer`, and hardening SSH to key-only auth.

- [ ] **Step 1: Write failing tests in `tests/test_workflows.py`**

```python
import pathlib
import tomllib
import unittest

REPO = pathlib.Path(__file__).resolve().parent.parent


class TestWorkflowsAndDocs(unittest.TestCase):
    def test_build_workflow_runs_tests_builds_and_signs_ghcr(self):
        wf = (REPO / ".github/workflows/build.yml").read_text()
        self.assertIn("python3 -m unittest discover -s tests -v", wf)
        self.assertIn("ghcr.io", wf)
        self.assertIn("cosign", wf)
        self.assertIn("SIGNING_SECRET", wf)
        self.assertIn("schedule:", wf)

    def test_iso_workflow_and_disk_config(self):
        wf = (REPO / ".github/workflows/build-iso.yml").read_text()
        self.assertIn("workflow_dispatch:", wf)
        self.assertIn("bootc-image-builder", wf)
        iso_toml = tomllib.loads((REPO / "disk_config/iso.toml").read_text())
        self.assertIn("customizations", iso_toml)

    def test_readme_covers_rebase_kargs_mok_local_build_and_maintenance_window(self):
        readme = (REPO / "README.md").read_text()
        for snippet in (
            "bootc switch",
            "ostree-image-signed:docker://ghcr.io/",
            "radeon.cik_support=0",
            "amdgpu.cik_support=1",
            "amdgpu.dc=1",
            "htpc-enroll-mok",
            "podman build",
            "htpc-maintenance-reboot.timer",
            "PasswordAuthentication no",
        ):
            self.assertIn(snippet, readme, f"README missing {snippet!r}")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m unittest tests.test_workflows -v`
Expected: FAIL (missing workflows, `disk_config/iso.toml`, `README.md`).

- [ ] **Step 3: Implement `.github/workflows/build.yml`, `.github/workflows/build-iso.yml`, `disk_config/iso.toml`, and `README.md`**

- `.github/workflows/build.yml`: triggers on `push` (`main`), `pull_request`, `schedule` (weekly Sunday 03:00 UTC), and `workflow_dispatch`; sets `packages: write`, `contents: read`, `id-token: write`; runs unit tests + `bash -n` across all shell scripts; uses `redhat-actions/buildah-build` (or `podman build`) with `IMAGE_OWNER=${{ github.repository_owner }}`, `IMAGE_NAME=kinote-bigscreen`, `REQUIRE_SIGNING_KEY=1` (on non-PR runs when `cosign.pub` is present); pushes `:latest` and `:45` to GHCR and signs with `sigstore/cosign-installer` + `cosign sign --yes --key env://COSIGN_PRIVATE_KEY`.
- `.github/workflows/build-iso.yml` + `disk_config/iso.toml`: `workflow_dispatch` workflow pulling the published GHCR image and running `bootc-image-builder --type anaconda-iso --config /config.toml`; `disk_config/iso.toml` configures Anaconda ISO customizations without replacing Fedora's signed `shim` EFI chain.
- `README.md`: crisp operator guide covering setup (`cosign generate-key-pair` -> commit `cosign.pub`, store `cosign.key` as `SIGNING_SECRET`, set GHCR package visibility to Public), rebasing from Kinoite 45 (`bootc switch` & `rpm-ostree rebase ostree-image-signed:`), Kaveri `rpm-ostree kargs --append-if-missing=...`, Secure Boot MOK enrollment (`sudo /usr/libexec/htpc-enroll-mok`), local `podman build` / `just build`, customizing the 04:00 AM maintenance window (`sudo systemctl edit htpc-maintenance-reboot.timer`), and optional SSH key-only hardening.

- [ ] **Step 4: Run full test suite and shell syntax verification**

Run: `python3 -m unittest discover -s tests -v && find build_files system_files/usr/libexec -type f -exec bash -n {} +`
Expected: All tests PASS with 0 failures/errors and exit code 0.

- [ ] **Step 5: Commit**

```bash
git add .github/workflows/build.yml .github/workflows/build-iso.yml disk_config/iso.toml README.md tests/test_workflows.py
git commit -m "feat: add GHCR build/signing CI, bootc-image-builder ISO workflow, and README"
```
