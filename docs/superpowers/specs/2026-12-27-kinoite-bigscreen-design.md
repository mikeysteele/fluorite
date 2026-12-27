# Kinoite Bigscreen HTPC — Design Document

**Date:** 2026-12-27
**Repository:** `kinote-bigscreen`
**Status:** Draft (pending approval)

## 1. Intent & Why

Build a custom, atomic Fedora 45 Kinoite OCI image tailored specifically for dedicated HTPC duties running **KDE Plasma Bigscreen**.

Stock Fedora Kinoite with `plasma-bigscreen` layered on top leaves far too many desktop KDE applications installed, cluttering the 10-foot launcher and shipping desktop tooling an HTPC never uses. At the same time, stock Fedora lacks non-free multimedia codecs and ships a standard Fedora kernel rather than Bazzite's tuned Open Gaming Collective (`ogc`) kernel and responsiveness tweaks.

The target machine is an **AMD Kaveri** (GCN 1.1 / GFX7 / Sea Islands) HTPC that requires **Linux 7.3 or greater** for proper `amdgpu` Display Core support, never needs standard Plasma Desktop in normal operation, and should boot straight into a clean Plasma Bigscreen interface ready for media playback.

## 2. Goals, Non-Goals, and Anti-Goals

### Goals
- **Clean Plasma Bigscreen HTPC shell:** Install `plasma-bigscreen`, `plasma-bigscreen-wayland`, and `plasma-remotecontrollers`, and aggressively remove unneeded desktop KDE applications so the launcher only surfaces HTPC-relevant apps.
- **Appliance-style boot:** Auto-login by default straight into the Plasma Bigscreen Wayland session.
- **Terminal maintenance access:** Keep a terminal emulator (`konsole`) and SSH access available for troubleshooting and administration; standard Plasma Desktop is not needed for normal operations.
- **Linux ≥ 7.3 OGC kernel:** Replace the stock kernel with Bazzite's Open Gaming Collective (`ogc`) kernel from `ghcr.io/ublue-os/akmods:ogc-45` at **Linux 7.3 or newer**, with AMD Kaveri `amdgpu` + Display Core kernel arguments configured.
- **Full non-free codecs (AMD/Mesa):** Bundle full non-free hardware video decode (VA-API / VDPAU freeworld Mesa drivers) and software codecs (`ffmpeg`, GStreamer non-free plugins, etc.) for smooth local and streaming playback.
- **HTPC-relevant Bazzite performance tweaks:** Bring over Bazzite's `tuned` profile, `zram` configuration, memory/network/responsiveness `sysctl` tweaks, and game controller udev/input support.
- **Input support:** Support USB/IR remotes, gamepads, and mini-keyboards out of the box.
- **Bundled media Flatpaks:** Pre-configure Flathub and automatically install **VacuumTube** (`rocks.shy.VacuumTube`), **Kodi** (`tv.kodi.Kodi`), and **Jellyfin Desktop** (`org.jellyfin.JellyfinDesktop`).
- **Secure Boot support:** Keep Secure Boot usable via Universal Blue's signed OGC kernel and akmods (`ublue-os-akmods-addons` / MOK certificate enrollment).
- **Reproducible public signed OCI builds:** Build and sign public images via GitHub Actions to GHCR with enforced host signature verification (`cosign` + `ostree-image-signed:` / `bootc switch`), plus support local builds with `podman`.

### Non-Goals
- **No NVIDIA support:** Single AMD/Intel Mesa x86_64 image only; no NVIDIA driver layers or multi-GPU matrix.
- **No HDMI-CEC:** Target hardware does not support HDMI-CEC; do not add dedicated CEC tools/configs beyond any hard RPM dependency of `plasma-remotecontrollers`.
- **No Bazzite gaming stack:** Do not include Steam, Lutris, Heroic, Gamescope session, Waydroid, Sunshine, Decky, Handheld Daemon (`hhd`), or Brew/gaming containers.
- **No desktop productivity workflow:** Standard Plasma Desktop session and KDE productivity apps (file manager, image/PDF viewers, text editors, etc.) are intentionally excluded from normal use.
- **No compiling kernels from source:** Consume pre-built upstream OGC kernel RPMs from Universal Blue's `akmods:ogc-45`.

### Anti-Goals (Failure Conditions)
- **Kernel < 7.3:** Shipping any kernel older than Linux 7.3 fails the Kaveri Display Core requirement. The build must explicitly assert `kernel >= 7.3` and fail fast if violated.
- **Desktop app clutter:** Leaving desktop KDE apps visible in Plasma Bigscreen's app launcher.
- **Broken Bigscreen dependencies:** Stripping an RPM that breaks Plasma Bigscreen, KWin Wayland, PipeWire audio, NetworkManager, or Bluetooth settings.
- **Interactive login or desktop fallback on boot:** Dropping to an SDDM password prompt or standard Plasma Desktop instead of auto-logging into Plasma Bigscreen.
- **Unbootable or non-compliant OCI image:** Missing initramfs regeneration after kernel swap or failing `bootc container lint`.

