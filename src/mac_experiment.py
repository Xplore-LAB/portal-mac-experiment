#!/usr/bin/python3
"""Authorized, temporary Wi-Fi MAC test with crash recovery.

This helper never automates Portal credentials or stores credentials, cookies,
or authentication tokens. It only changes the local Wi-Fi interface MAC for a
user-confirmed test and restores the original network state on request.
"""
import argparse
import contextlib
import fcntl
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from portal_monitor import probe_interface

STATE_DIR = Path("/var/lib/xplore-wifi-assistant")
STATE_FILE = STATE_DIR / "mac-experiment.json"
LOCK_FILE = Path("/run/lock/xplore-wifi-assistant-mac.lock")


class ExperimentError(RuntimeError):
    pass


@contextlib.contextmanager
def operation_lock():
    LOCK_FILE.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
    fd = os.open(str(LOCK_FILE), os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(fd)
        raise ExperimentError("已有 MAC 实验操作正在执行，请等待其结束。")
    try:
        yield
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def normalize_mac(value):
    value = (value or "").strip()
    if not re.fullmatch(r"(?i)(?:[0-9a-f]{12}|[0-9a-f]{2}(?::[0-9a-f]{2}){5}|[0-9a-f]{2}(?:-[0-9a-f]{2}){5})", value):
        raise ExperimentError("MAC 格式无效，请使用 AA:BB:CC:DD:EE:FF 格式。")
    raw = re.sub(r"[:-]", "", value).lower()
    first = int(raw[:2], 16)
    if raw == "000000000000" or first & 1 or raw == "ffffffffffff":
        raise ExperimentError("目标 MAC 必须是有效的单播 MAC 地址。")
    return ":".join(raw[i:i + 2] for i in range(0, 12, 2))


def parse_key_value(text):
    values = {}
    for line in (text or "").splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()
    return values


def run(argv, timeout=15, check=True):
    try:
        result = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.SubprocessError) as error:
        raise ExperimentError("无法执行 %s：%s" % (argv[0], error))
    if check and result.returncode != 0:
        detail = (result.stderr or result.stdout or "命令退出码 %s" % result.returncode).strip()
        raise ExperimentError("命令失败（%s）：%s" % (" ".join(argv[:3]), detail))
    return result


def require_root():
    if os.geteuid() != 0:
        raise ExperimentError("此操作需要管理员权限。图形界面请通过系统授权提示；命令行请使用 sudo。")


def is_active(service):
    result = run(["systemctl", "is-active", service], timeout=5, check=False)
    return result.returncode == 0 and result.stdout.strip() == "active"


def wireless_interfaces(sys_class_net="/sys/class/net"):
    found = []
    root = Path(sys_class_net)
    if not root.exists():
        return found
    for item in sorted(root.iterdir()):
        if (item / "wireless").is_dir():
            found.append(item.name)
    return found


def read_mac(iface):
    path = Path("/sys/class/net") / iface / "address"
    try:
        value = path.read_text(encoding="ascii").strip().lower()
    except OSError as error:
        raise ExperimentError("无法读取无线网卡 %s 的 MAC：%s" % (iface, error))
    return normalize_mac(value)


def read_ip(iface):
    result = run(["ip", "-4", "-o", "addr", "show", "dev", iface, "scope", "global"], check=False)
    if result.returncode:
        return ""
    match = re.search(r"\binet\s+(\d+(?:\.\d+){3}/\d+)", result.stdout)
    return match.group(1) if match else ""


def route_device(destination):
    result = run(["ip", "route", "get", destination], timeout=5, check=False)
    if result.returncode:
        return ""
    match = re.search(r"\bdev\s+(\S+)", result.stdout)
    return match.group(1) if match else ""


def check_management_path(iface):
    connection = os.environ.get("SSH_CONNECTION", "").split()
    if connection:
        client_ip = connection[0]
        route_iface = route_device(client_ip)
        if not route_iface:
            raise ExperimentError("检测到 SSH 会话，但无法确定管理流量路由。为避免失联，已停止。")
        if route_iface == iface:
            raise ExperimentError("当前 SSH 管理连接经过 %s。切换该无线网卡会中断 SSH；请改用树莓派本机终端或独立有线管理连接。" % iface)


