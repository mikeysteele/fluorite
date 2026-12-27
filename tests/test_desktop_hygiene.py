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

    def test_hide_never_modifies_konsole_or_other_sections(self):
        with tempfile.TemporaryDirectory() as tmp:
            apps = pathlib.Path(tmp)
            konsole_orig = "[Desktop Entry]\nName=Konsole\nExec=konsole\n"
            (apps / "org.kde.konsole.desktop").write_text(konsole_orig)
            (apps / "org.kde.ark.desktop").write_text(
                "[Desktop Entry]\nName=Ark\nExec=ark\n\n"
                "[Desktop Action new-window]\nName=New Window\nNoDisplay=false\n"
            )

            res = self._run_hide(apps, "org.kde.konsole.desktop", "org.kde.ark.desktop")
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertEqual((apps / "org.kde.konsole.desktop").read_text(), konsole_orig)

            ark = (apps / "org.kde.ark.desktop").read_text()
            entry_section, action_section = ark.split("[Desktop Action new-window]", 1)
            self.assertIn("NoDisplay=true", entry_section)
            self.assertIn("NoDisplay=false", action_section)

    def test_scripts_pass_bash_syntax_and_no_gaming_or_cec_bloat(self):
        for rel in ("build_files/20-bigscreen.sh", "build_files/30-codecs.sh"):
            path = REPO / rel
            res = subprocess.run(["bash", "-n", str(path)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, f"{rel}: {res.stderr}")
            text = path.read_text()
            for forbidden in ("steam", "lutris", "gamescope", "libcec", "cec-utils"):
                self.assertNotIn(forbidden, text.lower(), f"{rel} should not install {forbidden}")

    def test_scripts_exclude_kernel_packages_from_dnf5(self):
        for rel in ("build_files/20-bigscreen.sh", "build_files/30-codecs.sh"):
            text = (REPO / rel).read_text()
            self.assertIn("--exclude=", text, f"{rel} should exclude kernel packages during dnf5 ops")
            self.assertIn("kernel-core", text, f"{rel} should exclude kernel-core during dnf5 ops")

    def test_codecs_drops_libavcodec_freeworld_and_marks_retired_packages_optional(self):
        text = (REPO / "build_files/30-codecs.sh").read_text()
        self.assertNotIn("libavcodec-freeworld", text)
        for pkg in (
            "mesa-va-drivers-freeworld",
            "ffmpeg",
            "gstreamer1-plugins-ugly",
            "gstreamer1-plugins-bad-freeworld",
            "gstreamer1-plugin-libav",
        ):
            self.assertIn(pkg, text)
        self.assertIn("dnf5 repoquery --quiet --available mesa-vdpau-drivers-freeworld", text)
        self.assertIn("swap_or_install mesa-vdpau-drivers mesa-vdpau-drivers-freeworld", text)
        for line in text.splitlines():
            if "dnf5" in line and "swap" in line:
                self.assertNotIn("--skip-unavailable", line)
        self.assertIn("OPTIONAL_CODEC_PKGS=(\n    gstreamer1-vaapi\n)", text)
        opt_install = 'dnf5 -y install "${KERNEL_EXCLUDE}" --skip-unavailable "${OPTIONAL_CODEC_PKGS[@]}"'
        self.assertIn(opt_install, text)
        self.assertNotIn(f"{opt_install} \\", text)
        self.assertNotIn("|| log", text)
