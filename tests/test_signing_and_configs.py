import json
import pathlib
import stat
import subprocess
import tempfile
import unittest

REPO = pathlib.Path(__file__).resolve().parent.parent
SIGNING_SCRIPT = REPO / "build_files/50-signing.sh"


class TestSigningAndContainerfile(unittest.TestCase):
    def _run_signing(
        self,
        tmp_path: pathlib.Path,
        pub_text: str | None,
        require_key: str = "1",
        image_owner: str = "alice",
    ):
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
            "IMAGE_OWNER": image_owner,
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
            self.assertEqual(custom[0]["signedIdentity"], {"type": "matchRepository"})
            self.assertTrue(pub_dst.exists())
            self.assertEqual(stat.S_IMODE(pub_dst.stat().st_mode), 0o644)
            self.assertEqual(pub_dst.read_text(), pub)
            self.assertIn("ghcr.io/alice/kinote-bigscreen:", reg_file.read_text())
            self.assertIn("use-sigstore-attachments: true", reg_file.read_text())

    def test_fails_when_key_required_but_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            res, _, _, _ = self._run_signing(pathlib.Path(tmp), None, require_key="1")
            self.assertNotEqual(res.returncode, 0)

    def test_fails_when_key_required_but_invalid(self):
        with tempfile.TemporaryDirectory() as tmp:
            res, policy, pub_dst, _ = self._run_signing(pathlib.Path(tmp), "not a valid pem\n", require_key="1")
            self.assertNotEqual(res.returncode, 0)
            self.assertNotIn("ghcr.io/alice/kinote-bigscreen", policy["transports"]["docker"])
            self.assertFalse(pub_dst.exists())

    def test_skips_cleanly_on_local_dev_build_without_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            res, policy, pub_dst, _ = self._run_signing(pathlib.Path(tmp), None, require_key="0")
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertNotIn("ghcr.io/alice/kinote-bigscreen", policy["transports"]["docker"])
            self.assertFalse(pub_dst.exists())

    def test_skips_cleanly_on_local_dev_build_with_invalid_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            res, policy, pub_dst, _ = self._run_signing(pathlib.Path(tmp), "not a pem\n", require_key="0")
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertNotIn("ghcr.io/alice/kinote-bigscreen", policy["transports"]["docker"])
            self.assertFalse(pub_dst.exists())

    def test_containerfile_stages_and_bootc_lint(self):
        cf = (REPO / "Containerfile").read_text()
        self.assertIn("ghcr.io/ublue-os/kinoite-main:${FEDORA_VERSION}", cf)
        self.assertIn("ghcr.io/ublue-os/akmods:ogc-${FEDORA_VERSION}", cf)
        self.assertIn("ghcr.io/ublue-os/akmods-extra:ogc-${FEDORA_VERSION}", cf)
        self.assertIn("COPY system_files/ /", cf)
        self.assertIn("ostree container commit", cf)
        self.assertIn("bootc container lint", cf)
        for label in (
            "org.opencontainers.image.title",
            "org.opencontainers.image.description",
            "org.opencontainers.image.base.name",
        ):
            self.assertIn(label, cf)
        copy_idx = cf.index("COPY system_files/ /")
        tweaks_idx = cf.index("40-tweaks.sh")
        self.assertLess(copy_idx, tweaks_idx)
        for script in ("10-kernel.sh", "20-bigscreen.sh", "30-codecs.sh", "40-tweaks.sh", "50-signing.sh"):
            self.assertIn(script, cf)

    def test_registries_d_template_exists(self):
        reg_path = REPO / "system_files/etc/containers/registries.d/kinote-bigscreen.yaml"
        self.assertTrue(reg_path.exists())
        self.assertIn("use-sigstore-attachments: true", reg_path.read_text())

    def test_lowercases_image_ref_for_policy_and_registry_yaml(self):
        with tempfile.TemporaryDirectory() as tmp:
            pub = "-----BEGIN PUBLIC KEY-----\nMFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEtest\n-----END PUBLIC KEY-----\n"
            res, policy, _, reg_file = self._run_signing(
                pathlib.Path(tmp), pub, require_key="1", image_owner="AliceOrg"
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn("ghcr.io/aliceorg/kinote-bigscreen", policy["transports"]["docker"])
            self.assertNotIn("ghcr.io/AliceOrg/kinote-bigscreen", policy["transports"]["docker"])
            reg_text = reg_file.read_text()
            self.assertIn("ghcr.io/aliceorg/kinote-bigscreen:", reg_text)
            self.assertNotIn("AliceOrg", reg_text)

    def test_justfile_has_recipes(self):
        jf = (REPO / "Justfile").read_text()
        for recipe in ("test", "build", "lint", "build-iso"):
            self.assertRegex(jf, rf"(?m)^{recipe}\b.*:")
        self.assertIn("podman", jf)
        self.assertIn("python3", jf)
        self.assertIn("--type anaconda-iso", jf)

    def test_containerignore_excludes_private_keys_and_artifacts(self):
        ci_path = REPO / ".containerignore"
        self.assertTrue(ci_path.exists())
        lines = {line.strip() for line in ci_path.read_text().splitlines() if line.strip()}
        self.assertIn("cosign.key", lines)
        self.assertIn("output/", lines)
        self.assertNotIn("cosign.pub", lines)
        self.assertNotIn("build_files/", lines)
        self.assertNotIn("system_files/", lines)