## 3. Hardware & Platform Constraints

- **Architecture:** `x86_64`
- **Target Hardware:** AMD Kaveri APU (GFX7 / Sea Islands / CIK), integrated AMD graphics, no discrete NVIDIA GPU, no HDMI-CEC.
- **OS Base:** Fedora 45 Atomic (`ghcr.io/ublue-os/kinoite-main:45`).
- **Kernel Requirement:** Linux **≥ 7.3** (`ogc` flavor from `ghcr.io/ublue-os/akmods:ogc-45`).
- **Graphics Driver Stack:** `amdgpu` with Display Core (`DC`) enabled; Mesa freeworld VA-API/VDPAU drivers for hardware-accelerated video decoding.

## 4. Approaches Considered

We ruled out compiling a custom Fedora Kinoite tree via `rpm-ostree compose` / `pungi` or compiling Linux 7.3 from source as unnecessarily slow and fragile when Universal Blue already publishes Fedora 45 Kinoite and OGC 7.3+ kernel OCI layers. Three viable approaches remained:

1. **Universal Blue `Containerfile` + modular `build_files/` on `ghcr.io/ublue-os/kinoite-main:45` *(Chosen)***
   - Mirrors `ublue-os/image-template` and Bazzite's own multi-stage `Containerfile` architecture. Starts from `kinoite-main:45`, copies the OGC 7.3+ kernel and matching controller kmods from `ghcr.io/ublue-os/akmods:ogc-45`, swaps the kernel + regenerates initramfs, installs Bigscreen + codecs, prunes KDE desktop apps, layers system configs (`system_files/`), and finishes with `bootc container lint`.
   - *Trade-offs:* More explicit shell scripts than a YAML abstraction, but zero third-party framework lock-in, directly matches upstream Bazzite's `akmods:ogc-45` kernel-swap workflow, and gives fine-grained control over KDE package pruning and kernel version assertions.

2. **BlueBuild declarative `recipe.yml` on `ghcr.io/ublue-os/kinoite-main:45`**
   - Uses BlueBuild YAML modules (`dnf`, `akmods`, `default-flatpaks`, `files`, `systemd`, `signing`).
   - *Trade-offs:* Cleaner YAML boilerplate for simple package/Flatpak lists, but enforcing a ≥ 7.3 OGC kernel swap, initramfs rebuild, and safe KDE pruning still requires custom `script` modules, while adding a wrapper layer that can lag upstream Universal Blue/OGC naming changes.

3. **Build `FROM ghcr.io/ublue-os/bazzite:latest` (KDE) and strip Bazzite down**
   - Inherits Bazzite's kernel, codecs, and performance tweaks directly, then removes both KDE desktop apps and Bazzite's gaming stack.
   - *Trade-offs:* Fast initial setup, but works against the lean-HTPC goal—carving out Bazzite's deeply integrated gaming stack and services alongside KDE desktop apps is brittle and easily broken by upstream Bazzite changes.

**Why Approach 1 was chosen:** It stays minimal and transparent, consumes Bazzite's OGC 7.3+ kernel via the exact upstream Universal Blue mechanism, and gives direct control over package removal and Kaveri boot configuration.

## 5. System Design

### 5.1 Image Architecture & Build Layout
- Multi-stage `Containerfile` following `ublue-os/image-template`:
  - Base stage: `ghcr.io/ublue-os/kinoite-main:45`
  - Akmods stage(s): `ghcr.io/ublue-os/akmods:ogc-45` (and `akmods-extra:ogc-45` if needed for controller kmods)
  - Modular numbered scripts under `build_files/` (e.g., kernel swap, Bigscreen + KDE pruning, codecs, performance tweaks, services/cleanup)
  - Static OS overlay under `system_files/` (copied into `/`)
  - Final validation via `bootc container lint`

