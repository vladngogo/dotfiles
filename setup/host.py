"""Offline snapshots of explicitly selected machine-local workstation files."""
import argparse
import json
import os
from pathlib import Path
import platform
import stat
import sys
import tempfile
from datetime import datetime, timezone

from desktop_common import xdg


def names(values):
    if not isinstance(values, list) or any(not isinstance(v, str) or not v for v in values):
        raise ValueError("Expected a list of nonempty strings")
    if len(values) != len(set(values)):
        raise ValueError("Duplicate profile entry")
    return values


def local(root, name):
    relative = Path(name)
    if relative.is_absolute() or ".." in relative.parts or not relative.parts or str(relative) != name:
        raise ValueError(f"Expected relative path under {root}: {name}")
    path = root
    for part in relative.parts:
        path = path / part
        if path.is_symlink():
            raise ValueError(f"Refusing symlink: {path}")
    return path


def private_json(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError(f"Expected a private, user-owned JSON file: {path}")
    return json.loads(path.read_bytes())


def read_file(path):
    try:
        info = path.stat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_size > 1024 * 1024:
        raise ValueError(f"Expected a small regular text file: {path}")
    return {"text": path.read_bytes().decode(), "executable": bool(info.st_mode & stat.S_IXUSR)}


def validate(profile):
    required = {"hostname", "home", "user", "reference", "enabled", "masked", "kernel"}
    if not isinstance(profile, dict) or set(profile) != required:
        raise ValueError("Invalid hardware profile. See README for the required fields.")
    if profile["hostname"] != platform.node() or profile["home"] != str(Path.home()):
        raise ValueError("Different hostname or home. Review this machine's hardware profile.")
    for field in required - {"hostname", "home"}:
        names(profile[field])
    for name in profile["user"]:
        local(Path.home(), name)
    for name in profile["reference"]:
        if not name.startswith(("/etc/", "/usr/local/")):
            raise ValueError(f"Expected /etc or /usr/local reference: {name}")
        local(Path("/"), name[1:])
    for link in profile["enabled"]:
        path = Path(link)
        if (len(path.parts) != 2 or ".." in path.parts or str(path) != link
                or not path.parts[0].endswith(".wants")):
            raise ValueError(f"Expected target.wants/unit: {link}")
    for name in profile["masked"]:
        if Path(name).name != name or not name.endswith(".target"):
            raise ValueError(f"Expected a systemd target: {name}")


def system_checks(profile):
    flags = Path("/proc/cmdline").read_text().split()
    problems = []
    for key in profile["kernel"]:
        if key not in flags:
            problems.append("Kernel option differs: " + key.split("=")[0])
    for name in profile["masked"]:
        mask = Path("/etc/systemd/system") / name
        if not mask.is_symlink() or mask.resolve() != Path("/dev/null"):
            problems.append(f"Check persistent mask: {name}")
    return problems


def link_checks(profile):
    units = xdg("XDG_CONFIG_HOME", ".config") / "systemd/user"
    problems = []
    for name in profile["enabled"]:
        link = units / name
        unit = units / link.name
        if not link.is_symlink() or not unit.is_file() or link.resolve() != unit.resolve():
            problems.append(f"Check user enablement: {name}")
    return problems


def capture(state, profile, files):
    state.mkdir(parents=True, mode=0o700, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    with tempfile.NamedTemporaryFile(mode="w", dir=state, delete=False) as temp:
        pending = Path(temp.name)
        try:
            json.dump({"profile": profile, "files": files}, temp, indent=2)
            temp.close()
            target = state / f"{stamp}-{pending.name}.json"
            pending.rename(target)
        finally:
            pending.unlink(missing_ok=True)
    print(f"Private snapshot: {target}")


def restore(missing):
    for name, record in missing.items():
        path = local(Path.home(), name)
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        # Publish the complete file only if the destination is still absent.
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
            try:
                temp.write(record["text"].encode())
                temp.close()
                if record["executable"]:
                    os.chmod(temp.name, 0o700)
                os.link(temp.name, path)
            finally:
                Path(temp.name).unlink(missing_ok=True)
        print(f"Restored {name}")
    print("No units enabled or started. Run dotfiles host check to review.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("plan", "capture", "check", "restore"), nargs="?", default="plan")
    parser.add_argument("--snapshot", type=Path, help="Select a trusted snapshot for check or restore")
    args = parser.parse_args()
    if platform.system() != "Linux" or os.geteuid() == 0:
        parser.error("Run as a regular Linux user")
    if args.snapshot and args.action not in ("check", "restore"):
        parser.error("--snapshot requires check or restore")
    config = xdg("XDG_CONFIG_HOME", ".config") / "dotfiles/host.json"
    state = xdg("XDG_STATE_HOME", ".local/state") / "dotfiles/hardware"
    if not config.is_file():
        sys.exit(f"No hardware profile at {config}. See README for setup.")
    profile = private_json(config)
    validate(profile)
    files = {n: read_file(local(Path.home(), n)) for n in profile["user"]}
    files.update({n: read_file(Path(n)) for n in profile["reference"]})
    problems = system_checks(profile)
    missing = {}
    if args.action in ("check", "restore"):
        source = args.snapshot or max(state.glob("*.json"), default=None)
        if not source:
            sys.exit("No snapshot. Run dotfiles host capture after reviewing the plan.")
        saved = private_json(source)
        if saved["profile"] != profile or set(saved["files"]) != set(files):
            sys.exit("Snapshot does not match this host profile")
        for name, current in files.items():
            record = saved["files"][name]
            if not isinstance(record["text"], str) or not isinstance(record["executable"], bool):
                sys.exit("Invalid snapshot file entry")
            if current is None and name in profile["user"]:
                missing[name] = record
            elif record != current:
                problems.append(f"Changed or missing: {name}")
    else:
        for name, current in files.items():
            label = "Reference only" if name.startswith("/") else "User file"
            print(f"{label}: {name}")
            if current is None:
                problems.append(f"Missing: {name}")
    if args.action == "restore" and not problems:
        restore(missing)
        missing.clear()
    problems += link_checks(profile)
    for problem in problems:
        print(problem)
    for name in missing:
        print(f"Missing user file: {name}")
    print(f"{len(profile['user'])} user files, {len(profile['reference'])} system references")
    if args.action == "capture" and not problems:
        capture(state, profile, files)
    if args.action == "check" and not (problems or missing):
        print("Hardware files, links, masks and kernel options match.")
    return int(bool(problems or missing))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as error:
        sys.exit(f"Hardware profile stopped: {error}")
