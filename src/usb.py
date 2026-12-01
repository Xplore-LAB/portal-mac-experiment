"""Recognize an opt-in data marker on a locally mounted USB drive."""

import os
from pathlib import Path
import re
import stat
import subprocess
import sys

from gi.repository import Gio, GLib

APP_ID = "io.github.xplorelab.WifiAssistant"
MARKER_NAME = "xplore-wifi-assistant.launch"
MARKER = b"xplore-wifi-assistant-v1\n"
TOOL_NAME = "xplore-wifi-assistant.sh"
TOOL_HEADER = b"#!/usr/bin/env bash\n# xplore-wifi-assistant-usb-v1\n"
AUTOSTART_NAME = "xplore-wifi-assistant-usb.desktop"
ENTRY_POINT = Path(__file__).resolve().with_name("wifi-assistant")


def autostart_path():
    return Path(GLib.get_user_config_dir()) / "autostart" / AUTOSTART_NAME


def launch_path():
    data_dir = Path(GLib.get_user_data_dir()) / "xplore-wifi-assistant"
    if data_dir.resolve() in ENTRY_POINT.parents:
        return data_dir / "current" / "wifi-assistant"
    return ENTRY_POINT


def launch_arguments(*arguments):
    return [sys.executable, str(launch_path()), *arguments]


def desktop_quote(argument):
    quoted = re.sub(r'(["\\$`])', r'\\\1', argument).replace("%", "%%")
    return f'"{quoted}"'


def write_launcher(path, *, watch_usb=False):
    entry = GLib.KeyFile()
    section = "Desktop Entry"
    entry.set_string(section, "Type", "Application")
    entry.set_string(section, "Name", "Xplore 配网助手插盘监听" if watch_usb else "Xplore 配网助手")
    arguments = launch_arguments("--watch-usb") if watch_usb else launch_arguments()
    entry.set_string(section, "Exec", " ".join(map(desktop_quote, arguments)))
    entry.set_string(section, "TryExec", str(launch_path()))
    entry.set_boolean(section, "Terminal", False)
    if not watch_usb:
        entry.set_string(section, "Icon", "network-wireless")
        entry.set_string_list(section, "Categories", ["Network"])
    path.parent.mkdir(parents=True, exist_ok=True)
    contents, _ = entry.to_data()
    GLib.file_set_contents(str(path), contents.encode("utf-8"))


def enable_at_login(enabled):
    path = autostart_path()
    if not enabled:
        path.unlink(missing_ok=True)
        return
    write_launcher(path, watch_usb=True)


def read_regular_file(path, size):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as handle:
            if stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
                return handle.read(size)
    except OSError:
        pass
    return b""


def marker_matches(mount_path):
    root = Path(mount_path)
    marker = read_regular_file(root / MARKER_NAME, 96)
    if marker in (MARKER, MARKER.replace(b"\n", b"\r\n")):
        return True
    return read_regular_file(root / TOOL_NAME, len(TOOL_HEADER)) == TOOL_HEADER


def is_usb_device(device):
    if not device or not device.startswith("/dev/"):
        return False
    try:
        info = subprocess.run(
            ["/usr/bin/lsblk", "--inverse", "--noheadings", "--raw", "--output", "TRAN", "--", device],
            check=True, capture_output=True, text=True, timeout=2,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return "usb" in info.stdout.split()


def mount_added(_monitor, mount):
    if not autostart_path().is_file():
        return
    root = mount.get_root().get_path()
    volume = mount.get_volume()
    if not root or volume is None:
        return
    node = volume.get_identifier(Gio.VOLUME_IDENTIFIER_KIND_UNIX_DEVICE)
    if is_usb_device(node) and marker_matches(root):
        try:
            Gio.Subprocess.new(launch_arguments(), Gio.SubprocessFlags.NONE)
        except GLib.Error as error:
            print(f"Xplore USB launch: {error.message}", file=sys.stderr)


def watch():
    app = Gio.Application(application_id=APP_ID + ".Usb")

    def start(application):
        monitor = Gio.VolumeMonitor.get()
        monitor.connect("mount-added", mount_added)
        application.monitor = monitor
        application.hold()
        for mount in monitor.get_mounts():
            mount_added(monitor, mount)

    app.connect("startup", start)
    return app.run([sys.argv[0]])
