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

    def test_kernel_script_uses_ogc_versionlock_shims_and_skips_xpadneo(self):
        text = (REPO / "build_files/10-kernel.sh").read_text()
        self.assertNotIn("kmod-xpadneo", text)
        self.assertIn("kmod-xone", text)
        self.assertIn("dnf5 versionlock delete", text)
        self.assertIn("dnf5 versionlock add", text)
        self.assertIn("05-rpmostree.install", text)
        self.assertIn("50-dracut.install", text)
        self.assertIn("DRACUT_NO_XATTR=1", text)
