import configparser
import pathlib
import subprocess
import tempfile
import unittest

REPO = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = REPO / "system_files/usr/libexec/htpc-autologin-setup"


class TestAutologinSetup(unittest.TestCase):
    def _run(self, passwd_content: str, existing_conf: str | None = None):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = pathlib.Path(tmp)
            passwd = tmp_path / "passwd"
            passwd.write_text(passwd_content)
            conf = tmp_path / "sddm.conf.d/10-autologin.conf"
            if existing_conf is not None:
                conf.parent.mkdir(parents=True, exist_ok=True)
                conf.write_text(existing_conf)
            res = subprocess.run(
                [str(SCRIPT)],
                env={"PASSWD_FILE": str(passwd), "SDDM_AUTOLOGIN_CONF": str(conf), "PATH": "/usr/bin:/bin"},
                capture_output=True,
                text=True,
            )
            return res, conf.read_text() if conf.exists() else None

    def test_detects_first_regular_user_skipping_system_and_nobody(self):
        passwd = (
            "root:x:0:0:root:/root:/bin/bash\n"
            "sddm:x:988:988:SDDM:/var/lib/sddm:/sbin/nologin\n"
            "nobody:x:65534:65534:Nobody:/:/sbin/nologin\n"
            "htpc:x:1000:1000:HTPC:/home/htpc:/bin/bash\n"
            "second:x:1001:1001:Second:/home/second:/bin/bash\n"
        )
        res, conf_text = self._run(passwd)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIsNotNone(conf_text)
        cp = configparser.ConfigParser()
        cp.read_string(conf_text)
        self.assertEqual(cp["Autologin"]["User"], "htpc")
        self.assertEqual(cp["Autologin"]["Session"], "plasma-bigscreen-wayland")
        self.assertEqual(cp["Autologin"]["Relogin"], "false")

    def test_preserves_existing_admin_autologin_config(self):
        existing = "[Autologin]\nUser=customuser\nSession=plasma-bigscreen-wayland\nRelogin=true\n"
        res, conf_text = self._run("htpc:x:1000:1000::/home/htpc:/bin/bash\n", existing_conf=existing)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(conf_text, existing)

    def test_exits_cleanly_when_no_regular_user_exists(self):
        passwd = "root:x:0:0::/root:/bin/bash\nnobody:x:65534:65534::/:/sbin/nologin\n"
        res, conf_text = self._run(passwd)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIsNone(conf_text)

    def test_default_sddm_conf_and_service_ordering(self):
        sddm = configparser.ConfigParser()
        sddm.read(REPO / "system_files/usr/lib/sddm/sddm.conf.d/10-bigscreen.conf")
        self.assertEqual(sddm["Autologin"]["Session"], "plasma-bigscreen-wayland")
        self.assertEqual(sddm["Autologin"]["Relogin"], "false")

        unit = configparser.ConfigParser(strict=False)
        unit.read(REPO / "system_files/usr/lib/systemd/system/htpc-autologin-setup.service")
        self.assertIn("display-manager.service", unit["Unit"]["Before"])
        self.assertEqual(unit["Unit"]["ConditionPathExists"], "!/etc/sddm.conf.d/10-autologin.conf")
        self.assertEqual(unit["Service"]["Type"], "oneshot")
        self.assertEqual(unit["Service"]["ExecStart"], "/usr/libexec/htpc-autologin-setup")
        self.assertEqual(unit["Install"]["WantedBy"], "graphical.target")
