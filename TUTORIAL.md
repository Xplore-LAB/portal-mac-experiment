# 无屏设备接入需 Portal 认证网络：Xplore Wi-Fi Assistant 一键实验教程

## 1. 目标与边界

在获得网络管理方许可、且目标设备由操作者本人拥有或已获授权时，使用树莓派对 MAC/Portal 会话绑定行为进行验证。操作者输入目标设备 MAC，助手临时使用该 MAC 连接已配置的 Wi-Fi；用户本人在官方 Portal 页面登录；助手检测到外网连通或等待超时后自动恢复树莓派原始 MAC 和网络连接。最后再让目标设备重新连接并观察网络侧结果。

本工具不保证认证会话可继承。网络可能按 IP、DHCP Client ID、接入点会话、账号或其他信息绑定认证状态。

## 2. 用户侧流程图

```mermaid
flowchart TD
  A[安装并首次配置 Wi-Fi] --> B[输入目标设备 MAC 和等待时长]
  B --> C[确认已获授权、目标设备已离线、管理链路独立]
  C --> D[点击一键开始]
  D --> E[自动检测网卡和网络后端]
  E --> F[备份原始 MAC 和连接状态]
  F --> G[临时修改 MAC 并连接 Wi-Fi]
  G --> H[核验 MAC、关联状态和 IP]
  H --> I[自动打开 Portal 触发页面]
  I --> J[用户本人完成 Portal 登录]
  J --> K[程序自动检测外网连通性]
  K --> L{探测通过或等待超时？}
  L -->|是| M[自动断开临时连接并恢复原配置]
  M --> N[验证恢复结果并生成日志]
  N --> O[用户重新开启目标设备 Wi-Fi]
  O --> P[观察目标设备是否联网]
```

## 3. 准备条件

- Raspberry Pi OS 已识别真实无线接口，例如 `wlan0`。
- 树莓派已通过普通配网页连接目标 Wi-Fi。
- 安装 `curl`，用于接口绑定的 Portal 连通性检测。
- 操作者在树莓派本机操作，或通过独立于待切换无线接口的有线管理链路操作。
- 目标设备 Wi-Fi 已关闭，实验期间不会与树莓派同时使用同一 MAC。
- 已取得网络管理方许可，并使用本人合法账号完成 Portal 登录。

通过 SSH 操作前，检查 Windows 客户端的路由：

```bash
ip route get <Windows电脑IP>
```

若结果显示 `dev wlan0`，不要在该 SSH 会话中切换 `wlan0`。请改用本机终端或独立有线管理连接。

## 4. GUI 一键操作

1. 启动 Xplore Wi-Fi Assistant。
2. 在“连接网络”页扫描并连接目标 Wi-Fi。
3. 打开“设备登记”页，在目标设备 MAC 输入框填写 MAC。
4. 设置 Portal 检测超时，默认 180 秒，可在 30–900 秒内调整。
5. 勾选：已获网络管理方许可、目标设备 Wi-Fi 已关闭、管理连接独立于待切换接口。
6. 点击“一键开始（自动检测并恢复）”，按系统授权提示完成管理员授权。
7. 助手自动备份原配置、切换 MAC、重新关联 Wi-Fi、检查 IP，并打开 `http://neverssl.com` 触发 Portal 跳转。
8. 用户本人在网络方官方 Portal 页面输入账号和密码。
9. 助手每隔约 5 秒检测指定 Wi-Fi 接口的外网连通性；达到检测条件后自动恢复。等待超时也会自动恢复。
10. 确认助手提示恢复成功后，再打开目标设备 Wi-Fi，测试联网情况。

“重新打开 Portal 页面”和“恢复原始 MAC / 取消实验”作为备用入口保留。

## 5. CLI / Raspberry Pi OS Lite

安装：

```bash
sudo bash headless/install.sh
```

运行一键流程：

```bash
xplore-mac-experiment run \
  --target-mac AA:BB:CC:DD:EE:FF \
  --ssid 'YOUR_PORTAL_WIFI' \
  --timeout 180
```

