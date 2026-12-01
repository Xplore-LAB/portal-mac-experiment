# Xplore Wi-Fi Assistant 0.4.0

面向 Raspberry Pi OS 的 Wi-Fi 配网助手，提供普通 Wi-Fi 扫描/连接，以及经授权的临时 MAC / Portal 兼容性实验。v0.4.0 将 NetworkManager 与 Bullseye 常见的 `wpa_supplicant + dhcpcd` 网络栈纳入同一应用。

> **版本状态：** v0.4.0 当前位于 [release/v0.4.0 分支](https://github.com/Xplore-LAB/portal-mac-experiment/tree/release/v0.4.0)，对应 [PR #1](https://github.com/Xplore-LAB/portal-mac-experiment/pull/1)，尚未合并到 `main`，也尚未发布正式 GitHub Release。请将其视为候选版本，实机验证后再用于日常环境。

## 适用范围与安全边界

本项目用于网络管理方许可下，对操作者拥有或获授权的设备进行连接兼容性测试。目标场景是：设备已能关联 Wi-Fi，但上网前还需要用户在浏览器中完成 Portal 网页认证。

- MAC 临时模拟用于观察网络是否按 MAC 识别设备，不保证认证会话可转移。
- 不绕过 Portal，不自动输入账号密码，不读取或保存 Cookie / Token。
- 目标设备在实验期间必须关闭 Wi-Fi，避免两个设备同时使用相同 MAC。
- 如果 SSH 管理流量经过待修改的无线接口，程序会阻止实验；请使用本机终端或独立有线管理链路。
- 不把自动探测成功等同于目标设备已继承认证。最终结果必须在目标设备重新连接后单独验证。

## v0.4.0 更新

- 通过 sysfs 自动识别真实 Wi-Fi netdev，排除 P2P 非 netdev 接口。
- 自动选择 NetworkManager 或 `wpa_supplicant + dhcpcd` 后端；不会为了 Bullseye 强制安装 NetworkManager。
- GTK GUI 保留普通 Wi-Fi 扫描/连接，并增加临时 MAC 实验入口。
- CLI 提供 `run` 一键工作流：预检查、备份、临时 MAC、连接核验、Portal 人工登录、连通性监测、自动恢复。
- 成功探测、超时或取消时执行恢复；恢复状态在验证成功前保留。
- Debian 包和 headless 安装器安装 systemd 开机恢复服务。

## 获取 v0.4.0 候选版本

- [完整源码 ZIP（release/v0.4.0 分支）](https://github.com/Xplore-LAB/portal-mac-experiment/archive/refs/heads/release/v0.4.0.zip)
- [Debian 安装包](https://raw.githubusercontent.com/Xplore-LAB/portal-mac-experiment/release/v0.4.0/xplore-wifi-assistant_0.4.0_all.deb)
- [单文件桌面启动器](https://raw.githubusercontent.com/Xplore-LAB/portal-mac-experiment/release/v0.4.0/xplore-wifi-assistant.sh)
- [PR #1：查看更新与评审状态](https://github.com/Xplore-LAB/portal-mac-experiment/pull/1)

## 快速开始

### A. Raspberry Pi OS Desktop（推荐）

下载并解压完整源码 ZIP，进入项目目录：

```bash
sudo apt install ./xplore-wifi-assistant_0.4.0_all.deb
```

安装完成后，从桌面应用菜单启动 **Xplore 配网助手**，或在终端运行：

```bash
xplore-wifi-assistant
```

也可以使用单文件桌面启动器。它要求在树莓派图形桌面中由普通用户运行，且系统已安装启动器列出的依赖：

```bash
bash xplore-wifi-assistant.sh
```

不要用 `sudo bash xplore-wifi-assistant.sh` 启动图形程序。

### B. Raspberry Pi OS Lite / 无桌面 CLI

解压源码后，在项目根目录运行：

```bash
sudo bash headless/install.sh
```

安装脚本会检查 Python、iproute2、wpa_supplicant 和 curl，并安装开机恢复服务；它不会安装或启用 NetworkManager。传统 Bullseye 后端要求 `dhcpcd` 正在运行。

开始前，树莓派必须已经通过受支持的网络后端连接到目标 Wi-Fi。然后运行：

```bash
xplore-mac-experiment run \
  --target-mac AA:BB:CC:DD:EE:FF \
  --ssid 'YOUR_PORTAL_WIFI' \
  --timeout 180
```

程序会询问三项确认：网络使用已获授权、目标设备已关闭 Wi-Fi、管理连接不会因切换接口而中断。默认等待 180 秒，CLI 可设置 15–3600 秒。Portal 登录由用户本人完成；探测成功或超时后程序自动恢复。

如需指定接口，增加 `--iface wlan0`。CLI 参数以 `xplore-mac-experiment --help` 为准。

## 界面导览

以下配图展示 Wi-Fi 选择、实验参数填写、执行进度和恢复结果四个主要阶段。

![Wi-Fi 网络扫描与选择](docs/images/ui-01-wifi-scan.svg)

![目标 MAC 与实验参数填写](docs/images/ui-02-mac-settings.svg)

![自动实验执行状态](docs/images/ui-03-experiment-progress.svg)

![原始网络配置恢复结果](docs/images/ui-04-restore-success.svg)

## GUI 操作

1. 在“连接网络”页扫描并连接目标 Wi-Fi。
2. 打开“设备登记”页，在“临时 MAC 认证实验”区域输入目标设备的 Wi-Fi MAC。
3. 设置检测超时（GUI 默认 180 秒，可设置 30–900 秒）。
4. 勾选授权、目标设备离线、管理链路安全三项确认。
5. 点击“一键开始（自动检测并恢复）”并按系统提示授权。
6. 浏览器打开普通 HTTP 触发页后，由用户本人核验并完成网络方 Portal 登录。
7. 助手持续检测目标无线接口的外网连通性；成功或超时后自动恢复树莓派原始 MAC 和网络连接。

开始实验前，必须先在普通配网页连接目标 Wi-Fi。GUI 不会猜测 SSID 或替用户配置企业 Wi-Fi 认证参数。

## 自动检测的含义

监测器将 curl 请求绑定到实验无线接口，访问 Google、Android、Apple 三个公开连通性探测点。至少 2/3 探测点在连续两轮通过，才认为该接口具备外网连通性。

这是启发式信号，不是 Portal 服务端 API。网络可能屏蔽探测域名、重定向请求、设置白名单或使用不同出口。探测通过只说明树莓派的实验接口能访问这些探测点，不证明目标设备会继承会话；超时表示结果无法确认，程序仍会恢复原配置。

## 无屏浏览器认证

Raspberry Pi OS Lite 没有本地图形浏览器。可在网络管理方允许的前提下，通过独立有线 SSH 管理链路和 Windows SOCKS 隧道，在 Windows Firefox 中本人登录 Portal。必须先核对树莓派到 Portal 主机的实际路由确实经由实验无线接口；若流量走管理网口，认证请求不会作用于目标 Wi-Fi。完整步骤见 [树莓派连接与无屏浏览器指南](docs/connection-methods.md)。

## 恢复与维护

```bash
xplore-mac-experiment status
xplore-mac-experiment restore
```

Debian 包和 headless 安装器会安装开机恢复服务。若恢复失败，保留状态文件，不要开始下一次实验。状态文件位于 `/var/lib/xplore-wifi-assistant/mac-experiment.json`，权限为 root-only；其中包含恢复所需的 MAC、SSID、IP 和连接状态，不应公开。事件日志会省略 MAC、SSID、IP 和认证凭据。

## 文档

- [完整用户教程](TUTORIAL.md)
- [树莓派管理连接、SSH、VNC 与 SOCKS](docs/connection-methods.md)
- [系统架构与状态机](docs/architecture.md)
- [安全与隐私说明](SECURITY.md)
- [测试报告与实机验证边界](TEST_REPORT.md)
- [更新记录](CHANGELOG.md)

## 开发与测试

```bash
bash tests/smoke.sh
bash build.sh
```

离线测试验证程序逻辑和模拟命令路径，不代表真实树莓派无线驱动、Portal 策略或会话继承已通过。请在获准网络中按 [TEST_REPORT.md](TEST_REPORT.md) 完成实机验证后再考虑正式发布。
