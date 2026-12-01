# GitHub Release Checklist

- [ ] Choose and add a license (MIT / Apache-2.0 / another license).
- [ ] Review package maintainer, repository URL and contact details.
- [ ] Verify no real MAC, SSID, IP, BSSID, account or Portal URL is committed.
- [ ] Run `bash tests/smoke.sh` and `bash build.sh`.
- [ ] Test GUI scan on Raspberry Pi OS Bullseye.
- [ ] Test MAC change and restoration on the exact Wi-Fi chipset/driver.
- [ ] Test Portal monitoring and timeout behavior on an authorized network.
- [ ] Test recovery after forced process termination and reboot.
- [ ] Publish the test report with untested items clearly identified.