def current_backend(iface):
    if shutil.which("nmcli") and is_active("NetworkManager"):
        state = run(["nmcli", "-g", "GENERAL.STATE", "device", "show", iface], check=False)
        if state.returncode == 0 and state.stdout.strip().startswith("100"):
            return "networkmanager"
    if shutil.which("wpa_cli") and shutil.which("dhcpcd") and is_active("dhcpcd"):
        status = run(["wpa_cli", "-i", iface, "status"], check=False)
        values = parse_key_value(status.stdout)
        if status.returncode == 0 and values.get("wpa_state") == "COMPLETED":
            return "legacy"
    raise ExperimentError("未检测到已连接且可管理的 Wi-Fi。请先在普通配网页连接目标网络，再开始 MAC 实验。")


def current_network_info(iface, backend):
    if backend == "legacy":
        result = run(["wpa_cli", "-i", iface, "status"], check=False)
        values = parse_key_value(result.stdout)
        if result.returncode or values.get("wpa_state") != "COMPLETED" or not values.get("ssid"):
            raise ExperimentError("wpa_supplicant 未处于 COMPLETED 状态。")
        return {
            "ssid": values.get("ssid", ""),
            "bssid": values.get("bssid", "").lower(),
            "network_id": values.get("id", ""),
        }
    uuid_result = run(["nmcli", "-g", "GENERAL.CON-UUID", "device", "show", iface], check=False)
    conn_result = run(["nmcli", "-g", "GENERAL.CONNECTION", "device", "show", iface], check=False)
    uuid = uuid_result.stdout.strip()
    name = conn_result.stdout.strip()
    if uuid_result.returncode or not uuid or uuid == "--" or not name or name == "--":
        raise ExperimentError("NetworkManager 没有提供当前无线连接配置。")
    ssid_result = run(["nmcli", "-g", "802-11-wireless.ssid", "connection", "show", "uuid", uuid], check=False)
    if ssid_result.returncode or not ssid_result.stdout.strip():
        raise ExperimentError("无法从当前 NetworkManager 配置读取 SSID。")
    cloned = run(["nmcli", "-g", "802-11-wireless.cloned-mac-address", "connection", "show", "uuid", uuid], check=False)
    auto = run(["nmcli", "-g", "connection.autoconnect", "connection", "show", "uuid", uuid], check=False)
    return {
        "ssid": ssid_result.stdout.strip(),
        "bssid": "",
        "connection_uuid": uuid,
        "connection_name": name,
        "cloned_mac_policy": cloned.stdout.strip() if cloned.returncode == 0 else "",
        "autoconnect": auto.stdout.strip() if auto.returncode == 0 else "",
    }


def check_local_mac_conflict(iface, target_mac):
    root = Path("/sys/class/net")
    if not root.exists():
        return
    for item in root.iterdir():
        if item.name == iface:
            continue
        address_file = item / "address"
        try:
            address = address_file.read_text(encoding="ascii").strip().lower()
        except OSError:
            continue
        if address == target_mac:
            raise ExperimentError("目标 MAC 当前已被本机接口 %s 使用，拒绝造成重复 MAC。" % item.name)


def check_target_not_obviously_active(iface, target_mac, bssid=""):
    if bssid and target_mac.lower() == bssid.lower():
        raise ExperimentError("目标 MAC 与当前接入点 BSSID 相同，拒绝继续。")
    result = run(["ip", "neigh", "show", "dev", iface], check=False)
    if result.returncode == 0:
        for line in result.stdout.splitlines():
            fields = line.lower().split()
            if "lladdr" in fields:
                index = fields.index("lladdr")
                if index + 1 < len(fields) and fields[index + 1] == target_mac:
                    state = fields[-1] if fields else ""
                    if state in ("reachable", "delay", "probe"):
                        raise ExperimentError("邻居表显示目标 MAC 仍有活动记录。请确认目标设备已关闭 Wi-Fi，稍后再试。")


def save_state(state):
    STATE_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(STATE_DIR, 0o700)
    fd, temp_name = tempfile.mkstemp(prefix=".mac-experiment-", dir=str(STATE_DIR))
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(state, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, STATE_FILE)
        os.chmod(STATE_FILE, 0o600)
    finally:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass


