import importlib.util
import json
import sys
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("inventory", ROOT / "setup/inventory.py")
inventory = importlib.util.module_from_spec(spec)
spec.loader.exec_module(inventory)


class InventoryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)

    def test_only_plugin_ids_and_unit_names(self):
        panel = self.base / "cosmic/com.system76.CosmicPanel.Panel/v1"
        panel.mkdir(parents=True)
        (panel / "plugins_center").write_text('Some(["z.app", "a.app"])')
        (panel / "output").write_text("private")
        units = self.base / "systemd/user"
        wants = units / "default.target.wants"
        wants.mkdir(parents=True)
        (units / "one.service").write_text("private")
        (wants / "one.service").symlink_to("../one.service")
        data = inventory.desktop(self.base)
        self.assertEqual(list(data["panel_plugins"].values()), [["z.app", "a.app"]])
        self.assertEqual(data["local_units"], ["one.service"])
        self.assertEqual(data["wants"], ["default.target.wants/one.service"])
        self.assertNotIn("private", str(data))

    def test_cellar_and_tapped_formula(self):
        (self.base / "tool/1").mkdir(parents=True)
        (self.base / "lib/2").mkdir(parents=True)
        brewfile = self.base / "Brewfile"
        brewfile.write_text('brew "vendor/tap/tool"\nbrew "git"\n')
        data = inventory.brew_inventory(self.base, brewfile)
        self.assertEqual(data["missing"], ["git"])
        self.assertEqual(data["other_including_dependencies"], ["lib"])

    def test_missing_and_failing_commands_are_distinct(self):
        self.assertIsNone(inventory.query(["absent-inventory-test-tool"]))
        with self.assertRaises(subprocess.CalledProcessError):
            inventory.query(["false"])

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux inventory")
    def test_entrypoint_without_brew_or_live_package_managers(self):
        for name, command in {"bash": "/bin/bash",
                              "dirname": "/usr/bin/dirname", "python3": sys.executable}.items():
            (self.base / name).symlink_to(command)
        pacman = self.base / "pacman"
        pacman.write_text('#!/bin/sh\n[ "$*" = "-Qqe" ] || exit 1\necho z\necho a\n')
        pacman.chmod(0o755)
        config = self.base / "config/cosmic/test"
        config.mkdir(parents=True)
        env = {"HOME": str(self.base), "PATH": str(self.base),
               "XDG_CONFIG_HOME": str(self.base / "config")}
        result = subprocess.check_output([ROOT / "setup.sh", "inventory"], env=env)
        data = json.loads(result)
        self.assertEqual(data["pacman_explicit"], ["a", "z"])
        self.assertIsNone(data["apt_manual"])
        self.assertEqual(data["desktop"]["cosmic_components"], ["test"])
