"""Offline tests for MAC validation, discovery and recovery-state handling."""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(ROOT))
import mac_experiment as mac

assert mac.normalize_mac("02:aa:bb:cc:dd:ee") == "02:aa:bb:cc:dd:ee"
assert mac.normalize_mac("02-AA-BB-CC-DD-EE") == "02:aa:bb:cc:dd:ee"
assert mac.normalize_mac("02aabbccddee") == "02:aa:bb:cc:dd:ee"
for invalid in ("", "00:00:00:00:00:00", "ff:ff:ff:ff:ff:ff", "01:00:5e:00:00:01", "xyz"):
    try:
        mac.normalize_mac(invalid)
    except mac.ExperimentError:
        pass
    else:
        raise AssertionError("invalid MAC accepted: %r" % invalid)

values = mac.parse_key_value("wpa_state=COMPLETED\nssid=Test WiFi\nid=4\n")
assert values["wpa_state"] == "COMPLETED"
assert values["ssid"] == "Test WiFi"

with tempfile.TemporaryDirectory() as temp:
    root = Path(temp) / "sys" / "class" / "net"
    (root / "wlan0" / "wireless").mkdir(parents=True)
    (root / "p2p-dev-wlan0").mkdir(parents=True)
    (root / "eth0").mkdir(parents=True)
    assert mac.wireless_interfaces(str(root)) == ["wlan0"]

with tempfile.TemporaryDirectory() as temp:
    old_dir, old_file = mac.STATE_DIR, mac.STATE_FILE
    mac.STATE_DIR = Path(temp)
    mac.STATE_FILE = Path(temp) / "state.json"
    mac.save_state({"schema": 1, "stage": "prepared", "original_mac": "aa:bb:cc:dd:ee:ff"})
    assert mac.load_state()["stage"] == "prepared"
    assert oct(mac.STATE_FILE.stat().st_mode & 0o777) == "0o600"
    mac.STATE_FILE.unlink()
    assert mac.load_state() is None
    mac.STATE_DIR, mac.STATE_FILE = old_dir, old_file

print("MAC experiment unit tests: PASS")

# Simulate a complete legacy-backend start/restore cycle without changing a real NIC.
import subprocess
with tempfile.TemporaryDirectory() as temp:
    old_dir, old_file = mac.STATE_DIR, mac.STATE_FILE
    mac.STATE_DIR = Path(temp)
    mac.STATE_FILE = Path(temp) / "state.json"
    fake = {"mac": "02:11:22:33:44:55"}
    old_require_root = mac.require_root
    old_interfaces = mac.wireless_interfaces
    old_management = mac.check_management_path
    old_backend = mac.current_backend
    old_info = mac.current_network_info
    old_read_mac = mac.read_mac
    old_read_ip = mac.read_ip
    old_check_target = mac.check_target_not_obviously_active
    old_wait = mac.wait_for_link
    old_run = mac.run
    mac.require_root = lambda: None
    mac.wireless_interfaces = lambda: ["wlan0"]
    mac.check_management_path = lambda _iface: None
    mac.current_backend = lambda _iface: "legacy"
    mac.current_network_info = lambda _iface, _backend: {"ssid": "PortalNet", "bssid": "aa:bb:cc:dd:ee:01", "network_id": "7"}
    mac.read_mac = lambda _iface: fake["mac"]
    mac.read_ip = lambda _iface: "192.0.2.10/24"
    mac.check_target_not_obviously_active = lambda *_: None
    mac.wait_for_link = lambda iface, backend, expected, ssid, timeout=30: (
        None if fake["mac"] == expected and ssid == "PortalNet" else (_ for _ in ()).throw(AssertionError("wait target mismatch"))
    )
    def fake_run(argv, timeout=15, check=True):
        if argv[:4] == ["ip", "link", "set", "dev"] and "address" in argv:
            fake["mac"] = argv[-1]
        if argv[:3] == ["wpa_cli", "-i", "wlan0"] and argv[3] == "status":
            return subprocess.CompletedProcess(argv, 0, "wpa_state=COMPLETED\nssid=PortalNet\nid=7\n", "")
        return subprocess.CompletedProcess(argv, 0, "OK\n", "")
    mac.run = fake_run
    result = mac.start_experiment("wlan0", "02:aa:bb:cc:dd:ee", "PortalNet", {
        "authorized": True, "target_offline": True, "management_safe": True,
    })
    assert result["ok"] and fake["mac"] == "02:aa:bb:cc:dd:ee"
    restored = mac.restore_experiment()
    assert restored["restored"] and fake["mac"] == "02:11:22:33:44:55"
    assert mac.load_state() is None
    mac.require_root = old_require_root
    mac.wireless_interfaces = old_interfaces
    mac.check_management_path = old_management
    mac.current_backend = old_backend
    mac.current_network_info = old_info
    mac.read_mac = old_read_mac
    mac.read_ip = old_read_ip
    mac.check_target_not_obviously_active = old_check_target
    mac.wait_for_link = old_wait
    mac.run = old_run
    mac.STATE_DIR, mac.STATE_FILE = old_dir, old_file

