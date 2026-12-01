"""Fallback Wi-Fi backend for systems using wpa_supplicant + dhcpcd."""
from enum import IntEnum
import json
import os
import shutil
import subprocess
from time import monotonic
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, Request, build_opener

from gi.repository import GLib

from network import Activation, Connectivity, KeyManagement, WifiNetwork


class LegacyWpaBackend:
    backend_name = "wpa_supplicant / dhcpcd"

    def __init__(self):
        self._scan_generation = {}
        self._connect_priority_restore = {}
        self._connect_started = {}
        self._connectivity = {}
        self.last_error = ""
        self.diagnostic_message = ""
        self._wpa = shutil.which("wpa_cli") or "/usr/sbin/wpa_cli"
        self._ip = shutil.which("ip") or "/usr/sbin/ip"

    def _run(self, argv, timeout=8):
        try:
            result = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, check=False)
        except (OSError, subprocess.SubprocessError) as error:
            self.last_error = str(error)
            return None
        if result.returncode != 0:
            self.last_error = (result.stderr or result.stdout or f"命令退出码 {result.returncode}").strip()
            return None
        return result.stdout.strip()

    def _wpa_call(self, device, *args, timeout=8, multiline=False):
        output = self._run([self._wpa, "-i", device, *map(str, args)], timeout=timeout)
        if output is None:
            if not self.last_error:
                self.last_error = "无法访问 wpa_supplicant 控制接口；请检查当前用户是否属于 netdev 组。"
            return None
        lines = [line.strip() for line in output.splitlines() if line.strip()]
        if not lines:
            self.last_error = "wpa_cli 没有返回结果。"
            return None
        if any(line.startswith("FAIL") for line in lines) or "Could not connect to wpa_supplicant" in output:
            self.last_error = output
            return None
        return output if multiline else lines[-1]

    def devices(self):
        """Discover actual wireless netdevs via sysfs; excludes P2P pseudo entries."""
        result = []
        try:
            names = sorted(os.listdir("/sys/class/net"))
        except OSError as error:
            self.last_error = str(error)
            return result
        for name in names:
            if os.path.isdir(f"/sys/class/net/{name}/wireless"):
                result.append(name)
        if not result:
            self.diagnostic_message = "系统未发现无线网络接口。请检查无线驱动、rfkill 状态及 /sys/class/net。"
        elif not os.path.exists(self._wpa):
            self.diagnostic_message = "已发现无线网卡，但未找到 wpa_cli；请安装 wpasupplicant。"
        else:
            self.diagnostic_message = "已识别无线网卡，使用 wpa_supplicant / dhcpcd 管理网络。"
        return result

    def _status(self, device):
        output = self._run([self._wpa, "-i", device, "status"])
        values = {}
        if output:
            for line in output.splitlines():
                if "=" in line:
                    key, value = line.split("=", 1)
                    values[key] = value
        return values

    @staticmethod
    def _security(flags):
        upper = flags.upper()
        security = KeyManagement(0)
        if "PSK" in upper:
            security |= KeyManagement.PSK
        if "SAE" in upper:
            security |= KeyManagement.SAE
        if "OWE-TRANSITION" in upper:
            security |= KeyManagement.OWE_TRANSITION
        elif "OWE" in upper:
            security |= KeyManagement.OWE
        if "SUITE-B-192" in upper:
            security |= KeyManagement.EAP_SUITE_B
        elif "EAP" in upper:
            security |= KeyManagement.EAP
        return security

    @staticmethod
    def _strength(signal):
        try:
            value = int(signal)
        except (TypeError, ValueError):
            return 0
        return max(0, min(100, int((value + 100) * 2)))

    def _scan_rows(self, device):
        output = self._wpa_call(device, "scan_results", timeout=10, multiline=True)
        if output is None:
            return []
        rows = []
        for line in output.splitlines()[1:]:
            fields = line.split("\t", 4)
            if len(fields) != 5:
                # Some wpa_cli builds render columns with spaces rather than tabs.
                fields = line.split(None, 4)
            if len(fields) != 5:
                continue
            bssid, _frequency, signal, flags, ssid = fields
            if not ssid:
                continue
            security = self._security(flags)
            rows.append(WifiNetwork(
                f"legacy:{device}:{bssid.lower()}", device,
                ssid.encode("utf-8", errors="replace"), self._strength(signal),
                bool(security or "WEP" in flags.upper()), security,
            ))
        return rows

    def access_points(self):
        points = []
        for device in self.devices():
            points.extend(self._scan_rows(device))
        return sorted(points, key=lambda point: (-point.strength, point.name))

    def current_network(self, preferred_device=None):
        devices = (preferred_device,) if preferred_device else self.devices()
        for device in devices:
            status = self._status(device)
            if status.get("wpa_state") != "COMPLETED" or not status.get("ssid"):
                continue
            bssid = status.get("bssid", "unknown").lower()
            for point in self._scan_rows(device):
                if point.path.endswith(bssid):
                    return point
            key_mgmt = status.get("key_mgmt", "NONE").upper()
            security = self._security(key_mgmt)
            return WifiNetwork(
                f"legacy:{device}:{bssid}", device,
                status["ssid"].encode("utf-8", errors="replace"), 0,
                key_mgmt not in ("NONE", ""), security,
            )
        return None

    def last_scan(self, device):
        return self._scan_generation.get(device, 0)

    def scan(self, device, callback):
        self.last_error = ""
        result = self._wpa_call(device, "scan", timeout=8)
        if result is None:
            callback(None)
            return

        def finish():
            self._scan_generation[device] = self._scan_generation.get(device, 0) + 1
            callback(True)
            return GLib.SOURCE_REMOVE

        GLib.timeout_add_seconds(3, finish)

    def saved_profile(self, network):
        output = self._wpa_call(network.device, "list_networks", multiline=True)
        if output is None:
            return None
        for line in output.splitlines()[1:]:
            fields = line.split("\t")
            if len(fields) >= 2 and fields[1] == network.name:
                return fields[0]
        return None

    def _set_network(self, device, network_id, key, value):
        return self._wpa_call(device, "set_network", network_id, key, value) == "OK"

    def connect(self, network, profile, password, callback):
        device = network.device
        self.last_error = ""
        network_id = str(profile) if profile is not None else self._wpa_call(device, "add_network")
        if network_id is None:
            callback(None)
            return
        if profile is None:
            if not self._set_network(device, network_id, "ssid", network.ssid.hex()):
                self._wpa_call(device, "remove_network", network_id)
                callback(None)
                return
            modes = {"open": "NONE", "wpa-psk": "WPA-PSK", "sae": "SAE", "owe": "OWE"}
            key_mgmt = modes.get(network.mode)
            if key_mgmt is None:
                self.last_error = "该网络需要企业 Wi-Fi 或特殊认证，请先使用系统网络菜单配置。"
                self._wpa_call(device, "remove_network", network_id)
                callback(None)
                return
            if not self._set_network(device, network_id, "key_mgmt", key_mgmt):
                self._wpa_call(device, "remove_network", network_id)
                callback(None)
                return
            if password and key_mgmt in ("WPA-PSK", "SAE"):
                if not self._set_network(device, network_id, "psk", json.dumps(password, ensure_ascii=False)):
                    self._wpa_call(device, "remove_network", network_id)
                    callback(None)
                    return
            self._set_network(device, network_id, "priority", "999")
        else:
            old_priority = self._wpa_call(device, "get_network", network_id, "priority")
            if old_priority is not None:
                self._connect_priority_restore[(device, network_id)] = old_priority
            self._set_network(device, network_id, "priority", "999")

        if self._wpa_call(device, "enable_network", network_id) is None:
            callback(None)
            return
        self._connect_started[device] = monotonic()
        if self._wpa_call(device, "reassociate", timeout=8) is None:
            callback(None)
            return
        callback(f"legacy:{device}:{network_id}")

    def activation(self, path):
        try:
            _, device, network_id = path.split(":", 2)
        except (AttributeError, ValueError):
            return 0
        status = self._status(device)
        if status.get("wpa_state") == "COMPLETED":
            ip_output = self._run([self._ip, "-4", "-o", "addr", "show", "dev", device, "scope", "global"])
            if ip_output:
                old_priority = self._connect_priority_restore.pop((device, network_id), None)
                if old_priority is not None:
                    self._wpa_call(device, "set_network", network_id, "priority", old_priority)
                return Activation.ACTIVATED
        if status.get("wpa_state") in ("INTERFACE_DISABLED", "INACTIVE"):
            return Activation.DEACTIVATED
        return 0

    def connectivity(self, device):
        cached = self._connectivity.get(device)
        if cached and monotonic() - cached[0] < 30:
            return cached[1]
        return Connectivity.UNKNOWN

    def check_connectivity(self, callback):
        active = self.current_network()
        if active is None:
            callback(False)
            return
        status = Connectivity.LIMITED
        try:
            opener = build_opener(ProxyHandler({}))
            request = Request("http://connectivitycheck.gstatic.com/generate_204", headers={"User-Agent": "Xplore-WiFi-Assistant"})
            with opener.open(request, timeout=6) as response:
                final = urlsplit(response.geturl())
                if final.hostname and final.hostname.endswith("gstatic.com") and response.status == 204:
                    status = Connectivity.FULL
                elif final.hostname != "connectivitycheck.gstatic.com":
                    status = Connectivity.PORTAL
        except Exception:
            status = Connectivity.LIMITED
        self._connectivity[active.device] = (monotonic(), status)
        callback(True)

    def probe_url(self):
        return "http://neverssl.com" if self.current_network() else None
