# Changelog

## 0.4.0

- Combine the Bullseye wireless-interface discovery and `wpa_supplicant`/`dhcpcd` backend with the temporary MAC experiment.
- Add a one-click GUI workflow: start the temporary MAC, open the Portal trigger page, monitor connectivity and automatically restore on success or timeout.
- Add interface-bound Google/Android/Apple connectivity probes; require at least 2/3 probes to pass in two consecutive rounds.
- Add CLI `run` for the same start-monitor-restore workflow; preserve `start`, `monitor`, `status`, `restore` and `recover-on-boot`.
- Add systemd boot-recovery service to Debian and headless installations.
- Improve NetworkManager restore verification for original dynamic MAC policies.
- Refresh DHCP state after legacy MAC changes and restore.
- Keep Portal login manual; do not collect credentials, cookies or tokens.

## 0.3.0

- Added temporary MAC experiment, recovery journal, CLI helper and legacy network backend.

## 0.2.2

- Detect Wi-Fi netdevs via sysfs on Raspberry Pi OS Bullseye.
- Add legacy `wpa_supplicant` / `wpa_cli` Wi-Fi scanning and connection backend.
- Keep the NetworkManager D-Bus backend when NetworkManager manages Wi-Fi.

## v0.4.0 release preparation

- Merge PR #1 into `main` at `a7bd9040d7e7b4f99c84f4eaa17b3df23999ad37`.
- Update README and tutorial links to use the merged `main` branch.
- Add release notes for the v0.4.0 GitHub Release.