def write_event(event, state=None, details=None):
    """Append a privacy-minimized event; never log MAC, SSID, IP or credentials."""
    state = state or {}
    record = {
        "time": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "event": str(event),
        "backend": state.get("backend", ""),
        "interface": state.get("iface", ""),
        "stage": state.get("stage", ""),
    }
    if details:
        for key in ("reason", "probe_passed", "probe_total", "error_type"):
            if key in details:
                record[key] = details[key]
    try:
        STATE_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(STATE_DIR, 0o700)
        log_path = STATE_DIR / "events.jsonl"
        fd = os.open(str(log_path), os.O_CREAT | os.O_APPEND | os.O_WRONLY, 0o600)
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
                handle.flush()
                os.fsync(handle.fileno())
        except Exception:
            try:
                os.close(fd)
            except OSError:
                pass
            raise
    except OSError:
        # Logging must never block a safety-critical restore path.
        pass


def load_state():
    try:
        info = STATE_FILE.stat()
        if info.st_mode & 0o077:
            raise ExperimentError("恢复状态文件权限不安全，拒绝读取。")
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as error:
        raise ExperimentError("无法读取恢复状态：%s" % error)


def wait_for_link(iface, backend, expected_mac, expected_ssid, timeout=30):
    deadline = time.monotonic() + timeout
    last_state = ""
    while time.monotonic() < deadline:
        try:
            actual = read_mac(iface)
            if backend == "legacy":
                status = run(["wpa_cli", "-i", iface, "status"], check=False)
                values = parse_key_value(status.stdout)
                last_state = values.get("wpa_state", "")
                ssid_ok = values.get("ssid", "") == expected_ssid
                connected = last_state == "COMPLETED" and ssid_ok
            else:
                state = run(["nmcli", "-g", "GENERAL.STATE", "device", "show", iface], check=False)
                last_state = state.stdout.strip()
                connected = state.returncode == 0 and last_state.startswith("100")
            if actual == expected_mac and connected and read_ip(iface):
                return
        except ExperimentError:
            pass
        time.sleep(1)
    raise ExperimentError("Wi-Fi 未在 %s 秒内恢复关联并获取 IP（最后状态：%s）。恢复状态已保留，可执行 restore 重试。" % (timeout, last_state or "未知"))


def start_experiment(iface, target_mac, ssid, confirmations):
    require_root()
    target_mac = normalize_mac(target_mac)
    if not confirmations.get("authorized") or not confirmations.get("target_offline") or not confirmations.get("management_safe"):
        raise ExperimentError("缺少必要确认：必须确认网络使用已获授权、目标设备已断开 Wi-Fi、管理连接不会因切换网卡而中断。")
    if STATE_FILE.exists():
        raise ExperimentError("发现未完成的 MAC 实验状态。请先执行 restore 恢复原网络，再开始新实验。")
    if iface not in wireless_interfaces():
        raise ExperimentError("无线接口 %s 不存在或不是实际 Wi-Fi 网卡。" % iface)
    check_management_path(iface)
    backend = current_backend(iface)
    info = current_network_info(iface, backend)
    if ssid and ssid != info["ssid"]:
        raise ExperimentError("当前连接的 Wi-Fi 为「%s」，与指定网络「%s」不一致。请先连接目标网络。" % (info["ssid"], ssid))
    original_mac = read_mac(iface)
    if target_mac == original_mac:
        raise ExperimentError("目标 MAC 与树莓派当前 MAC 相同，无需进行模拟实验。")
    check_local_mac_conflict(iface, target_mac)
    check_target_not_obviously_active(iface, target_mac, info.get("bssid", ""))
    state = {
        "schema": 1,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "stage": "prepared",
        "backend": backend,
        "iface": iface,
        "ssid": info["ssid"],
        "target_mac": target_mac,
        "original_mac": original_mac,
        "original_ip": read_ip(iface),
        "original_default_route": run(["ip", "route", "show", "default", "dev", iface], check=False).stdout.strip(),
        "original": info,
        "temp_connection_name": "xplore-mac-temp-%s" % int(time.time()),
        "temp_connection_uuid": "",
    }
    save_state(state)
    write_event("prepared", state)
    try:
        if backend == "networkmanager":
            name = state["temp_connection_name"]
            run(["nmcli", "connection", "clone", "uuid", info["connection_uuid"], name])
            uuid_result = run(["nmcli", "-g", "UUID", "connection", "show", name])
            state["temp_connection_uuid"] = uuid_result.stdout.strip()
            state["stage"] = "profile-cloned"
            save_state(state)
            run(["nmcli", "connection", "modify", "uuid", state["temp_connection_uuid"],
                 "802-11-wireless.cloned-mac-address", target_mac,
                 "connection.autoconnect", "no"])
            state["stage"] = "connecting"
            save_state(state)
            run(["nmcli", "connection", "up", "uuid", state["temp_connection_uuid"], "ifname", iface], timeout=45)
        else:
            state["stage"] = "changing-mac"
            save_state(state)
            run(["ip", "link", "set", "dev", iface, "down"])
            run(["ip", "link", "set", "dev", iface, "address", target_mac])
            run(["ip", "link", "set", "dev", iface, "up"])
            run(["wpa_cli", "-i", iface, "reassociate"], timeout=12)
            # Drop the old address so the DHCP client re-evaluates the lease
            # after the link-layer identity has changed.
            run(["ip", "-4", "addr", "flush", "dev", iface, "scope", "global"], check=False)
            run(["dhcpcd", "-n", iface], timeout=12, check=False)
        wait_for_link(iface, backend, target_mac, info["ssid"], timeout=35)
        state["stage"] = "active"
        state["active_ip"] = read_ip(iface)
        save_state(state)
        write_event("temporary-mac-active", state)
        return {
            "ok": True, "stage": "active", "backend": backend, "iface": iface,
            "ssid": info["ssid"], "target_mac": target_mac,
            "ip": state["active_ip"], "portal_url": "http://neverssl.com",
            "default_route_iface": route_device("1.1.1.1"),
        }
    except Exception:
        try:
            restore_experiment(allow_incomplete=True)
        except Exception:
            pass
        raise


