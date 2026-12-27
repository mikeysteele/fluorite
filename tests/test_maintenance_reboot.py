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

    def test_does_not_reboot_on_rpm_ostree_no_staged_or_malformed_json(self):
        res, called = self._run_reboot_check(None, '{"deployments":[{"staged":false},{"booted":true}]}')
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(called, "")

        res, called = self._run_reboot_check(None, "not-json-output")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(called, "")

    def test_does_not_reboot_when_neither_tool_is_present(self):
        res, called = self._run_reboot_check(None, None)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(called, "")

    def test_fails_loudly_when_jq_is_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = pathlib.Path(tmp)
            reboot_log = tmp_path / "reboot.log"
            fake_systemctl = tmp_path / "systemctl"
            fake_systemctl.write_text(f'#!/usr/bin/env bash\necho "$@" >> "{reboot_log}"\n')
            fake_systemctl.chmod(0o755)
            fake_bootc = tmp_path / "bootc"
            fake_bootc.write_text('#!/usr/bin/env bash\necho \'{"status":{"staged":{}}}\'\n')
            fake_bootc.chmod(0o755)
            empty_bin = tmp_path / "empty-bin"
            empty_bin.mkdir()

            env = {
                "SYSTEMCTL_BIN": str(fake_systemctl),
                "BOOTC_BIN": str(fake_bootc),
                "PATH": str(empty_bin),
            }
            res = subprocess.run(["/usr/bin/bash", str(SCRIPT)], env=env, capture_output=True, text=True)
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("jq", res.stderr)
            self.assertFalse(reboot_log.exists())

    def test_stage_only_dropin_and_maintenance_timer_and_tuning_files(self):
        dropin = (REPO / "system_files/usr/lib/systemd/system/bootc-fetch-apply-updates.service.d/10-stage-only.conf").read_text()
        self.assertIn("ExecStart=\nExecStart=/usr/bin/bootc upgrade --quiet", dropin)
        self.assertNotIn("--apply", dropin)

        timer = configparser.ConfigParser(strict=False)
        timer.read(REPO / "system_files/usr/lib/systemd/system/htpc-maintenance-reboot.timer")
        self.assertEqual(timer["Timer"]["OnCalendar"], "*-*-* 04:00:00")
        self.assertEqual(timer["Timer"]["RandomizedDelaySec"], "10m")
        self.assertEqual(timer["Install"]["WantedBy"], "timers.target")

        service = configparser.ConfigParser(strict=False)
        service.read(REPO / "system_files/usr/lib/systemd/system/htpc-maintenance-reboot.service")
        self.assertEqual(service["Service"]["Type"], "oneshot")
        self.assertEqual(service["Service"]["ExecStart"], "/usr/libexec/htpc-maintenance-reboot")

        zram = configparser.ConfigParser(strict=False)
        zram.read(REPO / "system_files/usr/lib/systemd/zram-generator.conf")
        self.assertEqual(zram["zram0"]["zram-size"], "min(ram, 8192)")
        self.assertEqual(zram["zram0"]["compression-algorithm"], "zstd")
        self.assertEqual(zram["zram0"]["swap-priority"], "100")

        tuned = configparser.ConfigParser(strict=False)
        tuned.read(REPO / "system_files/usr/lib/tuned/profiles/balanced-htpc/tuned.conf")
        self.assertEqual(tuned["main"]["include"], "balanced")
        self.assertEqual(tuned["sysctl"]["kernel.sched_autogroup_enabled"], "1")
        self.assertIn("vm.dirty_ratio", tuned["sysctl"])
        self.assertIn("vm.dirty_background_ratio", tuned["sysctl"])

        sysctl = (REPO / "system_files/usr/lib/sysctl.d/99-htpc-performance.conf").read_text()
        self.assertIn("vm.swappiness = 100", sysctl)
        self.assertIn("vm.vfs_cache_pressure = 50", sysctl)
        self.assertIn("vm.max_map_count = 1048576", sysctl)
        self.assertIn("vm.page-cluster = 0", sysctl)
        self.assertIn("net.core.default_qdisc = fq", sysctl)
        self.assertIn("net.ipv4.tcp_congestion_control = bbr", sysctl)

        tweaks_path = REPO / "build_files/40-tweaks.sh"
        res = subprocess.run(["bash", "-n", str(tweaks_path)], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)

        tweaks = tweaks_path.read_text()
        for unit in (
            "sshd.service",
            "bluetooth.service",
            "tuned.service",
            "htpc-autologin-setup.service",
            "htpc-flatpak-setup.service",
            "htpc-maintenance-reboot.timer",
            "htpc-flatpak-update.timer",
            "bootc-fetch-apply-updates.timer",
        ):
            self.assertIn(unit, tweaks)
        self.assertIn("rpm-ostreed-automatic.timer", tweaks)
        self.assertIn("balanced-htpc", tweaks)
        self.assertIn("/etc/tuned/profile_mode", tweaks)
        self.assertIn("manual", tweaks)
        self.assertIn("command -v jq", tweaks)
        self.assertNotIn("|| true", tweaks)
        self.assertNotIn("PasswordAuthentication no", tweaks)
