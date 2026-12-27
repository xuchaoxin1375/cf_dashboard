# -*- coding: utf-8 -*-
"""本机拨测代理发现：只读枚举代理进程、配置与本地控制 API。

发现结果只作为候选：进程监听端口、mihomo 运行时配置与只读控制 API 的
mixed-port / HTTP 端口先合并去重，再经当前 DoH 解析器验证一次 HTTP 可用性。
不读取或返回控制器 secret、代理凭据与本机配置路径，不保存任何发现结果。
"""

from __future__ import annotations

import http.client
import ipaddress
import json
import os
import re
import socket
import struct
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional, cast
from urllib.parse import urlsplit

from .checker import test_proxy_connectivity
from .contracts import (
    MAX_PROXY_DISCOVERY_CANDIDATES,
    PROBE_PROXY_DISCOVERY_CONCURRENCY,
    PROBE_PROXY_DISCOVERY_TIMEOUT,
    DoHProvider,
)

PROXY_PROCESS_RE = re.compile(
    r"mihomo|clash|verge|flclash|v2ray|xray|sing-?box|singbox|nekoray|hiddify|"
    r"karing|ss-local|shadowsocks|trojan|hysteria|tuic|naive",
    re.I,
)
MIHOMO_CORE_RE = re.compile(r"mihomo|clash", re.I)
MIHOMO_GUI_RE = re.compile(r"clash-verge|mihomo-party|flclash", re.I)
PROCESS_PATH_FLAG_RE = re.compile(
    r"(?:^|\s)(-d|--directory|-home|-f|--config|-ext-ctl|--ext-ctl|"
    r"-secret|--secret)\s+(.+?)(?=\s+-[A-Za-z]|\s+--[A-Za-z]|$)"
)
PROCESS_EQ_FLAG_RE = re.compile(
    r"(?:^|\s)(-d|--directory|-home|-f|--config|-ext-ctl|--ext-ctl|"
    r"-secret|--secret)=(\"[^\"]*\"|'[^']*'|\S+)"
)
MAX_CONFIG_BYTES = 2 * 1024 * 1024
CONTROLLER_TIMEOUT = 1.5
MAX_CONTROLLER_BODY_BYTES = 256 * 1024


@dataclass(frozen=True)
class LocalProxyProcess:
    pid: int
    name: str
    cmdline: str = ""


@dataclass(frozen=True)
class ListeningPort:
    host: str
    port: int


@dataclass(frozen=True)
class RawProxyCandidate:
    url: str
    source: str
    label: str
    port: int
    pid: Optional[int] = None
    group: str = ""
    name: str = ""


def _strip_comment(value: str) -> str:
    quote = ""
    text = str(value or "")
    for index, char in enumerate(text):
        if quote:
            if char == quote:
                quote = ""
            continue
        if char in "'\"":
            quote = char
            continue
        if char == "#" and (index == 0 or text[index - 1].isspace()):
            return text[:index].rstrip()
    return text.strip()


def _unquote(value: str) -> str:
    text = str(value or "").strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "'\"":
        return text[1:-1]
    return text


def _clean_arg(value: str) -> str:
    """清理命令行参数值：去引号并剥离 Windows 长路径前缀。"""
    text = _unquote(str(value or "").strip())
    if text.startswith("\\\\?\\"):
        text = text[4:]
    return text


def _coerce_port(value: Any) -> int:
    if isinstance(value, bool):
        return 0
    try:
        port = int(str(value).strip())
    except (TypeError, ValueError):
        return 0
    return port if 1 <= port <= 65535 else 0


def _coerce_pid(value: Any) -> int:
    if isinstance(value, bool) or value is None:
        return 0
    try:
        pid = int(str(value).strip())
    except (TypeError, ValueError):
        return 0
    return pid if pid > 0 else 0


def _url_for_port(port: Any, host: str = "127.0.0.1") -> str:
    number = _coerce_port(port)
    if not number:
        return ""
    host_part = f"[{host}]" if ":" in host else host
    return f"http://{host_part}:{number}"


def _normalize_listen_host(address: str) -> str:
    text = str(address or "").strip().lower()
    if not text:
        return ""
    if text == "0.0.0.0" or text.startswith("127."):
        return "127.0.0.1"
    if text == "::" or text == "::1":
        return "::1"
    if text.startswith("::ffff:"):
        mapped = text[len("::ffff:") :]
        if mapped.startswith("127."):
            return "127.0.0.1"
    return ""