def restore_experiment(allow_incomplete=False):
    require_root()
    state = load_state()
    if not state:
        return {"ok": True, "restored": True, "message": "没有待恢复的 MAC 实验。"}
    iface = state["iface"]
    backend = state["backend"]
    write_event("restore-started", state)
    restore_errors = []
    if backend == "networkmanager":
        temp_uuid = state.get("temp_connection_uuid", "")
        temp_name = state.get("temp_connection_name", "")
        if temp_uuid:
            exists = run(["nmcli", "connection", "show", "uuid", temp_uuid], check=False)
            if exists.returncode == 0:
                run(["nmcli", "connection", "down", "uuid", temp_uuid], check=False)
                delete_result = run(["nmcli", "connection", "delete", "uuid", temp_uuid], check=False)
                if delete_result.returncode:
                    restore_errors.append((delete_result.stderr or delete_result.stdout or "无法删除临时 NetworkManager 配置").strip())
        elif temp_name:
            exists = run(["nmcli", "connection", "show", temp_name], check=False)
            if exists.returncode == 0:
                delete_result = run(["nmcli", "connection", "delete", temp_name], check=False)
                if delete_result.returncode:
                    restore_errors.append((delete_result.stderr or delete_result.stdout or "无法删除临时 NetworkManager 配置").strip())
        # Reset the live interface address before reactivating the untouched
        # original profile. This is important when that profile uses the
        # NetworkManager "preserve" policy.
        run(["ip", "link", "set", "dev", iface, "down"], check=False)
        reset_mac = run(["ip", "link", "set", "dev", iface, "address", state["original_mac"]], check=False)
        if reset_mac.returncode:
            restore_errors.append((reset_mac.stderr or reset_mac.stdout).strip())
        run(["ip", "link", "set", "dev", iface, "up"], check=False)
        original_uuid = state.get("original", {}).get("connection_uuid", "")
        if original_uuid:
            result = run(["nmcli", "connection", "up", "uuid", original_uuid, "ifname", iface], timeout=45, check=False)
            if result.returncode:
                restore_errors.append((result.stderr or result.stdout).strip())
    else:
        run(["ip", "link", "set", "dev", iface, "down"], check=False)
        set_mac = run(["ip", "link", "set", "dev", iface, "address", state["original_mac"]], check=False)
        if set_mac.returncode:
            restore_errors.append((set_mac.stderr or set_mac.stdout).strip())
        run(["ip", "link", "set", "dev", iface, "up"], check=False)
        original_id = state.get("original", {}).get("network_id", "")
        if original_id:
            run(["wpa_cli", "-i", iface, "select_network", str(original_id)], check=False)
        run(["wpa_cli", "-i", iface, "reassociate"], timeout=12, check=False)
        run(["ip", "-4", "addr", "flush", "dev", iface, "scope", "global"], check=False)
        run(["dhcpcd", "-n", iface], timeout=12, check=False)
    if restore_errors:
        raise ExperimentError("原网络配置恢复时出现错误：%s。恢复状态文件已保留，请检查后重试。" % "; ".join(restore_errors))
    try:
        actual = read_mac(iface)
    except ExperimentError:
        actual = ""
    if backend == "networkmanager":
        restored_info = current_network_info(iface, backend)
        original = state.get("original", {})
        policy_before = (original.get("cloned_mac_policy") or "").strip().lower()
        policy_after = (restored_info.get("cloned_mac_policy") or "").strip().lower()
        uuid_ok = restored_info.get("connection_uuid") == original.get("connection_uuid")
        policy_ok = policy_after == policy_before
        # Random/stable policies may legitimately produce a different address
        # after reactivation; the original profile and policy must be restored,
        # and the temporary target address must no longer be active.
        dynamic_policy = policy_before in ("random", "stable", "stable-ssid")
        mac_ok = actual != state["target_mac"] and (dynamic_policy or actual == state["original_mac"])
        if not (uuid_ok and policy_ok and mac_ok):
            raise ExperimentError(
                "NetworkManager 原连接或 MAC 策略恢复核验失败（当前 MAC：%s，原始 MAC：%s）。"
                "恢复状态文件已保留，请勿启动新实验。" % (actual or "无法读取", state["original_mac"])
            )
    elif actual != state["original_mac"]:
        raise ExperimentError("恢复命令已执行，但当前 MAC 为 %s，期望 %s。恢复状态文件已保留，请勿启动新实验。" % (actual or "无法读取", state["original_mac"]))
    # Preserve recovery data if the original SSID has not re-associated.
    deadline = time.monotonic() + (12 if allow_incomplete else 25)
    associated = False
    while time.monotonic() < deadline:
        if backend == "legacy":
            status = run(["wpa_cli", "-i", iface, "status"], check=False)
            values = parse_key_value(status.stdout)
            associated = values.get("wpa_state") == "COMPLETED" and values.get("ssid") == state["ssid"]
        else:
            status = run(["nmcli", "-g", "GENERAL.STATE", "device", "show", iface], check=False)
            associated = status.returncode == 0 and status.stdout.strip().startswith("100")
        if associated and read_ip(iface):
            break
        time.sleep(1)
    if not associated or not read_ip(iface):
        raise ExperimentError("MAC 已恢复，但原 Wi-Fi 尚未重新关联或获取 IP。恢复状态文件保留，可稍后再次执行 restore。")
    write_event("restore-completed", state)
    try:
        STATE_FILE.unlink()
    except FileNotFoundError:
        pass
    return {"ok": True, "restored": True, "iface": iface, "original_mac": state["original_mac"],
            "restored_mac": actual, "ssid": state["ssid"], "ip": read_ip(iface)}


