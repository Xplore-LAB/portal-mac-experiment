# Xplore Wi-Fi Assistant v0.4.0

## Overview

v0.4.0 unifies Wi-Fi interface discovery and two Raspberry Pi OS networking backends, and adds an end-to-end temporary MAC compatibility experiment with manual Portal login, interface-bound connectivity checks, and automatic recovery.

## Highlights

- Detect the actual Wi-Fi network interface through sysfs and avoid mistaking the P2P device for a wireless netdev.
- Support NetworkManager and the legacy `wpa_supplicant + dhcpcd` backend used by Raspberry Pi OS Bullseye installations.
- Retain the GTK desktop workflow for Wi-Fi scanning and connection, with a temporary MAC experiment entry point.
- Add CLI `run` to perform preflight checks, save recovery state, apply a temporary MAC, verify association and addressing, wait for the user's manual Portal login, monitor connectivity, and restore the original network state.
- Add a systemd boot-recovery service to the Debian package and headless installer.
- Keep Portal authentication user-driven: the application does not enter credentials or collect Portal cookies or tokens.

## Downloads

- [Source archive (main branch)](https://github.com/Xplore-LAB/portal-mac-experiment/archive/refs/heads/main.zip)
- [Debian package](https://raw.githubusercontent.com/Xplore-LAB/portal-mac-experiment/main/xplore-wifi-assistant_0.4.0_all.deb)
- [Desktop launcher](https://raw.githubusercontent.com/Xplore-LAB/portal-mac-experiment/main/xplore-wifi-assistant.sh)
- [Installation and usage guide](https://github.com/Xplore-LAB/portal-mac-experiment/blob/main/TUTORIAL.md)

## Installation

### Raspberry Pi OS Desktop

From the extracted project directory:

```bash
sudo apt install ./xplore-wifi-assistant_0.4.0_all.deb
xplore-wifi-assistant
```

The standalone desktop launcher can also be started as the logged-in desktop user:

```bash
bash xplore-wifi-assistant.sh
```

Do not launch the graphical application with `sudo`.

### Raspberry Pi OS Lite / headless

From the extracted project directory:

```bash
sudo bash headless/install.sh
xplore-mac-experiment run --target-mac AA:BB:CC:DD:EE:FF --ssid 'YOUR_PORTAL_WIFI' --timeout 180
```

The CLI asks the operator to confirm authorization, that the target device's Wi-Fi is disabled, and that the management connection is independent of the interface being changed.

## Recovery and safety

- Use only on networks where the network administrator permits the test, and only with devices you own or are authorized to test.
- Turn off Wi-Fi on the target device while the Raspberry Pi temporarily uses its MAC address. Never allow both devices to use the same MAC simultaneously.
- Do not run the experiment over the only SSH connection if that connection routes through the Wi-Fi interface being changed. Use a local console or independent wired management path.
- Check and restore unfinished experiments with `xplore-mac-experiment status` and `xplore-mac-experiment restore`.
- The automatic connectivity probes test the Raspberry Pi's own interface. A successful probe does not prove that another device inherited the Portal session. Reconnect the target device and verify it independently.

## Known limitations

- MAC cloning depends on the Raspberry Pi wireless chipset, driver, and network stack. Compatibility must be verified on the actual hardware.
- Portal systems may bind authorization to IP address, access-point session, account, or other attributes. MAC-based session inheritance is not guaranteed.
- Connectivity probes may be blocked or intercepted by a network; a timeout is not definitive proof that Portal login failed.
- Real hardware, DHCP behavior, Portal policy, and target-device session inheritance require testing on the intended Raspberry Pi and an authorized network.

## Source and documentation

See [README](https://github.com/Xplore-LAB/portal-mac-experiment/blob/main/README.md), [TUTORIAL](https://github.com/Xplore-LAB/portal-mac-experiment/blob/main/TUTORIAL.md), [CHANGELOG](https://github.com/Xplore-LAB/portal-mac-experiment/blob/main/CHANGELOG.md), and [SECURITY](https://github.com/Xplore-LAB/portal-mac-experiment/blob/main/SECURITY.md).
