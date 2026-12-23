#!/usr/bin/env python3
"""App launcher for MATE on X11.  Options: --install | --uninstall | --daemon"""
import os
import sys

# Must be set before gi is imported
os.environ.setdefault("GDK_DISABLE", "vulkan")
os.environ.setdefault("GSK_RENDERER", "cairo")

import json
import subprocess
import threading
import unicodedata

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, Gdk, GdkPixbuf, Gio, GLib

APP_ID = "org.example.AppLauncher"
AUTOSTART = os.path.join(GLib.get_user_config_dir(), "autostart", APP_ID + ".desktop")
STATE = os.path.join(GLib.get_user_config_dir(), "app-launcher.json")
SKIP = {"node_modules", "__pycache__", "venv", "target"}

CSS = """
window.launcher { background: transparent; }
.card, .card * { text-shadow: none; -gtk-icon-shadow: none; }
.card { background: #1f1f23; color: #f5f5f7; border: 1px solid #3a3a40;
        border-radius: 22px; font-family: "Inter", "SF Pro Text", "Cantarell", sans-serif; }
.body { padding: 20px 20px 12px 20px; }
.card entry.search { background: #2c2c32; color: #f5f5f7; border: 1px solid #3d3d44;
        border-radius: 14px; box-shadow: none; outline: none;
        min-height: 46px; padding: 0 14px; font-size: 17px; }
.card entry.search:focus-within { border-color: #0a84ff; }
.card entry.search image { color: #98989f; }
.heading { color: #98989f; font-size: 12px; font-weight: 600; padding: 18px 10px 8px 10px; }
.card scrolledwindow, .card viewport, .card flowbox, .card list { background: transparent; border: none; }
.card flowboxchild, .card row { background: transparent; color: #f5f5f7;
        border-radius: 14px; padding: 10px 6px; outline: none; }
.card row { padding: 8px 12px; }
.card flowboxchild:hover, .card row:hover { background: #2c2c32; }
.card flowboxchild:focus-visible { background: #34343b; box-shadow: inset 0 0 0 2px #0a84ff; }
.card row:selected { background: #0a84ff; color: #fff; }
.tile { font-size: 12px; }
.card menubutton > button { background: #2c2c32; color: #c7c7cc; border: none;
        box-shadow: none; border-radius: 14px; min-width: 46px; min-height: 46px; }
.card popover > contents { background: #2c2c32; color: #f5f5f7; border-radius: 12px; }
.card popover button { color: #f5f5f7; }
"""


def fold(text):
    """Casefold and strip accents, so searches ignore them."""
    norm = unicodedata.normalize("NFD", text.casefold())
    return "".join(c for c in norm if not unicodedata.combining(c))


def load_state():
    try:
        with open(STATE) as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    return {"pinned": data.get("pinned", []), "counts": data.get("counts", {}),
            "colors": data.get("colors", {})}


SWATCHES = ["#ffffff", "#f5f5f7", "#1f1f23", "#000000", "#0b2545",
            "#3b1f5e", "#0f5132", "#7a1f2b", "#ff9f0a", "#64d2ff"]

# The color panel keeps its own colors, so it stays readable whatever you pick
PICKER_CSS = """
.card box.picker { background: #26262b; border-radius: 14px; padding: 12px; margin-top: 8px; }
.card box.picker label { color: #ffffff; }
.card box.picker button { background: #3a3a42; color: #ffffff; border: none; }
""" + "".join(
    f".card box.picker button.sw{i} {{ background: {c}; border: 1px solid #777; "
    "border-radius: 99px; min-width: 30px; min-height: 30px; padding: 0; }\n"
    for i, c in enumerate(SWATCHES))


def color_css(colors):
    """Extra CSS for the colors the user picked (none picked: default look)."""
    css = PICKER_CSS
    if "background" in colors:
        css += f""".card, .card popover > contents {{ background: {colors["background"]}; }}"""
    if "text" in colors:
        c = colors["text"]
        css += f"""
        .card, .card label, .card entry.search, .card entry.search image,
        .card menubutton > button, .card popover button {{ color: {c}; }}
        .card label.heading {{ opacity: 0.65; }}
        .card entry.search, .card menubutton > button {{ background: alpha({c}, 0.08); }}
        .card flowboxchild:hover, .card row:hover {{ background: alpha({c}, 0.10); }}
        .card row:selected {{ background: #0a84ff; }}
        .card row:selected label {{ color: #fff; }}
        """
    return css


