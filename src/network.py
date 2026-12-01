"""Use the NetworkManager service already present on Raspberry Pi OS."""

from dataclasses import dataclass
from enum import IntEnum, IntFlag
import re
import os
import shutil
import subprocess
from urllib.parse import urlsplit

from gi.repository import Gio, GLib


NM = "org.freedesktop.NetworkManager"
ROOT = "/org/freedesktop/NetworkManager"
DEVICE_ACTIVATED = 100


class Connectivity(IntEnum):
    UNKNOWN = 0
    PORTAL = 2
    LIMITED = 3
    FULL = 4


class Activation(IntEnum):
    ACTIVATED = 2
    DEACTIVATED = 4


class KeyManagement(IntFlag):
    # NM80211ApSecurityFlags in the NetworkManager D-Bus specification.
    PSK = 0x100
    EAP = 0x200
    SAE = 0x400
    OWE = 0x800
    OWE_TRANSITION = 0x1000
    EAP_SUITE_B = 0x2000


def normalized_mac(text):
    text = text.strip()
    if not re.fullmatch(r"(?i)[0-9a-f]{12}|[0-9a-f]{2}([:-])[0-9a-f]{2}(?:\1[0-9a-f]{2}){4}", text):
        return None
    raw = re.sub(r"[:-]", "", text).lower()
    if raw == "000000000000" or int(raw[:2], 16) & 1:
        return None
    return ":".join(raw[i:i + 2] for i in range(0, 12, 2))


def browser_url(text, https_only=True):
    text = text.strip()
    if any(char.isspace() or ord(char) < 32 for char in text):
        return None
    try:
        url = urlsplit(text)
        url.port
    except ValueError:
        return None
    schemes = ("https",) if https_only else ("http", "https")
    if url.scheme not in schemes or not url.hostname or url.username is not None:
        return None
    return text


SECURITY_LABELS = {
    "open": "开放",
    "owe": "增强型开放",
    "wpa-psk": "Wi-Fi 密码",
    "sae": "WPA3 密码",
    "advanced": "使用系统网络菜单",
}


@dataclass(frozen=True)
class WifiNetwork:
    path: str
    device: str
    ssid: bytes
    strength: int
    privacy: bool
    security: KeyManagement

    @property
    def name(self):
        return self.ssid.decode("utf-8", errors="replace") if self.ssid else "隐藏网络"

    @property
    def mode(self):
        if self.security & KeyManagement.PSK:
            return "wpa-psk"
        if self.security & KeyManagement.SAE:
            return "sae"
        if self.security & (KeyManagement.OWE | KeyManagement.OWE_TRANSITION):
            return "owe"
        return "advanced" if self.privacy or self.security else "open"

    def matches_profile(self, settings):
        wireless = settings.get("802-11-wireless", {})
        if bytes(wireless.get("ssid", ())) != self.ssid:
            return False
        mode = settings.get("802-11-wireless-security", {}).get("key-mgmt", "open")
        if mode == "sae":
            return bool(self.security & KeyManagement.SAE)
        if mode == "wpa-eap":
            return bool(self.security & KeyManagement.EAP)
        if mode == "wpa-eap-suite-b-192":
            return bool(self.security & KeyManagement.EAP_SUITE_B)
        return mode == self.mode


def new_connection(network, password):
    settings = {"802-11-wireless": {"ssid": GLib.Variant("ay", network.ssid)}}
    if network.mode not in ("open", "advanced"):
        security = {"key-mgmt": GLib.Variant("s", network.mode)}
        if password:
            security["psk"] = GLib.Variant("s", password)
        settings["802-11-wireless-security"] = security
    options = {"persist": GLib.Variant("s", "memory")}
    return GLib.Variant("(a{sa{sv}}ooa{sv})", (settings, network.device, network.path, options))


def cached(proxy, key, default=None):
    value = proxy.get_cached_property(key) if proxy else None
    return value.unpack() if value is not None else default


def call(proxy, method, args, callback):
    if proxy is None:
        callback(None)
        return

    def finished(source, result, _):
        try:
            value = source.call_finish(result).unpack()
        except GLib.Error:
            callback(None)
        else:
            callback(value)

    proxy.call(method, args, Gio.DBusCallFlags.NONE, 12000, None, finished, None)


