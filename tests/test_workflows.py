import pathlib
import tomllib
import unittest

REPO = pathlib.Path(__file__).resolve().parent.parent


class TestWorkflowsAndDocs(unittest.TestCase):
    def test_build_workflow_runs_tests_builds_and_signs_ghcr(self):
        wf = (REPO / ".github/workflows/build.yml").read_text()
        self.assertIn("python3 -m unittest discover -s tests -v", wf)
        self.assertIn("find build_files system_files/usr/libexec -type f -exec bash -n {} +", wf)
        self.assertIn("ghcr.io", wf)
        self.assertIn("cosign", wf)
        self.assertIn("SIGNING_SECRET", wf)
        self.assertIn("schedule:", wf)
        self.assertNotIn("name: Test, Build, and Sign (${{ env.", wf)
        self.assertIn("REQUIRE_SIGNING_KEY", wf)
        self.assertIn("cosign.pub", wf)
        self.assertIn("tr '[:upper:]' '[:lower:]'", wf)
        self.assertIn("workflow_dispatch:", wf)
        self.assertIn("pull_request:", wf)
        self.assertIn("packages: write", wf)
        # Validate SIGNING_SECRET before pushing images to GHCR
        validate_idx = wf.find('[[ -z "${COSIGN_PRIVATE_KEY}" ]]')
        push_idx = wf.find("podman push")
        self.assertGreater(validate_idx, -1, "missing SIGNING_SECRET validation check")
        self.assertGreater(push_idx, -1, "missing podman push step")
        self.assertLess(
            validate_idx,
            push_idx,
            "SIGNING_SECRET validation must run before podman push",
        )

    def test_iso_workflow_and_disk_config(self):
        wf = (REPO / ".github/workflows/build-iso.yml").read_text()
        self.assertIn("workflow_dispatch:", wf)
        self.assertIn("runs-on: ubuntu-24.04", wf)
        self.assertIn('driver = "overlay"', wf)
        self.assertIn("quay.io/centos-bootc/bootc-image-builder:latest", wf)
        self.assertIn("--type anaconda-iso", wf)
        self.assertIn("--config /config.toml", wf)
        self.assertIn("--chown", wf)
        self.assertIn("compression-level: 0", wf)
        self.assertNotIn("--local", wf)
        self.assertIn("cd output", wf)
        self.assertIn("[[ -s output/SHA256SUMS ]]", wf)
        self.assertIn("^[A-Za-z0-9._-]+$", wf)
        self.assertIn("name: fluorite-iso-${{ steps.meta.outputs.image_tag }}", wf)
        # Ensure steps.meta.outputs.image_ref is passed via env:, never interpolated in run:
        in_run = False
        run_indent = 0
        for line in wf.splitlines():
            stripped = line.lstrip()
            indent = len(line) - len(stripped)
            if stripped.startswith("run:"):
                in_run = True
                run_indent = indent
                self.assertNotIn("${{ steps.meta.outputs.image_ref }}", stripped)
                continue
            if in_run:
                if stripped and indent <= run_indent:
                    in_run = False
                else:
                    self.assertNotIn(
                        "${{ steps.meta.outputs.image_ref }}",
                        line,
                        "image_ref must be passed via env:, not interpolated into run:",
                    )
        iso_toml = tomllib.loads((REPO / "disk_config/iso.toml").read_text())
        self.assertIn("customizations", iso_toml)
        # Ensure we do not replace Fedora's signed shim EFI bootloader chain
        raw_toml = (REPO / "disk_config/iso.toml").read_text()
        self.assertNotIn("bootloader", raw_toml.lower())

    def test_readme_covers_rebase_kargs_mok_local_build_and_maintenance_window(self):
        readme = (REPO / "README.md").read_text()
        for snippet in (
            "cosign generate-key-pair",
            "SIGNING_SECRET",
            "bootc switch",
            "rpm-ostree rebase ostree-image-signed:",
            "ostree-image-signed:docker://ghcr.io/",
            "radeon.cik_support=0",
            "amdgpu.cik_support=1",
            "amdgpu.dc=1",
            "htpc-enroll-mok",
            "podman build",
            "just build",
            "htpc-maintenance-reboot.timer",
            "PasswordAuthentication no",
            "sudo sshd -t && sudo systemctl reload sshd",
        ):
            self.assertIn(snippet, readme, f"README missing {snippet!r}")
        self.assertNotIn("systemctl enable --now sshd", readme)

    def test_gitignore_excludes_keys_and_build_artifacts(self):
        gitignore_path = REPO / ".gitignore"
        self.assertTrue(gitignore_path.is_file(), "missing root .gitignore")
        entries = {
            line.strip()
            for line in gitignore_path.read_text().splitlines()
            if line.strip() and not line.strip().startswith("#")
        }
        for pattern in ("cosign.key", "*.key", "output/", "__pycache__/"):
            self.assertIn(pattern, entries, f".gitignore missing {pattern!r}")
        self.assertNotIn("cosign.pub", entries, ".gitignore must not ignore cosign.pub")