def monitor_experiment(timeout=180, interval=5, verbose=False):
    """Monitor interface-bound Portal reachability, then always restore.

    A positive result requires at least two independent connectivity probes
    to pass in two consecutive rounds. If probes are blocked by the network,
    the timeout path restores the original configuration and reports that the
    Portal result was inconclusive.
    """
    timeout = int(timeout)
    if timeout < 15 or timeout > 3600:
        raise ExperimentError("检测超时必须在 15 到 3600 秒之间。")
    require_root()
    state = load_state()
    if not state:
        return {"ok": True, "restored": True, "portal_authenticated": False,
                "reason": "no-active-experiment", "message": "没有待监测的实验。"}
    if not shutil.which("curl"):
        with operation_lock():
            restored = restore_experiment()
        restored.update({"portal_authenticated": False, "reason": "probe-unavailable",
                         "message": "缺少 curl，无法自动检测 Portal 状态；已自动恢复原始网络配置。"})
        return restored
    iface = state["iface"]
    deadline = time.monotonic() + timeout
    consecutive = 0
    last_probe = None
    try:
        while time.monotonic() < deadline:
            if not STATE_FILE.exists():
                return {"ok": True, "restored": True, "portal_authenticated": False,
                        "reason": "restored-externally", "message": "实验已由其他操作恢复。"}
            try:
                last_probe = probe_interface(iface)
            except Exception as error:
                last_probe = {"authenticated": False, "passed": 0, "total": 3,
                              "error": str(error)}
            if last_probe.get("authenticated"):
                consecutive += 1
            else:
                consecutive = 0
            if verbose:
                print("Portal 连通性检测：%s/%s 个探测点通过；连续成功轮次：%s/2" % (
                    last_probe.get("passed", 0), last_probe.get("total", 0), consecutive
                ), flush=True)
            if consecutive >= 2:
                write_event("portal-connectivity-detected", state,
                            {"probe_passed": last_probe.get("passed", 0), "probe_total": last_probe.get("total", 0)})
                with operation_lock():
                    restored = restore_experiment()
                restored.update({"portal_authenticated": True, "reason": "internet-access-confirmed",
                                 "probe": last_probe})
                return restored
            time.sleep(max(1, int(interval)))
        write_event("portal-monitor-timeout", state,
                    {"probe_passed": (last_probe or {}).get("passed", 0),
                     "probe_total": (last_probe or {}).get("total", 0), "reason": "timeout"})
        with operation_lock():
            restored = restore_experiment()
        restored.update({"portal_authenticated": False, "reason": "timeout",
                         "probe": last_probe,
                         "message": "等待 Portal 认证超时，已恢复原始网络配置；认证结果无法确认。"})
        return restored
    except KeyboardInterrupt:
        with operation_lock():
            restored = restore_experiment()
        restored.update({"portal_authenticated": False, "reason": "cancelled",
                         "message": "监测已取消，原始网络配置已恢复。"})
        return restored