def parse_mihomo_process_paths(cmdline: str) -> dict[str, Any]:
    """从 mihomo 进程命令行提取 -d/-f、控制口与 secret（secret 不对外输出）。"""
    dirs: list[str] = []
    files: list[str] = []
    controller = ""
    secret = ""
    raw = str(cmdline or "")

    def apply(flag: str, raw_value: str) -> None:
        nonlocal controller, secret
        value = _clean_arg(raw_value)
        if not value:
            return
        if flag in {"-d", "--directory", "-home"}:
            if value not in dirs:
                dirs.append(value)
        elif flag in {"-f", "--config"}:
            if value not in files:
                files.append(value)
        elif flag in {"-ext-ctl", "--ext-ctl"}:
            controller = value
        elif flag in {"-secret", "--secret"}:
            secret = value

    for match in PROCESS_PATH_FLAG_RE.finditer(raw):
        apply(match.group(1).lower(), match.group(2))
    for match in PROCESS_EQ_FLAG_RE.finditer(raw):
        apply(match.group(1).lower(), match.group(2))
    return {
        "dirs": dirs,
        "files": files,
        "controller": controller,
        "secret": secret,
    }


def _set_listener_field(item: dict[str, Any], key: str, raw_value: str) -> None:
    value = _unquote(_strip_comment(raw_value))
    if key == "port":
        item["port"] = _coerce_port(value)
    elif key in {"name", "type", "proxy", "listen"}:
        item[key] = value


def parse_mihomo_listeners(text: str) -> list[dict[str, Any]]:
    """解析顶层 listeners 列表中的 name/type/port/proxy，不展开 YAML 锚点。"""
    listeners: list[dict[str, Any]] = []
    item: Optional[dict[str, Any]] = None
    in_section = False
    for raw in str(text or "").splitlines():
        line = raw.rstrip()
        if not line or line.lstrip().startswith("#"):
            continue
        if re.match(r"^listeners\s*:\s*$", line):
            in_section = True
            continue
        if in_section and re.match(r"^[A-Za-z][\w-]*\s*:", line):
            break
        if not in_section:
            continue
        stripped = line.lstrip()
        if stripped.startswith("-"):
            if item is not None:
                listeners.append(item)
            item = {}
            rest = stripped[1:].strip()
            if rest:
                match = re.match(r"^([A-Za-z0-9_-]+)\s*:\s*(.*)$", rest)
                if match:
                    _set_listener_field(item, match.group(1), match.group(2))
            continue
        if item is None:
            continue
        match = re.match(r"^([A-Za-z0-9_-]+)\s*:\s*(.*)$", stripped)
        if match:
            _set_listener_field(item, match.group(1), match.group(2))
    if item is not None:
        listeners.append(item)
    return listeners


def parse_mihomo_runtime_config(text: str) -> dict[str, Any]:
    """读取 mihomo 运行时配置的端口、控制口与 secret；不做完整 YAML 解析。"""
    keys: dict[str, str] = {}
    for raw in str(text or "").splitlines():
        if not raw or raw.lstrip().startswith("#"):
            continue
        if raw[:1].isspace():
            continue
        match = re.match(r"^([A-Za-z0-9-]+)\s*:\s*(.*)$", raw)
        if not match:
            continue
        key, value = match.group(1), _strip_comment(match.group(2))
        if key in {
            "mixed-port",
            "port",
            "socks-port",
            "external-controller",
            "secret",
        }:
            keys[key] = _unquote(value)
    return {
        "mixed_port": _coerce_port(keys.get("mixed-port")),
        "http_port": _coerce_port(keys.get("port")),
        "socks_port": _coerce_port(keys.get("socks-port")),
        "controller": keys.get("external-controller", ""),
        "secret": keys.get("secret", ""),
        "listeners": parse_mihomo_listeners(text),
    }


def _is_mihomo_core(process_name: str) -> bool:
    name = str(process_name or "")
    if MIHOMO_GUI_RE.search(name):
        return False
    return bool(MIHOMO_CORE_RE.search(name))


def _client_label(process_name: str, config_path: Optional[Path] = None) -> str:
    low = str(process_name or "").lower()
    if "party" in low:
        return "mihomo-party"
    if "flclash" in low:
        return "FlClash"
    if "verge" in low:
        if "mihomo" in low:
            hint = str(config_path or "").replace("\\", "/").lower()
            if "clash-verge" in hint or "io.github.clash-verge-rev" in hint:
                return "Clash Verge"
            return "mihomo"
        return "Clash Verge 客户端"
    if "mihomo" in low:
        return "mihomo"
    if "clash" in low:
        return "Clash"
    return process_name or "mihomo"


