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
PROCESS_PATH_FLAG_RE = re.compile(
    r"(?:^|\s)(-d|--directory|-home|-f|--config|-ext-ctl|--ext-ctl|"
    r"-secret|--secret)\s+(.+?)(?=\s+-[A-Za-z]|\s+--[A-Za-z]|$)"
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
    text = str(address or "").strip()
    if not text:
        return ""
    if text == "0.0.0.0" or text.startswith("127."):
        return "127.0.0.1"
    if text == "::" or text == "::1":
        return "::1"
    return ""


def parse_mihomo_process_paths(cmdline: str) -> dict[str, Any]:
    """从 mihomo 进程命令行提取 -d/-f、控制口与 secret（secret 不对外输出）。"""
    dirs: list[str] = []
    files: list[str] = []
    controller = ""
    secret = ""
    for match in PROCESS_PATH_FLAG_RE.finditer(str(cmdline or "")):
        flag = match.group(1).lower()
        value = _unquote(match.group(2).strip())
        if not value:
            continue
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


def _client_label(process_name: str) -> str:
    low = str(process_name or "").lower()
    if "verge" in low:
        return "Clash Verge"
    if "party" in low:
        return "mihomo-party"
    if "flclash" in low:
        return "FlClash"
    if "mihomo" in low:
        return "mihomo"
    if "clash" in low:
        return "Clash"
    return process_name or "mihomo"


def _mihomo_config_candidates(
    config: dict[str, Any],
    client: str,
    pid: Optional[int],
) -> list[RawProxyCandidate]:
    candidates: list[RawProxyCandidate] = []
    for key, suffix in (
        ("mixed_port", "mixed-port"),
        ("http_port", "HTTP 端口"),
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
                )
            )
    return candidates


def _loopback_controller(controller: str) -> Optional[tuple[str, int]]:
    text = str(controller or "").strip()
    if not text:
        return None
    if text.lower().startswith(("unix:", "/", ".")) or "/" in text:
        return None
    if not text.lower().startswith(("http://", "https://")):
        text = "http://" + text
    try:
        parsed = urlsplit(text)
        host = parsed.hostname or ""
        port = parsed.port
    except ValueError:
        return None
    if not host or not port:
        return None
    if host.lower() != "localhost":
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


def _find_mihomo_config_path(proc: LocalProxyProcess) -> Optional[Path]:
    if not MIHOMO_CORE_RE.search(proc.name or ""):
        return None
    paths = parse_mihomo_process_paths(proc.cmdline)
    for raw in paths["files"]:
        candidate = Path(str(raw)).expanduser()
        if candidate.is_file():
            return candidate
    for raw in paths["dirs"]:
        base = Path(str(raw)).expanduser()
        if not base.is_dir():
            continue
        for name in ("clash-verge.yaml", "config.yaml", "config.yml"):
            candidate = base / name
            if candidate.is_file():
                return candidate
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
            result[inode] = ListeningPort(host="::1", port=port)
            continue
        try:
            address = socket.inet_ntoa(struct.pack("<I", int(address_hex, 16)))
        except (ValueError, OSError, struct.error):
            continue
        if address.startswith("127.") or address == "0.0.0.0":
            result[inode] = ListeningPort(host="127.0.0.1", port=port)
    return result


def _collect_windows_processes() -> tuple[
    list[LocalProxyProcess], dict[int, list[ListeningPort]]
]:
    pattern = (
        "mihomo|clash|verge|flclash|v2ray|xray|sing-box|singbox|nekoray|hiddify|"
        "karing|ss-local|shadowsocks|trojan|hysteria|tuic|naive"
    )
    script = (
        "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;"
        "$ErrorActionPreference='SilentlyContinue';"
        f"$procs=@(Get-CimInstance Win32_Process | Where-Object {{ $_.Name -match '{pattern}' }} | Select-Object ProcessId,Name,CommandLine);"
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
    raw: list[RawProxyCandidate] = []
    controller_ports: set[int] = set()

    for proc in processes:
        config_path = _find_mihomo_config_path(proc)
        if config_path is None:
            continue
        text = read_config(config_path)
        if not text:
            continue
        config = parse_mihomo_runtime_config(text)
        paths = parse_mihomo_process_paths(proc.cmdline)
        client = _client_label(proc.name)
        raw.extend(_mihomo_config_candidates(config, client, proc.pid))

        for candidate_controller in (
            str(config["controller"] or ""),
            str(paths["controller"] or ""),
        ):
            port = _controller_port(candidate_controller)
            if port:
                controller_ports.add(port)
        controller = str(paths["controller"] or config["controller"] or "")
        secret = str(paths["secret"] or config["secret"] or "")
        if controller:
            runtime = fetch_runtime(controller, secret)
            if isinstance(runtime, dict):
                raw.extend(_mihomo_api_candidates(runtime, client, proc.pid))

    for proc in processes:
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
                    label=f"{proc.name} · 本机监听端口",
                    port=pair.port,
                    pid=proc.pid,
                )
            )

    return merge_proxy_candidates(raw)


def discover_proxy_entries(
    doh_provider: str,
    *,
    candidate_provider: Optional[Callable[[], list[RawProxyCandidate]]] = None,
    tester: Optional[Callable[[str, DoHProvider], tuple[bool, int, str]]] = None,
    timeout: tuple[float, float] = PROBE_PROXY_DISCOVERY_TIMEOUT,
    concurrency: int = PROBE_PROXY_DISCOVERY_CONCURRENCY,
) -> dict[str, Any]:
    """发现本机 HTTP 代理候选，并用 DoH 验证可用性；不保存、不回显凭据。"""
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

    if candidates:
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

    return {
        "candidates": [
            {
                "url": candidate.url,
                "source": candidate.source,
                "label": candidate.label,
                "elapsed_ms": elapsed_ms,
            }
            for candidate, elapsed_ms in usable
        ],
        "discovered": len(candidates),
        "skipped": len(candidates) - len(usable),
        "elapsed_ms": max(0, int((time.monotonic() - started) * 1000)),
    }
