#!/usr/bin/python3
"""Interface-bound captive-portal connectivity probes.

This module never handles Portal credentials. It tests whether the selected
Wi-Fi interface can reach known connectivity-check endpoints without being
redirected to a captive portal. Networks may block these endpoints, so the
result is a best-effort signal, not proof of session inheritance.
"""
from concurrent.futures import ThreadPoolExecutor
import shutil
import subprocess
from urllib.parse import urlsplit

PROBES = (
    ("google-204", "http://connectivitycheck.gstatic.com/generate_204", "204", "connectivitycheck.gstatic.com"),
    ("android-204", "http://connectivitycheck.android.com/generate_204", "204", "connectivitycheck.android.com"),
    ("apple-success", "http://captive.apple.com/hotspot-detect.html", "200-success", "captive.apple.com"),
)
MARKER = "\n__XPLORE_PROBE_RESULT__"


def _probe_one(iface, probe):
    name, url, expected, expected_host = probe
    if not shutil.which("curl"):
        return {"name": name, "ok": False, "reason": "curl-not-installed"}
    command = [
        "curl", "--interface", iface, "--noproxy", "*",
        "--connect-timeout", "3", "--max-time", "7", "--max-redirs", "4",
        "--location", "--silent", "--show-error",
        "--write-out", MARKER + "%{http_code}\t%{url_effective}", url,
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=9, check=False)
    except (OSError, subprocess.SubprocessError) as error:
        return {"name": name, "ok": False, "reason": str(error)}
    if result.returncode != 0 or MARKER not in result.stdout:
        return {"name": name, "ok": False, "reason": (result.stderr or "probe-failed").strip()}
    body, meta = result.stdout.rsplit(MARKER, 1)
    fields = meta.strip().split("\t", 1)
    if len(fields) != 2:
        return {"name": name, "ok": False, "reason": "invalid-probe-response"}
    status, final_url = fields
    try:
        host = (urlsplit(final_url).hostname or "").lower()
    except ValueError:
        host = ""
    if expected == "204":
        ok = status == "204" and host == expected_host
    else:
        ok = status == "200" and host == expected_host and "success" in body.lower()
    return {"name": name, "ok": bool(ok), "status": status, "host": host}


def probe_interface(iface):
    """Return details for 3 independent endpoints; authenticated if >=2 pass."""
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(lambda probe: _probe_one(iface, probe), PROBES))
    passed = sum(1 for result in results if result.get("ok"))
    return {
        "authenticated": passed >= 2,
        "passed": passed,
        "total": len(PROBES),
        "probes": results,
    }
