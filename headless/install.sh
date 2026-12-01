#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd -- "$(dirname -- "$0")/.." && pwd)
if (( EUID != 0 )); then
  exec sudo bash "$0" "$@"
fi
command -v python3 >/dev/null || { echo '需要 python3。' >&2; exit 1; }
command -v ip >/dev/null || { echo '需要 iproute2（ip 命令）。' >&2; exit 1; }
command -v wpa_cli >/dev/null || { echo '需要 wpasupplicant（wpa_cli 命令）。' >&2; exit 1; }
command -v dhcpcd >/dev/null || echo '提示：未检测到 dhcpcd；NetworkManager 后端仍可使用。'
command -v curl >/dev/null || { echo '需要 curl 以自动检测 Portal 登录状态；Debian 系统可执行 sudo apt install curl。' >&2; exit 1; }
install -d -m 0755 /usr/local/lib/xplore-wifi-assistant
install -m 0644 "$ROOT/src/mac_experiment.py" /usr/local/lib/xplore-wifi-assistant/mac_experiment.py
install -m 0644 "$ROOT/src/portal_monitor.py" /usr/local/lib/xplore-wifi-assistant/portal_monitor.py
cat > /usr/bin/xplore-mac-experiment <<'WRAPPER'
#!/usr/bin/env bash
set -euo pipefail
if [[ "${1:-}" == start || "${1:-}" == run ]] && [[ -n "${SSH_CONNECTION:-}" ]]; then
  set -- "$@" --ssh-connection "$SSH_CONNECTION"
fi
if [[ $(id -u) -eq 0 ]]; then
  exec /usr/bin/python3 /usr/local/lib/xplore-wifi-assistant/mac_experiment.py "$@"
fi
exec sudo /usr/bin/python3 /usr/local/lib/xplore-wifi-assistant/mac_experiment.py "$@"
WRAPPER
chmod 0755 /usr/bin/xplore-mac-experiment
install -m 0644 "$ROOT/debian/xplore-wifi-assistant-recovery.service" /etc/systemd/system/xplore-wifi-assistant-recovery.service
systemctl daemon-reload
systemctl enable xplore-wifi-assistant-recovery.service >/dev/null
systemctl start xplore-wifi-assistant-recovery.service || true
echo '安装完成。CLI：xplore-mac-experiment --help'
echo '一键实验：xplore-mac-experiment run --target-mac AA:BB:CC:DD:EE:FF --ssid YOUR_WIFI'
echo '注意：通过 SSH 操作时，管理连接必须走独立有线接口。'
