"""Offline tests for monitor -> automatic restore orchestration."""
from contextlib import contextmanager
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(ROOT))
import mac_experiment as mac

@contextmanager
def no_lock():
    yield

with tempfile.TemporaryDirectory() as temp:
    old_dir, old_file = mac.STATE_DIR, mac.STATE_FILE
    old_root, old_lock = mac.require_root, mac.operation_lock
    old_probe, old_restore, old_sleep = mac.probe_interface, mac.restore_experiment, mac.time.sleep
    mac.STATE_DIR = Path(temp)
    mac.STATE_FILE = Path(temp) / "mac-experiment.json"
    mac.save_state({"schema": 1, "stage": "active", "iface": "wlan0", "target_mac": "02:aa:bb:cc:dd:ee"})
    mac.require_root = lambda: None
    mac.operation_lock = no_lock
    probes = {"count": 0}
    def probe(_iface):
        probes["count"] += 1
        return {"authenticated": True, "passed": 3, "total": 3, "probes": []}
    def restore():
        mac.STATE_FILE.unlink(missing_ok=True)
        return {"ok": True, "restored": True, "original_mac": "02:11:22:33:44:55"}
    mac.probe_interface = probe
    mac.restore_experiment = restore
    mac.time.sleep = lambda _seconds: None
    try:
        result = mac.monitor_experiment(timeout=30, interval=1)
        assert result["restored"] is True
        assert result["portal_authenticated"] is True
        assert result["reason"] == "internet-access-confirmed"
        assert probes["count"] == 2, probes
        assert mac.load_state() is None
    finally:
        mac.STATE_DIR, mac.STATE_FILE = old_dir, old_file
        mac.require_root, mac.operation_lock = old_root, old_lock
        mac.probe_interface, mac.restore_experiment, mac.time.sleep = old_probe, old_restore, old_sleep

print("Automatic workflow monitor/restore tests: PASS")

# Timeout path also restores rather than leaving the temporary MAC active.
with tempfile.TemporaryDirectory() as temp:
    old_dir, old_file = mac.STATE_DIR, mac.STATE_FILE
    old_root, old_lock = mac.require_root, mac.operation_lock
    old_probe, old_restore = mac.probe_interface, mac.restore_experiment
    old_monotonic, old_sleep = mac.time.monotonic, mac.time.sleep
    mac.STATE_DIR = Path(temp)
    mac.STATE_FILE = Path(temp) / "mac-experiment.json"
    mac.save_state({"schema": 1, "stage": "active", "iface": "wlan0"})
    mac.require_root = lambda: None
    mac.operation_lock = no_lock
    mac.probe_interface = lambda _iface: {"authenticated": False, "passed": 0, "total": 3}
    restored = {"called": False}
    def restore_timeout():
        restored["called"] = True
        mac.STATE_FILE.unlink(missing_ok=True)
        return {"ok": True, "restored": True}
    mac.restore_experiment = restore_timeout
    ticks = iter([0.0, 0.0, 20.0])
    mac.time.monotonic = lambda: next(ticks)
    mac.time.sleep = lambda _seconds: None
    try:
        result = mac.monitor_experiment(timeout=15, interval=1)
        assert result["restored"] is True
        assert result["portal_authenticated"] is False
        assert result["reason"] == "timeout"
        assert restored["called"] is True
    finally:
        mac.STATE_DIR, mac.STATE_FILE = old_dir, old_file
        mac.require_root, mac.operation_lock = old_root, old_lock
        mac.probe_interface, mac.restore_experiment = old_probe, old_restore
        mac.time.monotonic, mac.time.sleep = old_monotonic, old_sleep

print("Automatic workflow timeout/restore tests: PASS")
