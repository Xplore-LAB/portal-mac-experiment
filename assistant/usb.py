"""Recognize an opt-in data marker on a locally mounted USB drive."""

import os
from pathlib import Path
import stat
import subprocess
import sys

from gi.repository import Gio, GLib

APP_ID = "io.github.xplorelab.WifiAssistant"
MARKER_NAME = "xplore-wifi-assistant.launch"
MARKER = b"xplore-wifi-assistant-v1\n"
AUTOSTART_NAME = "xplore-wifi-assistant-usb.desktop"
ENTRY_POINT = Path(__file__).resolve().with_name("wifi-assistant")


def autostart_path():
    return Path(GLib.get_user_config_dir()) / "autostart" / AUTOSTART_NAME


def enable_at_login(enabled):
    path = autostart_path()
    if not enabled:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "[Desktop Entry]\nType=Application\nName=Xplore 配网助手插盘监听\n"
        "Exec=/usr/bin/xplore-wifi-assistant --watch-usb\n"
        "TryExec=/usr/bin/xplore-wifi-assistant\nTerminal=false\n",
        encoding="utf-8",
    )


def marker_matches(mount_path):
    marker = Path(mount_path) / MARKER_NAME
    try:
        fd = os.open(marker, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as handle:
            return stat.S_ISREG(os.fstat(handle.fileno()).st_mode) and handle.read(96) in (
                MARKER, MARKER.replace(b"\n", b"\r\n")
            )
    except OSError:
        return False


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
    if not root or volume is None or not marker_matches(root):
        return
    node = volume.get_identifier(Gio.VOLUME_IDENTIFIER_KIND_UNIX_DEVICE)
    if is_usb_device(node):
        try:
            Gio.Subprocess.new([sys.executable, str(ENTRY_POINT)], Gio.SubprocessFlags.NONE)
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