def _instance_labels(
    processes: list[LocalProxyProcess],
    config_paths: Optional[dict[int, Optional[Path]]] = None,
) -> dict[int, str]:
    """同名代理客户端运行多个实例时按 PID 顺序追加实例序号，便于分组。"""
    paths = config_paths or {}
    base_by_pid = {
        proc.pid: _client_label(proc.name, paths.get(proc.pid))
        for proc in processes
    }
    counts: dict[str, int] = {}
    for base in base_by_pid.values():
        counts[base] = counts.get(base, 0) + 1
    ordinals: dict[str, int] = {}
    labels: dict[int, str] = {}
    for proc in sorted(processes, key=lambda item: (item.pid, item.name)):
        base = base_by_pid[proc.pid]
        if counts.get(base, 0) > 1:
            ordinals[base] = ordinals.get(base, 0) + 1
            labels[proc.pid] = f"{base} 实例 {ordinals[base]}"
        else:
            labels[proc.pid] = base
    return labels


def _mihomo_config_candidates(
    config: dict[str, Any],
    client: str,
    pid: Optional[int],
) -> list[RawProxyCandidate]:
    candidates: list[RawProxyCandidate] = []
    for key, suffix, display_name in (
        ("mixed_port", "mixed-port", "混合端口 (mixed-port)"),
        ("http_port", "HTTP 端口", "HTTP 端口"),
    ):
        port = _coerce_port(config.get(key))
        url = _url_for_port(port)
        if url:
            candidates.append(
                RawProxyCandidate(
                    url=url,
                    source="mihomo_config",
                    label=f"{client} 配置 · {suffix}",
                    port=port,
                    pid=pid,
                    group=client,
                    name=display_name,
                )
            )
    for listener in config.get("listeners") or []:
        if not isinstance(listener, dict):
            continue
        if str(listener.get("type") or "").lower() not in {"http", "mixed"}:
            continue
        port = _coerce_port(listener.get("port"))
        url = _url_for_port(port)
        if not url:
            continue
        name = str(listener.get("name") or "").strip()
        suffix = f"listener {name}" if name else "listener 端口"
        candidates.append(
            RawProxyCandidate(
                url=url,
                source="mihomo_config",
                label=f"{client} 配置 · {suffix}",
                port=port,
                pid=pid,
                group=client,
                name=name or "监听端口",
            )
        )
    return candidates


def _mihomo_api_candidates(
    runtime: dict[str, Any],
    client: str,
    pid: Optional[int],
) -> list[RawProxyCandidate]:
    candidates: list[RawProxyCandidate] = []
    for key, suffix in (
        ("mixed-port", "mixed-port"),
        ("port", "HTTP 端口"),
    ):
        port = _coerce_port(runtime.get(key))
        url = _url_for_port(port)
        if url:
            candidates.append(
                RawProxyCandidate(
                    url=url,
                    source="mihomo_api",
                    label=f"{client} 运行时 API · {suffix}",
                    port=port,
                    pid=pid,
                    group=client,
                    name=f"运行时 API · {suffix}",
                )
            )
    return candidates


def _loopback_controller(controller: str) -> Optional[tuple[str, int]]:
    text = str(controller or "").strip()
    if not text:
        return None
    low = text.lower()
    if low.startswith(("unix:", "/", "./", "../", "\\", "-")):
        return None
    raw = text
    if "://" not in raw:
        for wildcard, loopback in (
            ("0.0.0.0:", "127.0.0.1:"),
            ("[::]:", "[::1]:"),
            (":::", "[::1]:"),
        ):
            if raw.startswith(wildcard):
                raw = loopback + raw[len(wildcard) :]
                break
        raw = "http://" + raw
    try:
        parsed = urlsplit(raw)
        host = parsed.hostname or ""
        port = parsed.port
    except ValueError:
        return None
    if parsed.scheme not in {"http", "https"}:
        return None
    if parsed.username or parsed.password:
        return None
    if parsed.path not in {"", "/"} or parsed.query or parsed.fragment:
        return None
    if not host or not port or not 1 <= int(port) <= 65535:
        return None
    host = host.lower()
    if host == "0.0.0.0":
        host = "127.0.0.1"
    elif host in {"::", ":::"}:
        host = "::1"
    elif host != "localhost":
        try:
            if not ipaddress.ip_address(host).is_loopback:
                return None
        except ValueError:
            return None
    return host, int(port)


def _controller_port(controller: str) -> int:
    parsed = _loopback_controller(controller)
    return parsed[1] if parsed else 0


