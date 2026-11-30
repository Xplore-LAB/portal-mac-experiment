"""Desktop and launch checks. All network and removable media events are simulated."""

from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import patch

from gi.repository import Gio, GLib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "assistant"))
import network
import usb


DEVICE = "/org/freedesktop/NetworkManager/Devices/1"
POINT = "/org/freedesktop/NetworkManager/AccessPoint/1"
ACTIVE = "/org/freedesktop/NetworkManager/ActiveConnection/1"
REGISTRATION = "https://wifi.example.test/register"
PORTAL = "http://wifi.example.test/connectivity"


def point(ssid=b"Test: Wi-Fi", security=network.KeyManagement.PSK, privacy=True):
    return network.WifiNetwork(POINT, DEVICE, ssid, 79, privacy, security)


class NetworkTests(unittest.TestCase):
    def test_official_registration_data(self):
        self.assertEqual(network.normalized_mac(" 02-AB-00-11-CD-EF "), "02:ab:00:11:cd:ef")
        self.assertEqual(network.normalized_mac("02ab0011cdef"), "02:ab:00:11:cd:ef")
        for invalid in ("00:00:00:00:00:00", "ff:ff:ff:ff:ff:ff", "02:ab-00:11:cd:ef"):
            self.assertIsNone(network.normalized_mac(invalid))
        self.assertEqual(network.browser_url(REGISTRATION), REGISTRATION)
        self.assertIsNone(network.browser_url(PORTAL))
        self.assertEqual(network.browser_url(PORTAL, https_only=False), PORTAL)
        for invalid in ("file:///tmp/example", "https://user@example.test", "https://exa mple.test"):
            self.assertIsNone(network.browser_url(invalid))

    def test_networkmanager_request_preserves_ssid_and_address(self):
        wifi = point()
        args = network.new_connection(wifi, "test-only-secret")
        self.assertEqual(args.get_type_string(), "(a{sa{sv}}ooa{sv})")
        config, device, ap, options = args.unpack()
        self.assertEqual(bytes(config["802-11-wireless"]["ssid"]), wifi.ssid)
        self.assertEqual(set(config["802-11-wireless"]), {"ssid"})
        self.assertEqual(config["802-11-wireless-security"]["key-mgmt"], "wpa-psk")
        self.assertEqual((device, ap, options), (DEVICE, POINT, {"persist": "memory"}))
        open_wifi = point(security=network.KeyManagement(0), privacy=False)
        self.assertNotIn("802-11-wireless-security", network.new_connection(open_wifi, "").unpack()[0])

    def test_saved_profiles_and_enterprise_route(self):
        settings = {"802-11-wireless": {"ssid": b"Test: Wi-Fi"}, "802-11-wireless-security": {"key-mgmt": "sae"}}
        wifi = point(security=network.KeyManagement.PSK | network.KeyManagement.SAE)
        self.assertTrue(wifi.matches_profile(settings))
        self.assertFalse(point().matches_profile(settings))
        enterprise = point(security=network.KeyManagement.EAP)
        self.assertEqual(enterprise.mode, "advanced")
        settings["802-11-wireless-security"]["key-mgmt"] = "wpa-eap"
        self.assertTrue(enterprise.matches_profile(settings))


class UsbTests(unittest.TestCase):
    def test_marked_usb_opens_only_the_installed_program(self):
        class Mount:
            def get_root(self):
                return Gio.File.new_for_path(str(folder))

            def get_volume(self):
                return self

            def get_identifier(self, kind):
                return "/dev/sda1" if kind == "unix-device" else None

        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            marker = folder / usb.MARKER_NAME
            autostart = folder / usb.AUTOSTART_NAME
            with (
                patch.object(usb, "autostart_path", return_value=autostart),
                patch.object(usb, "is_usb_device", return_value=True) as usb_device,
                patch.object(Gio.Subprocess, "new") as launch,
            ):
                marker.write_bytes(usb.MARKER)
                usb.mount_added(None, Mount())
                launch.assert_not_called()
                usb.enable_at_login(True)
                self.assertIn(f"TryExec={usb.launch_path()}", autostart.read_text())
                usb_device.return_value = False
                usb.mount_added(None, Mount())
                launch.assert_not_called()
                usb_device.return_value = True
                usb.mount_added(None, Mount())
                launch.assert_called_once_with([sys.executable, str(usb.ENTRY_POINT)], Gio.SubprocessFlags.NONE)

                marker.write_bytes(usb.MARKER + b"extra")
                self.assertFalse(usb.marker_matches(folder))
                marker.rename(folder / "other")
                marker.symlink_to(folder / "other")
                self.assertFalse(usb.marker_matches(folder))
                marker.unlink()
                marker.write_bytes(usb.MARKER.replace(b"\n", b"\r\n"))
                self.assertTrue(usb.marker_matches(folder))
                marker.unlink()
                (folder / usb.TOOL_NAME).write_bytes(b"#!/usr/bin/env bash\nexit 0\n")
                self.assertFalse(usb.marker_matches(folder))
                (folder / usb.TOOL_NAME).write_bytes(usb.TOOL_HEADER + b"exit 0\n")
                launch.reset_mock()
                usb.mount_added(None, Mount())
                launch.assert_called_once_with(usb.launch_arguments(), Gio.SubprocessFlags.NONE)
                usb.enable_at_login(False)
                self.assertFalse(autostart.exists())


