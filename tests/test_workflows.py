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
        self.assertIn("REQUIRE_SIGNING_KEY", wf)
        self.assertIn("cosign.pub", wf)
        self.assertIn("tr '[:upper:]' '[:lower:]'", wf)
        self.assertIn("workflow_dispatch:", wf)
        self.assertIn("pull_request:", wf)
        self.assertIn("packages: write", wf)

    def test_iso_workflow_and_disk_config(self):
        wf = (REPO / ".github/workflows/build-iso.yml").read_text()
        self.assertIn("workflow_dispatch:", wf)
        self.assertIn("quay.io/centos-bootc/bootc-image-builder:latest", wf)
        self.assertIn("--type anaconda-iso", wf)
        self.assertIn("--config /config.toml", wf)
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
        ):
            self.assertIn(snippet, readme, f"README missing {snippet!r}")
