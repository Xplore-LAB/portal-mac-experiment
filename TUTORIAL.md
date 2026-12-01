# Xplore Wi-Fi Assistant 0.4.0：从零开始的完整使用教程

本文面向第一次使用树莓派的用户，按“理解问题 → 准备设备 → 获取目标 MAC → 配置树莓派 → 安装软件 → 执行实验 → 检查与恢复”的顺序说明。项目仅用于网络管理方许可下、本人拥有或获授权设备的兼容性测试。

## 1. 先理解实验目标

部分 Wi-Fi 网络允许设备先连接无线网络，再通过浏览器 Portal 页面输入账号、验证码或确认条款后访问互联网。智能音箱、摄像头等无屏设备可能没有浏览器，无法直接完成网页登录。

本项目使用树莓派临时设置为目标设备的 Wi-Fi MAC，连接同一个 Portal 网络，由用户本人完成网页登录，再观察网络是否按 MAC 识别会话。实验结束后恢复树莓派原始 MAC 和网络连接，再让目标设备重新连接。

**这是一项认证机制兼容性实验，不是绕过认证的方法。** 网络可能同时绑定 IP、接入点会话、账号或其他标识；即使 MAC 相同，也不能保证目标设备继承认证。最终必须让目标设备实际连接并单独验证。

## 2. 适用范围与限制

适用于：
- Wi-Fi 已能完成链路层连接，但访问互联网前还需要 Portal 网页登录。
- 树莓派无线网卡及驱动支持临时修改 MAC。
- 目标设备的 Wi-Fi MAC 可以可靠获取。
- 网络管理方允许此类测试，且目标设备属于操作者或已获授权。

不应直接用于：
- 未经许可模拟他人设备或共享认证状态。
- 需要绕过账号、验证码、计费或访问控制的场景。
- 未经管理员配置的 802.1X / WPA-Enterprise 企业 Wi-Fi。
- 目标设备仍在线、无法确认 MAC，或唯一 SSH 管理通道依赖待修改无线接口的场景。

Wi-Fi 若需要 WPA2/WPA3-Personal 密码，先确认树莓派的普通配网页能成功连接；本实验只处理已连接网络上的临时 MAC 与 Portal 流程，不代替复杂企业网络配置。

## 3. 需要准备什么？

| 物品 | 用途 |
|---|---|
| 树莓派及电源 | 执行临时 MAC 实验 |
| 已安装 Raspberry Pi OS 的 microSD 卡 | 启动系统 |
| 目标设备 | 实验结束后验证是否能联网 |
| 手机及设备 App（可选） | 查看设备 Wi-Fi MAC、配置目标设备 |
| 显示器、键盘、鼠标（可选） | 在树莓派本机操作 |
| 电脑、网线或私人路由器（无屏时） | 建立独立 SSH / VNC 管理链路 |
| 目标 Wi-Fi SSID | 指定要测试的网络 |
| 网络方允许使用的个人账号 | 由用户本人完成 Portal 登录 |

### 3.1 获取目标设备的 Wi-Fi MAC

MAC 地址是网络接口的二层地址，常见格式为 `AA:BB:CC:DD:EE:FF`；IP 地址如 `192.168.1.20`，两者不是同一概念。

建议按以下顺序查找：

1. **设备配套 App：** 打开设备详情、网络信息或设备信息页面，查找 Wi-Fi MAC / WLAN MAC。
2. **私人路由器设备列表：** 让目标设备连接你自己的路由器，在客户端列表中找到对应设备，查看 MAC 地址。
3. **个人热点辅助识别：** 临时让设备连接个人热点，在热点的已连接设备列表中查找。部分手机热点不显示 MAC，不能保证此方法可用。
4. **网络管理方设备登记页面：** 若有官方设备登记入口，按其说明查看或登记设备地址。

注意：
- 不要把 IP 地址、蓝牙 MAC、以太网 MAC 当成 Wi-Fi MAC。
- 部分设备启用“私有地址 / 随机 MAC”，可能对不同 SSID 使用不同地址。应获取它在目标 Wi-Fi 上实际使用的地址。
- 输入前检查 12 个十六进制字符是否完整；不要把真实 MAC 发布到公开日志或截图。

## 4. 先确保能稳定操作树莓派

