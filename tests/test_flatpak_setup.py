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
            self.assertIn(
                "remote-add --if-not-exists --system flathub https://dl.flathub.org/repo/flathub.flatpakrepo",
                calls,
            )
            for app in EXPECTED_APPS:
                self.assertIn(
                    f"install --system --or-update -y --noninteractive flathub {app}",
                    calls,
                )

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
            log = tmp_path / "flatpak.log"
            stamp = tmp_path / "state/flatpaks-installed"
            fake = tmp_path / "flatpak"
            fake.write_text(
                f'#!/usr/bin/env bash\n'
                f'echo "$@" >> "{log}"\n'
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
            calls = log.read_text()
            for app in EXPECTED_APPS:
                self.assertIn(app, calls)

    def test_systemd_units_configured_for_network_and_weekly_updates(self):
        setup = configparser.ConfigParser(strict=False)
        setup.read(REPO / "system_files/usr/lib/systemd/system/htpc-flatpak-setup.service")
        self.assertIn("network-online.target", setup["Unit"]["After"])
        self.assertIn("network-online.target", setup["Unit"]["Wants"])
        self.assertEqual(
            setup["Unit"]["ConditionPathExists"],
            "!/var/lib/htpc-bigscreen/flatpaks-installed",
        )
        self.assertEqual(setup["Service"]["Type"], "oneshot")
        self.assertEqual(setup["Service"]["ExecStart"], "/usr/libexec/htpc-flatpak-setup")
        self.assertEqual(setup["Install"]["WantedBy"], "multi-user.target")

        update = configparser.ConfigParser(strict=False)
        update.read(REPO / "system_files/usr/lib/systemd/system/htpc-flatpak-update.service")
        self.assertEqual(update["Service"]["Type"], "oneshot")
        self.assertEqual(
            update["Service"]["ExecStart"],
            "/usr/bin/flatpak update --system -y --noninteractive",
        )

        timer = configparser.ConfigParser(strict=False)
        timer.read(REPO / "system_files/usr/lib/systemd/system/htpc-flatpak-update.timer")
        self.assertEqual(timer["Timer"]["OnCalendar"], "weekly")
        self.assertEqual(timer["Timer"]["RandomizedDelaySec"], "1h")
        self.assertEqual(timer["Timer"]["Persistent"], "true")
        self.assertEqual(timer["Install"]["WantedBy"], "timers.target")
