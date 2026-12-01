# Xplore Wi-Fi Assistant 0.4.0

面向 Raspberry Pi OS 的 Wi-Fi 配网助手。保留普通 Wi-Fi 扫描/连接功能，并将临时 MAC 实验整合为“一次填写、启动后自动监测和恢复”的工作流。

> **使用边界：** 仅在网络管理方明确许可、且目标设备由操作者本人拥有或已获授权时使用。MAC 临时模拟用于验证网络认证机制，不保证 Portal 会话可转移，也不绕过 Portal 登录。Portal 凭据由用户本人在官方页面输入。

## 0.4.0 主要变化

- 修复 Raspberry Pi OS Bullseye 的无线接口发现与 Wi-Fi 扫描兼容性：通过 `/sys/class/net/<iface>/wireless` 识别真实无线 netdev，排除 P2P 非 netdev 项。
- 自动选择 NetworkManager 或 `wpa_supplicant + dhcpcd` 后端；不会强制安装或启用 NetworkManager。
- GUI 新增自动工作流：输入目标 MAC、设置检测超时、勾选授权和设备离线确认，点击一次开始。
- 临时 MAC 生效后自动打开 Portal 触发页面；程序通过绑定指定无线接口的多个外网探测点检测认证状态。
- 至少 2/3 个探测点在连续两轮检测中成功后，自动恢复；超时也会执行恢复。网络屏蔽探测点时，自动判断可能不成立，用户可手动恢复。
- CLI 新增 `run` 一键工作流；保留 `start`、`monitor`、`status`、`restore` 和 `recover-on-boot`。
- 增加 Debian 包 systemd 开机恢复服务；保留权限受限的恢复状态文件，恢复验证通过前不会删除。
- GUI 和 CLI 都会检查 SSH 管理路由；若 SSH 经过待切换无线接口则拒绝启动。
- 不读取、保存或记录 Portal 账号、密码、Cookie 或 Token。

## GUI 使用

1. 启动助手，在“连接网络”页扫描并连接需要 Portal 认证的 Wi-Fi。
2. 打开“设备登记”页，在目标设备 MAC 输入框中输入目标设备的 Wi-Fi MAC。
3. 在“临时 MAC 认证实验”区域设置 Portal 检测超时（默认 180 秒）。
4. 勾选三项确认：已获网络授权、目标设备 Wi-Fi 已关闭、管理连接独立于待切换无线接口。
5. 点击 **“一键开始（自动检测并恢复）”**，按系统授权提示完成管理员授权。
6. 助手自动切换 MAC、连接 Wi-Fi 并打开 Portal 触发页面。用户本人在官方 Portal 页面完成登录。
7. 助手持续检测外网连通性；检测成功或等待超时后，自动恢复原始 MAC 和网络配置。
8. 确认恢复成功后，再开启目标设备 Wi-Fi 并测试其联网状态。

“重新打开 Portal 页面”和“恢复原始 MAC / 取消实验”按钮作为手动备用入口保留。

**前提：** 当前助手要求树莓派已在普通配网页连接目标 Wi-Fi。实验使用当前已连接接口和 SSID，不会猜测或自动配置企业 Wi-Fi / 802.1X 参数。

## CLI / 无桌面模式

### 安装

桌面版可安装 Debian 包：

```bash
sudo apt install ./xplore-wifi-assistant_0.4.0_all.deb
```

Raspberry Pi OS Lite 可使用轻量 CLI 安装：

```bash
sudo bash headless/install.sh
```

CLI 安装需要 `python3`、`iproute2`、`wpasupplicant` 和 `curl`；传统 Bullseye 后端还需要运行中的 `dhcpcd`。NetworkManager 后端不要求安装 `dhcpcd`。

### 一键运行

```bash
xplore-mac-experiment run \
  --target-mac AA:BB:CC:DD:EE:FF \
  --ssid 'YOUR_PORTAL_WIFI' \
  --timeout 180
```

程序会询问网络授权、目标设备离线和管理链路安全确认，然后启动临时 MAC、打开 Portal 页面（有本地图形桌面时）并监测认证状态。无桌面环境下会输出 Portal 触发 URL；用户可通过 VNC 桌面或 SSH SOCKS 隧道在浏览器中手动完成登录。

### 无屏环境使用 Windows 浏览器

建议树莓派 `eth0` 连接私人路由器，Windows 电脑连接同一管理网络。先确认 SSH 路由走 `eth0`：

