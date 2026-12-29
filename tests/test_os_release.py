import pathlib
import stat
import subprocess
import tempfile
import unittest

REPO = pathlib.Path(__file__).resolve().parent.parent
COMMON_SH = REPO / "build_files/00-common.sh"
TWEAKS_SH = REPO / "build_files/40-tweaks.sh"

SAMPLE_FEDORA_REMIX = (
    'NAME="Fedora Remix"\n'
    'VERSION="45 (Kinoite)"\n'
    'ID=fedora-remix\n'
    'ID_LIKE="fedora"\n'
    'VERSION_ID=45\n'
    'PLATFORM_ID="platform:f45"\n'
    'PRETTY_NAME="Fedora Remix 45 (Kinoite)"\n'
    'VARIANT="Kinoite"\n'
    'VARIANT_ID=kinoite\n'
    'DEFAULT_HOSTNAME="fedora"\n'
)


class TestOsRelease(unittest.TestCase):
    def _run_update(self, target: pathlib.Path) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["bash", "-euo", "pipefail", "-c", 'source "$1"; update_os_release "$2"', "_", str(COMMON_SH), str(target)],
            capture_output=True,
            text=True,
        )

    def test_updates_fedora_remix_to_fedora_id_with_fluorite_branding(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = pathlib.Path(tmp) / "os-release"
            target.write_text(SAMPLE_FEDORA_REMIX)
            target.chmod(0o600)

            res = self._run_update(target)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o644)

            lines = target.read_text().splitlines()
            self.assertIn("ID=fedora", lines)
            self.assertFalse(any(line.startswith("ID_LIKE=") for line in lines))
            self.assertIn("VERSION_ID=45", lines)
            self.assertIn('PLATFORM_ID="platform:f45"', lines)
            self.assertIn('NAME="Fluorite"', lines)
            self.assertIn('PRETTY_NAME="Fluorite 45"', lines)
            self.assertIn('VARIANT="Fluorite"', lines)
            self.assertIn("VARIANT_ID=fluorite", lines)
            self.assertIn('DEFAULT_HOSTNAME="fluorite"', lines)

    def test_replaces_symlink_with_regular_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = pathlib.Path(tmp)
            real_dir = tmp_path / "os.release.d"
            real_dir.mkdir()
            real_file = real_dir / "os-release-kinoite"
            real_file.write_text(SAMPLE_FEDORA_REMIX)
            link = tmp_path / "os-release"
            link.symlink_to(real_file)

            res = self._run_update(link)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertFalse(link.is_symlink())
            self.assertTrue(link.is_file())
            self.assertEqual(stat.S_IMODE(link.stat().st_mode), 0o644)
            lines = link.read_text().splitlines()
            self.assertIn("ID=fedora", lines)
            self.assertIn('NAME="Fluorite"', lines)
            self.assertIn('PRETTY_NAME="Fluorite 45"', lines)
            self.assertIn('VARIANT="Fluorite"', lines)
            self.assertIn("VARIANT_ID=fluorite", lines)
            self.assertIn('DEFAULT_HOSTNAME="fluorite"', lines)

    def test_update_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = pathlib.Path(tmp) / "os-release"
            target.write_text(SAMPLE_FEDORA_REMIX)

            for _ in range(2):
                res = self._run_update(target)
                self.assertEqual(res.returncode, 0, res.stderr)

            lines = target.read_text().splitlines()
            for key in ("ID=", "NAME=", "PRETTY_NAME=", "VARIANT=", "VARIANT_ID=", "DEFAULT_HOSTNAME="):
                matches = [line for line in lines if line.startswith(key)]
                self.assertEqual(len(matches), 1, f"expected 1 {key} entry, got {matches}")

    def test_fails_when_version_id_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = pathlib.Path(tmp) / "os-release"
            target.write_text('ID=fedora-remix\nNAME="Fedora Remix"\n')

            res = self._run_update(target)
            self.assertNotEqual(res.returncode, 0)

    def test_tweaks_script_invokes_update_os_release(self):
        tweaks = TWEAKS_SH.read_text()
        self.assertIn("update_os_release /usr/lib/os-release", tweaks)
