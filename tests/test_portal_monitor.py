"""Offline tests for interface-bound captive Portal connectivity probes."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(ROOT))
import portal_monitor as monitor

calls = []
def fake_run(command, capture_output=True, text=True, timeout=9, check=False):
    calls.append(command)
    url = command[-1]
    if "generate_204" in url:
        host = "connectivitycheck.gstatic.com" if "gstatic" in url else "connectivitycheck.android.com"
        stdout = monitor.MARKER + "204\thttp://%s/generate_204" % host
    else:
        stdout = "<HTML>Success</HTML>" + monitor.MARKER + "200\thttp://captive.apple.com/hotspot-detect.html"
    return subprocess.CompletedProcess(command, 0, stdout, "")

old_run = monitor.subprocess.run
monitor.subprocess.run = fake_run
try:
    result = monitor.probe_interface("wlan0")
    assert result["authenticated"] is True
    assert result["passed"] == 3
    assert len(calls) == 3
    assert all("--interface" in call and "wlan0" in call for call in calls)
    assert all("--noproxy" in call for call in calls)
finally:
    monitor.subprocess.run = old_run

# A captive-portal redirect must not be classified as authenticated Internet.
def captive_run(command, capture_output=True, text=True, timeout=9, check=False):
    return subprocess.CompletedProcess(command, 0,
        "<html>login</html>" + monitor.MARKER + "200\thttp://login.example.edu/portal", "")
monitor.subprocess.run = captive_run
try:
    result = monitor.probe_interface("wlan0")
    assert result["authenticated"] is False
    assert result["passed"] == 0
finally:
    monitor.subprocess.run = old_run

print("Portal monitor tests: PASS")