### 5.2 Kernel Swap & AMD Kaveri Display Core Support
- Remove the stock Fedora kernel from `kinoite-main:45` and install the OGC kernel RPMs from `ghcr.io/ublue-os/akmods:ogc-45` (plus matching controller kmods such as `xone`/`xpadneo` where available for `ogc-45`).
- **Hard version gate:** Build script verifies the installed kernel version is `>= 7.3` (using `sort -V` / version comparison) and fails the build if it is lower. *(Our call: no silent fallback to non-OGC kernels; `ublue-os/akmods:ogc-45` already tracks Linux `7.3.x`, e.g., `7.3.4-ogc9.1.fc45.x86_64`, so a version below `7.3` should halt the build rather than swap in a different kernel stack.)*
- Regenerate the initramfs (`dracut`) for the installed OGC kernel so the image boots cleanly.
- **Kaveri kernel arguments *(our call)*:** Ship `/usr/lib/bootc/kargs.d/10-amd-kaveri.toml` adding `radeon.cik_support=0`, `amdgpu.cik_support=1`, and `amdgpu.dc=1` so `amdgpu` and Display Core are guaranteed active on Kaveri hardware. Document the equivalent `rpm-ostree kargs` one-liner in the README for systems rebasing from an existing Kinoite install.
- **Secure Boot:** Install Universal Blue's akmods MOK certificate package (`ublue-os-akmods-addons` / `/etc/pki/akmods/certs/akmods-ublue.der` from `akmods:ogc-45` or `kinoite-main:45`, exact path verified at build time), verify the OGC kernel (`vmlinuz`) and any added controller kmods are signed, and ship a small helper/README instructions for `mokutil --import` enrollment (plus ensure the optional `bootc-image-builder` ISO preserves Fedora's signed `shim` chain).

### 5.3 Plasma Bigscreen & KDE Desktop Pruning
- **Install:** `plasma-bigscreen`, `plasma-bigscreen-wayland`, `plasma-remotecontrollers`.
- **Keep:** `konsole` (terminal access), OpenSSH server (`openssh-server`), core Plasma/KWin/Kirigami/Wayland runtime, and system settings modules needed for Wi-Fi, Bluetooth, audio (PipeWire/WirePlumber), display, and remote/controller setup.
- **Prune:** Remove user-facing desktop KDE apps not needed on an HTPC (such as Dolphin, Kate, KWrite, Gwenview, Okular, Ark, Spectacle, KCalc, KCharSelect, KFind, Krfb, Krdc, KWalletManager, Skanpage, Discover, Elisa, Dragon, Firefox, etc.—exact list verified against `kinoite-main:45` dependencies).
- **Launcher hygiene *(our call)*:** For any desktop utility or session entry that cannot be cleanly uninstalled due to hard RPM dependencies of `plasma-bigscreen`, suppress it from the Bigscreen app grid via `NoDisplay=true` `.desktop` overrides so the launcher stays completely uncluttered.
- **Desktop session *(our call)*:** Keep standard Plasma Desktop out of normal operation by setting SDDM's default and autologin session to Plasma Bigscreen Wayland (and removing/hiding the standard desktop session entry only if doing so does not break `plasma-bigscreen` dependencies).

### 5.4 Autologin & Input Configuration
- **SDDM Autologin *(our call on username handling)*:** Because an OCI image shouldn't hardcode a personal username in git, ship:
  - `/usr/lib/sddm/sddm.conf.d/10-bigscreen.conf` setting the default Wayland session to Plasma Bigscreen.
  - A boot-time systemd oneshot service (`htpc-autologin-setup.service`, ordered `Before=display-manager.service`) that checks whether `/etc/sddm.conf.d/10-autologin.conf` already exists; if not, it detects the first regular local user (UID ≥ 1000, excluding `nobody`) and writes `/etc/sddm.conf.d/10-autologin.conf` enabling autologin into the Plasma Bigscreen Wayland session (with `Relogin=false` so explicitly logging out works if ever needed). An admin can override `/etc/sddm.conf.d/10-autologin.conf` at any time.
- **Input devices:**
  - USB/IR remotes: include kernel IR/HID support and `v4l-utils` (`ir-keytable`) for IR keymap customization if needed.
  - Gamepads: `plasma-remotecontrollers`, Bluetooth enabled by default, controller udev rules (`game-devices-udev` / Bazzite controller udev rules), and matching controller kmods (`xone` / `xpadneo`) from `akmods:ogc-45` if present.
  - Mini-keyboards: standard USB/Bluetooth HID works out of the box.
  - HDMI-CEC: explicitly out of scope (no extra CEC packages or configuration).

### 5.5 Non-Free Codecs
- Ensure full non-free multimedia support on top of `kinoite-main:45`:
  - RPM Fusion Free & Nonfree (matching Fedora 45) for any codecs not already provided by `kinoite-main:45`.
  - Swap/ensure `mesa-va-drivers-freeworld` and `mesa-vdpau-drivers-freeworld` for AMD hardware video decoding.
  - Ensure full `ffmpeg` (swapping out `ffmpeg-free`), `libavcodec-freeworld`, and GStreamer plugins (`gstreamer1-plugins-ugly`, `gstreamer1-plugins-bad-freeworld`, `gstreamer1-plugin-libav`, `gstreamer1-vaapi`).