def scan_files(limit=100_000):
    """Visible files and folders in the home directory, as (folded name, path)."""
    found = []
    for root, dirs, files in os.walk(GLib.get_home_dir()):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in SKIP]
        for name in dirs + files:
            if not name.startswith("."):
                found.append((fold(name), os.path.join(root, name)))
        if len(found) >= limit:
            break
    return found


def app_icon(info, size):
    gicon = info.get_icon() or Gio.ThemedIcon.new("application-x-executable")
    theme = Gtk.IconTheme.get_for_display(Gdk.Display.get_default())
    file = theme.lookup_by_gicon(gicon, size, 1, Gtk.TextDirection.NONE, 0).get_file()
    path = file.get_path() if file else None
    image = None
    # Render SVG themes with librsvg: GTK's own renderer can drop parts of complex icons
    if path and path.endswith(".svg") and not path.endswith("-symbolic.svg"):
        try:
            pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_size(path, size * 2, size * 2)
            image = Gtk.Image.new_from_paintable(Gdk.Texture.new_for_pixbuf(pixbuf))
        except GLib.Error:
            pass  # fall back to GTK
    image = image or Gtk.Image.new_from_gicon(gicon)
    image.set_pixel_size(size)
    return image


def watch_super(on_tap):
    """X11: call on_tap when the Super key is pressed and released on its own."""
    from Xlib import X, XK, display
    from Xlib.ext import record
    from Xlib.protocol import rq

    local, rec = display.Display(), display.Display()
    supers = {local.keysym_to_keycode(XK.string_to_keysym(n))
              for n in ("Super_L", "Super_R")} - {0}
    nothing = (0, 0)
    context = rec.record_create_context(0, [record.AllClients], [{
        "core_requests": nothing, "core_replies": nothing,
        "ext_requests": nothing * 2, "ext_replies": nothing * 2,
        "delivered_events": nothing, "errors": nothing,
        "device_events": (X.KeyPress, X.ButtonRelease),
        "client_started": False, "client_died": False}])
    alone = False

    def handle(reply):
        nonlocal alone
        if reply.category != record.FromServer or reply.client_swapped:
            return
        data = reply.data
        while data:
            event, data = rq.EventField(None).parse_binary_value(
                data, rec.display, None, None)
            if event.type == X.KeyPress:
                alone = event.detail in supers
            elif event.type == X.ButtonPress:
                alone = False  # Super + mouse moves windows
            elif event.type == X.KeyRelease and alone and event.detail in supers:
                alone = False
                on_tap(event.time)

    rec.record_enable_context(context, handle)  # blocks, so it runs in a thread


