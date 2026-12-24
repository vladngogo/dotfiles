"""Shared paths and atomic writes for opt-in desktop tools."""
import os
from pathlib import Path
import tempfile

PROFILES = Path(__file__).resolve().parents[1] / "profiles"


def xdg(name, fallback):
    root = Path(os.environ.get(name) or Path.home() / fallback)
    if not root.is_absolute():
        raise ValueError(f"{name} must be absolute")
    return root


def write_file(path, value):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    try:
        with tmp:
            tmp.write(value.encode())
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)
