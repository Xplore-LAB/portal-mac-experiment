"""Offline unit checks for the legacy backend parser; no Wi-Fi is modified."""
import importlib.util
import sys
import types
from pathlib import Path

# Stub PyGObject so these parser tests can run on a normal Linux build host.
gi = types.ModuleType("gi")
repository = types.ModuleType("gi.repository")
class DummyGio:
    class Error(Exception):
        pass
repository.Gio = DummyGio()
repository.GLib = types.SimpleNamespace(SOURCE_REMOVE=0, timeout_add_seconds=lambda *_: 0)
gi.repository = repository
sys.modules.setdefault("gi", gi)
sys.modules.setdefault("gi.repository", repository)

root = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(root))
from network import KeyManagement, WifiNetwork
from legacy_backend import LegacyWpaBackend

backend = LegacyWpaBackend()
assert backend._security("[WPA2-PSK-CCMP][ESS]") & KeyManagement.PSK
assert backend._security("[WPA2-EAP-CCMP][ESS]") & KeyManagement.EAP
assert backend._security("[WPA3-SAE-CCMP][ESS]") & KeyManagement.SAE
assert backend._strength("-50") == 100
assert backend._strength("-100") == 0

# Simulate the tab-separated output produced by `wpa_cli scan_results`.
backend._wpa_call = lambda *args, **kwargs: (
    "bssid / frequency / signal level / flags / ssid\n"
    "aa:bb:cc:dd:ee:ff\t2437\t-48\t[ESS]\tTest Portal WiFi\n"
    "11:22:33:44:55:66\t2412\t-72\t[WPA2-PSK-CCMP][ESS]\tOffice WiFi"
)
rows = backend._scan_rows("wlan0")
assert len(rows) == 2, rows
assert rows[0].name == "Test Portal WiFi"
assert rows[0].mode == "open"
assert rows[1].mode == "wpa-psk"
print("legacy backend parser tests: PASS")