def fetch_mihomo_runtime_ports(
    controller: str, secret: str, timeout: float = CONTROLLER_TIMEOUT
) -> Optional[dict[str, Any]]:
    """只读请求回环控制 API 的 /configs，返回运行时端口字典；失败返回 None。"""
    parsed = _loopback_controller(controller)
    if parsed is None:
        return None
    host, port = parsed
    use_tls = str(controller or "").strip().lower().startswith("https://")
    connection: http.client.HTTPConnection
    if use_tls:
        connection = http.client.HTTPSConnection(host, port, timeout=timeout)
    else:
        connection = http.client.HTTPConnection(host, port, timeout=timeout)
    headers = {
        "Accept": "application/json",
        "User-Agent": "cf-dashboard-probe-discovery",
    }
    if secret:
        headers["Authorization"] = f"Bearer {secret}"
    try:
        connection.request("GET", "/configs", headers=headers)
        response = connection.getresponse()
        if response.status != 200:
            return None
        raw = response.read(MAX_CONTROLLER_BODY_BYTES)
        data = json.loads(raw.decode("utf-8"))
        return data if isinstance(data, dict) else None
    except (
        OSError,
        http.client.HTTPException,
        UnicodeDecodeError,
        json.JSONDecodeError,
        ValueError,
    ):
        return None
    finally:
        connection.close()


def _find_mihomo_config_path(
    proc: LocalProxyProcess, paths: Optional[dict[str, Any]] = None
) -> Optional[Path]:
    if not _is_mihomo_core(proc.name):
        return None
    parsed = paths if paths is not None else parse_mihomo_process_paths(proc.cmdline)
    dirs: list[Path] = []
    for raw in parsed["dirs"]:
        try:
            base = Path(str(raw)).expanduser()
        except (OSError, ValueError):
            continue
        dirs.append(base)
    for raw in parsed["files"]:
        try:
            raw_path = Path(str(raw)).expanduser()
        except (OSError, ValueError):
            continue
        candidates = [raw_path] if raw_path.is_absolute() else [
            *(base / raw_path for base in dirs),
            raw_path,
        ]
        for candidate in candidates:
            try:
                if candidate.is_file():
                    return candidate
            except OSError:
                continue
    for base in dirs:
        try:
            if not base.is_dir():
                continue
        except OSError:
            continue
        for name in ("clash-verge.yaml", "config.yaml", "config.yml"):
            candidate = base / name
            try:
                if candidate.is_file():
                    return candidate
            except OSError:
                continue
    return None


def _read_text_limited(path: Path) -> Optional[str]:
    try:
        if path.stat().st_size > MAX_CONFIG_BYTES:
            return None
        return path.read_text(encoding="utf-8", errors="replace")[:MAX_CONFIG_BYTES]
    except OSError:
        return None


def _parse_proc_net_tcp(text: str, ipv6: bool) -> dict[int, ListeningPort]:
    result: dict[int, ListeningPort] = {}
    for line in str(text or "").splitlines()[1:]:
        parts = line.split()
        if len(parts) < 10 or parts[3] != "0A":
            continue
        try:
            address_hex, port_hex = parts[1].split(":")
            port = int(port_hex, 16)
            inode = int(parts[9])
        except ValueError:
            continue
        if not _coerce_port(port):
            continue
        if ipv6:
            try:
                raw = bytes.fromhex(address_hex)
                if len(raw) != 16:
                    continue
                addr_bytes = b"".join(
                    raw[index : index + 4][::-1] for index in range(0, 16, 4)
                )
                address = socket.inet_ntop(socket.AF_INET6, addr_bytes)
            except (ValueError, OSError):
                continue
            if address in {"::", "::1"}:
                result[inode] = ListeningPort(host="::1", port=port)
                continue
            try:
                ip = ipaddress.ip_address(address)
            except ValueError:
                continue
            if (
                isinstance(ip, ipaddress.IPv6Address)
                and ip.ipv4_mapped is not None
                and ip.ipv4_mapped.is_loopback
            ):
                result[inode] = ListeningPort(host="127.0.0.1", port=port)
            continue
        try:
            address = socket.inet_ntoa(struct.pack("<I", int(address_hex, 16)))
        except (ValueError, OSError, struct.error):
            continue
        if address.startswith("127.") or address == "0.0.0.0":
            result[inode] = ListeningPort(host="127.0.0.1", port=port)
    return result


