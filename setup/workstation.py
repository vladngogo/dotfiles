"""Shared desktop actions for the CLI and the two optional tray items."""
import argparse
import json
import os
from pathlib import Path
import platform
import re
import shlex
import subprocess

from desktop_common import PROFILES, write_file, xdg
import health

GROUPS = ("work", "develop", "gaming")
APPLETS = ("health", "actions")
COMMANDS = ("health", *GROUPS, "focus", "backup", "recover", "applet", "applets")
UNITS = {"backup": "restic-home.service", "recover": "fix-hdmi-audio-output.service"}


def launchers(group):
    defaults = json.loads((PROFILES / "launchers.json").read_text())
    local = xdg("XDG_CONFIG_HOME", ".config") / "dotfiles/launchers.json"
    if local.exists():
        custom = json.loads(local.read_text())
        if not isinstance(custom, dict) or not set(custom) <= set(GROUPS):
            raise ValueError("Expected launch groups in dotfiles/launchers.json")
        defaults.update(custom)
    ids = defaults[group]
    if not isinstance(ids, list) or not ids:
        raise ValueError(f"Empty or invalid launch group: {group}")
    return ids


def launcher_path(app):
    choices = app if isinstance(app, list) else [app]
    if not choices or any(not isinstance(i, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", i)
                          for i in choices):
        raise ValueError("Expected desktop IDs without arguments or paths")
    data = xdg("XDG_DATA_HOME", ".local/share")
    search = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    dirs = [data, *(Path(d) for d in search.split(":") if d.startswith("/")),
            data / "flatpak/exports/share", Path("/var/lib/flatpak/exports/share")]
    for choice in choices:
        for directory in dirs:
            path = directory / "applications" / (choice + ".desktop")
            if path.is_file():
                return path
    raise ValueError("Missing launcher: " + " or ".join(choices))


def focus(value="status", dry_run=False):
    root = xdg("XDG_CONFIG_HOME", ".config")
    path = root / "cosmic/com.system76.CosmicNotifications/v1/do_not_disturb"
    if any(p.is_symlink() for p in (path, path.parent, path.parents[1], path.parents[2])):
        raise ValueError("Refusing a symlink in notification settings")
    try:
        old = path.read_text().strip()
    except FileNotFoundError:
        old = "false"
    if old not in {"true", "false"}:
        raise ValueError("Unexpected COSMIC Do Not Disturb value")
    if value == "status":
        return old == "true"
    if value not in ("on", "off"):
        raise ValueError("Expected on or off")
    new = "true" if value == "on" else "false"
    if not dry_run and new != old:
        write_file(path, new)
    return new == "true"


def commands(action, target=None):
    if action in GROUPS:
        return [["gio", "launch", str(launcher_path(app))] for app in launchers(action)]
    if action == "recover" and target == "displays":
        return [["gio", "launch", str(launcher_path("com.system76.CosmicSettings.Displays"))]]
    if action == "recover" and target != "audio":
        raise ValueError("Choose audio or displays")
    if action not in UNITS:
        raise ValueError("Unknown workstation action")
    return [["systemctl", "--user", "--no-block", "start", UNITS[action]]]


def manage_applets(operation, selection, dry_run):
    template = PROFILES / "dotfiles-applet@.service"
    units = xdg("XDG_CONFIG_HOME", ".config") / "systemd/user"
    target = units / template.name
    names = APPLETS if selection == "both" else [selection]
    instances = [f"dotfiles-applet@{name}.service" for name in names]
    if target.is_symlink() or (target.exists() and target.read_bytes() != template.read_bytes()):
        raise ValueError(f"Refusing a different service template at {target}")
    if operation in ("enable", "start"):
        installed = Path.home() / ".local/bin/dotfiles"
        if not installed.is_file() or installed.resolve() != PROFILES.parent / "bin/dotfiles":
            raise ValueError("Run this command from the installed dotfiles checkout")
        if not dry_run:
            subprocess.run(["/usr/bin/python3", str(PROFILES.parent / "setup/tray.py"), "--check"],
                           check=True, timeout=10)
        if not target.exists():
            if dry_run:
                print(f"Install {template.name} in {units}")
            else:
                units.mkdir(parents=True, exist_ok=True)
                with target.open("xb") as stream:
                    stream.write(template.read_bytes())
    ctl = ["systemctl", "--user"]
    tasks = [ctl + ["daemon-reload"]] if operation in ("enable", "start") else []
    flags = ["--now"] if operation in ("enable", "disable") else []
    tasks.append(ctl + [operation, *flags, *instances])
    for command in tasks:
        if dry_run:
            print(shlex.join(command))
        else:
            subprocess.run(command, check=True, timeout=30)


def run(argv):
    if platform.system() != "Linux":
        raise ValueError("Linux desktop required")
    parser = argparse.ArgumentParser(prog="dotfiles desktop", description=__doc__)
    sub = parser.add_subparsers(required=True, dest="action")
    status = sub.add_parser("health", help="Read sysbaseline and backup freshness")
    status.add_argument("--details", action="store_true", help="Include private alert messages")
    status.add_argument("--json", action="store_true")
    status.add_argument("--check", action="store_true", help="Exit 1 for alerts or unverified data")
    for action in (*GROUPS, "focus", "backup", "recover"):
        command = sub.add_parser(action)
        command.add_argument("--dry-run", action="store_true")
        if action == "focus":
            command.add_argument("target", choices=("on", "off", "status"), default="status", nargs="?")
        if action == "recover":
            command.add_argument("target", choices=("audio", "displays"))
    sub.add_parser("applet").add_argument("target", choices=APPLETS)
    manage = sub.add_parser("applets")
    manage.add_argument("operation", choices=("start", "stop", "enable", "disable"))
    manage.add_argument("target", choices=(*APPLETS, "both"))
    manage.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    if args.action == "health":
        report = health.snapshot()
        if not args.details:
            del report["alerts"]
        if args.json:
            print(json.dumps(report, sort_keys=True))
        else:
            print(*health.summary(report), *report.get("alerts", []), sep="\n")
        return int(args.check and report["level"] != "ok")
    if args.action == "applets":
        manage_applets(args.operation, args.target, args.dry_run)
        return 0
    if args.action == "applet":
        # GTK introspection is installed for the distribution's Python.
        os.execv("/usr/bin/python3", ["/usr/bin/python3", str(Path(__file__).with_name("tray.py")), args.target])
    if args.action == "focus":
        enabled = focus(args.target, args.dry_run)
        print(("Preview: " if args.dry_run else "") + "Do Not Disturb " + ("on" if enabled else "off"))
        return 0
    for cmd in commands(args.action, getattr(args, "target", None)):
        if args.dry_run:
            print(shlex.join(cmd))
        else:
            subprocess.run(cmd, check=True, timeout=20)
            if cmd[0] == "systemctl":
                print(f"Start requested for {cmd[-1]}. Check completion with systemctl --user status {cmd[-1]}")
    return 0
