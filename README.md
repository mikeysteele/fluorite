# kinote-bigscreen

Custom Fedora Kinoite 45 `bootc` HTPC image built on `ghcr.io/ublue-os/kinoite-main:45` with:

- OGC kernel and akmods (`ublue-os/akmods:ogc-45` & `akmods-extra:ogc-45`)
- KDE Plasma Bigscreen session with first-boot SDDM autologin setup
- Multimedia codecs, AMD Kaveri `amdgpu` kernel arguments, and HTPC performance tweaks
- First-boot Flathub app setup and weekly Flatpak updates
- Daily `04:00 AM` staged-update maintenance reboot window (`htpc-maintenance-reboot.timer`)
- Cosign container image signature verification policy

## 1. Signing Setup & GHCR Publishing

Generate a `cosign` keypair on your workstation:

```bash
cosign generate-key-pair
```

1. Commit the generated public key `cosign.pub` to the root of this repository.
2. Add the contents of `cosign.key` as a GitHub repository secret named `SIGNING_SECRET`.
   - If you set a passphrase on `cosign.key`, also add it as `SIGNING_PASSWORD` (otherwise leave it unset).
3. After the first successful CI push, open the package settings on GHCR (`ghcr.io/<owner>/kinote-bigscreen`) and set visibility to **Public**.

On pushes to `main`, weekly Sunday `03:00 UTC` rebuilds, and manual dispatches, `.github/workflows/build.yml` runs unit tests, builds the image with `REQUIRE_SIGNING_KEY=1` (when `cosign.pub` is committed), pushes `:latest` and `:45` to GHCR, and signs the published digest with `cosign`. Pull requests run tests and a build-only check (`REQUIRE_SIGNING_KEY=0`).

## 2. Switching / Rebasing from Fedora Kinoite 45

Replace `<owner>` with your lowercase GitHub username or organization name.

Using `bootc`:

```bash
sudo bootc switch ghcr.io/<owner>/kinote-bigscreen:45
```

Using `rpm-ostree` with signed-image verification:

```bash
sudo rpm-ostree rebase ostree-image-signed:docker://ghcr.io/<owner>/kinote-bigscreen:45
```

> If your existing Kinoite install does not yet trust `cosign.pub`, perform a one-time bootstrap rebase using `ostree-unverified-registry:ghcr.io/<owner>/kinote-bigscreen:45`, reboot, and then rebase to `ostree-image-signed:docker://ghcr.io/<owner>/kinote-bigscreen:45`.

Reboot to boot into the new deployment.

## 3. AMD Kaveri Kernel Arguments

Images ship `/usr/lib/bootc/kargs.d/10-amd-kaveri.toml` to switch GCN 1.1/CIK graphics from `radeon` to `amdgpu` with display core enabled. On existing installs that predate `bootc` kargs syncing, apply them explicitly:

```bash
sudo rpm-ostree kargs \
  --append-if-missing=radeon.cik_support=0 \
  --append-if-missing=amdgpu.cik_support=1 \
  --append-if-missing=amdgpu.dc=1
```

## 4. Secure Boot MOK Enrollment

If UEFI Secure Boot is enabled, enroll the Universal Blue akmods Machine Owner Key so out-of-tree kernel modules load cleanly:

```bash
sudo /usr/libexec/htpc-enroll-mok
```

The helper imports `/etc/pki/akmods/certs/akmods-ublue.der` (falling back to `/etc/pki/akmods/certs/public_key.der`) via `mokutil`. Reboot and complete the blue MokManager enrollment prompt using the password you entered.

## 5. Local Builds & Testing

Run unit tests and shell syntax checks:

```bash
python3 -m unittest discover -s tests -v
find build_files system_files/usr/libexec -type f -exec bash -n {} +
```

Build locally with `just` or `podman build`:

```bash
just build

# Or directly with podman:
podman build \
  --build-arg FEDORA_VERSION=45 \
  --build-arg IMAGE_REGISTRY=ghcr.io \
  --build-arg IMAGE_OWNER=local \
  --build-arg IMAGE_NAME=kinote-bigscreen \
  --build-arg REQUIRE_SIGNING_KEY=0 \
  -t ghcr.io/local/kinote-bigscreen:latest \
  -f Containerfile \
  .
```

You can also run `just lint` to validate shell syntax and execute `bootc container lint` inside the built image, or `just build-iso` (rootful `podman`) to build an Anaconda installer ISO locally.

## 6. Customizing the Maintenance Reboot Window

The system checks for staged OS updates daily at `04:00 AM` (with up to 10 minutes of randomized delay). To change the schedule, create a systemd override:

```bash
sudo systemctl edit htpc-maintenance-reboot.timer
```

Add an override that clears the existing `OnCalendar=` line before setting your preferred time (for example, `05:30 AM` daily):

```ini
[Timer]
OnCalendar=
OnCalendar=*-*-* 05:30:00
```

Save and reload systemd timers:

```bash
sudo systemctl daemon-reload
sudo systemctl list-timers htpc-maintenance-reboot.timer
```

## 7. Optional SSH Key-Only Hardening

After adding your SSH public key to `~/.ssh/authorized_keys`, disable password logins with a drop-in config:

```bash
sudo tee /etc/ssh/sshd_config.d/99-key-only.conf >/dev/null <<'EOF'
PasswordAuthentication no
KbdInteractiveAuthentication no
EOF
sudo sshd -t && sudo systemctl reload sshd
```

Verify your key login works in a second terminal before closing your current session.

## 8. Optional Installer ISO (CI)

Trigger the **Build Installer ISO** workflow (`.github/workflows/build-iso.yml`) manually from GitHub Actions (`workflow_dispatch`). It uses `quay.io/centos-bootc/bootc-image-builder:latest` with `--type anaconda-iso` and `disk_config/iso.toml`, preserving Fedora's signed `shim` EFI Secure Boot chain, and uploads the resulting ISO and `SHA256SUMS` as a workflow artifact.