class LauncherWindow(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Start")
        self.set_default_size(720, 540)
        self.set_decorated(False)
        self.set_resizable(False)
        self.add_css_class("launcher")
        self.had_focus = False
        self.hidden_at = 0
        self.picker = None  # open color panel, if any
        self.state = load_state()
        self.files = []
        self.scanning = False
        self.scanned_at = 0

        # Same base look whatever the system theme
        Gtk.Settings.get_default().set_property("gtk-theme-name", "Default")
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS.encode())
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.colors_css = Gtk.CssProvider()
        self.colors_css.load_from_data(color_css(self.state["colors"]).encode())
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), self.colors_css,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)

        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        card.add_css_class("card")
        self.set_child(card)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        body.add_css_class("body")
        body.set_vexpand(True)
        card.append(body)

        self.entry = Gtk.SearchEntry(placeholder_text="Search apps and files")
        self.entry.set_key_capture_widget(self)
        self.entry.connect("changed", lambda *_: self.refresh())
        self.entry.connect("activate", self.on_enter)
        self.entry.set_hexpand(True)
        top = Gtk.Box(spacing=8)
        top.append(self.entry)
        top.append(self.build_color_menu())
        top.append(self.build_power())
        body.append(top)

        self.heading = Gtk.Label(xalign=0)
        self.heading.add_css_class("heading")
        body.append(self.heading)

        self.sections = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.START)
        self.results = Gtk.ListBox(valign=Gtk.Align.START)
        self.results.connect("row-activated", lambda _, r: r.run())

        self.stack = Gtk.Stack(vexpand=True)
        for name, child in (("grid", self.sections), ("results", self.results)):
            scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
            scroller.set_child(child)
            self.stack.add_named(scroller, name)
        body.append(self.stack)
        self.body = body

        keys = Gtk.EventControllerKey()
        keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self.on_key)
        self.add_controller(keys)
        self.connect("notify::is-active", self.on_active)
        self.connect("close-request", lambda *_: self.dismiss() or True)

        self.monitor = Gio.AppInfoMonitor.get()
        self.monitor.connect("changed", lambda *_: self.load_apps())
        self.load_apps()
        self.index_files()

    def build_color_menu(self):
        menu = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        button = Gtk.MenuButton(icon_name="open-menu-symbolic", has_frame=False,
                                valign=Gtk.Align.CENTER, tooltip_text="Colors")
        for text, action in (("Text color…", lambda: self.pick_color("text")),
                             ("Background color…", lambda: self.pick_color("background")),
                             ("Reset colors", self.reset_colors)):
            item = Gtk.Button(label=text, has_frame=False)
            item.connect("clicked", lambda _, run=action: (button.popdown(), run()))
            menu.append(item)
        button.set_popover(Gtk.Popover(child=menu))
        return button

    def pick_color(self, key):
        """Show a color panel under the apps, with live preview."""
        self.close_picker(save=False)
        before = dict(self.state["colors"])
        start = Gdk.RGBA()
        start.parse(before.get(key, "#f5f5f7" if key == "text" else "#1f1f23"))

        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        panel.add_css_class("picker")
        panel.before = before
        panel.append(Gtk.Label(label=f"{key.capitalize()} color", xalign=0))
        swatches = Gtk.Box(spacing=8)
        panel.append(swatches)

        sliders = {}
        for name, low, high, value in (("Red", 0, 255, start.red * 255),
                                       ("Green", 0, 255, start.green * 255),
                                       ("Blue", 0, 255, start.blue * 255),
                                       ("Opacity", 40, 100, start.alpha * 100)):
            row = Gtk.Box(spacing=10)
            row.append(Gtk.Label(label=name, xalign=0, width_chars=8))
            scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, low, high, 1)
            scale.set_hexpand(True)
            scale.set_value(value)
            sliders[name] = scale
            row.append(scale)
            panel.append(row)

        def preview(*_):
            r, g, b, a = (round(x.get_value()) for x in sliders.values())
            self.state["colors"][key] = f"rgba({r},{g},{b},{a / 100})"
            self.colors_css.load_from_data(color_css(self.state["colors"]).encode())

        def choose(_, color):
            rgba = Gdk.RGBA()
            rgba.parse(color)
            for name, part in (("Red", rgba.red), ("Green", rgba.green), ("Blue", rgba.blue)):
                sliders[name].set_value(part * 255)
            preview()

        for i, color in enumerate(SWATCHES):
            swatch = Gtk.Button(tooltip_text=color)
            swatch.add_css_class(f"sw{i}")
            swatch.connect("clicked", choose, color)
            swatches.append(swatch)
        for scale in sliders.values():
            scale.connect("value-changed", preview)

        buttons = Gtk.Box(spacing=8, halign=Gtk.Align.END)
        for text, save in (("Cancel", False), ("Done", True)):
            button = Gtk.Button(label=text)
            button.connect("clicked", lambda _, keep=save: self.close_picker(keep))
            buttons.append(button)
        panel.append(buttons)
        self.body.append(panel)
        self.picker = panel

    def close_picker(self, save):
        if not self.picker:
            return
        if not save:
            self.state["colors"] = self.picker.before
        self.apply_colors()
        self.body.remove(self.picker)
        self.picker = None
        self.entry.grab_focus()

    def reset_colors(self):
        self.close_picker(save=False)
        self.state["colors"] = {}
        self.apply_colors()

    def apply_colors(self):
        self.colors_css.load_from_data(color_css(self.state["colors"]).encode())
        self.save_state()

    def build_power(self):
        menu = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        for text, cmd in (("Lock", ["loginctl", "lock-session"]),
                          ("Sleep", ["systemctl", "suspend"]),
                          ("Restart", ["systemctl", "reboot"]),
                          ("Shut down", ["systemctl", "poweroff"])):
            button = Gtk.Button(label=text, has_frame=False)
            button.connect("clicked", lambda _, c=cmd: (self.dismiss(), subprocess.Popen(c)))
            menu.append(button)
        power = Gtk.MenuButton(icon_name="system-shutdown-symbolic", has_frame=False)
        power.set_popover(Gtk.Popover(child=menu))
        power.set_valign(Gtk.Align.CENTER)
        return power

    def load_apps(self):
        self.apps = []
        for info in Gio.AppInfo.get_all():
            if info.should_show():
                name = info.get_display_name()
                blob = fold(f"{name} {info.get_description() or ''} {info.get_executable() or ''}")
                self.apps.append((fold(name), name, blob, info))
        self.apps.sort(key=lambda a: a[0])

        self.build_grid()
        self.refresh()

    def build_grid(self):
        while self.sections.get_first_child():
            self.sections.remove(self.sections.get_first_child())
        by_id = {a[3].get_id(): a[3] for a in self.apps}
        pinned = [by_id[i] for i in self.state["pinned"] if i in by_id]
        counts = self.state["counts"]
        frequent = sorted((i for i in counts if i in by_id and i not in self.state["pinned"]),
                          key=counts.get, reverse=True)[:6]
        self.add_section("Pinned", pinned)
        self.add_section("Frequently used", [by_id[i] for i in frequent])
        self.add_section("All apps", [a[3] for a in self.apps])

    def add_section(self, title, infos):
        if not infos:
            return
        label = Gtk.Label(label=title, xalign=0)
        label.add_css_class("heading")
        self.sections.append(label)
        grid = Gtk.FlowBox(
            min_children_per_line=6, max_children_per_line=6, homogeneous=True,
            selection_mode=Gtk.SelectionMode.NONE)
        grid.connect("child-activated", lambda _, c: self.launch(c.info))
        for info in infos:
            name = info.get_display_name()
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            box.append(app_icon(info, 52))
            text = Gtk.Label(label=name, ellipsize=3, max_width_chars=10)
            text.add_css_class("tile")
            box.append(text)
            child = Gtk.FlowBoxChild(child=box, tooltip_text=f"{name}\nRight-click to pin or unpin")
            child.info = info
            self.add_pin_click(child, info)
            grid.append(child)
        self.sections.append(grid)

    def add_pin_click(self, widget, info):
        click = Gtk.GestureClick(button=3)
        click.connect("pressed", lambda *_: GLib.idle_add(self.toggle_pin, info.get_id()))
        widget.add_controller(click)

    def toggle_pin(self, app_id):
        pinned = self.state["pinned"]
        pinned.remove(app_id) if app_id in pinned else pinned.append(app_id)
        self.save_state()
        self.build_grid()
        self.heading.set_label("Pinned" if app_id in pinned else "Unpinned")
        self.heading.set_visible(not self.entry.get_text() == "")

    def save_state(self):
        os.makedirs(os.path.dirname(STATE), exist_ok=True)
        with open(STATE, "w") as f:
            json.dump(self.state, f)

    def index_files(self):
        """Rescan in the background, at most once a minute."""
        now = GLib.get_monotonic_time()
        if self.scanning or (self.scanned_at and now - self.scanned_at < 60_000_000):
            return
        self.scanning = True

        def done(found):
            self.files, self.scanning = found, False
            self.scanned_at = GLib.get_monotonic_time()
            if self.entry.get_text():
                self.refresh()

        threading.Thread(target=lambda: GLib.idle_add(done, scan_files()), daemon=True).start()

    def add_row(self, icon, title, subtitle, run):
        box = Gtk.Box(spacing=12)
        box.append(icon)
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
        texts.append(Gtk.Label(label=title, ellipsize=3, xalign=0))
        if subtitle:
            small = Gtk.Label(label=subtitle, ellipsize=2, xalign=0, opacity=0.6)
            small.add_css_class("tile")
            texts.append(small)
        box.append(texts)
        row = Gtk.ListBoxRow(child=box)
        row.run = run
        self.results.append(row)
        return row

    def open_file(self, path):
        try:
            Gio.AppInfo.launch_default_for_uri(
                Gio.File.new_for_path(path).get_uri(),
                self.get_display().get_app_launch_context())
            self.dismiss()
        except GLib.Error as error:
            self.heading.set_label(f"Could not open the file: {error.message}")

    def refresh(self):
        query = fold(self.entry.get_text().strip())
        self.heading.set_visible(bool(query))
        if not query:
            self.stack.set_visible_child_name("grid")
            return

        while self.results.get_row_at_index(0):
            self.results.remove(self.results.get_row_at_index(0))
        matches = [a for a in self.apps if query in a[2]]
        # Prefix matches first, then name matches
        matches.sort(key=lambda a: (not a[0].startswith(query), query not in a[0]))
        counts = self.state["counts"]
        matches.sort(key=lambda a: (not a[0].startswith(query), query not in a[0],
                                    -counts.get(a[3].get_id(), 0)))
        for _, name, _, info in matches[:8]:
            row = self.add_row(app_icon(info, 32), name, None,
                               lambda i=info: self.launch(i))
            self.add_pin_click(row, info)

        files = []
        if len(query) >= 2:
            files = [f for f in self.files if query in f[0]]
            files.sort(key=lambda f: (not f[0].startswith(query), len(f[0])))
        for _, path in files[:20]:
            content = "inode/directory" if os.path.isdir(path) else Gio.content_type_guess(path, None)[0]
            icon = Gtk.Image.new_from_gicon(Gio.content_type_get_icon(content))
            icon.set_pixel_size(32)
            folder = os.path.dirname(path).replace(GLib.get_home_dir(), "~", 1)
            self.add_row(icon, os.path.basename(path), folder,
                         lambda p=path: self.open_file(p))
        self.results.select_row(self.results.get_row_at_index(0))
        self.heading.set_label("Top results" if matches or files else
                               "Nothing found. Try another word.")
        self.stack.set_visible_child_name("results")

    def on_enter(self, _):
        row = self.results.get_selected_row()
        if self.entry.get_text().strip() and row:
            row.run()

    def launch(self, info):
        try:
            info.launch([], self.get_display().get_app_launch_context())
            counts = self.state["counts"]
            counts[info.get_id()] = counts.get(info.get_id(), 0) + 1
            self.save_state()
            self.dismiss()
        except GLib.Error as error:
            self.heading.set_label(f"Could not open the app: {error.message}")

    def on_key(self, _, keyval, keycode, state):
        if keyval == Gdk.KEY_Escape:
            if self.picker:
                self.close_picker(save=False)
                return True
            self.dismiss()
            return True
        if keyval in (Gdk.KEY_Up, Gdk.KEY_Down) and self.entry.get_text().strip():
            row = self.results.get_selected_row()
            if row:
                step = 1 if keyval == Gdk.KEY_Down else -1
                target = self.results.get_row_at_index(row.get_index() + step)
                if target:
                    self.results.select_row(target)
                    target.grab_focus()  # scrolls the list to the row
                    self.entry.grab_focus()
                    self.entry.set_position(-1)
            return True
        return False

    def open(self, time=0):
        self.had_focus = False
        self.entry.set_text("")
        self.build_grid()
        self.index_files()
        self.refresh()
        self.stack.get_child_by_name("grid").get_vadjustment().set_value(0)
        if time:
            self.present_with_time(time)  # so that Marco gives it focus
        else:
            self.present()
        self.entry.grab_focus()

    def dismiss(self):
        self.hidden_at = GLib.get_monotonic_time()
        self.set_visible(False)

    def toggle(self, time=0):
        self.close_picker(save=True)
        if self.is_visible() and self.is_active():
            self.dismiss()
        # Do not reopen if this same key press just closed it
        elif GLib.get_monotonic_time() - self.hidden_at > 250_000:
            self.open(time)

    def on_active(self, *_):
        if self.is_active():
            self.had_focus = True
        elif self.had_focus and self.is_visible() and not self.picker:
            # Wait briefly: focus may be lost only for a moment
            GLib.timeout_add(250, self.close_if_inactive)

    def close_if_inactive(self):
        if self.is_visible() and not self.is_active() and not self.picker:
            self.dismiss()
        return False


