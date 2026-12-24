"""Integration tests for local actions with synthetic data and isolated tools."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(sys.platform.startswith("linux"), "Linux desktop")
class WorkstationTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / "test user"
        self.bin = self.home / "bin"
        self.bin.mkdir(parents=True)
        for name in ("bash", "dirname"):
            (self.bin / name).symlink_to(shutil.which(name))
        (self.bin / "python3").symlink_to(sys.executable)
        self.log = self.home / "calls"
        for name in ("gio", "systemctl"):
            tool = self.bin / name
            tool.write_text('#!/bin/sh\nprintf "%s\\n" "$@" >> "$HOME/calls"\nexit "${RESULT:-0}"\n')
            tool.chmod(0o755)
        self.cfg = self.home / "settings"
        self.data = self.home / "data"
        self.base = self.home / "baseline"
        self.env = dict(HOME=str(self.home), PATH=str(self.bin), XDG_CONFIG_HOME=str(self.cfg),
                        XDG_DATA_HOME=str(self.data), XDG_DATA_DIRS=str(self.home / "shared"),
                        SYSBASELINE_DATA_DIR=str(self.base))
        self.queue = self.base / "alerts/pending.json"
        self.marker = self.home / "backup marker"
        self.health = self.base / "runs/2026-01-01T090000-health.json"

    def cli(self, *args, status=0):
        r = subprocess.run([ROOT / "bin/dotfiles", "desktop", *args], env=self.env,
                           capture_output=True, text=True, timeout=10)
        self.assertEqual(r.returncode, status, r.stdout + r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        return r.stdout

    def write(self, path, obj):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(obj))

    def healthy(self):
        self.write(self.base / "config.json", {"monitor_host": True, "backup_success_file": str(self.marker)})
        self.write(self.queue, {})
        self.write(self.health, {"tier": "health", "status": "ok"})
        self.marker.touch()

    def test_health_preserves_alerts_and_hides_details(self):
        self.healthy()
        warning = {"severity": "warning", "message": "private warning"}
        self.write(self.queue, {
            "first": {"alert": warning, "acked": False, "last_sent": "earlier"},
            "other": {"alert": warning, "acked": True},
            "third": {"alert": {"severity": "critical", "message": "private alert"}, "acked": False}})
        before = self.queue.read_bytes(), self.queue.stat().st_mtime_ns
        result = self.cli("health", "--json", "--check", status=1)
        self.assertNotIn("private", result)
        report = json.loads(result)
        self.assertEqual(report["level"], "critical")
        self.assertEqual(report["counts"], {"critical": 1, "warning": 1, "acknowledged": 1})
        details = self.cli("health", "--details")
        self.assertIn("private alert", details)
        self.assertEqual(details.count("private warning"), 1)
        self.assertEqual(before, (self.queue.read_bytes(), self.queue.stat().st_mtime_ns))
        self.assertFalse(self.log.exists())

    def test_unavailable_and_stale_inputs_never_report_ok(self):
        self.assertEqual(json.loads(self.cli("health", "--json"))["level"], "unknown")
        self.healthy()
        self.assertEqual(json.loads(self.cli("health", "--json", "--check"))["level"], "ok")
        for file, hours in [(self.queue, 4), (self.health, 49), (self.marker, 49), (self.marker, -1)]:
            with self.subTest(file=file, hours=hours):
                stamp = time.time() - 3600 * hours
                os.utime(file, (stamp, stamp))
                self.assertEqual(json.loads(self.cli("health", "--json", "--check", status=1))["level"],
                                 "unknown")
                file.touch()
        self.write(self.health, {"tier": "health", "status": "failed"})
        self.assertIn("did not pass", self.cli("health", "--check", status=1))
        self.queue.write_text("{")
        self.assertIn("queue unavailable", self.cli("health", "--check", status=1))

    def test_corrupt_entry_does_not_hide_critical_alert(self):
        self.healthy()
        self.write(self.queue, {"bad": {}, "valid": {"alert": {"severity": "critical"}, "acked": False}})
        report = json.loads(self.cli("health", "--json"))
        self.assertEqual(report["level"], "critical")
        self.assertTrue(report["issues"])

    def test_preflight_launch_group_and_local_override(self):
        override = self.cfg / "dotfiles/launchers.json"
        self.write(override, {"work": ["local.notes", "local.browser"]})
        apps = self.data / "applications"
        apps.mkdir(parents=True)
        (apps / "local.notes.desktop").touch()
        self.cli("work", status=1)
        self.assertFalse(self.log.exists())
        (apps / "local.browser.desktop").touch()
        self.assertIn("local.notes.desktop", self.cli("work", "--dry-run"))
        self.assertFalse(self.log.exists())
        self.cli("work")
        self.assertEqual(self.log.read_text().splitlines(),
                         ["launch", str(apps / "local.notes.desktop"),
                          "launch", str(apps / "local.browser.desktop")])
        self.write(override, {"work": ["../../bogus"]})
        self.cli("work", status=1)

    def test_services_are_explicit_user_requests(self):
        self.cli("backup", "--dry-run")
        self.cli("recover", "audio", "--dry-run")
        self.assertFalse(self.log.exists())
        self.cli("backup")
        self.cli("recover", "audio")
        prefix = ["--user", "--no-block", "start"]
        self.assertEqual(self.log.read_text().splitlines(), prefix + ["restic-home.service"] +
                         prefix + ["fix-hdmi-audio-output.service"])
        self.env["RESULT"] = "1"
        self.cli("backup", status=1)
        self.assertFalse(self.marker.exists())

    def test_focus_only_changes_dnd(self):
        path = self.cfg / "cosmic/com.system76.CosmicNotifications/v1/do_not_disturb"
        self.assertIn("off", self.cli("focus"))
        self.cli("focus", "on", "--dry-run")
        self.assertFalse(path.exists())
        self.cli("focus", "on")
        self.assertEqual(path.read_text(), "true")
        before = path.stat().st_ino
        self.cli("focus", "on")
        self.assertEqual(path.stat().st_ino, before)
        self.cli("focus", "off")
        self.assertEqual(path.read_text(), "false")
        path.write_text("unknown")
        self.cli("focus", "on", status=1)
        self.assertEqual(path.read_text(), "unknown")
        path.unlink()
        path.symlink_to(self.home / "elsewhere")
        self.cli("focus", "on", status=1)
        self.assertFalse(path.exists())

    def test_applet_service_lifecycle_is_opt_in(self):
        dotfiles = self.home / ".local/bin/dotfiles"
        dotfiles.parent.mkdir(parents=True)
        dotfiles.symlink_to(ROOT / "bin/dotfiles")
        unit = self.cfg / "systemd/user/dotfiles-applet@.service"
        preview = self.cli("applets", "enable", "both", "--dry-run")
        self.assertIn("enable --now dotfiles-applet@health.service dotfiles-applet@actions.service", preview)
        self.assertFalse(unit.exists())
        self.assertFalse(self.log.exists())
        unit.parent.mkdir(parents=True)
        unit.write_text("another service")
        self.cli("applets", "enable", "health", status=1)
        self.assertEqual(unit.read_text(), "another service")
        self.assertFalse(self.log.exists())
        unit.write_bytes((ROOT / "profiles" / unit.name).read_bytes())
        self.cli("applets", "disable", "actions")
        self.assertEqual(self.log.read_text().splitlines(),
                         ["--user", "disable", "--now", "dotfiles-applet@actions.service"])

    def test_display_action_uses_settings_launcher(self):
        launcher = self.data / "applications/com.system76.CosmicSettings.Displays.desktop"
        launcher.parent.mkdir(parents=True)
        launcher.touch()
        self.cli("recover", "displays")
        self.assertEqual(self.log.read_text().splitlines(), ["launch", str(launcher)])

    def test_develop_launches_only_ghostty(self):
        terminal = self.data / "applications/com.mitchellh.ghostty.desktop"
        terminal.parent.mkdir(parents=True)
        terminal.touch()
        self.cli("develop")
        self.assertEqual(self.log.read_text().splitlines(), ["launch", str(terminal)])

    def test_override_prefers_first_installed_alternative(self):
        self.write(self.cfg / "dotfiles/launchers.json",
                   {"develop": [["test.preferred", "test.fallback"]]})
        apps = self.data / "applications"
        apps.mkdir(parents=True)
        for name in ("test.fallback", "test.preferred"):
            path = apps / (name + ".desktop")
            path.touch()
            calls = self.cli("develop", "--dry-run").splitlines()
            self.assertEqual(len(calls), 1)
            self.assertIn(str(path), calls[0])
        self.assertFalse(self.log.exists())
