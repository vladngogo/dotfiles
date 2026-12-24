"""Exercise the installer in isolated homes without network or host installs."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class InstallTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.home = self.base / "home with spaces"
        self.home.mkdir()
        self.bin = self.base / "bin"
        self.bin.mkdir()
        self.tmpdir = self.base / "downloads"
        self.tmpdir.mkdir()
        # An allowlisted PATH prevents a host Corgi or tree-sitter from masking
        # the fresh-install path, and ensures curl can never reach the network.
        for command in ("bash", "basename", "dirname", "date", "mkdir", "mv",
                        "ln", "rm", "readlink", "install", "cat", "chmod", "mktemp",
                        "python3"):
            (self.bin / command).symlink_to(shutil.which(command))
        for command in ("sha256sum", "shasum"):
            if path := shutil.which(command):
                (self.bin / command).symlink_to(path)
        self.env = {
            "HOME": str(self.home),
            "PATH": str(self.bin),
            "TERM": "xterm-256color",
            "SHELL": str(self.bin / "bash"),
            "TMPDIR": str(self.tmpdir),
        }
        self.viewer = self.home / ".local/state/corgi/viewer.json"
        self.launcher = self.home / ".local/bin/corgi"
        self.installer = self.home / "fake-installer.sh"
        self.installer.write_text("""set -eu
printf 'ran\n' > "$HOME/installer-ran"
[ "$TERM" = dumb ]
[ "${FAKE_INSTALL_FAIL:-0}" = 0 ]
mkdir -p "$HOME/.local/bin"
printf '#!/bin/sh\nexit 0\n' > "$HOME/.local/bin/corgi"
chmod 755 "$HOME/.local/bin/corgi"
""")
        # Substitute only the pinned digest in an isolated checkout so tests
        # exercise real hashing of the fixture rather than mocking verification.
        self.dotfiles = self.base / "dotfiles"
        self.dotfiles.mkdir()
        for directory in ("bin", "corgi", "nvim", "agents", "claude", "opencode"):
            (self.dotfiles / directory).symlink_to(ROOT / directory)
        digest = hashlib.sha256(self.installer.read_bytes()).hexdigest()
        script, replacements = re.subn(r'expected="[0-9a-f]{64}"',
                                      f'expected="{digest}"', (ROOT / "install.sh").read_text())
        self.assertEqual(replacements, 1)
        (self.dotfiles / "install.sh").write_text(script)
        self.executable(self.bin / "curl", """#!/bin/sh
set -eu
printf '%s\n' "$*" >> "$HOME/curl.log"
while [ "$#" -gt 0 ]; do
    if [ "$1" = -o ]; then
        output=$2
        shift
    fi
    shift
done
cat "$HOME/fake-installer.sh" > "$output"
exit "${FAKE_CURL_FAIL:-0}"
""")

    def executable(self, path, content="#!/bin/sh\nexit 0\n"):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        path.chmod(0o755)

    def run_install(self, success=True):
        result = subprocess.run(
            [str(self.bin / "bash"), str(self.dotfiles / "install.sh")],
            env=self.env, capture_output=True, text=True, timeout=30,
        )
        if success:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(list(self.tmpdir.iterdir()), "download staging directory leaked")
        return result

    def test_tree_sitter_checks_binary_architecture(self):
        for command in ("awk", "grep"):
            (self.bin / command).symlink_to(shutil.which(command))
        self.executable(self.bin / "tree-sitter", "#!/bin/sh\necho 'tree-sitter 0.27.0'\n")
        self.executable(self.bin / "uname", '#!/bin/sh\necho "$HOST_CPU"\n')
        self.executable(self.bin / "file", """#!/bin/sh
case "$1" in
    -*L*) echo "$FILE_TYPE" ;;
    *) echo 'symbolic link to ../bin/tree-sitter' ;;
