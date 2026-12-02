"""Repo policy: dotfiles tracks no agent rulesets.

Global instructions are machine-local (README, "Agents" section). A tracked
AGENTS.md/CLAUDE.md would drift back into the repo, so this test fails the
build if one appears. agents/seed.md is the only instruction content allowed:
a small, agnostic starter seeded onto new machines.
"""
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

RULESET_NAMES = {"AGENTS.md", "CLAUDE.md", "AGENTS.local.md", "CLAUDE.local.md"}
SHELL_SHEBANG = re.compile(r"^#!.*[/ ](ba|da|k|z)?sh([\s]|$)")


def tracked_shell_scripts() -> set[str]:
    """Every tracked shell script, by suffix or by shebang.

    Deliberately independent of the Makefile's own derivation, so a change to
    that pattern that narrows coverage fails here.
    """
    tracked = subprocess.run(
        ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True,
        check=True).stdout.splitlines()
    found = set()
    for name in tracked:
        if name.endswith((".sh", ".bash")):
            found.add(name)
            continue
        try:
            first = (ROOT / name).read_text(errors="replace").split("\n", 1)[0]
        except (OSError, ValueError):
            continue
        if SHELL_SHEBANG.match(first):
            found.add(name)
    return found


class RepoRulesTest(unittest.TestCase):
    def test_no_agent_rulesets_are_tracked(self):
        tracked = subprocess.run(
            ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True,
            check=True).stdout.splitlines()
        rulesets = [t for t in tracked if Path(t).name in RULESET_NAMES]
        self.assertEqual(rulesets, [])

    def test_seed_is_small_and_agnostic(self):
        seed = ROOT / "agents/seed.md"
        self.assertTrue(seed.is_file())
        text = seed.read_text()
        self.assertLess(len(text.splitlines()), 20)
        self.assertIn("machine-local", text)


class LintCoverageTest(unittest.TestCase):
    def _make_lint(self, cwd) -> subprocess.CompletedProcess:
        """Run the real recipe in `cwd` with a stub shellcheck that echoes its
        arguments, since `make -n` prints the command substitution unexpanded."""
        with tempfile.TemporaryDirectory() as tmp:
            stub = Path(tmp) / "shellcheck"
            stub.write_text("#!/bin/sh\nprintf '%s\\n' \"$@\"\n")
            stub.chmod(0o755)
            # Drop MAKE* so a nested run prints no "Entering directory" banner
            # when this test itself is running under `make check`.
            env = {k: v for k, v in os.environ.items() if not k.startswith("MAKE")}
            env["PATH"] = f"{tmp}{os.pathsep}{os.environ['PATH']}"
            try:
                return subprocess.run(
                    ["make", "-s", "-f", str(ROOT / "Makefile"), "lint"],
                    cwd=cwd, env=env, capture_output=True, text=True)
            except FileNotFoundError:
                self.skipTest("make is not installed")

    def test_make_lint_checks_every_shell_script(self):
        """Under-coverage: a wildcard list of `*.sh` left bin/keystash and
        agents/bin/agent-link unlinted while CI stayed green."""
        lint = self._make_lint(ROOT)
        self.assertEqual(lint.returncode, 0, lint.stderr)
        self.assertEqual(tracked_shell_scripts() - set(lint.stdout.split()), set())

    def test_make_lint_ignores_shebang_outside_line_one(self):
        """Over-coverage: a quirk of the recipe used to select prose quoting a
        shebang, and `#!/usr/bin/env fish`, which shellcheck would reject."""
        with tempfile.TemporaryDirectory() as repo:
            subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
            (Path(repo) / "real").write_text("#!/bin/sh\necho hi\n")
            (Path(repo) / "doc.md").write_text("Docs:\n#!/bin/bash\necho hi\n")
            (Path(repo) / "fishy").write_text("#!/usr/bin/env fish\n")
            (Path(repo) / "plain").write_text("no shebang\n")
            subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
            lint = self._make_lint(repo)
        self.assertEqual(lint.returncode, 0, lint.stderr)
        self.assertEqual(set(lint.stdout.split()), {"real"})


if __name__ == "__main__":
    unittest.main()
