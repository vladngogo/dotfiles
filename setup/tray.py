"""Workstation StatusNotifierItems for COSMIC's existing status area."""
from pathlib import Path
import signal
import sys

import health
from workstation import focus

try:
    import gi
    gi.require_version("Gtk", "3.0")
    gi.require_version("AyatanaAppIndicator3", "0.1")
    from gi.repository import AyatanaAppIndicator3 as Indicator, Gio, GLib, Gtk
except (ImportError, ValueError) as error:
    sys.exit(f"Tray needs GTK 3, PyGObject and Ayatana AppIndicator for system Python: {error}")

ICONS = {"ok": "utilities-system-monitor", "warning": "dialog-warning",
         "critical": "dialog-error", "unknown": "dialog-information"}


def dialog(title, text, confirm=False):
    window = Gtk.MessageDialog(text=title, modal=True, buttons=Gtk.ButtonsType.NONE)
    window.set_title("Workstation")
    window.format_secondary_text(text)
    if confirm:
        window.add_button("Cancel", Gtk.ResponseType.CANCEL)
        window.add_button("Back up now", Gtk.ResponseType.OK)
        window.set_default_response(Gtk.ResponseType.CANCEL)
    else:
        window.add_button("Close", Gtk.ResponseType.OK)
    result = window.run()
    window.destroy()
    return result == Gtk.ResponseType.OK


class AlertDetails(Gtk.Window):
    def __init__(self, title):
        super().__init__(title=title)
        self.set_default_size(560, 380)
        self.set_border_width(18)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        self.summary = Gtk.Label(xalign=0)
        box.pack_start(self.summary, False, False, 0)
        scroll = Gtk.ScrolledWindow()
        text = Gtk.TextView(editable=False, cursor_visible=False, wrap_mode=Gtk.WrapMode.WORD_CHAR,
                            left_margin=10, right_margin=10, top_margin=10, bottom_margin=10)
        self.buffer = text.get_buffer()
        self.messages = None
        scroll.add(text)
        box.pack_start(scroll, True, True, 0)
        self.add(box)

    def update_report(self, report):
        self.summary.set_text("\n".join(health.summary(report)))
        if report["alerts"] != self.messages:
            self.messages = report["alerts"]
            self.buffer.set_text("\n\n".join(self.messages) or "No alert details available.")


class Tray:
    def __init__(self, kind):
        self.kind = kind
        self.last = None
        self.details_window = None
        self.busy = False
        self.title = "Workstation health" if kind == "health" else "Desktop actions"
        self.item = Indicator.Indicator.new("dotfiles-" + kind, "system-run-symbolic",
                                            Indicator.IndicatorCategory.APPLICATION_STATUS)
        self.item.set_title(self.title)
        self.refresh()
        self.item.set_status(Indicator.IndicatorStatus.ACTIVE)
        GLib.timeout_add_seconds(30, self.refresh)

    def add(self, label, callback=None, *args):
        item = Gtk.MenuItem.new_with_label(label)
        if callback is None:
            item.set_sensitive(False)
        else:
            item.connect("activate", lambda _: callback(*args))
        self.menu.append(item)

    def refresh(self):
        if self.kind == "health":
            report = health.snapshot()
            if self.details_window is not None:
                self.details_window.update_report(report)
            state = (report["level"], health.summary(report))
            icon = ICONS[report["level"]]
        else:
            try:
                state = ("focus", focus())
            except (ValueError, OSError):
                state = ("focus", None)
            icon = "system-run-symbolic"
        if self.last == state:
            return True
        self.last = state
        self.item.set_icon_full(icon, self.title)
        self.menu = Gtk.Menu()
        self.add(self.title)
        self.menu.append(Gtk.SeparatorMenuItem())
        if self.kind == "health":
            for row in state[1]:
                self.add(row)
            self.add("View alert details…", self.details)
            self.add("Refresh now", self.refresh)
            self.menu.append(Gtk.SeparatorMenuItem())
            self.add("Back up home…", self.backup)
        else:
            self.add("Open work apps", self.action, "work")
            self.add("Open development tools", self.action, "develop")
            self.add("Open game launchers", self.action, "gaming")
            self.menu.append(Gtk.SeparatorMenuItem())
            if state[1] is None:
                self.add("Do Not Disturb unavailable")
            else:
                target = "off" if state[1] else "on"
                self.add(f"Turn {target} Do Not Disturb", self.action, "focus", target)
            self.add("Repair monitor audio", self.action, "recover", "audio")
            self.add("Display settings…", self.action, "recover", "displays")
        self.menu.append(Gtk.SeparatorMenuItem())
        self.add("Quit", Gtk.main_quit)
        self.menu.show_all()
        self.item.set_menu(self.menu)
        return True

    def details(self):
        if self.details_window is None:
            self.details_window = AlertDetails(title=self.title)
            self.details_window.connect("destroy", self.details_closed)
        self.details_window.update_report(health.snapshot())
        self.details_window.show_all()
        self.details_window.present()

    def details_closed(self, window):
        self.details_window = None

    def backup(self):
        if dialog("Start a home backup?", "This requests the existing Restic user service.", True):
            self.action("backup")

    def action(self, *args):
        if self.busy:
            return
        command = [sys.executable, str(Path(__file__).with_name("desktop.py")), *args]
        try:
            child = Gio.Subprocess.new(command, Gio.SubprocessFlags.NONE)
        except GLib.Error as error:
            dialog("Could not start action", str(error))
            return
        self.busy = True
        child.wait_async(None, self.finished, args)

    def finished(self, child, result, args):
        self.busy = False
        try:
            child.wait_finish(result)
            if not child.get_successful():
                dialog("Action failed", "For details run dotfiles desktop " + " ".join(args))
            elif args[0] in ("backup", "recover") and args[-1] != "displays":
                dialog("Service requested", "The request was accepted. Completion is still pending.")
        except GLib.Error as error:
            dialog("Action failed", str(error))
        self.refresh()


if __name__ == "__main__":
    if sys.argv[1:] == ["--check"]:
        sys.exit(0)
    if len(sys.argv) != 2 or sys.argv[1] not in ("health", "actions"):
        sys.exit("Choose health or actions")
    if not Gtk.init_check()[0]:
        sys.exit("Start this applet in a graphical session")
    try:
        from gi.repository import GLibUnix
        add_signal = GLibUnix.signal_add
    except (ImportError, AttributeError):
        add_signal = GLib.unix_signal_add
    add_signal(GLib.PRIORITY_DEFAULT, signal.SIGTERM, Gtk.main_quit)
    tray = Tray(sys.argv[1])
    Gtk.main()
    tray.item.set_status(Indicator.IndicatorStatus.PASSIVE)
