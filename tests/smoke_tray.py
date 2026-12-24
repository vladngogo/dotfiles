"""Exercise real GTK tray registration and DBusMenu events in a private session."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
WATCHER = "org.kde.StatusNotifierWatcher"


def wait_for(probe):
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        result = probe()
        if result:
            return result
        time.sleep(0.05)
    raise AssertionError(f"Timed out waiting for {probe}")


def session():
    import dbus
    import dbus.service
    from dbus.mainloop.glib import DBusGMainLoop
    from gi.repository import GLib

    DBusGMainLoop(set_as_default=True)
    bus = dbus.SessionBus()
    registered = {}

    class Watcher(dbus.service.Object):
        # Ayatana 0.6 checks the host property before registering any items.
        @dbus.service.method(dbus.PROPERTIES_IFACE, in_signature="s", out_signature="a{sv}")
        def GetAll(self, interface):
            if interface == WATCHER:
                return {"IsStatusNotifierHostRegistered": dbus.Boolean(True)}
            return {}

        @dbus.service.method(WATCHER, in_signature="s", out_signature="", sender_keyword="sender")
        def RegisterStatusNotifierItem(self, path, sender=None):
            registered[path.rsplit("/", 1)[-1]] = bus.get_object(sender, path, introspect=False)

    name = dbus.service.BusName(WATCHER, bus, do_not_queue=True)
    watcher = Watcher(name, "/StatusNotifierWatcher")

    def ready():
        GLib.MainContext.default().iteration(False)
        return len(registered) == 2

    def prop(kind, key):
        return registered["dotfiles_" + kind].Get(
            "org.kde.StatusNotifierItem", key, dbus_interface="org.freedesktop.DBus.Properties")

    def menu(kind):
        item = registered["dotfiles_" + kind]
        proxy = bus.get_object(item.bus_name, prop(kind, "Menu"))
        actions = dbus.Interface(proxy, "com.canonical.dbusmenu")
        _, tree = actions.GetLayout(0, -1, ["label"])
        labels = {str(node[1].get("label")): node[0] for node in tree[2]}
        return actions, labels

    def click(kind, label):
        actions, labels = menu(kind)
        actions.Event(labels[label], "clicked", dbus.Int32(0, variant_level=1), 0)

    home = Path.home()
    queue = home / ".local/share/sysbaseline/alerts/pending.json"
    queue.parent.mkdir(parents=True)
    queue.write_text(json.dumps({"id": {"acked": False,
                                       "alert": {"severity": "critical", "message": "secret"}}}))
    children = []
    try:
        # -u confines the HTTP frontend. GTK uses the separate :87 display socket.
        children.append(subprocess.Popen(["broadwayd", "-u", str(home / "http.sock"), ":87"]))
        wait_for(lambda: (home / "http.sock").is_socket())
        for kind in ("health", "actions"):
            children.append(subprocess.Popen([ROOT / "bin/dotfiles", "desktop", "applet", kind]))
        wait_for(ready)
        assert prop("health", "IconName") == "dialog-error"
        assert "secret" not in str(menu("health")[1])
        assert "Open development tools" in menu("actions")[1]
        queue.write_text("{}")
        click("health", "Refresh now")
        wait_for(lambda: prop("health", "IconName") == "dialog-information")
        wait_for(lambda: any(label.startswith("0 critical") for label in menu("health")[1]))
        click("actions", "Turn on Do Not Disturb")
        dnd = home / ".config/cosmic/com.system76.CosmicNotifications/v1/do_not_disturb"
        wait_for(lambda: dnd.is_file() and dnd.read_text() == "true")
        wait_for(lambda: "Turn off Do Not Disturb" in menu("actions")[1])
        # A panel restart drops all earlier registrations.
        bus.release_name(WATCHER)
        registered.clear()
        bus.request_name(WATCHER)
        wait_for(ready)
        assert "View alert details…" in menu("health")[1]
        assert "Open work apps" in menu("actions")[1]
        for kind in ("health", "actions"):
            click(kind, "Quit")
        assert all(child.wait(timeout=5) == 0 for child in children[1:])
        print("Both applets registered, exported menus, refreshed, re-registered and quit.")
        check_details(queue)
    finally:
        watcher.remove_from_connection()
        for child in reversed(children):
            if child.poll() is None:
                child.terminate()
                child.wait(timeout=5)


def check_details(queue):
    import gc
    sys.path.insert(0, str(ROOT / "setup"))
    from tray import Gtk, Tray

    item = Tray("health")
    item.details()
    gc.collect()
    window = item.details_window
    assert window.get_visible()
    item.details()
    assert item.details_window is window
    queue.write_text(json.dumps({"new": {"acked": False,
                                         "alert": {"severity": "warning", "message": "updated"}}}))
    item.refresh()
    assert "updated" in window.buffer.get_text(*window.buffer.get_bounds(), True)
    window.destroy()
    assert item.details_window is None
    item.details()
    assert item.details_window is not window and item.details_window in Gtk.Window.list_toplevels()
    item.details_window.destroy()
    print("Alert window survived collection, refreshed, reused and reopened.")


if __name__ == "__main__":
    if len(sys.argv) == 1:
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(HOME=tmp, XDG_RUNTIME_DIR=tmp, PATH="/usr/bin:/bin",
                       GDK_BACKEND="broadway", BROADWAY_DISPLAY=":87", GSETTINGS_BACKEND="memory",
                       NO_AT_BRIDGE="1", GIO_USE_VFS="local", LANG="C.UTF-8")
            subprocess.run(["dbus-run-session", "--", "/usr/bin/python3", __file__, "isolated"],
                           env=env, check=True, timeout=60)
    elif sys.argv[1:] == ["isolated"] and os.environ.get("XDG_RUNTIME_DIR") == str(Path.home()):
        session()
    else:
        sys.exit("Run without arguments")