```bash
ip route get <Windows电脑IP>
```

然后在 Windows PowerShell 建立 SOCKS 隧道：

```powershell
ssh -N -D 127.0.0.1:1080 用户名@树莓派有线IP
```

Firefox 配置 SOCKS v5：主机 `127.0.0.1`、端口 `1080`，启用代理 DNS。访问 `http://neverssl.com`，由用户本人完成 Portal 登录。**注意：** SOCKS 服务端发起的连接由树莓派按路由表转发；请在树莓派检查 `ip route get 1.1.1.1`，确认浏览器访问的目标站点会经由实验无线接口（例如 `dev wlan0`）。如果默认路由经由管理网口 `eth0`，SOCKS 浏览器请求可能走错出口，Portal 登录不会认证到正在模拟 MAC 的 Wi-Fi。应使用能确保 Portal 主机路由经由 `wlan0` 的浏览器/路由配置。CLI 工作流会在检测到外网可达或超时后自动恢复。

若 SSH 管理流量经过待切换的 `wlan0`，程序会阻止实验。不要在唯一的无线 SSH 会话中切换该无线接口。

### 单独维护命令

```bash
# 查看当前实验
xplore-mac-experiment status

# 启动临时 MAC，但由用户自行决定何时恢复
xplore-mac-experiment start --target-mac AA:BB:CC:DD:EE:FF --ssid 'YOUR_WIFI'

# 自动监测 Portal，成功或超时后恢复
xplore-mac-experiment monitor --timeout 180

# 立即恢复
xplore-mac-experiment restore

# 开机恢复服务调用的命令
sudo xplore-mac-experiment recover-on-boot
```

## 自动检测原理和限制

自动监测通过 `curl --interface <无线接口>` 访问 Google、Android 和 Apple 的公开连通性探测页面，绕开系统代理，并检查 HTTP 状态码、最终主机名和响应内容。至少 2/3 个探测点在连续两轮中成功，才报告“检测到互联网访问”。

这是一种启发式判断，不是 Portal 服务端认证 API。网络可能屏蔽探测域名、代理 HTTP 请求、允许白名单访问或使用特殊重定向策略。因此：

- 探测成功表示指定接口可以访问多个外网探测点，不证明目标设备一定能继承会话。
- 探测失败或超时不等于 Portal 登录失败；程序会优先恢复原网络，避免长期占用临时 MAC。
- 如果探测点被网络屏蔽，可使用手动 `start` / `restore` 流程，并自行判断认证结果。
- 不支持自动输入账号密码、读取浏览器 Cookie 或复制认证 Token。

## 恢复与异常处理

恢复状态存放于 `/var/lib/xplore-wifi-assistant/mac-experiment.json`，目录权限 `0700`、文件权限 `0600`。状态在任何 MAC 修改前持久化。恢复验证通过前不会删除状态文件。隐私最小化事件日志位于同目录 `events.jsonl`，权限 `0600`，仅记录时间、后端、接口、阶段和探测结果，不记录 MAC、SSID、IP 或认证凭据。

Debian 包会启用 `xplore-wifi-assistant-recovery.service`，在开机网络服务启动后尝试恢复未完成实验。CLI Lite 安装也会安装该服务。若服务恢复失败，保留状态文件，可手动执行：

```bash
sudo xplore-mac-experiment status
sudo xplore-mac-experiment restore
```

如果通过单文件启动器在用户目录解包运行，开机恢复服务不会自动安装；仍可在重新打开助手后使用恢复按钮，或从 CLI 执行恢复命令。

## 网络后端

- **NetworkManager：** 克隆当前活动连接配置，临时设置 `802-11-wireless.cloned-mac-address`，关闭临时配置自动连接。恢复时删除临时配置，恢复原始接口地址并重新激活原连接。原连接配置不被修改。
- **wpa_supplicant + dhcpcd：** 保留原有 supplicant 网络条目，临时通过 `ip link` 修改 MAC，重新关联并触发 DHCP 更新；恢复时写回原 MAC、选择原网络 ID、重新关联并更新 DHCP。不会改写 `wpa_supplicant.conf`。

## 开发与测试

```bash
bash tests/smoke.sh
bash build.sh
```

离线单元测试不能替代真实树莓派硬件和网络验证。请阅读 `TEST_REPORT.md` 和 `SECURITY.md`。上传 GitHub 前自行选择许可证，并检查是否包含真实 MAC、SSID、IP、账号或状态文件。
