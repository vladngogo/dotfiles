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
    def test_make_lint_checks_every_shell_script(self):
        """`make lint` covers extensionless scripts too.

        A wildcard list of `*.sh` left bin/keystash and agents/bin/agent-link
        unlinted while CI stayed green. Run the real recipe with a stub
        shellcheck that prints its arguments, since `make -n` prints the
        command substitution unexpanded.
        """
        with tempfile.TemporaryDirectory() as tmp:
            stub = Path(tmp) / "shellcheck"
            stub.write_text("#!/bin/sh\nprintf '%s\\n' \"$@\"\n")
            stub.chmod(0o755)
            env = {**os.environ, "PATH": f"{tmp}{os.pathsep}{os.environ['PATH']}"}
            try:
                lint = subprocess.run(
                    ["make", "lint"], cwd=ROOT, env=env, capture_output=True, text=True)
            except FileNotFoundError:
                self.skipTest("make is not installed")
        self.assertEqual(lint.returncode, 0, lint.stderr)
        linted = set(lint.stdout.split())
        self.assertEqual(tracked_shell_scripts() - linted, set())


if __name__ == "__main__":
    unittest.main()