class FakeWifi:
    def __init__(self):
        self.access_point = point()
        self.active = None
        self.scan_count = 0
        self.internet = network.Connectivity.PORTAL
        self.last_connection = None

    def devices(self):
        return [DEVICE]

    def access_points(self):
        return [self.access_point]

    def last_scan(self, _):
        return self.scan_count

    def scan(self, _, callback):
        self.scan_count += 1
        callback(())

    def current_network(self, preferred_device=None):
        return self.active

    def saved_profile(self, _):
        return None

    def connect(self, ap, profile, password, callback):
        self.last_connection = (ap, profile, bool(password))
        self.active = ap
        callback(ACTIVE)

    def activation(self, _):
        return network.Activation.ACTIVATED

    def connectivity(self, _):
        return self.internet

    def check_connectivity(self, callback):
        callback(True)

    def probe_url(self):
        return PORTAL


class DesktopTests(unittest.TestCase):
    def test_connect_enroll_verify_and_open_on_usb(self):
        from os import environ

        if not environ.get("DISPLAY") and not environ.get("WAYLAND_DISPLAY"):
            self.skipTest("GTK desktop check needs a display, for example Xvfb")
        program = runpy.run_path(str(ROOT / "assistant/wifi-assistant"), run_name="XploreWifiTest")
        Gtk = program["Gtk"]
        app = Gtk.Application(application_id=usb.APP_ID + ".Test")
        self.assertTrue(app.register(None))
        wifi = FakeWifi()
        window = program["Assistant"](app, wifi)
        self.addCleanup(window.destroy)
        window.show_all()

        self.assertEqual(window.pages.get_visible_child_name(), "connection")
        self.assertEqual(wifi.scan_count, 1)
        self.assertTrue(window.choices.set_active_id(POINT))
        with patch.object(window, "request_password", return_value="test-only-secret"):
            window.connect_button.clicked()
        window.tick()
        self.assertEqual(wifi.last_connection, (wifi.access_point, None, True))
        self.assertIn("需要网页认证", window.pi_status.get_text())
        self.assertIn("待验证", window.device_status.get_text())

        with patch.object(Gio.AppInfo, "launch_default_for_uri") as launch:
            window.portal_button.clicked()
            launch.assert_called_with(PORTAL, None)
            window.pages.set_visible_child_name("enrollment")
            self.assertEqual(window.pages.get_visible_child_name(), "enrollment")
            window.official_url.set_text(REGISTRATION)
            window.registration_button.clicked()
            launch.assert_called_with(REGISTRATION, None)
        window.mac.set_text("02-ab-00-11-cd-ef")
        self.assertTrue(window.copy_button.is_sensitive())
        window.copy_button.clicked()
        clipboard = Gtk.Clipboard.get(program["Gdk"].SELECTION_CLIPBOARD)
        self.assertEqual(clipboard.wait_for_text(), "02:ab:00:11:cd:ef")
        window.verified.set_active(True)
        self.assertIn("用户已确认联网", window.device_status.get_text())

        wifi.internet = network.Connectivity.FULL
        window.pages.set_visible_child_name("connection")
        window.check_button.clicked()
        self.assertTrue(window.pi_status.get_text().endswith("已联网"))
        self.assertFalse(window.wifi_note.get_visible())
        window.mac.set_text("02:00:00:00:00:01")
        self.assertIn("待验证", window.device_status.get_text())

        with tempfile.TemporaryDirectory() as directory, patch.object(Gio.Subprocess, "new") as start:
            autostart = Path(directory) / usb.AUTOSTART_NAME
            with patch.object(usb, "autostart_path", return_value=autostart):
                window.usb_toggle.set_active(True)
                self.assertTrue(autostart.exists())
                start.assert_called_once()
                window.usb_toggle.set_active(False)
                self.assertFalse(autostart.exists())


if __name__ == "__main__":
    unittest.main()
