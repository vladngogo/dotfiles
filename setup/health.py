"""Read sysbaseline and backup state without invoking the analyzer or marking alerts."""
import json
import os
from pathlib import Path
import time


def data_dir():
    default = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "sysbaseline"
    return Path(os.environ.get("SYSBASELINE_DATA_DIR") or default)


def read_map(path):
    data = json.loads(path.read_bytes())
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object")
    return data


def age(path, now):
    seconds = now - path.stat().st_mtime
    if seconds < 0:
        raise ValueError("Future timestamp")
    if seconds < 60:
        label = "just now"
    elif seconds < 3600:
        label = f"{int(seconds // 60)}m ago"
    else:
        label = f"{int(seconds // 3600)}h ago"
    return seconds, label


def snapshot(now=None):
    now = time.time() if now is None else now
    root = data_dir()
    queue = root / "alerts/pending.json"
    counts = {"critical": 0, "warning": 0, "acknowledged": 0}
    issues, alerts, rows = [], [], []
    try:
        config = read_map(root / "config.json")
    except FileNotFoundError:
        config = {}
    except (OSError, ValueError):
        config = {}
        issues.append("Unreadable sysbaseline configuration")
    try:
        pending = read_map(queue)
        invalid = False
        for item in pending.values():
            if not isinstance(item, dict) or not isinstance(item.get("alert"), dict):
                invalid = True
                continue
            alert = item["alert"]
            severity = alert.get("severity")
            if severity not in ("critical", "warning") or not isinstance(item.get("acked"), bool):
                invalid = True
                continue
            if item["acked"]:
                counts["acknowledged"] += 1
            else:
                counts[severity] += 1
                message = alert.get("message")
                if isinstance(message, str):
                    clean = "".join(c if c.isprintable() else " " for c in message)
                    alerts.append(f"[{severity}] " + " ".join(clean.split()))
        if invalid:
            issues.append("One or more alerts unreadable")
        seconds, label = age(queue, now)
        rows.append(f"Analyzer updated {label}")
        if seconds > (3 if config.get("monitor_host") else 48) * 3600:
            issues.append("Analyzer data is stale")
    except (OSError, ValueError):
        issues.append("Alert queue unavailable or invalid")
    try:
        run = max((root / "runs").glob("*-health.json"))
        data = read_map(run)
        seconds, label = age(run, now)
        rows.append(f"Health check {label}")
        if data.get("status") != "ok" or data.get("tier") != "health":
            issues.append("Last health check did not pass")
        elif seconds > 48 * 3600:
            issues.append("Health check is overdue")
    except (OSError, ValueError):
        issues.append("Health check unavailable")
    try:
        default = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "restic/home.success"
        marker = Path(config.get("backup_success_file") or default)
        if not marker.is_absolute() or not marker.is_file():
            raise ValueError("No backup marker")
        seconds, label = age(marker, now)
        rows.append(f"Home backup {label}")
        if seconds > 48 * 3600:
            issues.append("Home backup is overdue")
    except (OSError, TypeError, ValueError):
        issues.append("Backup success unverified")
    level = ("critical" if counts["critical"] else "warning" if counts["warning"]
             else "unknown" if issues else "ok")
    return {"level": level, "counts": counts, "rows": rows, "issues": issues, "alerts": alerts}


def summary(report):
    c = report["counts"]
    warnings = "warning" if c["warning"] == 1 else "warnings"
    return [f"{c['critical']} critical · {c['warning']} {warnings} · {c['acknowledged']} acknowledged",
            *report["rows"], *report["issues"]]
