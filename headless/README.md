# Raspberry Pi OS Lite / Headless CLI

此目录用于没有图形桌面、不能运行 GTK 助手的 Raspberry Pi OS Lite 环境。它只安装 CLI 工作流，不安装、不启用 NetworkManager，也不改写现有网络配置。

安装前确保 `python3`、`iproute2`、`wpasupplicant` 和 `curl` 已安装；传统 Bullseye 后端需要运行中的 `dhcpcd`。

```bash
sudo bash headless/install.sh
```

一键工作流：

```bash
xplore-mac-experiment run \
  --target-mac AA:BB:CC:DD:EE:FF \
  --ssid 'YOUR_PORTAL_WIFI' \
  --timeout 180
```

程序会询问网络授权、目标设备离线和管理链路安全确认。Portal 登录由用户本人完成；成功探测或超时后自动恢复。无桌面浏览器时，可通过独立有线 SSH 管理连接和 SOCKS 隧道，在 Windows 浏览器中完成 Portal 登录。

维护命令：

```bash
xplore-mac-experiment status
xplore-mac-experiment restore
xplore-mac-experiment recover-on-boot
```

安装脚本会安装并启用 systemd 开机恢复服务。若 SSH 管理流量经过待切换的无线接口，助手会拒绝启动。详见项目根目录 `TUTORIAL.md` 与 `SECURITY.md`。