程序会逐项询问授权、目标设备离线和管理链路安全确认。支持的维护命令：

```bash
xplore-mac-experiment status
xplore-mac-experiment restore
xplore-mac-experiment recover-on-boot
```

若只执行 `start`，则不会自动监测；用户完成 Portal 登录后必须执行 `restore`。

## 6. 无屏设备的浏览器认证

无屏树莓派可以通过独立有线网络远程管理：树莓派 `eth0` 接私人路由器 LAN 口，Windows 连接同一路由器 Wi-Fi。先确认 SSH 管理流量走 `eth0`，然后在 Windows PowerShell 建立 SOCKS 隧道：

```powershell
ssh -N -D 127.0.0.1:1080 用户名@树莓派有线IP
```

Firefox 设置 SOCKS v5：主机 `127.0.0.1`、端口 `1080`，启用代理 DNS。访问 `http://neverssl.com`，由用户本人完成 Portal 登录。认证探测和恢复由树莓派后台继续执行。**注意：** SOCKS 服务端连接由树莓派按路由表转发；请检查 `ip route get 1.1.1.1`，确认浏览器请求会经由实验无线接口（例如 `dev wlan0`）。如果默认路由经由管理网口 `eth0`，SOCKS 请求可能走错出口，Portal 登录不会作用于模拟 MAC 的 Wi-Fi。

也可通过 VNC 远程桌面使用树莓派本机浏览器。VNC 需要系统有图形桌面及相应远程桌面服务，本工具不会自动安装 VNC。

## 7. Portal 自动检测机制

助手将 curl 请求绑定到待测无线接口，并访问三个公开连通性探测点：Google 204、Android 204 和 Apple Success 页面。至少 2/3 探测点在连续两轮检测中通过，才认为指定接口具备外网访问能力。

这不是 Portal 服务端 API。网络可能屏蔽这些域名或存在白名单，因此自动检测可能无法判断认证成功。发生这种情况时，助手会在超时后恢复原网络。用户可提高等待时间，或使用手动 `start` / `restore` 模式。

## 8. 异常恢复

恢复状态存放在 `/var/lib/xplore-wifi-assistant/mac-experiment.json`，权限为 `0600`，所在目录权限为 `0700`。状态会在修改 MAC 前保存。事件日志位于同目录 `events.jsonl`，只记录操作阶段和探测统计，不记录 MAC、SSID、IP 或认证凭据。Debian 包和 headless 安装脚本会启用开机恢复服务；如果服务未能自动恢复，可执行：

```bash
sudo xplore-mac-experiment status
sudo xplore-mac-experiment restore
```

恢复失败时不要删除状态文件，也不要开始下一次实验。

## 9. 隐私与安全

- 仅对已获授权的设备和网络进行实验。
- 目标设备必须全程关闭 Wi-Fi，避免重复 MAC。
- 不在唯一的无线 SSH 管理链路上切换接口。
- Portal 登录由用户本人完成；程序不采集账号、密码、Cookie 或 Token。
- NetworkManager 模式临时克隆已配置连接，恢复时删除克隆；传统模式不改写 `wpa_supplicant.conf`。
- 发布日志前应脱敏 MAC、SSID、IP、账号和网络标识。

## 10. 实验记录

| 项目 | 结果 |
|---|---|
| 目标 MAC | 脱敏记录 |
| 无线接口 | 例如 wlan0 |
| 网络后端 | NetworkManager / wpa_supplicant + dhcpcd |
| 临时 MAC 生效 | 是 / 否 |
| Portal 探测通过 | 是 / 否 / 不确定 |
| 原 MAC 恢复 | 是 / 否 |
| 目标设备联网 | 是 / 否 |
| 备注 | 记录错误提示和时间，不记录凭据 |

## 11. 验证范围

项目中的单元测试和模拟测试验证程序逻辑、MAC 格式、接口发现、探测响应解析和恢复命令流程。真实无线芯片是否支持 MAC 修改、Portal 探测点是否可达、认证会话是否可继承，必须在获准的真实环境中验证。