def _parse_windows_listening_table(
    raw: bytes, ipv6: bool = False
) -> list[tuple[int, int, str]]:
    """解析 GetExtendedTcpTable 返回的 OWNER_PID_LISTENER 表：PID、端口、监听地址。"""
    if len(raw) < 4:
        raise ValueError("监听端口表为空")
    count = struct.unpack_from("<I", raw, 0)[0]
    row_format = "<16sII16sIIII" if ipv6 else "<6I"
    row_size = struct.calcsize(row_format)
    if len(raw) < 4 + count * row_size:
        raise ValueError("监听端口表长度不足")
    rows: list[tuple[int, int, str]] = []
    for index in range(count):
        offset = 4 + index * row_size
        if ipv6:
            (
                local_addr,
                _local_scope,
                local_port,
                _remote_addr,
                _remote_scope,
                _remote_port,
                _state,
                pid,
            ) = struct.unpack_from(row_format, raw, offset)
            address = socket.inet_ntop(socket.AF_INET6, local_addr)
        else:
            _state, local_addr, local_port, _remote_addr, _remote_port, pid = (
                struct.unpack_from(row_format, raw, offset)
            )
            address = socket.inet_ntoa(struct.pack("<I", local_addr))
        rows.append((int(pid), socket.ntohs(local_port & 0xFFFF), address))
    return rows


def _collect_windows_processes_native() -> tuple[
    list[LocalProxyProcess], dict[int, list[ListeningPort]]
]:
    """原生 Win32 枚举代理进程、命令行与监听端口，避免 PowerShell/WMI 启动开销。"""
    import ctypes
    from ctypes import wintypes

    process_query_limited_information = 0x1000
    process_command_line_information = 60
    th32cs_snapprocess = 0x00000002
    tcp_table_owner_pid_listener = 3
    af_inet = 2
    af_inet6 = 23
    error_insufficient_buffer = 122
    invalid_handle_value = ctypes.c_void_p(-1).value

    class ProcessEntry32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", wintypes.LONG),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * 260),
        ]

    class UnicodeString(ctypes.Structure):
        _fields_ = [
            ("Length", wintypes.USHORT),
            ("MaximumLength", wintypes.USHORT),
            ("Buffer", wintypes.LPWSTR),
        ]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    ntdll = ctypes.WinDLL("ntdll")
    iphlpapi = ctypes.WinDLL("iphlpapi")

    kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.Process32FirstW.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(ProcessEntry32W),
    ]
    kernel32.Process32FirstW.restype = wintypes.BOOL
    kernel32.Process32NextW.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(ProcessEntry32W),
    ]
    kernel32.Process32NextW.restype = wintypes.BOOL
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    ntdll.NtQueryInformationProcess.argtypes = [
        wintypes.HANDLE,
        wintypes.ULONG,
        wintypes.LPVOID,
        wintypes.ULONG,
        ctypes.POINTER(wintypes.ULONG),
    ]
    ntdll.NtQueryInformationProcess.restype = wintypes.LONG

    def read_command_line(pid: int) -> str:
        handle = kernel32.OpenProcess(
            process_query_limited_information, False, pid
        )
        if not handle:
            return ""
        try:
            needed = wintypes.ULONG(0)
            ntdll.NtQueryInformationProcess(
                handle,
                process_command_line_information,
                None,
                0,
                ctypes.byref(needed),
            )
            if needed.value <= 0:
                return ""
            buffer = ctypes.create_string_buffer(needed.value)
            status = ntdll.NtQueryInformationProcess(
                handle,
                process_command_line_information,
                buffer,
                len(buffer),
                ctypes.byref(needed),
            )
            if status != 0:
                return ""
            value = UnicodeString.from_buffer(buffer)
            if not value.Buffer or value.Length <= 0:
                return ""
            return ctypes.wstring_at(value.Buffer, value.Length // 2)
        finally:
            kernel32.CloseHandle(handle)

    snapshot = kernel32.CreateToolhelp32Snapshot(th32cs_snapprocess, 0)
    if not snapshot or snapshot == invalid_handle_value:
        raise OSError("无法枚举 Windows 进程")
    processes: list[LocalProxyProcess] = []
    try:
        entry = ProcessEntry32W()
        entry.dwSize = ctypes.sizeof(ProcessEntry32W)
        has_entry = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
        if not has_entry:
            raise OSError("无法读取 Windows 进程列表")
        while has_entry:
            name = str(entry.szExeFile)
            pid = int(entry.th32ProcessID)
            if pid and PROXY_PROCESS_RE.search(name):
                processes.append(
                    LocalProxyProcess(
                        pid=pid, name=name, cmdline=read_command_line(pid)
                    )
                )
            has_entry = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snapshot)

    get_table = iphlpapi.GetExtendedTcpTable
    get_table.argtypes = [
        wintypes.LPVOID,
        ctypes.POINTER(wintypes.DWORD),
        wintypes.BOOL,
        wintypes.ULONG,
        wintypes.ULONG,
        wintypes.ULONG,
    ]
    get_table.restype = wintypes.DWORD

    def read_table(af: int, ipv6: bool) -> list[tuple[int, int, str]]:
        size = wintypes.DWORD(0)
        result = get_table(
            None,
            ctypes.byref(size),
            False,
            af,
            tcp_table_owner_pid_listener,
            0,
        )
        if result not in (0, error_insufficient_buffer) or size.value < 4:
            raise OSError(f"无法读取 Windows 监听端口表 ({result})")
        buffer = ctypes.create_string_buffer(size.value)
        result = get_table(
            buffer,
            ctypes.byref(size),
            False,
            af,
            tcp_table_owner_pid_listener,
            0,
        )
        if result != 0:
            raise OSError(f"无法读取 Windows 监听端口表 ({result})")
        return _parse_windows_listening_table(buffer.raw[: size.value], ipv6)

    listener_rows = read_table(af_inet, False)
    try:
        listener_rows.extend(read_table(af_inet6, True))
    except OSError:
        pass

    proxy_pids = {proc.pid for proc in processes}
    ports: dict[int, list[ListeningPort]] = {}
    for pid, port, address in listener_rows:
        if pid not in proxy_pids:
            continue
        host = _normalize_listen_host(address)
        if host and port:
            ports.setdefault(pid, []).append(ListeningPort(host=host, port=port))
    return processes, ports