esac
""")
        for arch, description, mismatch in (
            ("x86_64", "ELF 64-bit LSB pie executable, x86-64, version 1", False),
            ("aarch64", "ELF 64-bit LSB executable, ARM aarch64", False),
            ("arm64", "Mach-O 64-bit executable x86_64", True),
            ("arm64", "Mach-O universal binary [x86_64] [arm64]", False),
            ("arm64", "POSIX shell script, ASCII text executable", False),
        ):
            with self.subTest(arch=arch, description=description):
                self.env.update(HOST_CPU=arch, FILE_TYPE=description)
                output = self.run_install().stdout
                self.assertIn("tree-sitter 0.27.0 OK", output)
                self.assertEqual("incompatible architecture" in output, mismatch)

    def test_fresh_install_seeds_preferences_and_links_configs(self):
        self.run_install()
        self.assertTrue(os.access(self.launcher, os.X_OK))
        self.assertRegex((self.home / "curl.log").read_text(),
                         r"https://corgi\.computer/releases/[^/]+/install\.sh")
        self.assertEqual(json.loads(self.viewer.read_text()), {
            "preset": "corgi", "prefix": "ctrl_a", "theme": "corgi",
            "onboarding_complete": False,
        })
        self.assertFalse(self.viewer.is_symlink())
        self.assertEqual(self.viewer.stat().st_mode & 0o777, 0o600)
        for target, source in ((".config/nvim/init.lua", "nvim/init.lua"),
                               (".local/bin/corgi-annotate", "corgi/bin/corgi-annotate"),
                               (".local/bin/keystash", "bin/keystash"),
                               (".config/opencode/skills/build-evals", "agents/skills/build-evals")):
            self.assertEqual((self.home / target).resolve(), ROOT / source)
        settings = self.home / ".claude/settings.json"
        self.assertFalse(settings.is_symlink())
        self.assertEqual(json.loads(settings.read_text()), self.repo_settings())
        self.assertFalse((self.home / ".tmux.conf").is_symlink())
        canonical, targets = self.instruction_targets()
        self.assertEqual(canonical.read_text(),
                         (ROOT / "agents/seed.md").read_text())
        self.assertFalse(canonical.is_symlink())
        for target in targets:
            self.assertEqual(os.readlink(target), str(canonical))
        self.assertFalse((self.home / ".claude/AGENTS.md").exists())

    def instruction_targets(self):
        config = Path(self.env.get("XDG_CONFIG_HOME", self.home / ".config"))
        canonical = config / "agent-instructions/AGENTS.md"
        return canonical, (self.home / ".claude/CLAUDE.md",
                           self.home / ".codex/AGENTS.md",
                           config / "opencode/AGENTS.md")

    def test_existing_local_instructions_survive_repeated_installs(self):
        self.env["XDG_CONFIG_HOME"] = str(self.home / "custom config")
        canonical, targets = self.instruction_targets()
        for path in (canonical, *targets):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("Machine-local instructions\n")
            path.chmod(0o600)
        self.run_install()
        self.run_install()
        for path in (canonical, *targets):
            self.assertFalse(path.is_symlink())
            self.assertEqual(path.read_text(), "Machine-local instructions\n")
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertFalse(list(path.parent.glob(f"{path.name}.bak.*")))

    def test_canonical_seeded_when_tool_entry_points_exist(self):
        # Hand-written claude/codex files must not block seeding the canonical;
        # otherwise the opencode link points at a file that never appears.
        self.env["XDG_CONFIG_HOME"] = str(self.home / "custom config")
        canonical, targets = self.instruction_targets()
        for target in targets[:2]:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("My own instructions\n")
        self.run_install()
        self.run_install()
        self.assertEqual(canonical.read_text(),
                         (ROOT / "agents/seed.md").read_text())
        for target in targets[:2]:
            self.assertFalse(target.is_symlink())
            self.assertEqual(target.read_text(), "My own instructions\n")
        self.assertEqual(os.readlink(targets[2]), str(canonical))
        self.assertTrue(targets[2].exists())

    def test_foreign_instruction_symlinks_are_preserved(self):
        local = self.home / "my-instructions.md"
        local.write_text("My rules\n")
        for target in self.instruction_targets()[1]:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.symlink_to(local)
        self.run_install()
        self.run_install()
        for target in self.instruction_targets()[1]:
            self.assertEqual(os.readlink(target), str(local))
        self.assertEqual(local.read_text(), "My rules\n")

    def test_repo_instruction_links_migrate_to_the_machine_canonical(self):
        self.env["XDG_CONFIG_HOME"] = str(self.home / "custom config")
        canonical, targets = self.instruction_targets()
        sources = {targets[0]: self.dotfiles / "claude/CLAUDE.md",
                   targets[1]: self.dotfiles / "agents/AGENTS.md",
                   targets[2]: self.dotfiles / "agents/AGENTS.md"}
        legacy = self.home / ".claude/AGENTS.md"
        legacy.parent.mkdir(parents=True)
        legacy.symlink_to(self.dotfiles / "agents/AGENTS.md")
        for target, source in sources.items():
            target.parent.mkdir(parents=True, exist_ok=True)
            target.symlink_to(source)
        self.run_install()
        self.assertFalse(legacy.exists() or legacy.is_symlink())
        self.assertEqual(canonical.read_text(),
                         (ROOT / "agents/seed.md").read_text())
        for target in targets:
            self.assertEqual(os.readlink(target), str(canonical))
        for path in (*targets, legacy):
            self.assertFalse(list(path.parent.glob(f"{path.name}.bak.*")))
        before = sorted(str(p) for p in self.home.rglob("*"))
        self.run_install()
        self.assertEqual(sorted(str(p) for p in self.home.rglob("*")), before)

    def repo_settings(self):
        return json.loads((ROOT / "claude/settings.json").read_text())

    def test_opencode_retires_stale_links_and_preserves_preferences(self):
        config = self.home / "custom config/opencode"
        config.mkdir(parents=True)
        self.env["XDG_CONFIG_HOME"] = str(config.parent)
        for name in ("opencode.jsonc", "skills", "architect-handoff",
                     "agents/architect.md", "agents/builder.md"):
            path = config / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.symlink_to(self.dotfiles / "opencode" / name)
        (config / "herdr-opencode").mkdir()
        (config / "herdr-opencode/tui.js").write_text(
            "// installed by herdr\n// HERDR_INTEGRATION_ID=opencode-tui-v2\n")
        cli = config / "cli.json"
        original = {"diffs": {"wrap": "word"}, "plugins": [
            "./architect-handoff", "./herdr-opencode", "my-plugin"]}
        cli.write_text(json.dumps(original))
        self.run_install()
        self.assertEqual(json.loads(cli.read_text()), {
            "diffs": {"wrap": "word"}, "plugins": ["my-plugin"]})
        self.assertEqual(json.loads(next((config / "retired").glob("*/cli.json")).read_text()), original)
        self.assertFalse((config / "opencode.jsonc").is_symlink())
        for path in config.rglob("*"):
            if "retired" not in path.parts and path.is_symlink():
                self.assertTrue(path.exists(), str(path))
        before = sorted(str(p) for p in config.rglob("*"))
        self.run_install()
        self.assertEqual(sorted(str(p) for p in config.rglob("*")), before)

    def test_opencode_preserves_custom_config_and_unowned_plugins(self):
        config = self.home / ".config/opencode"
        (config / "herdr-opencode").mkdir(parents=True)
        custom = config / "opencode.jsonc"
        custom.write_text('{"model": "custom/model"}\n')
        plugin = config / "herdr-opencode/tui.js"
        plugin.write_text("// personal plugin\n")
        cli = config / "cli.json"
        cli.write_text('{"plugins": ["./herdr-opencode"]}\n')
        self.run_install()
        self.assertEqual(custom.read_text(), '{"model": "custom/model"}\n')
        self.assertEqual(plugin.read_text(), "// personal plugin\n")
        self.assertEqual(cli.read_text(), '{"plugins": ["./herdr-opencode"]}\n')

    def test_opencode_unmanaged_skills_link_fails_before_changes(self):
        config = self.home / ".config/opencode"
        config.mkdir(parents=True)
        personal = self.home / "personal-skills"
        personal.mkdir()
        (config / "skills").symlink_to(personal)
        instructions = config / "AGENTS.md"
        instructions.write_text("personal instructions\n")
        stale = config / "architect-handoff"
        stale.symlink_to(self.dotfiles / "opencode/architect-handoff")
        cli = config / "cli.json"
        original = '{"plugins": ["./architect-handoff"]}\n'
        cli.write_text(original)
        result = self.run_install(success=False)
        self.assertIn("unmanaged symlink", result.stderr)
        self.assertEqual(instructions.read_text(), "personal instructions\n")
        self.assertFalse(instructions.is_symlink())
        self.assertEqual(cli.read_text(), original)
        self.assertTrue(stale.is_symlink())
        self.assertEqual((config / "skills").resolve(), personal)
        self.assertFalse((config / "retired").exists())

    def test_opencode_herdr_cleanup_preserves_custom_legacy_settings(self):
        for extra_settings in (False, True):
            with self.subTest(extra_settings=extra_settings):
                config = self.home / f"config-{extra_settings}/opencode"
                (config / "plugins").mkdir(parents=True)
                self.env["XDG_CONFIG_HOME"] = str(config.parent)
                for name, marker in (
                    ("plugins/herdr-agent-state.js", "opencode"),
                    ("herdr-tui-session.js", "opencode-tui"),
                ):
                    (config / name).write_text(
                        f"// installed by herdr\n// HERDR_INTEGRATION_ID={marker}\n")
                legacy = config / "tui.jsonc"
                settings = {"plugin": ["./herdr-tui-session.js"]}
                if extra_settings:
                    settings["theme"] = "personal-theme"
                original = json.dumps(settings) + "\n"
                legacy.write_text(original)
                self.run_install()
                archives = list((config / "retired").iterdir())
                self.assertEqual(len(archives), 1)
                for name in ("plugins/herdr-agent-state.js", "herdr-tui-session.js"):
                    self.assertFalse((config / name).exists())
                    self.assertTrue((archives[0] / name).is_file())
                if extra_settings:
                    self.assertEqual(legacy.read_text(), original)
                else:
                    self.assertFalse(legacy.exists())
                    self.assertEqual((archives[0] / "tui.jsonc").read_text(), original)

    def test_settings_merge_keeps_local_entries_and_is_idempotent(self):
        self.executable(self.launcher)
        settings = self.home / ".claude/settings.json"
        settings.parent.mkdir(parents=True)
        corgi = {"hooks": [{"type": "command", "command": "corgi hook claude"}]}
        repo = self.repo_settings()
        shared_deny = repo["permissions"]["deny"][0]
        settings.write_text(json.dumps({
            "theme": "auto",
            "env": {"LOCAL_PROVIDER_TOKEN": "keep-on-this-machine"},
            "permissions": {"deny": [shared_deny, "Read(~/local-only)"]},
            "hooks": {"PreToolUse": [corgi], "Stop": [corgi]},
        }))
        settings.chmod(0o644)
        self.run_install()
        merged = json.loads(settings.read_text())
        self.assertEqual(merged["theme"], "auto")
        self.assertEqual(merged["env"], {"LOCAL_PROVIDER_TOKEN": "keep-on-this-machine"})
        self.assertEqual(merged["hooks"]["Stop"], [corgi])
        self.assertEqual(merged["hooks"]["PreToolUse"],
                         [corgi] + repo["hooks"]["PreToolUse"])
        deny = merged["permissions"]["deny"]
        self.assertEqual(deny[:2], [shared_deny, "Read(~/local-only)"])
        self.assertEqual(len(deny), len(set(deny)))
        self.assertTrue(set(repo["permissions"]["deny"]) <= set(deny))
        self.assertEqual(settings.stat().st_mode & 0o777, 0o644)
        first = settings.read_text()
        self.run_install()
        self.assertEqual(settings.read_text(), first)
        self.assertFalse(list(settings.parent.glob("*.bak.*")))
        self.assertFalse(list(settings.parent.glob(".settings.json.*")))

    def test_settings_link_from_old_installer_becomes_a_copy(self):
        self.executable(self.launcher)
        settings = self.home / ".claude/settings.json"
        settings.parent.mkdir(parents=True)
        settings.symlink_to(self.dotfiles / "claude/settings.json")
        self.run_install()
        self.assertFalse(settings.is_symlink())
        self.assertEqual(json.loads(settings.read_text()), self.repo_settings())

    def test_settings_merge_keys_hooks_by_command(self):
        self.executable(self.launcher)
        settings = self.home / ".claude/settings.json"
        settings.parent.mkdir(parents=True)
        guard = self.repo_settings()["hooks"]["PreToolUse"][0]["hooks"][0]
        mine = {"type": "command", "command": "my-check"}
        # The guard already runs, regrouped under a different matcher.
        regrouped = {"matcher": "Bash|Edit", "hooks": [mine, guard]}
        settings.write_text(json.dumps({"hooks": {"PreToolUse": [regrouped]}}))
        self.run_install()
        merged = json.loads(settings.read_text())
        self.assertEqual(merged["hooks"]["PreToolUse"], [regrouped])

    def test_settings_symlink_elsewhere_stops_install_untouched(self):
        self.executable(self.launcher)
        settings = self.home / ".claude/settings.json"
        settings.parent.mkdir(parents=True)
        elsewhere = self.home / "my-settings.json"
        elsewhere.write_text('{"theme": "dark"}\n')
        settings.symlink_to(elsewhere)
        result = self.run_install(success=False)
        self.assertIn("symlink to somewhere else", result.stderr)
        self.assertEqual(os.readlink(settings), str(elsewhere))
        self.assertEqual(elsewhere.read_text(), '{"theme": "dark"}\n')

    def test_invalid_settings_stop_install_untouched(self):
        self.executable(self.launcher)
        settings = self.home / ".claude/settings.json"
        settings.parent.mkdir(parents=True)
        settings.write_text("{not json")
        result = self.run_install(success=False)
        self.assertIn("not valid JSON", result.stderr)
        self.assertEqual(settings.read_text(), "{not json")

    def test_existing_corgi_on_path_skips_download(self):
        self.executable(self.bin / "corgi")
        self.run_install()
        self.assertFalse((self.home / "curl.log").exists())
        self.assertTrue(self.viewer.exists())

    def test_foreign_config_links_are_backed_up_and_reinstall_is_idempotent(self):
        target = self.home / ".config/nvim/init.lua"
        target.parent.mkdir(parents=True)
        original = self.home / "my-nvim.lua"
        original.write_text("-- personal config\n")
        target.symlink_to(original)
        self.run_install()
        backups = list(target.parent.glob("init.lua.bak.*"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].resolve(), original)
        self.assertEqual(original.read_text(), "-- personal config\n")
        self.run_install()
        self.assertEqual(list(target.parent.glob("init.lua.bak.*")), backups)

    def test_nvim_respects_xdg_and_app_name(self):
        config = self.home / "my configs"
        self.env.update(XDG_CONFIG_HOME=str(config), NVIM_APPNAME="work-nvim")
        self.run_install()
        self.assertEqual((config / "work-nvim/init.lua").resolve(), ROOT / "nvim/init.lua")
        self.assertFalse((self.home / ".config/nvim").exists())

    def test_existing_local_launcher_off_path_skips_download(self):
        self.executable(self.launcher)
        self.run_install()
        self.assertFalse((self.home / "curl.log").exists())

    def test_xdg_preferences_and_session_state_survive_repeated_installs(self):
        self.executable(self.launcher)
        state = self.base / "custom state" / "corgi"
        state.mkdir(parents=True)
        self.env["XDG_STATE_HOME"] = str(state.parent)
        self.run_install()
        viewer = state / "viewer.json"
        self.assertTrue(viewer.is_file())
        self.assertFalse(self.viewer.exists())
        saved = '{"prefix":"ctrl_b","onboarding_complete":true,"future_option":42}\n'
        viewer.write_text(saved)
        workspace = state / "workspaces.json"
        workspace.write_text('{"local":"session"}\n')
        self.run_install()
        self.run_install()
        self.assertEqual(viewer.read_text(), saved)
        self.assertEqual(workspace.read_text(), '{"local":"session"}\n')
        self.assertFalse(list(state.glob("*.bak.*")))

    def test_removes_old_repo_link_even_when_dangling(self):
        self.executable(self.launcher)
        old = self.home / ".tmux.conf"
        old.symlink_to(self.dotfiles / "tmux/tmux.conf")
        self.run_install()
        self.assertFalse(old.is_symlink())
        self.assertFalse(old.exists())

    def test_preserves_unmanaged_tmux_config_and_links(self):
        self.executable(self.launcher)
        old = self.home / ".tmux.conf"
        old.write_text("personal configuration\n")
        self.run_install()
        self.assertEqual(old.read_text(), "personal configuration\n")
        old.unlink()
        custom = self.home / "custom-tmux.conf"
        custom.write_text("personal configuration\n")
        old.symlink_to(custom)
        self.run_install()
        self.assertTrue(old.is_symlink())
        self.assertEqual(old.resolve(), custom)
        self.assertEqual(custom.read_text(), "personal configuration\n")

    def test_preserves_existing_viewer_symlink(self):
        self.executable(self.launcher)
        self.viewer.parent.mkdir(parents=True)
        missing = self.home / "external-viewer.json"
        self.viewer.symlink_to(missing)
        self.run_install()
        self.assertTrue(self.viewer.is_symlink())
        self.assertEqual(os.readlink(self.viewer), str(missing))
        self.assertFalse(missing.exists())

    def test_download_or_install_failure_stops_before_config_changes(self):
        old = self.home / ".tmux.conf"
        old.symlink_to(self.dotfiles / "tmux/tmux.conf")
        for failure in ("FAKE_CURL_FAIL", "FAKE_INSTALL_FAIL"):
            with self.subTest(failure=failure):
                self.env[failure] = "1"
                self.run_install(success=False)
                self.env.pop(failure)
                self.assertFalse(self.viewer.exists())
                self.assertTrue(old.is_symlink())
                self.assertFalse((self.home / ".config/nvim").exists())
                self.assertEqual((self.home / "installer-ran").exists(),
                                 failure == "FAKE_INSTALL_FAIL")

    def test_checksum_mismatch_never_executes_download(self):
        self.installer.write_text(self.installer.read_text() + "# changed upstream\n")
        result = self.run_install(success=False)
        self.assertIn("checksum mismatch", result.stderr)
        self.assertFalse((self.home / "installer-ran").exists())
        self.assertFalse(self.viewer.exists())

    def test_missing_checksum_tools_never_executes_download(self):
        for command in ("sha256sum", "shasum"):
            (self.bin / command).unlink(missing_ok=True)
        result = self.run_install(success=False)
        self.assertIn("requires sha256sum or shasum", result.stderr)
        self.assertFalse((self.home / "installer-ran").exists())
        self.assertFalse(self.viewer.exists())

    def test_shasum_fallback_verifies_download(self):
        if not (self.bin / "shasum").exists():
            self.skipTest("shasum is not installed")
        (self.bin / "sha256sum").unlink(missing_ok=True)
        self.run_install()
        self.assertTrue(os.access(self.launcher, os.X_OK))


if __name__ == "__main__":
    unittest.main()
