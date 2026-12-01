# Xplore Wi-Fi Assistant 0.4.0 架构说明

## 1. 系统组成

```mermaid
flowchart TB
  U[用户] --> GUI[GTK GUI]
  U --> CLI[CLI]
  GUI --> NM[WifiManager]
  CLI --> WF[MAC Experiment Workflow]
  NM --> NMB[NetworkManager Backend]
  NM --> LEG[Legacy wpa_supplicant / dhcpcd Backend]
  WF --> DET[Preflight & Management-path Guard]
  DET --> BK[Persistent Recovery Journal]
  BK --> MAC[Temporary MAC / Wi-Fi Association]
  MAC --> PORTAL[Manual Portal Login]
  PORTAL --> MON[Interface-bound Connectivity Monitor]
  MON --> REST[Restore Original MAC & Connection]
  REST --> VERIFY[Verify & retain/remove journal]
  SYS[systemd boot recovery] --> BK
```

- `src/wifi-assistant`：GTK 桌面程序，提供 Wi-Fi 扫描/连接、设备 MAC 输入和自动实验界面。
- `src/network.py`：NetworkManager D-Bus 后端及网络抽象。
- `src/legacy_backend.py`：基于 sysfs、`wpa_cli` 的传统无线后端，适配 Bullseye 常见的 `wpa_supplicant + dhcpcd`。
- `src/mac_experiment.py`：CLI、预检查、状态备份、MAC 临时切换、网络恢复和开机恢复。
- `src/portal_monitor.py`：绑定指定无线接口的连通性探测。
- `headless/install.sh`：Lite 环境 CLI 安装及 systemd 恢复服务部署。

## 2. 后端选择

### NetworkManager

应用通过 NetworkManager D-Bus 发现和管理 Wi-Fi。MAC 实验会克隆当前活动连接配置，在克隆配置上设置临时 MAC 并激活；原始配置保持不变。恢复时停止并删除临时连接，恢复接口原始 MAC，再重新激活原始连接。

### wpa_supplicant + dhcpcd

通过 `/sys/class/net/<iface>/wireless` 识别真实无线接口，避免把 P2P pseudo-interface 当成可用 Wi-Fi netdev。扫描和连接由 `wpa_cli` 完成。MAC 实验期间不改写 `wpa_supplicant.conf`：临时修改接口地址、重新关联、刷新 IPv4 地址并通知 dhcpcd 更新租约；恢复时选择原 network ID、重新关联并刷新 DHCP。

传统后端要求 `wpa_cli` 和运行中的 `dhcpcd`。企业 EAP 网络参数不由本项目自动配置。

## 3. 一次实验的状态机

```mermaid
stateDiagram-v2
  [*] --> Preflight
  Preflight --> Prepared: 授权/离线/管理链路检查通过
  Prepared --> ChangingMAC: 恢复日志已持久化
  ChangingMAC --> Active: 目标 MAC、关联和 IP 核验通过
  ChangingMAC --> Restoring: 启动失败
  Active --> Monitoring: Portal 由用户本人登录
  Monitoring --> Restoring: 连通性探测通过
  Monitoring --> Restoring: 超时/取消
  Restoring --> Verified: 原 MAC 和连接恢复核验通过
  Restoring --> RecoveryPending: 恢复失败
  RecoveryPending --> Restoring: 手动重试或开机恢复
  Verified --> [*]
```

在任何修改 MAC 之前，程序先写入恢复状态。状态文件位于 `/var/lib/xplore-wifi-assistant/mac-experiment.json`。恢复核验通过前不会删除该文件；失败时保留，以便手动或开机后重试。

## 4. 安全检查

- 需要用户确认网络授权、目标设备已离线、管理链路独立。
- 检查当前 SSH 客户端的回程路由，若经过待修改无线接口则拒绝启动。
- 拒绝无效/组播/广播/全零 MAC、与当前接口相同的 MAC、与 BSSID 相同的地址，以及本机其他接口正在使用的地址。
- 检查本机邻居表中是否存在明显活动的目标 MAC；该检查不能证明远端设备绝对离线，因此仍需要用户确认。
- 使用文件锁避免并发实验。
- 不读取、保存或记录 Portal 登录凭据、Cookie、Token。

## 5. Portal 连通性检测

`portal_monitor.py` 使用 `curl --interface <iface>` 访问三个公开探测点（Google 204、Android 204、Apple Success）。至少 2/3 探测点在连续两轮通过后，报告指定接口可访问互联网。

这不是 Portal 服务端认证 API。探测域名可能被网络屏蔽、代理或加入白名单；因此“通过”只说明实验接口可访问这些探测点，“超时”表示结果无法确认。二者都不能直接证明目标设备是否继承认证会话。目标设备需在树莓派恢复并离线后重新连接验证。

## 6. 恢复状态与隐私数据

恢复状态包含接口、网络后端、SSID、目标/原始 MAC、原始 IP/默认路由、原连接标识及当前阶段；目录权限为 `0700`，状态文件为 `0600`。这是完成恢复所必需的本地状态，不应上传到公开仓库。

事件日志仅记录时间、后端、接口、阶段和探测计数，不记录 MAC、SSID、IP 或认证凭据。NetworkManager 临时克隆配置可能包含原连接中已保存的 Wi-Fi 凭据，恢复时会删除克隆配置。

## 7. 开机恢复

Debian 安装包与 headless 安装器安装 `xplore-wifi-assistant-recovery.service`。服务在启动时等待接口和网络管理服务就绪，再调用 `recover-on-boot`。若恢复仍失败，状态文件会保留。单文件桌面启动器不安装该 systemd 服务，异常退出后应重新启动助手并检查/恢复实验状态。

## 8. 当前验证边界

离线测试覆盖程序逻辑、模拟后端、恢复流程和探测解析。真实 MAC 修改能力取决于无线芯片/驱动；DHCP、Portal 探测点可达性和会话继承必须在授权的真实树莓派及网络环境中验证。参见 `TEST_REPORT.md`。
