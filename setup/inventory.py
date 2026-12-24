"""Collect a comparable Linux desktop inventory without exporting settings."""
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def query(command):
    if not shutil.which(command[0]):
        return None
    result = subprocess.run(command, capture_output=True, text=True, check=True,
                            timeout=60, env={**os.environ, "LC_ALL": "C"})
    return sorted(set(result.stdout.splitlines()))


def entries(directory):
    try:
        return list(directory.iterdir())
    except FileNotFoundError:
        return []


def desktop(config):
    cosmic = config / "cosmic"
    panels = {}
    for component in entries(cosmic):
        if not component.name.startswith("com.system76.CosmicPanel."):
            continue
        for path in entries(component / "v1"):
            if path.name in {"plugins_center", "plugins_wings"}:
                # Only record plugin identifiers, never shortcut commands or settings.
                panels[str(path.relative_to(cosmic))] = re.findall(
                    r'"([a-zA-Z0-9_.-]+)"', path.read_text())
    units = config / "systemd/user"
    return {
        "panel_plugins": panels,
        "cosmic_components": sorted(p.name for p in entries(cosmic) if p.is_dir()),
        "local_units": sorted(p.name for p in entries(units)
                              if p.suffix in {".service", ".timer", ".path", ".socket"}),
        "wants": sorted(f"{d.name}/{p.name}" for d in entries(units)
                        if d.suffix == ".wants" and d.is_dir()
                        for p in entries(d) if p.is_symlink()),
    }


def brew_inventory(cellar, brewfile):
    # The repo's Linux bootstrap uses the standard prefix. Avoid brew API refreshes.
    declared = {name.split("/")[-1] for name in
                re.findall(r'^brew "([^"]+)"', brewfile.read_text(), re.M)}
    installed = {p.name for p in entries(cellar) if p.is_dir() and entries(p)}
    return {"declared": sorted(declared), "missing": sorted(declared - installed),
            "other_including_dependencies": sorted(installed - declared)}


def main():
    if platform.system() != "Linux":
        sys.exit("Desktop inventory requires Linux.")
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    report = {
        "desktop": desktop(config),
        "brew": brew_inventory(Path("/home/linuxbrew/.linuxbrew/Cellar"), ROOT / "Brewfile"),
        "apt_manual": query(["apt-mark", "showmanual"]),
        "pacman_explicit": query(["pacman", "-Qqe"]),
        "flatpak": query(["flatpak", "list", "--app", "--columns=application,installation"]),
    }
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.SubprocessError, UnicodeError) as error:
        sys.exit(f"Inventory failed: {error}")
