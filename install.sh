#!/usr/bin/env bash
# install.sh — config-only installer; setup.sh also provisions dependencies
set -euo pipefail

DOTFILES="$(cd "$(dirname "$0")" && pwd)"

# Back up $1 to a timestamped path so repeated runs never clobber an earlier backup.
backup() {
    local target="$1"
    if [ -e "$target" ] || [ -L "$target" ]; then
        local dest
        dest="${target}.bak.$(date +%Y%m%d%H%M%S)"
        while [ -e "$dest" ] || [ -L "$dest" ]; do dest="${dest}.1"; done
        echo "Backing up existing $target → $dest"
        mv "$target" "$dest"
    fi
}

link() {
    local src="$1" target="$2"
    mkdir -p "$(dirname "$target")"
    if [ -L "$target" ] && [ "$(readlink "$target")" = "$src" ]; then return; fi
    backup "$target"
    ln -s "$src" "$target"
    echo "Linked $target → $src"
}

remove_instruction_link() {
    # Old installers linked instruction files into this checkout; those sources
    # are gone, so such links dangle. Remove them; real files are never touched.
    local src="$1" target="$2"
    if [ -L "$target" ] && [ "$(readlink "$target")" = "$src" ]; then
        rm "$target"
        echo "Removed stale instruction link $target → $src"
    fi
}

# ── corgi ─────────────────────────────────────────────────────
install_corgi() (
    # Pin both the release URL and the script bytes before executing upstream code.
    local version="20261106T233845Z-03c72b717526"
    local expected="480a76d9dbd0867d71d5620a492f911ae887ed3f0b197dc8716c580eed272ca9"
    local tmp actual
    tmp="$(mktemp -d)"
    trap 'rm -rf "$tmp"' EXIT
    curl --disable -fsSL --proto '=https' --proto-redir '=https' \
        --connect-timeout 10 --max-time 60 \
        "https://corgi.computer/releases/$version/install.sh" -o "$tmp/install.sh"
    if command -v sha256sum >/dev/null 2>&1; then
        actual="$(sha256sum "$tmp/install.sh")"
    elif command -v shasum >/dev/null 2>&1; then
        actual="$(shasum -a 256 "$tmp/install.sh")"
    else
        echo "Corgi installation requires sha256sum or shasum." >&2
        exit 1
    fi
    if [ "${actual%% *}" != "$expected" ]; then
        echo "Corgi installer checksum mismatch; refusing to execute it." >&2
        exit 1
    fi
    # Plain output also disables the upstream installer's interactive launch.
    TERM=dumb bash "$tmp/install.sh"
)

if ! command -v corgi >/dev/null 2>&1 && [ ! -x "${CORGI_INSTALL_BIN:-$HOME/.local/bin/corgi}" ]; then
    echo "Installing Corgi…"
    install_corgi
else
    echo "Corgi already installed"
fi

# Corgi rewrites viewer.json atomically, so seed it rather than symlinking it.
# Keep existing preferences (and all runtime/session state) on subsequent runs.
CORGI_STATE_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/corgi"
CORGI_VIEWER="$CORGI_STATE_DIR/viewer.json"
if [ ! -e "$CORGI_VIEWER" ] && [ ! -L "$CORGI_VIEWER" ]; then
    mkdir -p "$CORGI_STATE_DIR"
    install -m 600 "$DOTFILES/corgi/viewer.json" "$CORGI_VIEWER"
    echo "Seeded $CORGI_VIEWER ← $DOTFILES/corgi/viewer.json"
else
    echo "Keeping existing $CORGI_VIEWER"
fi

# Retire only the link created by this repo's old installer, even if dangling.
if [ -L "$HOME/.tmux.conf" ] && [ "$(readlink "$HOME/.tmux.conf")" = "$DOTFILES/tmux/tmux.conf" ]; then
    rm "$HOME/.tmux.conf"
    echo "Removed legacy dotfiles link $HOME/.tmux.conf"
fi

# ── nvim ──────────────────────────────────────────────────────
NVIM_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/${NVIM_APPNAME:-nvim}"
mkdir -p "$NVIM_DIR"

for f in init.lua lazy-lock.json; do
    target="$NVIM_DIR/$f"
    link "$DOTFILES/nvim/$f" "$target"
done

# ── agents (tool-agnostic) ────────────────────────────────────
# agents/ holds shared skills, hooks and tools. Each
# tool gets per-item links, never a link to its whole config dir: those dirs
# also hold credentials, history and session state that must stay local.
AGENTS_SRC="$DOTFILES/agents"

link "$DOTFILES/corgi/bin/corgi-annotate" "$HOME/.local/bin/corgi-annotate"
link "$DOTFILES/bin/keystash" "$HOME/.local/bin/keystash"
link "$DOTFILES/bin/dotfiles" "$HOME/.local/bin/dotfiles"

# Global instructions belong to the machine: this repo tracks no ruleset. Each
# machine keeps one canonical file, linked into every tool's entry point. The
# canonical is seeded only when missing and never modified; an entry point that
# already exists (own file or foreign link) is left alone.
AGENTS_CANONICAL="${XDG_CONFIG_HOME:-$HOME/.config}/agent-instructions/AGENTS.md"
CLAUDE_DIR="$HOME/.claude"