class NetworkManagerBackend:
    def __init__(self):
        try:
            self.objects = Gio.DBusObjectManagerClient.new_for_bus_sync(
                Gio.BusType.SYSTEM, Gio.DBusObjectManagerClientFlags.DO_NOT_AUTO_START,
                NM, "/org/freedesktop", None, None, None,
            )
        except GLib.Error:
            self.objects = None

    def proxy(self, path, interface=""):
        return self.objects.get_interface(path, NM + interface) if self.objects else None

    def devices(self):
        paths = cached(self.proxy(ROOT), "Devices", ())
        return [
            path for path in paths
            if self.proxy(path, ".Device.Wireless") and cached(self.proxy(path, ".Device"), "Managed")
        ]

    def point(self, device, path):
        ap = self.proxy(path, ".AccessPoint")
        if ap is None:
            return None
        flags = cached(ap, "WpaFlags", 0) | cached(ap, "RsnFlags", 0)
        return WifiNetwork(
            path, device, bytes(cached(ap, "Ssid", ())), cached(ap, "Strength", 0),
            bool(cached(ap, "Flags", 0) & 0x1), KeyManagement(flags),
        )

    def access_points(self):
        points = []
        for device in self.devices():
            for path in cached(self.proxy(device, ".Device.Wireless"), "AccessPoints", ()):
                point = self.point(device, path)
                if point and point.ssid:
                    points.append(point)
        return sorted(points, key=lambda point: (-point.strength, point.name))

    def current_network(self, preferred_device=None):
        for device in (preferred_device,) if preferred_device else self.devices():
            if cached(self.proxy(device, ".Device"), "State") != DEVICE_ACTIVATED:
                continue
            path = cached(self.proxy(device, ".Device.Wireless"), "ActiveAccessPoint", "/")
            point = self.point(device, path)
            if point is not None:
                return point
        return None

    def last_scan(self, device):
        return cached(self.proxy(device, ".Device.Wireless"), "LastScan", -1)

    def scan(self, device, callback):
        call(self.proxy(device, ".Device.Wireless"), "RequestScan", GLib.Variant("(a{sv})", ({},)), callback)

    def saved_profile(self, network):
        device = self.proxy(network.device, ".Device")
        for path in cached(device, "AvailableConnections", ()):
            proxy = self.proxy(path, ".Settings.Connection")
            if proxy is None:
                continue
            try:
                settings, = proxy.call_sync("GetSettings", None, Gio.DBusCallFlags.NONE, 300, None).unpack()
            except GLib.Error:
                continue
            if network.matches_profile(settings):
                return path
        return None

    def connect(self, network, profile, password, callback):
        if profile:
            method = "ActivateConnection"
            args = GLib.Variant("(ooo)", (profile, network.device, network.path))
        else:
            method = "AddAndActivateConnection2"
            args = new_connection(network, password)

        def activated(result):
            path = None if result is None else result[0 if profile else 1]
            callback(path)

        call(self.proxy(ROOT), method, args, activated)

    def activation(self, path):
        return cached(self.proxy(path, ".Connection.Active"), "State", 0)

    def connectivity(self, device):
        proxy = self.proxy(device, ".Device")
        states = {cached(proxy, "Ip4Connectivity"), cached(proxy, "Ip6Connectivity")}
        for status in (Connectivity.PORTAL, Connectivity.FULL, Connectivity.LIMITED):
            if status in states:
                return status
        return Connectivity.UNKNOWN

    def check_connectivity(self, callback):
        call(self.proxy(ROOT), "CheckConnectivity", None, lambda result: callback(result is not None))

    def probe_url(self):
        uri = cached(self.proxy(ROOT), "ConnectivityCheckUri", "")
        return browser_url(uri, https_only=False)


from legacy_backend import LegacyWpaBackend


class WifiManager:
    """Prefer NetworkManager; fall back to wpa_supplicant/dhcpcd on Bullseye."""

    def __init__(self):
        manager = NetworkManagerBackend()
        if manager.devices():
            self.backend = manager
            self.backend_name = "NetworkManager"
        else:
            legacy = LegacyWpaBackend()
            if legacy.devices():
                self.backend = legacy
                self.backend_name = legacy.backend_name
            else:
                self.backend = manager
                self.backend_name = "未检测到可用的 Wi-Fi 管理后端"
        self.diagnostic_message = getattr(self.backend, "diagnostic_message", "")

    def __getattr__(self, name):
        return getattr(self.backend, name)