class LauncherApp(Gtk.Application):
    def __init__(self, hidden):
        super().__init__(application_id=APP_ID)
        self.hidden = hidden
        self.win = None

    def do_startup(self):
        Gtk.Application.do_startup(self)
        self.win = LauncherWindow(self)
        action = Gio.SimpleAction.new("toggle", None)
        action.connect("activate", lambda *_: self.win.toggle())
        self.add_action(action)
        self.hold()
        if os.environ.get("XDG_SESSION_TYPE") == "x11":
            threading.Thread(target=watch_super, daemon=True, args=(
                lambda time: GLib.idle_add(self.win.toggle, time),)).start()

    def do_activate(self):
        if not self.hidden:
            self.win.open()
        self.hidden = False


def configure(install):
    """Add or remove the autostart entry."""
    if install:
        os.makedirs(os.path.dirname(AUTOSTART), exist_ok=True)
        with open(AUTOSTART, "w") as f:
            f.write("[Desktop Entry]\nType=Application\nName=App Launcher\n"
                    f'Exec=python3 "{os.path.abspath(__file__)}" --daemon\n')
        print("Autostart enabled.")
    elif os.path.exists(AUTOSTART):
        os.remove(AUTOSTART)
        print("Autostart removed.")


if __name__ == "__main__":
    if "--install" in sys.argv or "--uninstall" in sys.argv:
        configure("--install" in sys.argv)
    else:
        LauncherApp("--daemon" in sys.argv).run([sys.argv[0]])
