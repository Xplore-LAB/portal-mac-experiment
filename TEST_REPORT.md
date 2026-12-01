# Test Report — Xplore Wi-Fi Assistant 0.4.0

## Executed in the build environment

- `bash -n` checks for build, launcher, CLI wrapper and headless installer.
- Python bytecode compilation for all application modules and GTK entry point.
- Legacy Wi-Fi scan-result parser tests.
- MAC format validation and wireless-interface discovery tests, including P2P pseudo-interface exclusion.
- State-file permissions and simulated legacy / NetworkManager start-restore tests.
- SSH same-interface management-path guard test.
- Portal monitor tests for successful Google/Android/Apple probe responses and captive-portal redirects.
- Automatic monitor success/timeout restoration tests and privacy-log redaction/permission tests.
- Debian package build, metadata inspection, embedded package SHA256 verification and ZIP integrity test.

## Not executed / requires real Raspberry Pi and authorized network

- GUI launch and GTK behavior on Raspberry Pi OS Bullseye.
- Actual `wpa_supplicant + dhcpcd` MAC change, reassociation, DHCP renewal and restoration on the user's Wi-Fi chipset/driver.
- Actual NetworkManager clone/activation/restore on a live NetworkManager host.
- Whether the real Portal permits the authenticated session to be reused by the target device.
- Whether the selected network allows the three public connectivity-check endpoints.
- Systemd recovery behavior after power loss during each transaction stage.

## Interpretation

Passing offline tests proves only the tested program logic and mocked command paths. It does not establish hardware support, live Portal success or session inheritance. Before a production release, test on the target Raspberry Pi with the target network administrator's authorization. Confirm the original MAC, original SSID, IP and route are restored before enabling the target device Wi-Fi.
