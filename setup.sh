#!/usr/bin/env bash
# Bootstrap uses only the system shell; Python comes from the shared Brewfile.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
action="${1:-install}"
case "$action" in
    host) shift; exec python3 "$ROOT/setup/host.py" "$@" ;;
    desktop) shift; exec python3 "$ROOT/setup/desktop.py" "$@" ;;
    install|update|apply-update|doctor|plan|inventory|connections) ;;
    *) echo "Usage: ./setup.sh [install|update|doctor|plan|inventory|host|desktop|connections]" >&2; exit 64 ;;
esac
[ "$#" -le 1 ] || { echo "Expected one command" >&2; exit 64; }

if [ "$action" = inventory ]; then
    exec python3 "$ROOT/setup/inventory.py"
fi

os="$(uname -s)"
arch="$(uname -m)"
packages=()
case "$os:$arch" in
    Darwin:arm64) ;;
    Darwin:*) echo "Use a native Apple Silicon terminal (uname -m must be arm64), not Rosetta." >&2; exit 1 ;;
    Linux:x86_64|Linux:aarch64)
        # shellcheck disable=SC1091
        . /etc/os-release
        case "$ID" in
            ubuntu|pop) packages=(build-essential procps) ;;
            arch|cachyos)
                if [ "$arch" != x86_64 ]; then
                    echo "Arch and CachyOS require x86_64 for this setup." >&2
                    exit 1
                fi
                packages=(base-devel procps-ng)
                ;;
            *) echo "Supported Linux distributions: Ubuntu, Pop!_OS, Arch and CachyOS." >&2; exit 1 ;;
        esac
        packages+=(curl file git unzip fontconfig wl-clipboard xclip)
        ;;
    *) echo "Unsupported platform: $os $arch" >&2; exit 1 ;;
esac

if [ "$action" = connections ]; then
    cat "$ROOT/setup/connections.txt"
    exit 0
fi
if [ "$action" = plan ]; then
    printf 'Platform: %s %s\n' "$os" "$arch"
    cat "$ROOT/Brewfile"
    echo "Also: Claude Code, Codex (user-local npm), Corgi, Plannotator, shell/config links."
    if [ "$os" = Linux ]; then echo "Linux prerequisites: ${packages[*]}"; fi
    echo "No provider accounts, endpoints, keys or login sessions are copied."
    exit 0
fi

if [ "$action" = update ]; then
    if [ -n "$(git -C "$ROOT" status --porcelain)" ]; then
        echo "Checkout has local changes; commit or stash them before dotfiles update." >&2
        exit 1
    fi
    git -C "$ROOT" pull --ff-only
    exec bash "$ROOT/setup.sh" apply-update
fi

brew_bin="$(command -v brew || true)"
if [ -z "$brew_bin" ]; then
    for candidate in /opt/homebrew/bin/brew /home/linuxbrew/.linuxbrew/bin/brew; do
        if [ -x "$candidate" ]; then brew_bin="$candidate"; break; fi
    done
fi
if [ -z "$brew_bin" ]; then
    echo "Homebrew is required. On this host, run the bootstrap commands in README.md, then rerun ./setup.sh." >&2
    exit 1
fi
prefix="$("$brew_bin" --prefix)"
if [ "$os" = Darwin ] && [ "$prefix" != /opt/homebrew ]; then
    echo "Apple Silicon requires native Homebrew at /opt/homebrew (found $prefix)." >&2
    exit 1
fi
if [ "$os" = Linux ] && [ "$prefix" != /home/linuxbrew/.linuxbrew ]; then
    echo "Use Homebrew's supported Linux prefix /home/linuxbrew/.linuxbrew (found $prefix)." >&2
    exit 1
fi
export PATH="$HOME/.local/share/dotfiles/npm/bin:$prefix/opt/python@3.13/libexec/bin:$prefix/bin:$prefix/sbin:$HOME/.local/bin:$PATH"

if [ "$action" != doctor ]; then
    if [ "$os" = Linux ]; then
        if [ "$ID" = arch ] || [ "$ID" = cachyos ]; then
            if ! pacman -Q "${packages[@]}" >/dev/null 2>&1; then
                echo "Linux host — run this command yourself, then rerun ./setup.sh:" >&2
                echo "sudo pacman -Syu --needed ${packages[*]}" >&2
                exit 1
            fi
        else
            for package in "${packages[@]}"; do
                if [ "$(dpkg-query -W -f='${Status}' "$package" 2>/dev/null || true)" != "install ok installed" ]; then
                    echo "Linux host — run this block yourself, then rerun ./setup.sh:" >&2
                    echo "sudo apt-get update" >&2
                    echo "sudo apt-get install -y ${packages[*]}" >&2
                    exit 1
                fi
            done
        fi
    elif ! xcode-select -p >/dev/null 2>&1; then
        echo "Mac host — run xcode-select --install, complete the installer, then rerun ./setup.sh." >&2
        exit 1
    fi
    export HOMEBREW_NO_INSTALL_CLEANUP=1
    "$brew_bin" update
    "$brew_bin" bundle --file="$ROOT/Brewfile"
fi
exec python3 "$ROOT/setup/manage.py" "$action"
