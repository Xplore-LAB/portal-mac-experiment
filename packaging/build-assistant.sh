#!/usr/bin/env bash
set -euo pipefail

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
version=0.1.1
name=xplore-wifi-assistant
dest="$root/release/wifi-assistant-v$version"
deb="${name}_${version}_all.deb"
installer="${name}-install-v${version}.sh"
archive="${name}-usb-v${version}.zip"
install -d "$dest"
stage=$(mktemp -d "$dest/.build.XXXXXX")
trap 'rm -r -- "$stage"' EXIT

install -d "$stage/deb/DEBIAN" "$stage/deb/usr/bin" "$stage/usb"
program="$stage/deb/usr/lib/$name"
install -d "$program" "$stage/deb/usr/share/applications"
install -m 755 "$root/assistant/wifi-assistant" "$program/"
install -m 644 "$root/assistant/network.py" "$root/assistant/usb.py" "$program/"
desktop=io.github.xplorelab.WifiAssistant.desktop
install -m 644 "$root/assistant/$desktop" "$stage/deb/usr/share/applications/"
ln -s "../../share/applications/$desktop" "$program/$desktop"
ln -s "../lib/$name/wifi-assistant" "$stage/deb/usr/bin/$name"

cat > "$stage/deb/DEBIAN/control" <<CONTROL
Package: $name
Version: $version
Section: net
Priority: optional
Architecture: all
Depends: python3 (>= 3.9), python3-gi, gir1.2-gtk-3.0, network-manager, gvfs, udisks2, util-linux
Maintainer: Xplore-LAB <xplore-lab@users.noreply.github.com>
Homepage: https://github.com/Xplore-LAB/portal-mac-experiment
Description: Raspberry Pi desktop Wi-Fi and device enrollment assistant
 Connects the Raspberry Pi using NetworkManager and opens official
 browser-based sign-in or device enrollment pages.
CONTROL

dpkg-deb --root-owner-group -Zgzip --build "$stage/deb" "$stage/usb/$deb"
bash "$root/packaging/build-installer.sh" "$stage/usb/$deb" "$stage/usb"
sed -e "s/@@DEB@@/$deb/g" -e "s/@@INSTALLER@@/$installer/g" \
    "$root/packaging/START-HERE.html" > "$stage/usb/START-HERE.html"
printf 'xplore-wifi-assistant-v1\n' > "$stage/usb/xplore-wifi-assistant.launch"
(
    cd "$stage/usb"
    files=(START-HERE.html "$installer" "$deb" xplore-wifi-assistant.launch)
    sha256sum "${files[@]}" > SHA256SUMS
    zip -q "../$archive" "${files[@]}" SHA256SUMS
)
mv -- "$stage/usb/$deb" "$stage/usb/$installer" "$stage/usb/$installer.sha256" "$stage/$archive" "$dest/"
(
    cd "$dest"
    sha256sum "$deb" "$installer" "$archive" > SHA256SUMS
    sha256sum "$archive" > "$archive.sha256"
)
printf '%s\n' "$dest/$archive"