def _collect_windows_processes_powershell() -> tuple[
    list[LocalProxyProcess], dict[int, list[ListeningPort]]
]:
    pattern = (
        "mihomo|clash|verge|flclash|v2ray|xray|sing-box|singbox|nekoray|hiddify|"
        "karing|ss-local|shadowsocks|trojan|hysteria|tuic|naive"
    )
    filter_terms = " OR ".join(
        f"Name LIKE '%{hint}%'"
        for hint in (
            "mihomo",
            "clash",
            "verge",
            "flclash",
            "v2ray",
            "xray",
            "sing",
            "nekoray",
            "hiddify",
            "karing",
            "ss-local",
            "shadowsocks",
            "trojan",
            "hysteria",
            "tuic",
            "naive",
        )
    )
    script = (
        "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;"
        "$ErrorActionPreference='SilentlyContinue';"
        f"$procs=@(Get-CimInstance Win32_Process -Filter \"{filter_terms}\" | Where-Object {{ $_.Name -match '{pattern}' }} | Select-Object ProcessId,Name,CommandLine);"
        "$data=@{processes=$procs;ports=@()};"
        "if ($procs.Count -gt 0) {"
        "$pids=@($procs | ForEach-Object { [int]$_.ProcessId });"
        "$data.ports=@(Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { $pids -contains [int]$_.OwningProcess } | Select-Object LocalAddress,LocalPort,OwningProcess);"
        "}"
        "$data | ConvertTo-Json -Depth 5 -Compress"
    )
    command = [
        "powershell.exe",
        "-NoProfile",
        "-NonInteractive",
        "-ExecutionPolicy",
        "Bypass",
        "-Command",
        script,
    ]
    try:
        proc = subprocess.run(
            command,
            capture_output=True,
            timeout=8,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        return [], {}
    raw = proc.stdout.decode("utf-8", errors="replace").strip()
    if not raw:
        return [], {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return [], {}
    if not isinstance(data, dict):
        return [], {}

    def rows(value: Any) -> list[dict[str, Any]]:
        if isinstance(value, list):
            return [item for item in value if isinstance(item, dict)]
        if isinstance(value, dict):
            return [value]
        return []

    processes: list[LocalProxyProcess] = []
    for row in rows(data.get("processes")):
        name = str(row.get("Name") or "")
        if not PROXY_PROCESS_RE.search(name):
            continue
        pid = _coerce_pid(row.get("ProcessId"))
        if not pid:
            continue
        processes.append(
            LocalProxyProcess(
                pid=pid,
                name=name,
                cmdline=str(row.get("CommandLine") or ""),
            )
        )
    ports: dict[int, list[ListeningPort]] = {}
    for row in rows(data.get("ports")):
        pid = _coerce_pid(row.get("OwningProcess"))
        port = _coerce_port(row.get("LocalPort"))
        host = _normalize_listen_host(str(row.get("LocalAddress") or ""))
        if pid and host and port:
            ports.setdefault(pid, []).append(ListeningPort(host=host, port=port))
    return processes, ports


def _collect_windows_processes() -> tuple[
    list[LocalProxyProcess], dict[int, list[ListeningPort]]
]:
    try:
        return _collect_windows_processes_native()
    except (AttributeError, ImportError, OSError, ValueError):
        return _collect_windows_processes_powershell()


def _collect_linux_processes() -> tuple[
    list[LocalProxyProcess], dict[int, list[ListeningPort]]
]:
    proc_root = Path("/proc")
    if not proc_root.is_dir():
        return [], {}
    inode_ports: dict[int, ListeningPort] = {}
    for name, ipv6 in (("tcp", False), ("tcp6", True)):
        try:
            text = (proc_root / "net" / name).read_text(
                encoding="utf-8", errors="replace"
            )
        except OSError:
            continue
        inode_ports.update(_parse_proc_net_tcp(text, ipv6))
    processes: list[LocalProxyProcess] = []
    ports: dict[int, list[ListeningPort]] = {}
    for entry in proc_root.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            comm = (entry / "comm").read_text(
                encoding="utf-8", errors="replace"
            ).strip()
            raw_args = (entry / "cmdline").read_bytes()
            args = [
                chunk.decode("utf-8", "replace")
                for chunk in raw_args.split(b"\0")
                if chunk
            ]
        except OSError:
            continue
        exe_name = os.path.basename(args[0]) if args else ""
        name = comm or exe_name
        if not PROXY_PROCESS_RE.search(name) and not PROXY_PROCESS_RE.search(
            exe_name
        ):
            continue
        try:
            pid = int(entry.name)
        except ValueError:
            continue
        processes.append(
            LocalProxyProcess(pid=pid, name=name, cmdline=" ".join(args))
        )
        found: list[ListeningPort] = []
        try:
            for fd in (entry / "fd").iterdir():
                try:
                    link = os.readlink(fd)
                except OSError:
                    continue
                if not link.startswith("socket:["):
                    continue
                try:
                    inode = int(link[8:-1])
                except ValueError:
                    continue
                if inode in inode_ports:
                    found.append(inode_ports[inode])
        except OSError:
            pass
        if found:
            ports[pid] = found
    return processes, ports


def _dedupe_listening(ports: list[ListeningPort]) -> list[ListeningPort]:
    by_port: dict[int, ListeningPort] = {}
    for item in ports:
        existing = by_port.get(item.port)
        if existing is None or item.host == "127.0.0.1":
            by_port[item.port] = item
    return sorted(by_port.values(), key=lambda item: item.port)


def collect_local_processes() -> tuple[
    list[LocalProxyProcess], dict[int, list[ListeningPort]]
]:
    if os.name == "nt":
        processes, ports = _collect_windows_processes()
    elif Path("/proc").is_dir():
        processes, ports = _collect_linux_processes()
    else:
        return [], {}
    return processes, {
        pid: _dedupe_listening(items) for pid, items in ports.items()
    }


def merge_proxy_candidates(items: list[RawProxyCandidate]) -> list[RawProxyCandidate]:
    """按来源优先级去重并限制候选数：运行时 API > 配置 > 进程监听端口。"""
    priority = {"mihomo_api": 0, "mihomo_config": 1, "process": 2}
    ordered = sorted(items, key=lambda item: priority.get(item.source, 9))
    seen: set[str] = set()
    merged: list[RawProxyCandidate] = []
    for item in ordered:
        if item.url in seen:
            continue
        seen.add(item.url)
        merged.append(item)
        if len(merged) >= MAX_PROXY_DISCOVERY_CANDIDATES:
            break
    return merged


def discover_local_candidates(
    *,
    process_provider: Optional[
        Callable[[], tuple[list[LocalProxyProcess], dict[int, list[ListeningPort]]]]
    ] = None,
    config_reader: Optional[Callable[[Path], Optional[str]]] = None,
    controller_fetcher: Optional[
        Callable[[str, str], Optional[dict[str, Any]]]
    ] = None,
) -> list[RawProxyCandidate]:
    """只读枚举本机代理候选：mihomo 配置/API 与代理进程监听端口。"""
    processes, ports_by_pid = (process_provider or collect_local_processes)()
    read_config = config_reader or _read_text_limited
    fetch_runtime = controller_fetcher or fetch_mihomo_runtime_ports
    parsed_paths = {
        proc.pid: parse_mihomo_process_paths(proc.cmdline) for proc in processes
    }
    config_paths = {
        proc.pid: _find_mihomo_config_path(proc, parsed_paths.get(proc.pid))
        for proc in processes
    }
    active_processes = [
        proc
        for proc in processes
        if config_paths.get(proc.pid) is not None
        or bool(ports_by_pid.get(proc.pid))
    ]
    instance_labels = _instance_labels(active_processes, config_paths)
    ordered_processes = sorted(
        active_processes, key=lambda item: (item.pid, item.name)
    )
    raw: list[RawProxyCandidate] = []
    controller_ports: set[int] = set()

    for proc in ordered_processes:
        paths = parsed_paths.get(proc.pid) or parse_mihomo_process_paths(proc.cmdline)
        config: Optional[dict[str, Any]] = None
        config_path = config_paths.get(proc.pid)
        if config_path is not None:
            text = read_config(config_path)
            if text:
                config = parse_mihomo_runtime_config(text)
                client = instance_labels.get(proc.pid, _client_label(proc.name, config_path))
                raw.extend(_mihomo_config_candidates(config, client, proc.pid))
        config_controller = str((config or {}).get("controller") or "")
        path_controller = str(paths.get("controller") or "")
        for candidate_controller in (config_controller, path_controller):
            port = _controller_port(candidate_controller)
            if port:
                controller_ports.add(port)
        controller = path_controller or config_controller
        secret = str(paths.get("secret") or (config or {}).get("secret") or "")
        if controller:
            runtime = fetch_runtime(controller, secret)
            if isinstance(runtime, dict):
                client = instance_labels.get(
                    proc.pid, _client_label(proc.name, config_paths.get(proc.pid))
                )
                raw.extend(_mihomo_api_candidates(runtime, client, proc.pid))

    for proc in ordered_processes:
        instance = instance_labels.get(
            proc.pid, _client_label(proc.name, config_paths.get(proc.pid))
        )
        pairs = ports_by_pid.get(proc.pid) or []
        for pair in pairs:
            if pair.port in controller_ports:
                continue
            url = _url_for_port(pair.port, pair.host)
            if not url:
                continue
            raw.append(
                RawProxyCandidate(
                    url=url,
                    source="process",
                    label=f"{instance} · 本机监听端口",
                    port=pair.port,
                    pid=proc.pid,
                    group=instance,
                    name="本机监听端口",
                )
            )

    return merge_proxy_candidates(raw)


def discover_proxy_entries(
    doh_provider: str,
    *,
    candidate_provider: Optional[Callable[[], list[RawProxyCandidate]]] = None,
    tester: Optional[Callable[[str, DoHProvider], tuple[bool, int, str]]] = None,
    verify: bool = False,
    timeout: tuple[float, float] = PROBE_PROXY_DISCOVERY_TIMEOUT,
    concurrency: int = PROBE_PROXY_DISCOVERY_CONCURRENCY,
) -> dict[str, Any]:
    """发现本机 HTTP 代理候选；默认按可用返回，verify=True 时再经 DoH 验证。"""
    started = time.monotonic()
    provider = cast(DoHProvider, doh_provider)
    candidates = merge_proxy_candidates(
        (candidate_provider or discover_local_candidates)()
    )
    usable: list[tuple[RawProxyCandidate, int]] = []

    def run_test(url: str, current_provider: DoHProvider) -> tuple[bool, int, str]:
        func = tester or (
            lambda proxy_url, item_provider: test_proxy_connectivity(
                proxy_url, item_provider, timeout=timeout
            )
        )
        return func(url, current_provider)

    if verify and candidates:
        workers = max(1, min(int(concurrency), len(candidates)))
        with ThreadPoolExecutor(
            max_workers=workers, thread_name_prefix="site-probe-proxy-discover"
        ) as executor:
            futures = [
                (candidate, executor.submit(run_test, candidate.url, provider))
                for candidate in candidates
            ]
            for candidate, future in futures:
                try:
                    ok, elapsed_ms, _error = future.result()
                except Exception:  # noqa: BLE001 - 单个候选探测异常不影响其他候选
                    ok, elapsed_ms = False, 0
                if ok:
                    usable.append((candidate, max(0, int(elapsed_ms))))
        returned = usable
        skipped = len(candidates) - len(usable)
    else:
        returned = [(candidate, 0) for candidate in candidates]
        skipped = 0

    return {
        "candidates": [
            {
                "url": candidate.url,
                "source": candidate.source,
                "label": candidate.label,
                "group": candidate.group,
                "name": candidate.name or candidate.label,
                "elapsed_ms": elapsed_ms,
            }
            for candidate, elapsed_ms in returned
        ],
        "discovered": len(candidates),
        "skipped": skipped,
        "verified": verify,
        "elapsed_ms": max(0, int((time.monotonic() - started) * 1000)),
        "checked_at": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
    }
