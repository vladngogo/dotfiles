"""Exercise the private host command without contacting a running user manager."""
import json
import os
from pathlib import Path
import platform
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(platform.system() == "Linux" and os.geteuid() != 0, "regular Linux user")
class HostTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / "user home"
        self.config = self.home / "settings/dotfiles/host.json"
        self.config.parent.mkdir(parents=True)
        self.state = self.home / "state"
        self.env = dict(HOME=str(self.home), PATH=os.environ["PATH"],
                        XDG_CONFIG_HOME=str(self.home / "settings"), XDG_STATE_HOME=str(self.state))
        self.script = self.home / "bin/helper"
        self.script.parent.mkdir()
        self.script.write_bytes(b"private\r\n")
        self.script.chmod(0o700)
        self.units = self.home / "settings/systemd/user"
        self.unit = self.units / "helper.service"
        self.link = self.units / "default.target.wants/helper.service"
        self.link.parent.mkdir(parents=True)
        self.unit.write_text("unit data")
        self.link.symlink_to("../helper.service")
        self.data = dict(hostname=platform.node(), home=str(self.home),
                         user=["bin/helper", "settings/systemd/user/helper.service"],
                         reference=[], enabled=["default.target.wants/helper.service"],
                         masked=[], kernel=[])
        self.write_config()

    def write_config(self):
        self.config.write_text(json.dumps(self.data))
        self.config.chmod(0o600)

    def run_host(self, *args, success=True):
        result = subprocess.run([ROOT / "setup.sh", "host", *args], env=self.env,
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        self.assertNotIn("unit data", result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result

    def test_capture_check_and_restore(self):
        self.run_host("plan")
        self.assertFalse(self.state.exists())
        self.run_host("capture")
        saved, = self.state.rglob("*.json")
        self.assertEqual(saved.stat().st_mode & 0o777, 0o600)
        self.run_host("check", "--snapshot", saved)
        self.script.unlink()
        self.unit.unlink()
        self.run_host("check", success=False)
        self.run_host("restore")
        self.assertEqual(self.script.read_bytes(), b"private\r\n")
        self.assertEqual(self.script.stat().st_mode & 0o777, 0o700)
        self.assertEqual(self.unit.stat().st_mode & 0o777, 0o600)
        before = self.unit.stat().st_ino
        self.run_host("restore")
        self.assertEqual(before, self.unit.stat().st_ino)
        self.link.unlink()
        self.run_host("restore", success=False)
        self.assertFalse(self.link.is_symlink())

    def test_conflicts_block_partial_restore(self):
        self.run_host("capture")
        self.script.unlink()
        self.unit.write_text("new settings")
        self.run_host("restore", success=False)
        self.assertFalse(self.script.exists())
        self.assertEqual(self.unit.read_text(), "new settings")

    def test_snapshot_cannot_choose_destination(self):
        self.run_host("capture")
        saved, = self.state.rglob("*.json")
        self.script.unlink()
        saved.chmod(0o644)
        self.run_host("restore", success=False)
        saved.chmod(0o600)
        snapshot = json.loads(saved.read_text())
        snapshot["files"]["extra"] = snapshot["files"]["bin/helper"]
        saved.write_text(json.dumps(snapshot))
        self.run_host("restore", success=False)
        self.assertFalse(self.script.exists())
        self.assertFalse((self.home / "extra").exists())

    def test_reject_unsafe_sources_and_other_hosts(self):
        for field, value in (("hostname", "different-" + platform.node()), ("home", "/other"),
                             ("user", ["../outside"]), ("user", ["/etc/hosts"]),
                             ("user", ["settings/systemd/user/default.target.wants/helper.service"]),
                             ("reference", ["/etc/../var/example"]), ("enabled", ["../file"]),
                             ("masked", ["missing-test.target"]), ("kernel", ["missing-test=enabled"])):
            with self.subTest(field=field):
                old = self.data[field]
                self.data[field] = value
                self.write_config()
                self.run_host("capture", success=False)
                self.data[field] = old
        self.assertFalse(self.state.exists())

    def test_system_references_never_restored(self):
        self.data["reference"] = ["/etc/hosts"]
        self.write_config()
        self.run_host("capture")
        saved, = self.state.rglob("*.json")
        snapshot = json.loads(saved.read_text())
        snapshot["files"]["/etc/hosts"]["text"] = "different"
        saved.write_text(json.dumps(snapshot))
        self.script.unlink()
        result = self.run_host("restore", success=False)
        self.assertIn("Changed or missing: /etc/hosts", result.stdout)
        self.assertFalse(self.script.exists())
