#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd -- "$(dirname -- "$0")/.." && pwd)
bash -n "$ROOT/xplore-wifi-assistant.sh"
bash -n "$ROOT/build.sh"
bash -n "$ROOT/src/xplore-mac-experiment"
bash -n "$ROOT/headless/install.sh"
sh -n "$ROOT/debian/postinst"
sh -n "$ROOT/debian/postrm"
python3 -m py_compile "$ROOT"/src/*.py "$ROOT/src/wifi-assistant"
python3 "$ROOT/tests/test_legacy_backend.py"
python3 "$ROOT/tests/test_mac_experiment.py"
python3 "$ROOT/tests/test_portal_monitor.py"
python3 "$ROOT/tests/test_auto_workflow.py"
python3 "$ROOT/tests/test_privacy_log.py"
echo 'Smoke tests: PASS'