def open_portal_page():
    """Open a generic HTTP page to trigger the network's official Portal redirect."""
    url = "http://neverssl.com"
    if os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"):
        opener = shutil.which("xdg-open")
        if opener:
            sudo_user = os.environ.get("SUDO_USER") if os.geteuid() == 0 else ""
            if sudo_user and shutil.which("runuser"):
                command = ["runuser", "-u", sudo_user, "--", "env"]
                for key in ("DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY", "DBUS_SESSION_BUS_ADDRESS"):
                    if os.environ.get(key):
                        command.append(key + "=" + os.environ[key])
                command.extend([opener, url])
            else:
                command = [opener, url]
            subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return {"opened": True, "url": url}
    return {"opened": False, "url": url}


def status_experiment():
    state = load_state()
    if not state:
        return {"ok": True, "active": False, "message": "没有待恢复的 MAC 实验。"}
    actual = ""
    try:
        actual = read_mac(state["iface"])
    except ExperimentError:
        pass
    return {"ok": True, "active": True, "stage": state.get("stage"), "iface": state["iface"],
            "ssid": state["ssid"], "target_mac": state["target_mac"],
            "original_mac": state["original_mac"], "current_mac": actual}


def recover_on_boot():
    """Wait briefly for the saved interface/backend, then restore a pending run."""
    require_root()
    state = load_state()
    if not state:
        return {"ok": True, "restored": True, "message": "没有待恢复的 MAC 实验。"}
    iface = state.get("iface", "")
    backend = state.get("backend", "")
    deadline = time.monotonic() + 75
    while time.monotonic() < deadline:
        if iface in wireless_interfaces():
            if backend == "legacy" and is_active("dhcpcd"):
                wpa_status = run(["wpa_cli", "-i", iface, "status"], check=False)
                if wpa_status.returncode == 0 and "wpa_state=" in wpa_status.stdout:
                    break
            if backend == "networkmanager" and is_active("NetworkManager"):
                nm_status = run(["nmcli", "-g", "GENERAL.STATE", "device", "show", iface], check=False)
                if nm_status.returncode == 0:
                    break
        time.sleep(2)
    else:
        raise ExperimentError("开机恢复等待网络接口或网络管理服务超时；恢复状态已保留，可稍后手动执行 restore。")
    with operation_lock():
        return restore_experiment()