### 5.6 Bazzite Performance & System Tweaks
- Cherry-pick HTPC-beneficial tweaks from `ublue-os/bazzite` (without its gaming stack):
  - **TuneD:** Ship Bazzite's `balanced-bazzite` (or HTPC-adapted equivalent) profile and set it as default via `tuned`.
  - **ZRAM:** Configure `/usr/lib/systemd/zram-generator.conf` with `zstd` compression and tuned sizing for smooth playback and multi-app switching (Kodi/Jellyfin/VacuumTube).
  - **Sysctl:** Ship `/usr/lib/sysctl.d/99-htpc-performance.conf` with Bazzite's memory responsiveness, VM watermark, and network queue (`fq` + `bbr`) tuning.
  - **SSH *(our call)*:** Enable `sshd.service` by default so the HTPC can be administered remotely over the LAN without needing a keyboard plugged into the TV. Keep Fedora's default SSH auth policy (both key and password authentication allowed) so first-boot LAN access works without baking personal SSH keys into the repository; document hardening to key-only auth in the README.
  - **Automatic updates & maintenance window:** Stage OS updates in the background without interrupting playback (override `bootc-fetch-apply-updates.service` to stage-only or use `rpm-ostreed-automatic` in `stage` mode, avoiding mid-playback reboots), and ship a scheduled maintenance window reboot timer *(our call: default 04:00 AM daily via a systemd timer + script that reboots only if a new OS deployment is staged, easily overridden via systemd drop-in)* alongside a weekly Flatpak update timer.

### 5.7 Bundled Flatpaks
- **First-boot installation *(our call on delivery mechanism)*:** Because Flatpaks reside in host `/var/lib/flatpak` rather than the immutable `/usr` OSTree layer:
  - Configure the Flathub system remote.
  - Ship a systemd oneshot service (`htpc-flatpak-setup.service`, `After=network-online.target`, `Wants=network-online.target`) that idempotently installs from Flathub on first boot (using a stamp file under `/var/lib/htpc-bigscreen/`):
    - `rocks.shy.VacuumTube` (VacuumTube)
    - `tv.kodi.Kodi` (Kodi)
    - `org.jellyfin.JellyfinDesktop` (Jellyfin Desktop)
  - Failure-tolerant: if offline at first boot, retries on next boot until all three are installed, then writes the completion stamp.

### 5.8 Build, Signing, and Installation
- **GitHub Actions CI & Signing:** `.github/workflows/build.yml` builds on push to `main`, PRs (build-only check), and a weekly schedule; publishes **public** images to `ghcr.io/<owner>/kinote-bigscreen:latest` and `:45`; and signs published images with a static `cosign` keypair (`cosign.pub` committed in the repo, `SIGNING_SECRET` in GitHub Secrets, matching `ublue-os/image-template`).
- **Host Signature Verification:** Ship `/etc/containers/policy.json` (or policy drop-in / `ublue-os-signing` convention) and `/etc/containers/registries.d/` configuring `cosign.pub` verification for `ghcr.io/<owner>/kinote-bigscreen` so rebases and automatic updates verify image signatures.
- **Installation paths *(our call)*:**
  - Primary: Rebase an existing Fedora Kinoite 45 installation onto the signed public image (`sudo bootc switch` / `sudo rpm-ostree rebase ostree-image-signed:docker://ghcr.io/<owner>/kinote-bigscreen:latest`), plus README steps for MOK enrollment (`mokutil --import`) if Secure Boot is enabled and applying Kaveri kargs on pre-existing installs.
  - Secondary: Optional manual-dispatch workflow (or local script) using `bootc-image-builder` to build a fresh-install ISO.
- **Local builds:** Provide both a `Justfile` (Universal Blue convention) and plain `podman build` commands in the README so local builds work even without `just` installed.

## 6. Left to the Builder

The following implementation details are intentionally left to the planning/build phase to inspect and verify directly against the live `ghcr.io/ublue-os/kinoite-main:45` and `ghcr.io/ublue-os/akmods:ogc-45` container images:
- Exact RPM list installed in `kinoite-main:45` and the exact safe `dnf remove` list + any needed `NoDisplay=true` `.desktop` overrides.
- Exact SDDM `.desktop` session name provided by `plasma-bigscreen-wayland`.
- Exact directory layout and RPM filenames inside `ghcr.io/ublue-os/akmods:ogc-45` (and whether `akmods-extra:ogc-45` contains `xone`/`xpadneo` for Fedora 45).
- Exact codec packages already pre-installed in `kinoite-main:45` vs. which RPM Fusion packages need explicit installation/swapping.
- Exact `dracut` flags and `bootc container lint` compliance checks.
- Exact `tuned.conf`, `zram-generator.conf`, and `sysctl.d` parameter values verified against current `ublue-os/bazzite` `system_files/`.
- Exact MOK certificate path (`akmods-ublue.der` / `public_key.der`) and signature verification check (`sbverify` / `modinfo`) for the OGC kernel and controller kmods from `ghcr.io/ublue-os/akmods:ogc-45`.