核心原则：**树莓派的测试 Wi-Fi 和管理连接要分开。** 实验会重连无线接口；如果 SSH 本身正通过这张无线网卡维持，切换后 SSH 会断开。

### 方式 A：有显示器

连接 HDMI 显示器、键盘和鼠标，进入 Raspberry Pi OS 桌面或终端。此方式最直接，Portal 浏览器也可以在树莓派本机打开。

### 方式 B：无显示器，通过独立有线网口 SSH（推荐）

1. 树莓派 `eth0` 接私人路由器 LAN，Windows 电脑也连接同一私人管理网络；或者按 [连接指南](docs/connection-methods.md) 配置 Windows 与树莓派网线直连。
2. 从路由器设备列表或已配置的静态地址查找树莓派 IP。
3. Windows PowerShell 连接：

   ```powershell
   ssh youruser@192.168.88.2
   ```

4. 在树莓派检查 SSH 客户端地址的回程路由：

   ```bash
   ip route get <Windows电脑IP>
   ```

   输出应使用 `eth0` 等独立管理接口，而不是实验用的 `wlan0`。

不要仅凭“网线插着”判断 SSH 一定走有线；必须核对实际路由。

### 方式 C：无显示器，使用 VNC

如果树莓派安装的是带桌面的 Raspberry Pi OS，且已建立独立有线管理网络，可启用兼容的远程桌面服务，通过 Windows VNC Viewer 操作树莓派桌面和浏览器。Raspberry Pi OS Lite 没有图形桌面，不能直接按此方法使用。详细步骤见 [连接指南](docs/connection-methods.md)。

### 方式 D：无桌面 CLI + Windows 浏览器 SOCKS 隧道

Raspberry Pi OS Lite 没有本地图形浏览器。可在网络管理方允许代理/隧道认证的情况下，通过独立有线 SSH 管理链路，把 Windows Firefox 的浏览器流量经树莓派转发。

1. 树莓派先通过独立 `eth0` SSH 管理连接。
2. 实验启动后，在树莓派检查公网探测地址的路由：

   ```bash
   ip -4 route get 1.1.1.1
   ```

   应确认实际测试流量经由实验 Wi-Fi（例如 `dev wlan0`）。如果走 `eth0`，浏览器代理请求可能走错出口。还应检查具体 Portal 主机地址的路由。

3. Windows 另开 PowerShell 窗口：

   ```powershell
   ssh -N -D 127.0.0.1:1080 youruser@192.168.88.2
   ```

4. 在 Firefox 的网络设置中选择 SOCKS v5：主机 `127.0.0.1`，端口 `1080`，启用 SOCKS DNS 代理（若选项存在）。
5. 访问 `http://neverssl.com`，确认跳转到网络方官方 Portal 后，由本人输入账号或验证码。

SOCKS 仅改变浏览器流量从何处发出，不能保证网络允许代理或允许认证会话继承。若网络禁止代理、路由出口不确定或 Portal 页面无法正常显示，应停止该方法。实验结束后关闭 SOCKS 隧道并恢复 Firefox 原代理设置。

## 5. 安装 Xplore Wi-Fi Assistant v0.4.0

> v0.4.0 当前位于 GitHub 的 `release/v0.4.0` 候选分支和 PR #1，尚未合并至 `main`，也尚未发布正式 Release。下载前请确认自己取的是该分支版本。