def ask_yes_no(prompt):
    try:
        answer = input(prompt + " [y/N] ").strip().lower()
    except EOFError:
        return False
    return answer in ("y", "yes")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Xplore Wi-Fi 临时 MAC 实验与自动恢复工具")
    sub = parser.add_subparsers(dest="command", required=True)

    def add_start_arguments(command_parser):
        command_parser.add_argument("--target-mac", required=True)
        command_parser.add_argument("--iface", default="")
        command_parser.add_argument("--ssid", default="")
        command_parser.add_argument("--confirm-authorized", action="store_true")
        command_parser.add_argument("--confirm-target-offline", action="store_true")
        command_parser.add_argument("--confirm-management-safe", action="store_true")
        command_parser.add_argument("--ssh-connection", default="", help=argparse.SUPPRESS)
        command_parser.add_argument("--json", action="store_true")

    start = sub.add_parser("start", help="仅启动临时 MAC；认证后需执行 restore")
    add_start_arguments(start)
    run_all = sub.add_parser("run", help="启动临时 MAC、监测 Portal，并自动恢复")
    add_start_arguments(run_all)
    run_all.add_argument("--timeout", type=int, default=180, help="Portal 检测超时秒数，默认 180")
    monitor = sub.add_parser("monitor", help="监测 Portal 状态，成功或超时后自动恢复")
    monitor.add_argument("--timeout", type=int, default=180)
    monitor.add_argument("--interval", type=int, default=5)
    monitor.add_argument("--json", action="store_true")
    restore = sub.add_parser("restore", help="立即恢复原始 MAC 和 Wi-Fi 连接")
    restore.add_argument("--json", action="store_true")
    status = sub.add_parser("status", help="查看是否存在待恢复实验")
    status.add_argument("--json", action="store_true")
    recover = sub.add_parser("recover-on-boot", help="供 systemd 开机恢复服务调用")
    recover.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)
    try:
        if args.command in ("start", "run"):
            if args.command == "run" and not 15 <= int(args.timeout) <= 3600:
                raise ExperimentError("检测超时必须在 15 到 3600 秒之间。")
            if args.ssh_connection:
                os.environ["SSH_CONNECTION"] = args.ssh_connection
            iface = args.iface
            if not iface:
                devices = wireless_interfaces()
                connected = []
                for device in devices:
                    try:
                        backend = current_backend(device)
                        connected.append((device, backend))
                    except ExperimentError:
                        continue
                if not connected:
                    raise ExperimentError("未发现已连接的无线接口。请先连接目标 Wi-Fi。")
                iface, _backend = connected[0]
            confirmations = {
                "authorized": args.confirm_authorized or ask_yes_no("我已获得网络管理方许可，并有权操作目标设备。是否确认？"),
                "target_offline": args.confirm_target_offline or ask_yes_no("目标设备已关闭 Wi-Fi，实验期间不会使用该 MAC。是否确认？"),
                "management_safe": args.confirm_management_safe or ask_yes_no("当前操作不依赖正在切换的无线管理连接。是否确认？"),
            }
            with operation_lock():
                result = start_experiment(iface, args.target_mac, args.ssid, confirmations)
            if args.command == "run":
                route_iface = result.get("default_route_iface", "")
                if route_iface and route_iface != iface:
                    print("警告：系统默认外网路由经由 %s，而实验接口是 %s。Portal 浏览器请求可能走错出口，请先核对到 Portal 主机的实际路由。" % (route_iface, iface), file=sys.stderr)
                browser = open_portal_page()
                if not browser["opened"]:
                    print("请在能够通过该树莓派实验 Wi-Fi 出口访问的浏览器中打开：%s" % browser["url"], file=sys.stderr)
                result = monitor_experiment(timeout=args.timeout, verbose=not args.json)
            else:
                result["message"] = "临时 MAC 已生效。请完成 Portal 登录后执行 restore，或执行 monitor 自动检测并恢复。"
        elif args.command == "monitor":
            signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
            signal.signal(signal.SIGINT, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
            result = monitor_experiment(timeout=args.timeout, interval=args.interval, verbose=not args.json)
        elif args.command == "restore":
            with operation_lock():
                result = restore_experiment()
        elif args.command == "recover-on-boot":
            result = recover_on_boot()
        else:
            result = status_experiment()
        if getattr(args, "json", False):
            print(json.dumps(result, ensure_ascii=False))
        else:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except ExperimentError as error:
        print(str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
