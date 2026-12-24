"""Opt-in Linux desktop profiles. Keep application and configuration writes separate."""
import argparse
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile

PROFILES = Path(__file__).resolve().parents[1] / "profiles"
REMOTES = {
    "flathub": "https://dl.flathub.org/repo/flathub.flatpakrepo",
    "cosmic": "https://apt.pop-os.org/cosmic/cosmic.flatpakrepo",
}


def xdg(name, fallback):
    root = Path(os.environ.get(name) or Path.home() / fallback)
    if not root.is_absolute():
        raise ValueError(f"{name} must be absolute")
    return root


def applications(data, profile):
    apps = {}
    commands = set()
    for group in data["profiles"][profile]:
        commands.update(data["commands"].get(group, []))
        for remote, names in data["groups"][group].items():
            if remote not in REMOTES:
                raise ValueError(f"Unknown remote {remote}")
            for name in names:
                if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_.-]+", name) or name in apps:
                    raise ValueError(f"Invalid or duplicate application {name}")
                apps[name] = remote
    return apps, commands


def flatpak(*args):
    return subprocess.check_output(["flatpak", *args], text=True, timeout=60).splitlines()


def app_plan(apps, install=False):
    if not shutil.which("flatpak"):
        print("Missing Flatpak. Install it with your distribution's package manager.")
        if install:
            raise ValueError("Flatpak required")
        return False
    current = set(flatpak("list", "--app", "--columns=application"))
    remotes = set(flatpak("remotes", "--user", "--columns=name"))
    missing = sorted(set(apps) - current)
    print(f"Flatpaks present: {len(apps) - len(missing)}/{len(apps)}")
    for remote, url in REMOTES.items():
        names = [name for name in missing if apps[name] == remote]
        if not names:
            continue
        if remote not in remotes:
            print(f"flatpak remote-add --user --if-not-exists {remote} {url}")
            if install:
                raise ValueError("Review and add the missing user remote first")
    for remote in REMOTES:
        names = [name for name in missing if apps[name] == remote]
        if names:
            print(f"Missing from {remote}: " + " ".join(names), flush=True)
            if install:
                subprocess.run(["flatpak", "install", "--user", "--app", remote, *names],
                               check=True)
    if install and missing:
        return app_plan(apps)
    return not missing


def report_optional_panel_apps():
    data_home = xdg("XDG_DATA_HOME", ".local/share")
    search = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    dirs = [data_home, *(Path(d) for d in search.split(":") if d)]
    plugin = "io.github.hepp3n.kdeconnect"
    if not any((d / "applications" / (plugin + ".desktop")).is_file() for d in dirs):
        print(f"Optional dock applet unavailable: {plugin}")


def settings():
    data = json.loads((PROFILES / "cosmic-v1.json").read_text())
    for component, fields in data.items():
        if not re.fullmatch(r"[A-Za-z]+(?:\.[A-Za-z]+)*", component):
            raise ValueError("Invalid COSMIC component")
        for key, value in fields.items():
            if not re.fullmatch(r"[a-z][a-z0-9_]*", key) or not isinstance(value, str):
                raise ValueError("Invalid COSMIC field")
            yield Path("com.system76.Cosmic" + component) / "v1" / key, value


def config_plan(root):
    changes = {}
    preserved = []
    matched = 0
    for relative, desired in settings():
        path = root / relative
        if any(p.is_symlink() for p in (root, path.parent.parent, path.parent, path)):
            raise ValueError(f"Refusing symlink in COSMIC path: {relative}")
        try:
            old = path.read_text()
        except FileNotFoundError:
            old = None
        if old == desired:
            matched += 1
        elif old is not None and relative.parts[0] == "com.system76.CosmicSettings.Shortcuts":
            # Local mappings can include power-button and voice commands.
            preserved.append(relative)
        else:
            changes[relative] = (old, desired)
    print(f"COSMIC: {matched} matched, {len(changes)} pending, {len(preserved)} local")
    for relative in preserved:
        print(f"Keep local shortcut map: {relative}")
    for relative, (old, _) in changes.items():
        print("Create" if old is None else "Replace", relative)
    return changes


def write_file(path, value):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    try:
        with tmp:
            tmp.write(value.encode())
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def apply_config(root, changes, replace):
    existing = [rel for rel, (old, _) in changes.items() if old is not None]
    if existing:
        if not replace:
            raise ValueError("Review conflicts with desktop plan, then use apply --replace")
        state = xdg("XDG_STATE_HOME", ".local/state") / "dotfiles"
        state.mkdir(parents=True, exist_ok=True, mode=0o700)
        backup = Path(tempfile.mkdtemp(prefix="cosmic-", dir=state))
        for rel in existing:
            write_file(backup / rel, changes[rel][0])
        print(f"Backed up replaced settings in {backup}", flush=True)
    for rel, (_, desired) in changes.items():
        write_file(root / rel, desired)


def main():
    data = json.loads((PROFILES / "apps.json").read_text())
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["plan", "check", "apps", "apply"], nargs="?", default="plan")
    parser.add_argument("--profile", choices=data["profiles"], default="desktop")
    parser.add_argument("--replace", action="store_true", help="Back up and replace conflicting settings")
    args = parser.parse_args()
    if platform.system() != "Linux":
        parser.error("Linux desktop required")
    if args.replace and args.action != "apply":
        parser.error("--replace requires apply")
    apps, commands = applications(data, args.profile)
    root = xdg("XDG_CONFIG_HOME", ".config") / "cosmic"
    if args.action == "apply":
        changes = config_plan(root)
        apply_config(root, changes, args.replace)
        return int(bool(config_plan(root))) if changes else 0
    if args.action == "apps":
        return int(not app_plan(apps, install=True))
    missing = sorted(cmd for cmd in commands if not shutil.which(cmd))
    print("Missing host commands: " + (", ".join(missing) or "none"))
    report_optional_panel_apps()
    ready = app_plan(apps)
    changes = config_plan(root)
    return int(args.action == "check" and (bool(missing) or not ready or bool(changes)))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        sys.exit(f"Desktop profile stopped: {exc}")