获取方式：
- [下载源码 ZIP](https://github.com/Xplore-LAB/portal-mac-experiment/archive/refs/heads/release/v0.4.0.zip)
- [下载 Debian 安装包](https://raw.githubusercontent.com/Xplore-LAB/portal-mac-experiment/release/v0.4.0/xplore-wifi-assistant_0.4.0_all.deb)
- [下载单文件桌面启动器](https://raw.githubusercontent.com/Xplore-LAB/portal-mac-experiment/release/v0.4.0/xplore-wifi-assistant.sh)

### 5.1 Raspberry Pi OS Desktop

将 ZIP 解压到树莓派，在项目目录安装：

```bash
sudo apt install ./xplore-wifi-assistant_0.4.0_all.deb
```

然后从桌面应用菜单打开“Xplore 配网助手”，或运行：

```bash
xplore-wifi-assistant
```

单文件启动器适用于图形桌面，应由当前登录的普通用户运行，不能用 root 启动：

```bash
bash xplore-wifi-assistant.sh
```

启动器会检查依赖；缺少依赖时按提示安装。它不是 Raspberry Pi OS Lite 的 CLI 安装器。

### 5.2 Raspberry Pi OS Lite / Headless CLI

在已解压的项目根目录运行：

```bash
sudo bash headless/install.sh
```

安装器检查 `python3`、`ip`、`wpa_cli` 和 `curl`，并安装 systemd 开机恢复服务。传统 Bullseye 后端还需要 `dhcpcd` 正在运行。安装器不会安装或启用 NetworkManager。

## 6. 开始实验前的检查

1. 确认目标设备 Wi-Fi 已关闭，实验期间不会同时使用目标 MAC。
2. 确认网络管理方允许本次测试。
3. 确认树莓派能正常连接目标 Wi-Fi。
4. 确认管理连接独立于待切换无线接口。
5. 确认没有上一轮未完成的实验：

   ```bash
   xplore-mac-experiment status
   ```

   若显示有待恢复状态，先执行恢复：

   ```bash
   xplore-mac-experiment restore
   ```

6. 记录目标设备 MAC，避免把 IP 或其他接口 MAC 填错。

## 7. GUI 界面导览

![Wi-Fi 网络扫描与选择](docs/images/ui-01-wifi-scan.svg)

![目标 MAC 与实验参数填写](docs/images/ui-02-mac-settings.svg)

![自动实验执行状态](docs/images/ui-03-experiment-progress.svg)

![原始网络配置恢复结果](docs/images/ui-04-restore-success.svg)

## 7. GUI 一键操作

1. 打开“连接网络”页，扫描并连接目标 Wi-Fi。
2. 打开“设备登记”页。
3. 在“临时 MAC 认证实验”区域输入目标设备 Wi-Fi MAC。
4. 设置 Portal 检测超时，默认 180 秒；GUI 范围为 30–900 秒。
5. 勾选三项安全确认：
   - 已获得网络管理方许可；
   - 目标设备已关闭 Wi-Fi；
   - 当前使用本机终端或独立管理连接。
6. 点击“一键开始（自动检测并恢复）”，按系统授权提示完成管理员授权。
7. 浏览器会打开 `http://neverssl.com` 作为 Portal 触发页。核实最终页面属于网络方官方认证站点后，由本人完成登录。
8. 程序每隔约 5 秒检测实验接口的外网连通性。达到检测条件或等待超时后，自动恢复原始 MAC 和网络配置。
9. 确认界面显示恢复结果后，再打开目标设备 Wi-Fi，检查它能否联网。

如果自动检测失败或网络屏蔽探测点，程序会在超时后恢复并报告“结果无法确认”，不能把超时解释为认证一定失败。

## 8. CLI 一键操作

开始前，树莓派必须已通过受支持后端连接目标 Wi-Fi。运行：

```bash
xplore-mac-experiment run \
  --target-mac AA:BB:CC:DD:EE:FF \
  --ssid 'YOUR_PORTAL_WIFI' \
  --timeout 180
```

可选参数：
- `--iface wlan0`：指定无线接口；默认自动选择已连接的无线接口。
- `--timeout 180`：等待时间，CLI 范围为 15–3600 秒，默认 180 秒。

程序会交互询问三项安全确认。不要为了省略确认而在不满足条件时添加确认参数。Portal 登录由本人完成；GUI 桌面会尝试打开浏览器，Lite 环境会输出需要在可用浏览器中打开的触发 URL，然后持续监测。

## 9. 无桌面模式的 Portal 登录细节

通过 Windows SOCKS 浏览器登录时，需确认浏览器请求确实从树莓派的实验 Wi-Fi 出口发出。树莓派的默认路由、Portal 域名路由和公网探测路由可能不同。请先运行：

```bash
ip -4 route get 1.1.1.1
```

再按第 4.2 节建立 SSH 隧道。若出口路由不经实验接口，不要把浏览器显示登录成功当作当前实验 MAC 已完成认证。

如果没有独立有线管理连接，可使用树莓派本机显示器，或先配置好有线管理连接；不要在唯一的 wlan0 SSH 会话中修改 wlan0。

## 10. 自动检测如何判断？

监测器通过 `curl --interface <无线接口>` 访问三个公开连通性探测点：
- Google 204；
- Android 204；
- Apple Success 页面。

至少 2/3 探测点在连续两轮成功，才报告该接口检测到外网访问。监测器不是 Portal 服务端 API，网络可能屏蔽探测点、代理 HTTP、允许白名单访问或存在不同的 IPv4/IPv6 路由。

- 探测成功：说明树莓派实验接口可访问这些探测点，不证明目标设备会继承会话。
- 探测超时：说明在限定时间内无法确认，程序会恢复原网络。
- 探测不可用：优先恢复，不会保存或尝试获取认证凭据。

## 11. 恢复与故障处理

自动工作流在探测成功、超时或取消时会尝试恢复。手动维护命令：

```bash
xplore-mac-experiment status
xplore-mac-experiment restore
```

Debian 包和 headless 安装器安装 systemd 开机恢复服务。若树莓派重启后仍有未完成状态，服务会等待网络接口和网络管理服务就绪后尝试恢复。恢复失败时，状态文件会保留，用户可以稍后重试。

常见问题：

| 现象 | 排查方向 |
|---|---|
| 找不到无线网卡 | 运行 `iw dev`、`ip -br link`、`rfkill list`，检查驱动和硬件开关 |
| Bullseye 显示 NetworkManager inactive | 这是传统网络栈的正常情况；确认 `wpa_supplicant` 和 `dhcpcd` 正在运行 |
| 扫描失败 | 检查 `wpa_cli -i wlan0 status`、控制接口权限及 `netdev` 组 |
| 修改 MAC 失败 | 无线芯片/驱动可能不支持；不要强制改注册表或刷驱动 |
| SSH 断开风险提示 | 使用本地终端或独立有线 SSH 管理链路 |
| 浏览器打开但没有 Portal 跳转 | 核对目标 Wi-Fi、HTTP 触发页、Portal 地址和出口路由 |
| 探测超时 | 网络可能屏蔽探测点；检查是否实际登录及接口路由，程序会先恢复 |
| 恢复失败 | 保留恢复状态，运行 `status` 查看并重试 `restore`；不要启动新实验 |

## 12. 隐私与安全

- 仅在获得授权的网络和设备上操作。
- 目标设备实验期间必须离线，避免重复 MAC。
- 不在唯一的无线 SSH 管理通道上修改该无线接口。
- 程序不采集 Portal 账号、密码、Cookie 或 Token。
- 恢复状态文件位于 `/var/lib/xplore-wifi-assistant/mac-experiment.json`，其中包含恢复所需的接口、SSID、MAC、IP、路由和连接标识；目录权限为 `0700`，文件权限为 `0600`。不要公开或提交此文件。
- 事件日志 `events.jsonl` 只记录时间、后端、接口、阶段和探测结果，不记录 MAC、SSID、IP 和认证凭据。
- NetworkManager 模式会临时克隆当前连接配置；该配置可能包含 NetworkManager 已保存的 Wi-Fi 凭据，恢复时删除临时配置。
- 发布问题报告前，对 MAC、SSID、IP、BSSID、账号和网络标识脱敏。

## 13. 实验记录模板

| 记录项 | 结果 |
|---|---|
| 系统版本 | Raspberry Pi OS / Debian 版本 |
| 无线接口 | wlan0 等 |
| 网络后端 | NetworkManager / wpa_supplicant + dhcpcd |
| MAC 临时修改 | 成功 / 失败 |
| Wi-Fi 关联与 IP | 成功 / 失败 |
| Portal 本人登录 | 完成 / 未完成 |
| 连通性探测 | 通过 / 超时 / 不确定 |
| 原始 MAC 恢复 | 成功 / 失败 |
| 目标设备联网 | 成功 / 失败 / 未测试 |
| 备注 | 记录错误信息，先脱敏再分享 |

## 14. 验证范围

离线单元测试和模拟测试覆盖接口识别、MAC 校验、后端操作模拟、状态文件权限、SSH 管理链路保护、Portal 探测响应解析、成功/超时恢复和日志脱敏。真实树莓派无线驱动是否允许 MAC 修改、DHCP 是否恢复、目标网络是否允许探测点访问，以及 Portal 会话是否能被目标设备继承，仍必须在目标硬件和获准网络中实测。详见 [TEST_REPORT.md](TEST_REPORT.md)。
