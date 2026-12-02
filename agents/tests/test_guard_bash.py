"""Table tests for agents/hooks/guard-bash."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parents[1] / "hooks" / "guard-bash"

# (command, blocked on branch main, blocked on branch feat)
CASES = [
    ("ls -la", False, False),
    ("echo 'git push origin main'", False, False),  # quoted text, not a push
    ("git status && git log", False, False),
    # bare push follows the current branch
    ("git push", True, False),
    ("git push origin", True, False),
    ("git push -u origin", True, False),
    ("git push origin HEAD", True, False),
    ("git push origin @", True, False),
    # explicit destinations
    ("git push origin main", True, True),
    ("git push origin refs/heads/main", True, True),
    ("git push origin HEAD:main", True, True),
    ("git push origin HEAD:refs/heads/master", True, True),
    ("git push origin :main", True, True),
    ("git push origin --delete main", True, True),
    ("git push -u origin feat", False, False),
    ("git push origin feat:feat", False, False),
    ("git push origin refs/tags/main", False, False),
    ("git push --tags origin", False, False),  # tags only
    ("git push --tags origin main", True, True),
    # force
    ("git push --force origin feat", True, True),
    ("git push -f origin feat", True, True),
    ("git push -uf origin feat", True, True),
    ("git push origin +feat", True, True),
    ("git push origin +HEAD:refs/heads/main", True, True),
    ("git push --force-with-lease origin feat", False, False),
    ("git push --force-with-lease --force-if-includes origin feat", False, False),
    ("git push -o ci.skip origin feat", False, False),
    # git treats the first positional as the repository even with --repo, so
    # `--repo origin main` pushes to a repo named "main" and fails harmlessly.
    ("git push --repo origin main", True, False),  # main: bare-push rule
    ("git push --repo origin origin main", True, True),
    ("git push --repo=origin origin +main", True, True),
    # everything at once
    ("git push --all origin", True, True),
    ("git push --mirror origin", True, True),
    # git global options and compound commands
    ("git -C . push origin +feat", True, True),
    ("git -c push.default=current push origin main", True, True),
    ("cd repo && git push origin main", True, True),
    ("git add -A; git commit -m 'x' && git push origin main", True, True),
    ("git commit -m 'git push origin main'", False, False),
    # credential paths
    ("cat ~/.ssh/id_ed25519", True, True),
    ("ls $HOME/.aws/", True, True),
    ("cat ~/.secrets/openai", True, True),
    ("keystash save openai", False, False),
    ("cat ~/.config/gh/hosts.yml", True, True),
    ("cat .env", True, True),
    ("source app/.env.local", True, True),
    ("grep KEY < .env", True, True),
    ("cp .env.example .env.sample", False, False),
    ("python3 -m venv .venv && .venv/bin/pip install -r requirements.txt", False, False),
    ("ssh-keygen -l -f key.pub", False, False),
    # sudo can't prompt in an agent shell
    ("sudo apt install foo", True, True),
    ("cd /tmp && sudo -n true", True, True),
    ("FOO=1 sudo make install", True, True),
    ("if sudo -n true; then echo ok; fi", True, True),
    ("echo x | sudo tee /etc/foo", True, True),
    ("ls\nsudo reboot", True, True),
    ("ls # list\nsudo reboot", True, True),
    ("echo $(sudo cat /etc/hostname)", True, True),
    ("foo |& sudo tee /etc/foo", True, True),
    ("time -p sudo ls", True, True),
    ("env -i sudo ls", True, True),
    ("/usr/bin/sudo ls", True, True),
    # redirections may come before the command word
    ("</dev/null sudo apt-get install -y foo", True, True),
    ("2>/dev/null sudo reboot", True, True),
    ("&>/dev/null sudo reboot", True, True),
    ("2>&1 >out sudo -n true", True, True),
    ("ls > sudo", False, False),
    # wrapper options that take a value
    ("env -u HOME sudo apt install foo", True, True),
    ("env -u sudo ls", False, False),
    ("time -o out sudo ls", True, True),
    ("exec -a name sudo ls", True, True),
    ("command -p sudo reboot", True, True),
    ("command -V sudo", False, False),
    ("env -iu HOME sudo make install", True, True),  # clustered short options
    ("time -po out sudo ls", True, True),
    ("env -uHOME sudo ls", True, True),
    ("command -pv sudo", False, False),
    # `<<` in quoted text, a comment or arithmetic is not a heredoc
    ("printf '%s\\n' 'use << EOF to start'\nsudo reboot\nEOF", True, True),
    ("ls # see << EOF\nsudo reboot\nEOF", True, True),
    ("echo $((1<<2))\nsudo ls", True, True),
    ("cat <<<'EOF'\nsudo reboot\nEOF", True, True),  # here-string, not a heredoc
    ("echo 'sudo apt install foo'", False, False),
    ("apt-cache policy sudo", False, False),
    ("command -v sudo", False, False),
    ("grep -r sudo README.md", False, False),
    ("ls # sudo reboot", False, False),
    # root commands written out for the user are text, not a sudo call
    ("cat > root.sh <<'EOF'\nsudo apt install foo\nEOF", False, False),
    ("cat > root.sh <<\\EOF\nsudo apt install foo\nEOF", False, False),
    ("cat > root.sh <<'END-ROOT'\nsudo apt install foo\nEND-ROOT", False, False),
    ("cat <<EOF | sudo tee /etc/foo\nx\nEOF", True, True),
    ("printf '%s\\n' \"run:\nsudo apt install foo\"", False, False),
    # pkill -f matches the agent's own shell
    ("pkill -f 'python server.py'", True, True),
    ("pkill -9 -f server", True, True),
    ("pkill --full server", True, True),
    ("pkill --fu server", True, True),  # getopt abbreviation
    ("/usr/bin/pkill -f server", True, True),
    ("sleep 1; pkill -fx 'python server.py'", True, True),
    ("pkill -x nvim", False, False),
    ("pkill -TERM firefox", False, False),
    ("pkill -INFO firefox", False, False),  # signal name, not -f
    ("pgrep -af server", False, False),
    ("kill 1234", False, False),
    # transparent wrappers run the command that follows them
    ("timeout 30 sudo apt install foo", True, True),
    ("timeout -k 5 30 sudo reboot", True, True),  # option value, then DURATION
    ("timeout --signal=KILL 10 sudo reboot", True, True),
    ("nice -n 10 sudo ls", True, True),
    ("nice sudo ls", True, True),
    ("setsid sudo ls", True, True),
    ("stdbuf -oL sudo ls", True, True),
    ("watch -n 2 sudo ls", True, True),
    ("find . | xargs sudo rm", True, True),
    ("find . | xargs -I{} sudo rm {}", True, True),
    ("timeout 30 sleep 5", False, False),
    ("nice -n 10 ls", False, False),
    ("watch -n 2 ls", False, False),
    ("xargs -n 1 echo", False, False),
    # command substitution runs even inside double quotes
    ('echo "$(sudo id)"', True, True),
    ('x="$(sudo cat /etc/foo)"', True, True),
    ("echo `sudo id`", True, True),
    ('echo "`sudo id`"', True, True),
    ('echo "$(echo $(sudo id))"', True, True),  # nested
    ('echo "$(git push origin main)"', True, True),
    ('echo "$(cat ~/.ssh/id_ed25519)"', True, True),
    ('echo "$(ls)"', False, False),
    ('echo "${HOME}"', False, False),  # parameter expansion, not a command
    ("echo '$(sudo id)'", False, False),  # single quotes: literal text
    # process substitution runs the command too
    ("diff <(sudo cat /etc/passwd) /tmp/x", True, True),
    ("cat >(sudo tee /etc/foo)", True, True),
    ("diff <(cat a) b", False, False),
    # a heredoc fed to a shell is code, not data
    ("bash <<'EOF'\nsudo apt install foo\nEOF", True, True),
    ("sh <<EOF\npkill -f server\nEOF", True, True),
    ("cat <<'EOF' | bash\nsudo reboot\nEOF", True, True),
    ("bash -s <<'EOF'\necho hi\nEOF", False, False),
    # the heredoc belongs to the command before `<<`, not the pipeline's last
    ("bash <<'EOF' 2>&1 | tee /tmp/out\nsudo id\nEOF", True, True),
    ("bash <<EOF | cat\npkill -f server\nEOF", True, True),
    ("bash <<EOF | wc -l\necho hi\nEOF", False, False),
    # a backslash inside single quotes is literal, not an escape
    ("p='C:\\'; x=\"$(sudo id)\"", True, True),
    ("p='C:\\'; echo ok", False, False),
    # heredoc bodies are data for every check, not just the sudo one
    ("cat > deploy.sh <<'EOF'\ngit push origin main\nEOF", False, False),
    ("cat <<EOF\nsource ~/.env\nEOF", False, False),
    ("cat <<EOF | sh\ngit push origin main\nEOF", True, True),
    # `<<` inside arithmetic is a bit shift, not a heredoc opener
    ("x=$((1<<2))\nsudo id\n2", True, True),
    ("echo $((1<<sudo))\nsudo rm -rf /\nsudo", True, True),
    ("x=$((1<<2)); echo ok", False, False),
    # a shell fed a command string runs it: -c and here-strings
    ('bash -c "sudo id"', True, True),
    ("sh -c 'pkill -f myproc'", True, True),
    ("env bash -c 'sudo id'", True, True),
    ("bash -ec 'sudo id'", True, True),
    ("bash <<< 'sudo id'", True, True),
    ("bash -c 'echo hi'", False, False),
    # comments and unexpanded heredoc bodies are data for substitutions too
    ("echo hi # $(sudo -l)", False, False),
    ("echo hi # `sudo -l`", False, False),
    ("cat <<'EOF'\n$(sudo id)\nEOF", False, False),
    ("bash <<EOF\n$(sudo id)\nEOF", True, True),
    # a quoted multi-word command word is a command string (`watch` uses sh -c)
    ("watch 'sudo ls'", True, True),
    ("watch 'pkill -f server'", True, True),
    ("env -S 'sudo id'", True, True),
    ('bash -c "git push origin main"', True, True),
    ("watch 'ls -la'", False, False),
    ("grep 'sudo apt' README.md", False, False),
    ("echo 'sudo ls'", False, False),
    ('git commit -m "document sudo and pkill handling"', False, False),
    # an unquoted heredoc delimiter expands $(...) in the body
    ("cat <<EOF\n$(sudo id)\nEOF", True, True),
    ("cat <<EOF\n$(cat ~/.ssh/id_ed25519)\nEOF", True, True),
    ("cat <<EOF\nsudo apt install foo\nEOF", False, False),  # plain text stays data
    # wrappers invoked by path are still wrappers
    ("/usr/bin/env sudo apt install foo", True, True),
    ("/usr/bin/timeout 30 sudo ls", True, True),
    ("/bin/nice sudo ls", True, True),
    ("/usr/bin/xargs sudo rm", True, True),
    ("/usr/bin/env bash <<'EOF'\nsudo id\nEOF", True, True),
    ("/usr/bin/env ls", False, False),
    # env's split-string runs its value, in every spelling
    ("env --split-string='sudo id'", True, True),
    ("env -S'sudo id'", True, True),
    ("env -S 'sudo id'", True, True),
    # ionice runs the command after its options
    ("ionice -c3 sudo rm -rf /tmp/x", True, True),
    ("ionice -c3 ls", False, False),
    # -c with the command attached to the flag
    ("bash -c'sudo id'", True, True),
    ("sh -ec'pkill -f x'", True, True),
    ("bash -c'echo hi'", False, False),
    # xargs long spellings, and find -exec
    ("find . | xargs --max-args 1 sudo rm", True, True),
    ("find . -name '*.orig' -exec sudo rm {} +", True, True),
    ("find . -name '*.orig' -exec rm {} +", False, False),
    ("xargs --max-args 1 echo", False, False),
    # `#` after an escaped space is text, so the command after `;` still runs
    ("echo foo\\ # ; sudo id", True, True),
    ("echo foo # ; sudo id", False, False),
    # a whitespace-only command word must not crash the hook
    (' " " ; sudo rm -rf /', True, True),
    # env split-string keeps its command, and getopt abbreviations match
    ("env -S 'A=1' sudo id", True, True),
    ("env -iS 'sudo id'", True, True),
    ("env --split='sudo id'", True, True),
    ("env -S 'A=1' ls", False, False),
    # a quoted command string may contain a path, so keep it whole
    ("watch 'sudo ls /tmp'", True, True),
    ("watch 'pkill -f server /tmp'", True, True),
    ("watch 'ls /tmp'", False, False),
    # every find -exec clause counts, including one after `;`
    ("find . -exec echo {} + -exec sudo rm {} +", True, True),
    ("find . -exec echo {} \\; -exec sudo rm {} \\;", True, True),
    ("find . -exec echo {} +", False, False),
    # ANSI-C quoting keeps a leading $ on the token
    ("bash -c $'sudo id'", True, True),
    ("env -S$'sudo id'", True, True),
    ("watch $'sudo ls'", True, True),
    ("bash -c $'echo hi'", False, False),
    ("bash -c $'cd /tmp\nsudo id'", True, True),
    ("bash -c $'cd /tmp\necho hi'", False, False),
    # getopt_long accepts an unambiguous prefix of a value-taking option
    ("env --uns HOME sudo id", True, True),
    ("timeout --sig KILL 10 sudo id", True, True),
    ("env --unset HOME ls", False, False),
    # `#` after an operator is a comment; a kept apostrophe must not break the scan
    ("echo hi;# it's fine\nsudo reboot", True, True),
    ("echo hi;# sudo reboot", False, False),
    ("echo hi;# don't panic", False, False),
    # an abbreviated --split-string with a separate value
    ("env --split 'sudo id'", True, True),
    # a bare `--` ends option parsing instead of eating the command
    ("env -- sudo id", True, True),
    ("find . | xargs -- sudo rm", True, True),
    ("env -- ls", False, False),
    # a function body is not a single opaque token
    ("f() { sudo id; }; f", True, True),
    ("f() { echo hi; }; f", False, False),
]


class GuardBashTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.repos = {}
        for branch in ("main", "feat"):
            repo = Path(cls.tmp.name) / branch
            repo.mkdir()
            for args in (["init", "-q", "-b", branch],
                         ["-c", "user.name=t", "-c", "user.email=t@t",
                          "commit", "-q", "--allow-empty", "-m", "init"]):
                subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)
            cls.repos[branch] = repo

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def blocked(self, cmd: str, branch: str) -> bool:
        payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd}})
        r = subprocess.run([str(HOOK)], cwd=self.repos[branch], input=payload,
                           capture_output=True, text=True)
        self.assertIn(r.returncode, (0, 2), r.stderr)
        if r.returncode == 2:
            self.assertTrue(r.stderr.startswith("Blocked:"), r.stderr)
        return r.returncode == 2

    def test_table(self):
        for cmd, on_main, on_feat in CASES:
            with self.subTest(cmd=cmd, branch="main"):
                self.assertEqual(self.blocked(cmd, "main"), on_main)
            with self.subTest(cmd=cmd, branch="feat"):
                self.assertEqual(self.blocked(cmd, "feat"), on_feat)

    def test_argv_input_and_bad_json(self):
        r = subprocess.run([str(HOOK), "git push origin main"], capture_output=True)
        self.assertEqual(r.returncode, 2)
        r = subprocess.run([str(HOOK)], input=b"not json", capture_output=True)
        self.assertEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
