"""Exercise the CLI with disposable XDG roots and a local Flatpak double."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / "profiles/cosmic-v1.json").read_text())
APPS = json.loads((ROOT / "profiles/apps.json").read_text())


class ProfileTest(unittest.TestCase):
    def test_portable_settings(self):
        text = json.dumps(CONFIG)
        for token in ("Spawn(", "/home/", "/Users/", "XF86PowerOff", "edid", "pinned_workspaces"):
            self.assertNotIn(token, text)
        self.assertEqual(set(CONFIG["Comp"]), {"active_hint", "autotile", "autotile_behavior",
                                              "workspaces", "xkb_config"})
        panel = str(CONFIG["Panel.Panel"])
        for app in APPS["groups"]["panel"]["cosmic"]:
            self.assertIn(app, panel)

    def test_profiles(self):
        for profile, count in (("minimal", 4), ("desktop", 15), ("full", 21)):
            apps = [name for group in APPS["profiles"][profile]
                    for names in APPS["groups"][group].values() for name in names]
            self.assertEqual(len(set(apps)), count)
            self.assertEqual(len(apps), count)


@unittest.skipUnless(sys.platform.startswith("linux"), "Linux desktop")
class DesktopTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / "fresh home"
        self.home.mkdir()
        self.config = self.home / "custom config/cosmic"
        self.state = self.home / "custom state"
        self.bin = Path(tmp.name) / "bin"
        self.bin.mkdir()
        for name in ("bash", "dirname", "cat"):
            (self.bin / name).symlink_to(shutil.which(name))
        (self.bin / "python3").symlink_to(sys.executable)
        for names in APPS["commands"].values():
            for name in names:
                (self.bin / name).symlink_to("/bin/false")
        self.env = {"PATH": str(self.bin), "HOME": str(self.home),
                    "XDG_CONFIG_HOME": str(self.config.parent), "XDG_STATE_HOME": str(self.state)}
        stub = self.bin / "flatpak"
        stub.write_text("""#!/bin/sh
case "$1" in
    list) if [ -f "$HOME/apps" ]; then cat "$HOME/apps"; fi ;;
    remotes)
        [ "$2" = "--user" ] || exit 8
        if [ -z "$NO_FLATHUB" ]; then echo flathub; fi
        if [ -z "$NO_COSMIC" ]; then echo cosmic; fi ;;
    install)
        [ "$2 $3" = "--user --app" ] || exit 8
        echo "$*" >> "$HOME/log"
        shift 4
        for name in "$@"; do echo "$name" >> "$HOME/apps"; done ;;
    *) exit 7 ;;
esac
""")
        stub.chmod(0o755)

    def invoke(self, *args, success=True):
        result = subprocess.run([ROOT / "bin/dotfiles", "desktop", *args],
                                capture_output=True, text=True, env=self.env, timeout=10)
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        return result

    def test_rebuild_check_and_repeat(self):
        self.invoke("plan")
        self.invoke("check", success=False)
        self.assertEqual(list(self.home.iterdir()), [])
        self.invoke("apps")
        self.assertFalse(self.config.exists())
        self.invoke("apply")
        self.invoke("check")
        self.invoke("check", "--profile", "full", success=False)
        for name, fields in CONFIG.items():
            for key, value in fields.items():
                self.assertEqual((self.config / f"com.system76.Cosmic{name}/v1" / key).read_text(), value)
        before = {p: p.stat().st_mtime_ns for p in self.home.rglob("*")}
        self.invoke("apps")
        self.invoke("apply")
        self.assertEqual(before, {p: p.stat().st_mtime_ns for p in self.home.rglob("*")})
        self.assertEqual(len((self.home / "log").read_text().splitlines()), 2)

    def test_conflicts_backups_and_local_keys(self):
        mode = self.config / "com.system76.CosmicTheme.Mode/v1/is_dark"
        mode.parent.mkdir(parents=True)
        mode.write_text("false")
        shortcut = self.config / "com.system76.CosmicSettings.Shortcuts/v1/custom"
        shortcut.parent.mkdir(parents=True)
        shortcut.write_text("local-private-command")
        pinned = self.config / "com.system76.CosmicComp/v1/pinned_workspaces"
        pinned.parent.mkdir(parents=True)
        pinned.write_text("local-output")
        self.invoke("apply", success=False)
        self.assertEqual(len(list(self.config.iterdir())), 3)
        self.assertFalse(self.state.exists())
        result = self.invoke("apply", "--replace")
        self.assertNotIn("local-private-command", result.stdout)
        self.assertEqual(mode.read_text(), "true")
        self.assertEqual(next(self.state.rglob("is_dark")).read_text(), "false")
        self.assertEqual(shortcut.read_text(), "local-private-command")
        self.assertEqual(pinned.read_text(), "local-output")

    def test_no_writes_through_symlink(self):
        self.config.mkdir(parents=True)
        (self.config / "com.system76.CosmicPanel").symlink_to(self.home)
        self.invoke("apply", "--replace", success=False)
        self.assertFalse((self.home / "v1").exists())
        self.assertEqual(len(list(self.config.iterdir())), 1)

    def test_preflight_missing_remote_prevents_install(self):
        self.env["NO_COSMIC"] = "1"
        self.assertIn("cosmic.flatpakrepo", self.invoke("apps", success=False).stdout)
        self.assertFalse((self.home / "log").exists())

    def test_minimal_explains_runtime_source_without_requiring_it(self):
        self.env.update(NO_FLATHUB="1", NO_COSMIC="1")
        result = self.invoke("apps", "--profile", "minimal", success=False)
        self.assertIn("flathub.flatpakrepo", result.stdout)
        self.assertIn("cosmic.flatpakrepo", result.stdout)
        self.assertFalse((self.home / "log").exists())
        # A separately provisioned runtime needs no additional remote.
        del self.env["NO_COSMIC"]
        self.assertIn("flathub.flatpakrepo", self.invoke("plan", "--profile", "minimal").stdout)
        self.invoke("apps", "--profile", "minimal")
        self.assertNotIn("remote-add", self.invoke("plan", "--profile", "minimal").stdout)
