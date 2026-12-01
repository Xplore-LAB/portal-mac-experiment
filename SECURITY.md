# Security and Privacy

## Intended use

This project is for authorized connectivity testing on devices and networks the operator owns or is explicitly permitted to administer. Do not use it to evade network policy, impersonate devices without permission, or access services without authorization.

## Safety controls

- GUI/CLI require explicit authorization, target-device-offline and independent-management-path confirmations.
- An SSH session routed through the Wi-Fi interface being changed is blocked.
- Invalid, multicast, broadcast, zero, current-interface and access-point BSSID MAC values are rejected.
- The tool checks the local neighbor table for an obviously active target MAC; this is only a supplementary check and cannot prove that a remote device is offline.
- A single-operation lock prevents concurrent start/restore operations.
- Recovery state is atomically written before changing the MAC, in a root-owned `0700` directory with a `0600` file.
- The original profile is not modified in NetworkManager mode; a temporary clone is removed during restore.
- A systemd boot-recovery service is installed by the Debian package and headless installer.
- Portal credentials, cookies and tokens are never requested, stored, copied or logged.

## Portal monitoring

The monitor binds curl requests to the selected Wi-Fi interface and checks three public connectivity-check endpoints. Two of three must pass in two consecutive rounds. This is a heuristic and may be affected by endpoint blocking, proxies, allowlists, DNS interception or network policy. A positive result only means that the selected interface can reach those probes; it does not prove that another device will inherit the Portal session. A timeout triggers restoration and reports an inconclusive result.

## Data handled

The recovery state contains interface name, backend, SSID, target and original MAC, original IP/default route, connection identifiers and transaction stage. It does not contain Portal credentials. The separate `events.jsonl` log is permission-restricted and records only timestamps, backend, interface, stage and probe counts; it omits MAC addresses, SSID, IP addresses and credentials. NetworkManager mode temporarily clones the active Wi-Fi profile; the clone may include the Wi-Fi authentication material already stored by NetworkManager and is deleted during restore.

## Reporting

Before publishing logs or bug reports, redact MAC addresses, SSIDs, IP addresses, account identifiers, BSSIDs and network-specific information. Do not commit `/var/lib/xplore-wifi-assistant/mac-experiment.json`.