seed_canonical() {
    if [ -e "$AGENTS_CANONICAL" ] || [ -L "$AGENTS_CANONICAL" ]; then return; fi
    mkdir -p "$(dirname "$AGENTS_CANONICAL")"
    install -m 644 "$AGENTS_SRC/seed.md" "$AGENTS_CANONICAL"
    echo "Seeded $AGENTS_CANONICAL (machine-local; installs never overwrite it)"
}

link_instructions() {
    local target="$1"
    remove_instruction_link "$AGENTS_SRC/AGENTS.md" "$target"
    remove_instruction_link "$DOTFILES/claude/CLAUDE.md" "$target"
    if [ -e "$target" ] || [ -L "$target" ]; then return; fi
    mkdir -p "$(dirname "$target")"
    ln -s "$AGENTS_CANONICAL" "$target"
    echo "Linked $target → $AGENTS_CANONICAL"
}

seed_canonical
link_instructions "$CLAUDE_DIR/CLAUDE.md"
link_instructions "$HOME/.codex/AGENTS.md"
# Legacy entry point from older installs; Claude Code reads CLAUDE.md only.
remove_instruction_link "$AGENTS_SRC/AGENTS.md" "$CLAUDE_DIR/AGENTS.md"
# Claude Code and Corgi rewrite settings.json, so merge the repo's entries into
# the local file instead of linking it.
python3 "$DOTFILES/claude/merge-settings" "$DOTFILES/claude/settings.json" "$CLAUDE_DIR/settings.json"
for skill in "$AGENTS_SRC"/skills/*/; do
    skill="${skill%/}"
    link "$skill" "$CLAUDE_DIR/skills/$(basename "$skill")"
done
for hook in "$AGENTS_SRC"/hooks/*; do
    link "$hook" "$CLAUDE_DIR/hooks/$(basename "$hook")"
done

for bin in "$AGENTS_SRC"/bin/*; do
    link "$bin" "$HOME/.local/bin/$(basename "$bin")"
done
case ":$PATH:" in
    *":$HOME/.local/bin:"*) ;;
    *) echo "WARNING: ~/.local/bin is not on PATH — add it to run corgi and the agent tools." ;;
esac

# OpenCode V2: shared skills; instructions, preferences and runtime state local.
python3 "$DOTFILES/opencode/install" "$DOTFILES" \
    "${XDG_CONFIG_HOME:-$HOME/.config}/opencode" "$AGENTS_CANONICAL"


# ── treesitter prerequisites ──────────────────────────────────
# nvim-treesitter (main branch) shells out to `tree-sitter build` for every
# parser, so a matching CLI must exist before nvim first starts. These are
# warnings, not failures: the symlinks above are still valid without them.
TS_CLI_MIN="0.26.1"

version_lt() {
    python3 - "$1" "$2" <<'PY'
import re
import sys
def version(text):
    return tuple(int(part) for part in re.match(r"\d+(?:\.\d+)*", text)[0].split("."))
sys.exit(0 if version(sys.argv[1]) < version(sys.argv[2]) else 1)
PY
}

echo ""
if ! command -v tree-sitter >/dev/null 2>&1; then
    echo "WARNING: tree-sitter CLI not found — parsers cannot be built."
    echo "  Without it nvim starts fine but has no syntax highlighting."
    echo "  Install (>= $TS_CLI_MIN, via a package manager, NOT npm):"
    echo "    macOS:  brew install tree-sitter-cli"
    echo "    Linux:  cargo install tree-sitter-cli   # or your distro package"
else
    ts_path="$(command -v tree-sitter)"
    ts_version="$(tree-sitter --version 2>/dev/null | awk '{print $2}')"

    if [ -n "$ts_version" ] && version_lt "$ts_version" "$TS_CLI_MIN"; then
        echo "WARNING: tree-sitter $ts_version is older than $TS_CLI_MIN ($ts_path)."
        echo "  The nvim-treesitter main branch requires >= $TS_CLI_MIN. Upgrade it."
    else
        echo "tree-sitter ${ts_version:-unknown} OK ($ts_path)"
    fi

    # An x86_64 CLI on an arm64 host builds parsers nvim cannot dlopen. This is
    # the Rosetta/Apple-Silicon trap: everything looks installed but nothing loads.
    # Only inspect real executables — version-manager shims are wrapper scripts
    # with no architecture of their own, and would report a false mismatch.
    host_arch="$(uname -m)"
    if command -v file >/dev/null 2>&1; then
        ts_file_type="$(file -Lb "$ts_path" 2>/dev/null || true)"
        case "$ts_file_type" in
            *Mach-O*|*ELF*)
                # Linux file(1) spells uname's x86_64 as x86-64.
                if [[ ${ts_file_type//x86-64/x86_64} != *"$host_arch"* ]]; then
                    echo "WARNING: $ts_path is not $host_arch — parsers it builds will fail"
                    echo "  to load with \"incompatible architecture\". Reinstall for $host_arch."
                fi
                ;;
        esac
    fi
fi

echo ""
echo "Done! Run corgi in your project directory; restart nvim to pick up changes."
echo ""
echo "On a new machine nvim auto-installs parsers on first launch. If highlighting"
echo "is missing, run :checkhealth vim.treesitter and :TSUpdate."
