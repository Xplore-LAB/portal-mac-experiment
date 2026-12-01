"""Verify event logs are permission-restricted and privacy-minimized."""
import sys
import tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(ROOT))
import mac_experiment as mac

with tempfile.TemporaryDirectory() as temp:
    old_dir = mac.STATE_DIR
    mac.STATE_DIR = Path(temp) / "state"
    try:
        mac.write_event("temporary-mac-active", {
            "backend": "legacy", "iface": "wlan0", "stage": "active",
            "target_mac": "02:aa:bb:cc:dd:ee", "original_mac": "02:11:22:33:44:55",
            "ssid": "private-network", "active_ip": "192.0.2.20",
        }, {"reason": "probe", "probe_passed": 2, "probe_total": 3,
            "password": "must-not-log"})
        log = (mac.STATE_DIR / "events.jsonl").read_text()
        assert "temporary-mac-active" in log
        assert "wlan0" in log and "legacy" in log
        for secret in ("02:aa:bb:cc:dd:ee", "02:11:22:33:44:55", "private-network", "192.0.2.20", "must-not-log"):
            assert secret not in log
        assert oct((mac.STATE_DIR.stat().st_mode) & 0o777) == "0o700"
        assert oct(((mac.STATE_DIR / "events.jsonl").stat().st_mode) & 0o777) == "0o600"
    finally:
        mac.STATE_DIR = old_dir
print("Privacy log tests: PASS")
