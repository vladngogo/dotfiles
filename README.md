# dotfiles

One work environment for **Apple Silicon macOS** and **Ubuntu/Pop!_OS Linux**
(x86_64 or aarch64), plus **Arch Linux and CachyOS** (x86_64). Tokyonight in Neovim; [Corgi](https://corgi.computer/)'s
native theme and shortcuts with a Ctrl-a prefix for terminals and agents.
Tools and keybindings travel with this repo. Accounts, connections and global
agent instructions stay on each machine.

## Install and update

### One-time host prerequisites

**Mac:** use a native terminal (`uname -m` must print `arm64`, not Rosetta).
Install Apple's compiler tools if missing, and finish the installer dialog:

```bash
xcode-select --install
```

**Ubuntu / Pop!_OS:** run this block on the Linux host:

```bash
sudo apt-get update
sudo apt-get install -y build-essential procps curl file git unzip fontconfig wl-clipboard xclip
```

**Arch Linux / CachyOS** (x86_64) host prerequisites

```bash
sudo pacman -Syu --needed base-devel procps-ng curl file git unzip fontconfig wl-clipboard xclip
```

**All platforms:** if Homebrew is missing, install it using its official installer in your
own terminal (it may request administrator access):

```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
```

Use Homebrew's standard prefix. If `brew` is not yet on PATH, substitute
`/home/linuxbrew/.linuxbrew/bin/brew` on Linux or `/opt/homebrew/bin/brew`
on Apple Silicon in the commands below. Setup discovers these paths
automatically. It never executes sudo. It prints missing prerequisites
and the commands to install them.

Homebrew 6 and later require [explicit trust](https://docs.brew.sh/Tap-Trust)
for third-party formulae in a bundle. Review the
[OpenCode V2 formula](https://github.com/anomalyco/homebrew-tap/blob/master/opencode-v2.rb).
If you accept it, use `brew install anomalyco/tap/opencode-v2` before setup.
If the bundle already stopped at this formula, run
`brew trust --formula anomalyco/tap/opencode-v2` and rerun setup.
Both commands scope trust to that formula.

### Set up the environment

```bash
git clone https://github.com/vladngogo/dotfiles.git ~/github/dotfiles
cd ~/github/dotfiles
./setup.sh plan           # read-only: show platform and what will be installed
./setup.sh                # packages, CLIs, configs, shell, plugins and parsers
```

Open a new terminal, select **JetBrainsMono Nerd Font** in its settings, then:

```bash
dotfiles doctor          # check binaries and minimum versions; no credential reads
dotfiles connections     # local sign-in/key-storage instructions
corgi                    # start a workspace in your project directory
```

The installer adds a small managed block to Bash and Zsh startup files (including
`ZDOTDIR` when set), preserving their other content and keeping backups. It sets
`EDITOR`/`VISUAL` to `nvim` and puts the shared toolchain on PATH. Your login shell
and terminal application remain your choice. Configure your terminal's Option/Alt
key to send Alt if you use Alt bindings on macOS.
If CachyOS starts in Fish, run `bash -l` after setup to load the managed environment.

### Linux desktop inventory

Run `./setup.sh inventory` with Python 3 on Linux, including before setup.
This command works independently of installer distro support. It prints sorted
JSON for comparing machines. Keep reports private and outside the checkout.

- APT manual marks and explicit Pacman packages include distribution defaults.
  Flatpak rows contain the application ID and installation separated by a tab.
  A missing command produces `null`. A failed query exits with an error.
- Homebrew compares literal Linux formula declarations in this Brewfile with
  the standard Linux Cellar. Other entries include dependencies.
- COSMIC component names, v1 panel plugin IDs, local user unit names and
  wants links describe what to investigate when rebuilding. The report omits
  settings values, service contents, credentials and hardware configuration.

Treat the inventory as a checklist. Review packages and machine-specific
services before adding them to a portable installation profile.

### Private hardware profile

Keep hardware workarounds in a private profile on each Linux host. This is
separate from the portable desktop commands. A new checkout never activates
the source machine's services, sleep policy or kernel options.

Create `$XDG_CONFIG_HOME/dotfiles/host.json` (default `~/.config/dotfiles/host.json`)
with mode 0600. Use the machine's hostname and absolute home directory.
For example, replace the placeholders and remove entries that do not apply.

```json
{
  "hostname": "<hostname>",
  "home": "<home>",
  "user": [".local/bin/helper", ".config/systemd/user/helper.service"],
  "reference": ["/etc/systemd/system/helper.service"],
  "enabled": ["default.target.wants/helper.service"],
  "masked": [],
  "kernel": []
}
```

- `user` selects home-relative text files. Include only the helpers and units
  needed on this machine. Never list credentials or service environment files.
- `reference` selects readable text under `/etc` or `/usr/local` for manual
  comparison. Files in either list must be regular, at most 1 MiB, with no
  symlinks in the path below the home or system root.
- `enabled` checks links under the user's `systemd/user` configuration.
  `masked` checks persistent system target masks under `/etc/systemd/system`.
  `kernel` checks exact arguments on the running kernel command line.

```bash
dotfiles host plan
dotfiles host capture
dotfiles host check
```

Capture stores a private JSON snapshot of the selected text and executable
flags under `$XDG_STATE_HOME/dotfiles/hardware` (default `~/.local/state/dotfiles/hardware`).
Keep the profile and snapshots outside Git and include them in encrypted backups.
Review changes before capturing a new baseline.

`dotfiles host restore` recreates missing user files from the latest snapshot
on the same host and account. Check and restore accept `--snapshot FILE` to
select an older trusted snapshot. Changed files, a different profile or missing
system requirements block writes. Restored files are private. Review enablement
separately. No command creates links, starts services, edits the bootloader or
writes system files. A reinstall with different hardware or disk identifiers
requires a fresh review of the profile and system settings.

### Optional Linux desktop profiles

Use Python 3.9+ and an existing COSMIC v1 desktop. Desktop profiles are
independent of the CLI toolchain. Regular setup and updates leave the desktop
alone. Run these from the checkout, or use `dotfiles desktop` after setup.

```bash
./setup.sh desktop plan
./setup.sh desktop apps
./setup.sh desktop apply
./setup.sh desktop check
```

| Profile | Flatpaks | Selection |
| --- | ---: | --- |
| `minimal` | 4 | Panel applets |
| `desktop` (default) | 15 | Panel, everyday, creative and gaming apps |
| `full` | 21 | Desktop plus extra applets, utilities and the Proton Pass Flatpak |

Pass `--profile minimal` or `--profile full` to each command for that selection.
All profiles use the same COSMIC layout. Edit [the application groups](profiles/apps.json)
to change membership. The command lists describe host tools to provision separately
through the distribution or vendor. Some tools can also be installed as Flatpaks.
The full profile includes both the Proton Pass command and its Flatpak.

- `plan` reports missing host commands, Flatpaks and pending COSMIC settings.
  `check` also exits nonzero if any are missing or pending. Neither installs apps.
  They check executable names and application IDs, without verifying versions,
  remote provenance, running services or sign-in state.
- `apps` installs missing Flatpaks for the current user, with Flatpak's normal
  prompts. Existing system and user installations count. No apps are removed.
  Review the printed commands for missing user remotes. The minimal profile
  may need Flathub for the applets' Freedesktop runtime, even if Flathub
  is already configured system-wide. The
  sources are [Flathub](https://docs.flatpak.org/en/latest/using-flatpak.html)
  and the [COSMIC applet repository](https://github.com/pop-os/cosmic-flatpak).
- `apply` writes only the settings in [the COSMIC profile](profiles/cosmic-v1.json).
  Run while logged out of COSMIC from a text console to avoid competing writes.
  Each JSON string stores the original RON value for one v1 key. The profile
  covers the dock, panel, favorites, dark and light themes, tiling, workspaces,
  US keyboard layout with Caps as Escape, and initial shortcuts. Ghostty is
  the terminal. The KDE Connect dock entry is optional.
- Existing shortcut maps are always kept, including under `--replace`.
  On a fresh account, the profile seeds Super+Left/Right for workspace changes
  and disables Super+Print. Configure power handling and dictation separately.
  Monitor assignments, input devices, wallpaper paths, accounts and services
  stay local.
- Other conflicts stop the whole apply before any settings change. After
  reviewing the key names, `./setup.sh desktop apply --replace` backs up
  conflicting keys below `$XDG_STATE_HOME/dotfiles` (default
  `~/.local/state/dotfiles`) and replaces them. To recover replaced keys,
  copy the contents of the printed backup directory into
  `${XDG_CONFIG_HOME:-$HOME/.config}/cosmic/` while logged out.
  New keys have no previous value. Writes are atomic per file. Rerun after
  an interrupted apply to finish remaining keys.

### Workstation actions and tray applets

The following optional Linux commands work independently of package setup.

| Command | Behavior |
| --- | --- |
| `dotfiles desktop health` | Show unacknowledged alert counts, analyzer and health check ages, and the last successful home backup. |
| `dotfiles desktop work` | Launch Firefox, Obsidian and ChatGPT. |
| `dotfiles desktop develop` | Launch Ghostty. |
| `dotfiles desktop gaming` | Open Steam and Heroic. GameMode hooks stay local. |
| `dotfiles desktop focus` | Read COSMIC Do Not Disturb. Use `focus on` or `focus off` to change it until toggled again. |
| `dotfiles desktop backup` | Request the existing `restic-home.service` user unit. |
| `dotfiles desktop recover audio` | Request the existing `fix-hdmi-audio-output.service` user unit. |
| `dotfiles desktop recover displays` | Open COSMIC display settings and leave the layout decision to you. |

Preview a launch, focus change, service request or applet management command
with `--dry-run`. Service requests return after queuing. Use
`systemctl --user status <unit>` to check the result. The two services above
must already be installed. This checkout supplies neither their hardware
configuration nor backup credentials.

Launch groups resolve all desktop files before invoking `gio launch`. Edit
[the defaults](profiles/launchers.json) or replace individual groups in
`$XDG_CONFIG_HOME/dotfiles/launchers.json` (default
`~/.config/dotfiles/launchers.json`). Use desktop IDs without extensions.
For example, `{"work": ["firefox"]}` opens only Firefox for the work group.
A nested list selects the first installed alternative.

Health reads sysbaseline's `alerts/pending.json`, config and latest daily health
run under `$SYSBASELINE_DATA_DIR` or the XDG data directory's `sysbaseline`
folder. The success marker comes from `backup_success_file`, falling back to
`restic/home.success` under the XDG config directory. It never runs the
analyzer, acknowledges alerts or reads backup credentials.

- `--details` includes private, unacknowledged alert messages. `--json` gives
  machine-readable results. Default output omits messages.
- `--check` exits 1 on open unacknowledged alerts or incomplete, failed or
  stale checks. Daily health data and backup markers expire after 48 hours.
  Queue freshness uses three hours with hourly host monitoring and 48 hours
  otherwise. Ages use file modification times.

#### COSMIC status area

The **Workstation health** applet refreshes every 30 seconds, shows alert
details on demand and asks for confirmation before requesting a backup.
**Desktop actions** provides launch groups, Do Not Disturb, audio recovery
and display settings. Both use the existing Status Area via StatusNotifierItem
and DBusMenu. They leave the panel layout and keyboard shortcuts alone.

Use a Linux desktop session with system Python, GTK 3, PyGObject and the
Ayatana AppIndicator 3 typelib. On Ubuntu and Pop!_OS the packages include
`python3-gi`, `gir1.2-gtk-3.0` and `gir1.2-ayatanaappindicator3-0.1`.
On Arch or CachyOS look for `python-gobject`, `gtk3` and
[libayatana-appindicator](https://archlinux.org/packages/extra/x86_64/libayatana-appindicator/files/).
Some releases print a deprecation warning for the GTK 3 indicator library.

```bash
dotfiles desktop applet health         # foreground, no login changes
dotfiles desktop applet actions        # run in another terminal
dotfiles desktop applets start both    # start as user services this session
dotfiles desktop applets stop both     # stop for this session
dotfiles desktop applets enable both   # start now and at login
dotfiles desktop applets disable both  # stop and remove login enablement
```

Choose `health` or `actions` instead of `both` to manage one. Use either
foreground or service mode for a given item. Service mode requires the
installed `~/.local/bin/dotfiles` link and a systemd user session. Start and
enable install a user service template if missing. Disable leaves the
inactive template available for later. Regular setup never starts the applets.

For an isolated GTK integration test, use `make smoke-tray` on Linux with
`dbus-run-session`, Python D-Bus bindings and GTK 3's `broadwayd`.
The test uses a disposable home, a private bus and a local display socket.

### Updates

```bash
dotfiles update
```

This requires a clean checkout with an upstream branch, pulls with `--ff-only`,
installs missing tools and upgrades the Brewfile's packages and managed agent CLIs, runs
`corgi update`, reapplies configuration, restores Neovim's committed plugin
lockfile, and checks parser loading. It stops on errors; fix the reported problem
and rerun. Regular `./setup.sh` performs the same install/update reconciliation
without pulling Git, so it also works while you are editing this checkout.
Successful setup cleans obsolete versions/downloads for the Brewfile's packages.
Temporary npm/download staging is removed even on failure. Existing credentials,
configuration backups, unrelated packages and the user's npm cache are preserved.
Homebrew/agent packages track current releases; this is not a version-locked OS
image. Minimum versions are checked before configuration changes. Managed npm
CLIs take precedence over older installations on PATH; independently installed
copies are not deleted because they may belong to other package managers.

Keep this checkout in place: configuration symlinks point into it. Existing files
and foreign symlinks are backed up before replacement. Claude settings are merged,
OpenCode's local preferences are preserved, and Corgi preferences are seeded only
when absent. `./install.sh` remains available as the lower-level config installer
for machines where you provision dependencies yourself.

### What setup provides

| Component | Shared setup |
| --- | --- |
| Editor | Neovim, tree-sitter CLI, locked plugins, eight compiled parsers, Go LSP (`gopls`) |
| Tools | Git, GitHub CLI, curl, jq, ripgrep, ShellCheck |
| Runtimes | Python 3.13, Node.js/npm, Go |
| Agents | Claude Code and Codex in `~/.local/share/dotfiles/npm`; OpenCode V2 through Homebrew |
| Workspace | Corgi, `corgi-annotate` and its checksum-pinned Plannotator backend |
| Helpers | `dotfiles`, `keystash`, `agent-eval`, `agent-link` |
| Configuration | Shared agent skills/hooks, Neovim keybindings, Bash/Zsh environment |
| Font / clipboard | JetBrainsMono Nerd Font; macOS `pbcopy`/`pbpaste`, Linux Wayland and X11 tools |

The same flow everywhere: `corgi` in a project, `nvim` to edit, **Ctrl-a** for
Corgi commands, **Space e** for the file tree, **Space ff/fg** for finding files/text,
**Ctrl-h/j/k/l** for editor panes, **Space A** for document review, and visual
**Space a** for annotation capture. Finish Corgi onboarding with the seeded preset.
Existing machines retain their chosen Corgi preferences; use `corgi onboard` to
select Corgi / Ctrl-a / Corgi theme if needed.

### Connections are intentionally local

Run `dotfiles connections` for the exact steps. Use the appropriate work or
personal account through `gh auth login`, Claude's startup sign-in, `codex login`,
or OpenCode's `/connect`. Set Git author identity locally yourself. Setup never
signs in, copies authentication files, exports provider keys or selects a provider.

For API keys, use `keystash save <service>` on **each machine**. Pass
`keystash path <service>` to tools supporting key files, or export the provider's
documented environment variable only in that terminal. Custom provider URLs,
models and MCP connections belong in the application's local configuration.
Do not store them in this checkout or `shell/env.sh`. Existing local connections
survive setup and updates. See [Secrets and keys](#secrets-and-keys).

## Requirements

- **Git and Bash** — used by the installer and helper scripts.
- **Neovim 0.12.0+** — `nvim-treesitter` tracks its `main` branch, which requires 0.12
  and does not work on 0.11.
- **`tree-sitter` CLI >= 0.26.1**, matching your CPU architecture — install via a
  package manager, *not npm*. The `main` branch shells out to `tree-sitter build`
  for every parser, so highlighting silently does nothing without it.
  ```bash
  brew install tree-sitter-cli      # macOS
  cargo install tree-sitter-cli     # Linux (or your distro package)
  ```
- **A C compiler**, plus `tar` and `curl` on PATH — used to fetch and compile parsers.
- **`ripgrep` (`rg`)** — required for Telescope's live grep (`Space fg`).
- **Go** — required to install and run `gopls`, the configured Go language server.
- **A Nerd Font** in your terminal — `nvim-web-devicons`, `lualine`, and the
  gitsigns delete glyph all render icon codepoints that a regular font doesn't
  have. Without one they show as boxes/tofu instead of icons. Grab one from
  [nerdfonts.com](https://www.nerdfonts.com/) and set it as your terminal's font.
- **A clipboard tool**, for Neovim's `unnamedplus` to reach the system
  clipboard — `pbcopy` (macOS, built in), `wl-clipboard` (Wayland), or
  `xclip`/`xsel` (X11). Neovim autodetects whichever is installed.
- **macOS Apple Silicon or Linux amd64/arm64** for Corgi's official
  binaries. `install.sh` installs Corgi when it is missing using its
  [official installer](https://corgi.computer/install.sh), pinned to a release and
  SHA-256 checksum before execution. This requires `curl` and `sha256sum` or `shasum`.
- **Python 3.11+** for the installer helpers, keystash's terminal input and `corgi-annotate`.

`install.sh` warns if the tree-sitter CLI is missing, too old, or built for the wrong
architecture, but does not install it for you.

`setup.sh` supplies these requirements and installs plugins/parsers before
finishing. With the config-only `install.sh`, Neovim downloads them on first
launch; give it a minute before expecting highlighting to work.

### Corgi setup and migration

Run `corgi` in your project directory. First-run setup starts with the **Corgi**
shortcut preset and **Ctrl-a** prefix from `corgi/viewer.json`; complete setup to
keep them. Use `corgi onboard` (or `Ctrl-a i`) to revisit setup and import existing
tmux or Herdr sessions. Start Corgi in a terminal outside the session being migrated.
The [import guide](https://github.com/tals/corgi/blob/main/docs/reference.md#set-up-and-import)
explains layout copies and supported Herdr process handoffs.

Preferences are copied once to `${XDG_STATE_HOME:-$HOME/.local/state}/corgi/viewer.json`.
Corgi rewrites this file when settings change, so it is a local file rather than
a symlink. Re-running `install.sh` preserves existing preferences; use setup to
select **Corgi**, **Ctrl-a**, and the **Corgi** theme on an existing installation.
Workspace layouts, recovery data and accounts remain local. Changes to the
tracked defaults apply to fresh installations.

The installer removes `~/.tmux.conf` only when it is the old symlink into this
checkout. There are no Herdr install scripts or settings tracked in this repo.
If your shell startup files launch tmux or Herdr automatically, change that command
to `corgi` too.

Corgi normally installs its launcher at `~/.local/bin/corgi`. Ensure
`~/.local/bin` is on PATH (open a new shell after the upstream installer updates
your shell configuration). Run `corgi update` to update an existing installation.
Fresh installations bootstrap release `20261106T233845Z-03c72b717526`. To bump
that baseline, review the new versioned `releases/<version>/install.sh`, update
both `version` and `expected` in `install_corgi()`, and rerun the checks below.

### Annotations with Corgi

The installer also links `corgi-annotate`, a Herdr Annotate-style replacement using
Plannotator TUI. Run `corgi-annotate setup` to install its checksum-pinned backend.

```bash
corgi-annotate plan.md               # review a document in a new split (same as open plan.md)
corgi-annotate last-newest           # annotate the latest assistant reply
corgi-annotate terminal              # annotate this pane's terminal output
```

Run from a Corgi shell: the workspace's sole agent is selected automatically;
multiple agents get a named picker, where Enter repeats your last choice. `--pane`
and `--to` provide explicit overrides.

Use `c` to comment, Enter to save, and `E` to send feedback. In Neovim, **Space A**
reviews the current file and visual-mode **Space a** captures selected text as a
persistent note. See the
[annotation guide](corgi/ANNOTATE.md) for capture management, targeting, SSH,
clipboard support, and migration details.

### Secrets and keys

`keystash` stores API keys and other secrets in `~/.secrets` (override with
`KEYSTASH_DIR`). The secret is read from stdin with echo off, so it never shows
on screen, in shell history, or in `ps`. The directory is 700, files are 600 from
the moment they are created, and existing names are never overwritten without `--force`.

```bash
keystash save openai                   # paste (multi-line is fine), then Ctrl-D
wl-paste -n | keystash save openai     # or pipe it from the clipboard
export OPENAI_API_KEY="$(cat "$(keystash path openai)")"
keystash rsa deploy                    # 4096-bit RSA pair; prompts for a passphrase
ssh -i "$(keystash path deploy)" host
keystash list                          # names only, never contents
```

When pasting interactively, `****** Input received` appears as soon as input
arrives. The fixed mask does not reveal the secret's length. Press Ctrl-D to save
or Ctrl-C to cancel; Enter is not needed. Empty input is rejected, and a successful
save confirms the destination and byte count.

`keystash rsa` uses `ssh-keygen` (`--bits N` for a larger key, minimum 3072). For new SSH keys
where RSA isn't required, `ssh-keygen -t ed25519` is smaller and faster.
Input is stored byte for byte, so pressing Enter before Ctrl-D adds a trailing newline.
`settings.json` and `guard-bash` guard against agents accidentally reading the default
`~/.secrets` path; like the other credential rules, they don't cover a custom
`KEYSTASH_DIR` or a path hidden behind `$(keystash path …)`.

## Structure

```
setup.sh            — bootstrap the shared toolchain and run setup/manage.py
install.sh          — config-only installer
Brewfile            — shared packages and runtimes
Makefile            — local and CI checks
setup/              — setup orchestration, editor provisioning and connection notes
shell/env.sh        — shared Bash/Zsh environment
bin/
  dotfiles          — setup command available from any directory (→ ~/.local/bin)
  keystash          — save secrets and generate RSA keys privately (→ ~/.local/bin)
nvim/
  init.lua          — single-file nvim config (lazy.nvim, telescope, gitsigns, native LSP, etc.)
  lazy-lock.json    — plugin lockfile
corgi/
  viewer.json       — first-run preferences (Corgi preset/theme, Ctrl-a prefix)
  bin/corgi-annotate — document/reply reviews and persistent terminal notes (→ ~/.local/bin)
  ANNOTATE.md       — annotation commands, targeting and migration guide
tests/              — installer, keystash and annotation tests; opt-in live smoke test
agents/             — shared agent skills, hooks and tools
  seed.md           — starter global instructions, seeded once per machine
  skills/<name>/    — SKILL.md skills (build-evals, fold-or-keep)
  hooks/guard-bash  — blocks pushes to main/master, force pushes, and credential-path access
  hooks/lint-edit   — runs shellcheck on shell scripts right after an agent edits them
  bin/agent-eval    — eval loop: run cases in parallel worktrees, grade, compare (→ ~/.local/bin)
  bin/agent-link    — attach repos/<repo>.md to a repo as CLAUDE.local.md, uncommitted
  repos/<repo>.md   — personal notes for one repo
  tests/            — agent tools, hooks and CI review tests
claude/             — thin Claude Code adapter
  settings.json     — deny reads of secrets, allow read-only system queries, wires the guard and lint hooks
  merge-settings    — merge settings.json into ~/.claude/settings.json (install.sh)
opencode/           — thin OpenCode V2 adapter
  install           — link shared skills and archive stale integrations
evals/              — reviewer replay cases and recorded comparison results
.github/            — CI workflows, review prompt and review helper scripts
```

### Agents

Global instructions are machine-local: this repo tracks no ruleset, because
each machine's working style and facts differ. Every machine keeps one
canonical ruleset, and setup wires each tool's entry point to it:

| Tool | Entry point (symlink to the canonical file) |
|---|---|
| Claude Code | `~/.claude/CLAUDE.md` |
| Codex | `~/.codex/AGENTS.md` |
| OpenCode | `${XDG_CONFIG_HOME:-~/.config}/opencode/AGENTS.md` |

The canonical file is
`${XDG_CONFIG_HOME:-~/.config}/agent-instructions/AGENTS.md`. Setup seeds it
from `agents/seed.md` only when it is missing, and never modifies it
afterwards. An entry point that already exists — your own file, or a link to
anywhere — is left untouched. Links that older installers pointed into this
checkout are removed, since their sources are gone. If you used
`~/.claude/local.md` or a hand-written `~/.claude/CLAUDE.md`, fold those rules
into the canonical file yourself.

Instruction scopes:

| Layer | Where | Committed to the project repo? |
|---|---|---|
| Personal, this machine | the canonical file above | no |
| Team, one repo | that repo's `AGENTS.md` (+ `CLAUDE.md` containing `@AGENTS.md`) | yes |
| Personal, one repo | `agents/repos/<repo>.md` → `CLAUDE.local.md` via `agent-link` | no |

Test for where a line goes: would a teammate on a different OS, who's never
seen your setup, get worse results without it? Then it's the repo's. If it
would be wrong or irrelevant for them, it's personal. Rules that must never
break go in CODEOWNERS, branch protection, hooks or CI, not only in prose.

Machine facts (hostnames, hardware, local doc paths) belong in the canonical
file on that machine, outside this repo.

`tests/test_repo_rules.py` fails the build if an agent ruleset is ever tracked
here again, so the layers can't silently re-merge.

Run `agent-link --init` in a fresh clone to attach (or create) your notes. It
hides the link with `.git/info/exclude`, so the team's `.gitignore` is untouched.

`install.sh` links individual skills/hooks into `~/.claude/` and
`${XDG_CONFIG_HOME:-~/.config}/opencode/`, never
the whole directory, because those also hold credentials and session history.
`settings.json` is the exception: Claude Code (`/config`) and Corgi rewrite it,
so `claude/merge-settings` adds the repo's permission rules and hooks to the local
file instead, keeping everything already there. To share a new setting, add it
to `claude/settings.json` and re-run `install.sh`; removing one from the repo
does not remove it locally, and a repo hook deleted locally comes back on the
next install (remove it from the repo to opt out).

OpenCode gets individual shared skill links. Global instructions, server
configuration and `cli.json` preferences stay local; no custom agents or
plugins are required. The installer removes the former instruction link and
archives dangling links to this checkout's old OpenCode files and Herdr-marked
integrations under the OpenCode config directory's `retired/` folder, removing
their CLI plugin references while preserving other preferences. Original
CLI settings are backed up there. Unrelated plugins and configuration are
preserved.

Skills go stale as models improve. Before adding one, check the model doesn't
already do the task well without it, and prune ones that no longer earn their
place.

`guard-bash` and the `settings.json` deny rules stop *accidents*, not a determined
agent: a script or `eval` can hide any command. Server-side branch protection
and a sandbox are the real boundaries.

### Checks

```bash
make check              # ShellCheck and both Python test suites
make smoke              # networked; needs the editor toolchain on PATH
```

Individual checks are `make lint`, `make test`, and `make test-agents`.
Set `PYTHON` to select an interpreter, for example `make check PYTHON=python3.11`.
The default `make` target is `check`; the networked smoke test is opt-in.

CI runs the tests and editor smoke check on Ubuntu and Apple Silicon macOS.
The smoke check uses a disposable home, installs the locked plugins, checks
repeatable parser setup, repairs a broken existing parser, and verifies that a
failed plugin fetch fails setup rather than reporting success.

---

## Neovim Cheat Sheet

Leader key is **Space**.

### Navigation

| Key | Mode | Action |
|-----|------|--------|
| `Ctrl-h/j/k/l` | Normal | Move between splits |
| `gd` | Normal | Go to definition (LSP) |
| `gr` | Normal | Go to references (LSP) |
| `K` | Normal | Hover docs (LSP) |
| `[d` / `]d` | Normal | Prev / next diagnostic |
| `[h` / `]h` | Normal | Prev / next git hunk |
| `jk` | Insert | Escape to normal mode |
| `Esc` | Normal | Clear search highlight |

### File Tree (nvim-tree)

| Key | Action |
|-----|--------|
| `Space e` | Toggle file tree |
| `Space o` | Focus file tree |

### Telescope (Fuzzy Finder)

| Key | Action |
|-----|--------|
| `Space ff` | Find files |
| `Space fg` | Live grep (search content) |
| `Space fb` | Open buffers |
| `Space fh` | Help tags |

### LSP / Code

| Key | Action |
|-----|--------|
| `Space rn` | Rename symbol |
| `Space ca` | Code action |
| `Space f` | Format file |
| `Space a` (visual mode) | Capture selection as a Corgi annotation |
| `Space A` | Review the current file in a Corgi split |

### Git

| Key | Action |
|-----|--------|
| `Space gs` | Git status (fugitive) |
| `Space gc` | Git commit |
| `Space gp` | Git push |
| `Space gl` | Git log |
| `Space hp` | Preview hunk (gitsigns) |
| `Space hr` | Reset hunk (gitsigns) |

### Autocomplete (nvim-cmp)

| Key | Action |
|-----|--------|
| `Ctrl-Space` | Trigger completion |
| `Tab` / `Shift-Tab` | Navigate completion items |
| `Enter` | Confirm selection |

---

## Corgi Cheat Sheet

These shortcuts use the **Corgi** preset with **Ctrl-a** as the prefix. Press and
release the prefix, then the next key; `Ctrl-a Ctrl-a` sends a literal Ctrl-a.
`Ctrl-a ?` shows your current keymap; `corgi keys corgi` prints the preset's table.

### Workspaces and agents

| Key / command | Action |
|-----|--------|
| `corgi` | Start or reconnect (shell) |
| `corgi list` | List workspaces, tabs and panes (shell) |
| `Ctrl-a N` | New workspace (name and folder) |
| `Ctrl-a w` | Choose workspace |
| `Ctrl-a a` | Choose agent |
| `Ctrl-a g` | Find agent |
| `F1` / `Ctrl-a f` | Jump to an agent needing attention |
| `Ctrl-a d` / `Ctrl-a q` | Detach, leaving processes running |

### Tabs and panes

| Key | Action |
|-----|--------|
| `Ctrl-t` / `Ctrl-a c` | New tab: agent or terminal picker |
| `Ctrl-a p` / `Ctrl-a n` | Previous / next tab |
| `Ctrl-a 1-9` | Select tab |
| `Ctrl-a ,` | Rename tab |
| `Ctrl-a X` | Close tab and its processes |
| `Ctrl-a v` | Split right |
| `Ctrl-a -` | Split down |
| `Ctrl-a h/j/k/l` | Focus left / down / up / right |
| `Ctrl-a r`, then `h/j/k/l` | Resize pane; another key exits resize mode |
| `Ctrl-a x` | Close pane and its processes |
| `Ctrl-a z` | Toggle pane zoom |
| `Ctrl-a u` | Reopen the last recoverable closed agent |

### Copy, review and settings

| Key | Action |
|-----|--------|
| `Ctrl-a s` / mouse wheel | Enter scroll / copy mode |
| `j/k`, `g/G`, PageUp/PageDown | Navigate scrollback |
| `/`, then `n/N` | Search scrollback, next / previous match |
| `y` / Enter | Copy in scroll mode |
| `q` | Exit scroll mode |
| `Ctrl-a e` | Open / focus / close the review panel |
| `Ctrl-a b` | Toggle sidebar |
| `Ctrl-a m` | Mute / unmute sounds |
| `Ctrl-a i` | Open setup |

---

## Common Workflows

### Quick project session

```bash
cd ~/github/myproject
corgi
# Ctrl-a v to split right, then open nvim on one side
# Ctrl-a d to detach; run corgi again to reconnect
```

### Fuzzy find + jump to definition

1. `Space ff` to find and open a file
2. Navigate to a function call
3. `gd` to jump to its definition
4. `Ctrl-o` to jump back

### Code review flow in nvim

1. `Space gs` to open git status (fugitive)
2. Move cursor to a changed file, press `=` to inline diff
3. `]h` / `[h` to jump between hunks
4. `Space hp` to preview a hunk, `Space hr` to reset it

### Search and replace across files

1. `Space fg` to live grep for a pattern
2. Send results to quickfix: `Ctrl-q` in Telescope
3. `:cdo s/old/new/g | update` to replace across all matches

### Multi-pane dev layout

```bash
# Terminal: start Corgi, split into 3 panes
corgi
# Ctrl-a v → split right (editor | terminal)
# Ctrl-a - → split down in the right pane (terminal on top, logs on bottom)
# Ctrl-a h/j/k/l to move between panes; Ctrl-h/j/k/l for Neovim splits
```

---

## Tips and Tricks

- **Clipboard** — nvim uses `unnamedplus`; drag terminal text in Corgi to copy it. Hold Shift over mouse-aware applications.
- **Mouse navigation** — click tabs, panes or sidebar agents to focus them; drag split dividers to resize.
- **Tab shortcuts start at 1** with the Corgi preset.
- **Inline git blame** is always on via gitsigns — see who wrote each line without leaving nvim.
- **`:Lazy`** opens the plugin manager UI — update plugins with `U`, check status, sync lockfile.
  Treesitter is pinned to a specific commit in `init.lua`; update that pin deliberately
  and rebuild parsers with `:TSUpdate` when upgrading it.
- **`:Mason`** manages LSP servers — currently auto-installs `gopls`. Add more in `init.lua`.
- **Relative line numbers** make `5j` / `12k` jumps easy — just read the number next to the target line.
- **`Ctrl-a z`** zooms a Corgi pane and back — great for temporarily focusing on one pane.
- **Agent integration** — run your agent in a Corgi pane; Corgi detects it and handles its integration. `corgi integration status` reports hook status.
- **Remote sessions** — `ssh -t host corgi` reconnects to the runtime on that host.

---

## Troubleshooting

### No syntax highlighting

Start with `:checkhealth vim.treesitter` — it lists every parser it found, its ABI
version, and its path. Parsers install to `~/.local/share/nvim/site/parser/`.

**`attempt to call field 'get_installed' (a nil value)` on startup**

`nvim-treesitter` is on the archived `master` branch instead of `main`. The two have
incompatible APIs, and lazy.nvim aborts the whole plugin config on this error.

The spec in `init.lua` pins `branch = "main"` — if that pin is ever dropped,
lazy.nvim checks out the plugin's default branch (`master`) and rewrites
`lazy-lock.json`, so the problem returns on every sync. Verify with:

```bash
grep treesitter nvim/lazy-lock.json     # must read "branch": "main"
```

Then `:Lazy sync` to correct it.

**`incompatible architecture (have 'x86_64', need 'arm64')`**

Parsers were compiled for a different CPU than your nvim — typically leftovers from
an Intel → Apple Silicon migration. Highlighting fails even though the parsers look
installed. Check what you have, then rebuild:

```bash
file "$(command -v tree-sitter)"                        # must match `uname -m`
file ~/.local/share/nvim/site/parser/*.so | grep -c arm64

rm -f ~/.local/share/nvim/site/parser/*.so              # clear stale parsers
nvim -c 'TSUpdate'                                      # rebuild for this arch
```

Fix the CLI's architecture *first* — rebuilding with an x86_64 CLI just reproduces
the same broken parsers. Note that stale `.so` files inside the plugin directory are
untracked, so they survive branch switches and shadow correct parsers via
`runtimepath`; delete them rather than assuming a reinstall clears them.

**Highlighting works in some filetypes but not others**

The parser for that language isn't installed. `init.lua` installs a fixed list —
add the language there, or run `:TSInstall <lang>` for a one-off.

---

## Remap CapsLock to Escape

CapsLock is wasted real estate. Remapping it to Escape makes vim/nvim significantly more comfortable — no more reaching for the corner of the keyboard.

### macOS

1. **System Settings** (built-in, no install needed):
   - System Settings → Keyboard → Keyboard Shortcuts → Modifier Keys
   - Set CapsLock to Escape
   - Done. Works globally, survives reboots.

2. **Alternative — [Karabiner-Elements](https://karabiner-elements.pqrs.org/)** (more powerful):
   ```bash
   brew install --cask karabiner-elements
   ```
   - Open Karabiner-Elements → Simple Modifications
   - Map `caps_lock` → `escape`
   - Karabiner also supports dual-purpose keys (CapsLock = Esc on tap, Ctrl on hold) via Complex Modifications.

### Linux (X11)

Add to your `~/.profile` or `~/.bashrc`:

```bash
setxkbmap -option caps:escape
```

Or make it permanent in `/etc/default/keyboard`:

```
XKBOPTIONS="caps:escape"
```

Then run `sudo dpkg-reconfigure keyboard-configuration` and reboot.

**Dual-purpose** (Esc on tap, Ctrl on hold) — install [xcape](https://github.com/alols/xcape):

```bash
sudo apt install xcape
setxkbmap -option ctrl:nocaps       # CapsLock becomes Ctrl
xcape -e 'Control_L=Escape'         # tapping Ctrl fires Escape
```

### Linux (Wayland / GNOME)

```bash
gsettings set org.gnome.desktop.input-sources xkb-options "['caps:escape']"
```