print("MAC experiment legacy start/restore simulation: PASS")

# Simulate a NetworkManager profile-clone/restore cycle.
with tempfile.TemporaryDirectory() as temp:
    old_dir, old_file = mac.STATE_DIR, mac.STATE_FILE
    mac.STATE_DIR = Path(temp)
    mac.STATE_FILE = Path(temp) / "state.json"
    fake = {"mac": "02:11:22:33:44:55", "temp_uuid": "temp-uuid"}
    saved = {
        "ssid": "PortalNet", "bssid": "", "connection_uuid": "original-uuid",
        "connection_name": "PortalNet", "cloned_mac_policy": "permanent", "autoconnect": "yes",
    }
    old_require_root = mac.require_root
    old_interfaces = mac.wireless_interfaces
    old_management = mac.check_management_path
    old_backend = mac.current_backend
    old_info = mac.current_network_info
    old_read_mac = mac.read_mac
    old_read_ip = mac.read_ip
    old_check_target = mac.check_target_not_obviously_active
    old_wait = mac.wait_for_link
    old_run = mac.run
    mac.require_root = lambda: None
    mac.wireless_interfaces = lambda: ["wlan0"]
    mac.check_management_path = lambda _iface: None
    mac.current_backend = lambda _iface: "networkmanager"
    mac.current_network_info = lambda _iface, _backend: saved
    mac.read_mac = lambda _iface: fake["mac"]
    mac.read_ip = lambda _iface: "192.0.2.20/24"
    mac.check_target_not_obviously_active = lambda *_: None
    mac.wait_for_link = lambda iface, backend, expected, ssid, timeout=30: (
        None if fake["mac"] == expected and backend == "networkmanager" else (_ for _ in ()).throw(AssertionError("NM wait mismatch"))
    )
    def fake_nm_run(argv, timeout=15, check=True):
        if argv[:3] == ["nmcli", "-g", "UUID"]:
            return subprocess.CompletedProcess(argv, 0, fake["temp_uuid"] + "\n", "")
        if argv[:3] == ["nmcli", "connection", "up"]:
            if "original-uuid" in argv:
                fake["mac"] = "02:11:22:33:44:55"
            elif fake["temp_uuid"] in argv:
                fake["mac"] = "02:aa:bb:cc:dd:ee"
        if argv[:3] == ["nmcli", "-g", "GENERAL.STATE"]:
            return subprocess.CompletedProcess(argv, 0, "100 (connected)\n", "")
        return subprocess.CompletedProcess(argv, 0, "OK\n", "")
    mac.run = fake_nm_run
    result = mac.start_experiment("wlan0", "02:aa:bb:cc:dd:ee", "PortalNet", {
        "authorized": True, "target_offline": True, "management_safe": True,
    })
    assert result["ok"] and fake["mac"] == "02:aa:bb:cc:dd:ee"
    restored = mac.restore_experiment()
    assert restored["restored"] and fake["mac"] == "02:11:22:33:44:55"
    assert mac.load_state() is None
    mac.require_root = old_require_root
    mac.wireless_interfaces = old_interfaces
    mac.check_management_path = old_management
    mac.current_backend = old_backend
    mac.current_network_info = old_info
    mac.read_mac = old_read_mac
    mac.read_ip = old_read_ip
    mac.check_target_not_obviously_active = old_check_target
    mac.wait_for_link = old_wait
    mac.run = old_run
    mac.STATE_DIR, mac.STATE_FILE = old_dir, old_file

print("MAC experiment NetworkManager start/restore simulation: PASS")

# SSH safety guard: changing the same interface used by the management session is blocked.
old_ssh = os.environ.get("SSH_CONNECTION")
old_route = mac.route_device
os.environ["SSH_CONNECTION"] = "192.0.2.44 50000 192.0.2.10 22"
mac.route_device = lambda _destination: "wlan0"
try:
    try:
        mac.check_management_path("wlan0")
    except mac.ExperimentError as error:
        assert "SSH" in str(error)
    else:
        raise AssertionError("same-interface SSH route was not blocked")
finally:
    mac.route_device = old_route
    if old_ssh is None:
        os.environ.pop("SSH_CONNECTION", None)
    else:
        os.environ["SSH_CONNECTION"] = old_ssh

print("MAC experiment SSH management guard: PASS")
