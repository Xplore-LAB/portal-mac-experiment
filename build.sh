#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd -- "$(dirname -- "$0")" && pwd)
VERSION=0.4.0
STAGE="$ROOT/build/package-root"
rm -rf "$STAGE"
mkdir -p "$STAGE/DEBIAN" "$STAGE/usr/lib/xplore-wifi-assistant" "$STAGE/usr/bin" "$STAGE/usr/share/applications" "$STAGE/lib/systemd/system"
chmod 755 "$STAGE/DEBIAN" "$STAGE/usr" "$STAGE/usr/lib" "$STAGE/usr/bin" "$STAGE/usr/share" "$STAGE/usr/share/applications"
chmod g-s "$STAGE/DEBIAN" "$STAGE/usr" "$STAGE/usr/lib" "$STAGE/usr/bin" "$STAGE/usr/share" "$STAGE/usr/share/applications"
cp "$ROOT/debian/control" "$STAGE/DEBIAN/control"
cp "$ROOT/debian/postinst" "$STAGE/DEBIAN/postinst"
cp "$ROOT/debian/postrm" "$STAGE/DEBIAN/postrm"
chmod 755 "$STAGE/DEBIAN/postinst" "$STAGE/DEBIAN/postrm"
cp "$ROOT/debian/xplore-wifi-assistant-recovery.service" "$STAGE/lib/systemd/system/xplore-wifi-assistant-recovery.service"
cp -a "$ROOT/src/." "$STAGE/usr/lib/xplore-wifi-assistant/"
find "$STAGE/usr/lib/xplore-wifi-assistant" -type d -name __pycache__ -prune -exec rm -rf {} +
find "$STAGE/usr/lib/xplore-wifi-assistant" -type f -name "*.pyc" -delete
ln -s ../lib/xplore-wifi-assistant/wifi-assistant "$STAGE/usr/bin/xplore-wifi-assistant"
cp "$ROOT/src/xplore-mac-experiment" "$STAGE/usr/bin/xplore-mac-experiment"
chmod 755 "$STAGE/usr/bin/xplore-mac-experiment" "$STAGE/usr/lib/xplore-wifi-assistant/wifi-assistant" "$STAGE/usr/lib/xplore-wifi-assistant/mac_experiment.py"
cp "$ROOT/src/io.github.xplorelab.WifiAssistant.desktop" "$STAGE/usr/share/applications/io.github.xplorelab.WifiAssistant.desktop"
dpkg-deb --build --root-owner-group "$STAGE" "$ROOT/xplore-wifi-assistant_${VERSION}_all.deb" >/dev/null
HASH=$(sha256sum "$ROOT/xplore-wifi-assistant_${VERSION}_all.deb" | awk '{print $1}')
BASE="$ROOT/xplore-wifi-assistant.sh"
cp "$ROOT/debian/xplore-wifi-assistant.sh.in" "$BASE"
python3 - "$BASE" "$ROOT/xplore-wifi-assistant_${VERSION}_all.deb" "$HASH" <<'PY'
from pathlib import Path
import base64, re, sys
launcher = Path(sys.argv[1])
deb = Path(sys.argv[2]).read_bytes()
hash_value = sys.argv[3]
text = launcher.read_text(encoding="utf-8")
text = text.replace("version='0.2.2'", "version='0.4.0'")
text = text.replace("version='0.3.0'", "version='0.4.0'")
text = re.sub(r"package_hash='[^']+'", "package_hash='%s'" % hash_value, text, count=1)
text = re.sub(r"dependencies='[^']+'", "dependencies='python3 (>= 3.9), python3-gi, gir1.2-gtk-3.0, gvfs, udisks2, util-linux, iproute2, iw, wpasupplicant, curl, policykit-1'", text, count=1)
payload = base64.b64encode(deb).decode("ascii")
payload = "\n".join(payload[i:i+76] for i in range(0, len(payload), 76))
pattern = r"(decode_package\(\) \{\n    base64 -d <<'PACKAGE_PAYLOAD'\n).*?(\nPACKAGE_PAYLOAD\n\})"
text, count = re.subn(pattern, lambda m: m.group(1) + payload + m.group(2), text, count=1, flags=re.S)
if count != 1:
    raise SystemExit("could not replace embedded Debian package")
# Install a per-user CLI wrapper when launching from the self-contained script.
needle = "mv -Tf -- \"$work/current\" \"$data_dir/current\"\nflock -u 9\n"
replacement = "\n".join([
    'mv -Tf -- "$work/current" "$data_dir/current"',
    'mkdir -p "$HOME/.local/bin"',
    "printf '#!/usr/bin/env bash\nif [[ \"${1:-}\" == start || \"${1:-}\" == run ]] && [[ -n \"${SSH_CONNECTION:-}\" ]]; then set -- \"$@\" --ssh-connection \"$SSH_CONNECTION\"; fi\nif [ \"$(id -u)\" -eq 0 ]; then exec /usr/bin/python3 %q \"$@\"; fi\nexec sudo /usr/bin/python3 %q \"$@\"\n' \"$data_dir/current/mac_experiment.py\" \"$data_dir/current/mac_experiment.py\" > \"$HOME/.local/bin/xplore-mac-experiment\"",
    'chmod 755 "$HOME/.local/bin/xplore-mac-experiment"',
    'flock -u 9',
    '',
])
if needle not in text:
    raise SystemExit("launcher install insertion point not found")
text = text.replace(needle, replacement, 1)
launcher.write_text(text, encoding="utf-8")
PY
chmod 755 "$BASE"
(cd "$ROOT" && sha256sum "xplore-wifi-assistant_${VERSION}_all.deb" xplore-wifi-assistant.sh > SHA256SUMS.txt)
printf 'Built Debian package: %s\nSHA256: %s\n' "$ROOT/xplore-wifi-assistant_${VERSION}_all.deb" "$HASH"
