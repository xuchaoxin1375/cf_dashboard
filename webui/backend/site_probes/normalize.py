# -*- coding: utf-8 -*-
"""站点主机名规范化与批量文本 / CSV 解析。

纯函数模块：不读写存储，不依赖 FastAPI。规范化失败抛 ValueError，由领域层
转换为面向用户的 400 错误。
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

from .contracts import (
    MAX_BULK_BYTES,
    MAX_BULK_SITES,
    MAX_PROBE_PATH_CHARS,
)

_LABEL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
_PROBE_PATH_RE = re.compile(r"^/[A-Za-z0-9._~!$&'()*+,;=:@%/-]*$")
_HEADER_KEYS = {
    "host",
    "hostname",
    "domain",
    "site",
    "url",
    "域名",
    "主机名",
    "站点",
}
MAX_RAW_DISPLAY = 120


@dataclass
class BulkParseResult:
    """批量导入解析结果：有效主机名保留重复项，无效项按数据序号记录。"""

    hosts: list[str] = field(default_factory=list)
    invalid: list[dict[str, Any]] = field(default_factory=list)


def _validate_host(host: str) -> str:
    text = host.strip().lower().rstrip(".")
    if not text:
        raise ValueError("主机名为空")
    if "%" in text or "*" in text:
        raise ValueError("主机名包含不支持的字符")
    if any(ch.isspace() for ch in text):
        raise ValueError("主机名包含空白字符")
    try:
        text = text.encode("idna").decode("ascii").lower()
    except UnicodeError as exc:
        raise ValueError("主机名编码无效") from exc
    if len(text) > 253:
        raise ValueError("主机名超过 253 个字符")
    labels = text.split(".")
    if len(labels) < 2:
        raise ValueError("请输入完整域名（需包含点号）")
    for label in labels:
        if not label or len(label) > 63 or not _LABEL_RE.match(label):
            raise ValueError("主机名格式错误")
    return text


def normalize_host(raw: str) -> str:
    """把域名、主机名或 http(s) URL 规范化为小写 punycode 主机名。"""
    text = str(raw or "").strip().strip("\"'")
    if not text:
        raise ValueError("主机名为空")
    if any(ch.isspace() for ch in text):
        raise ValueError("主机名包含空白字符")

    try:
        if "://" in text:
            try:
                parts = urlsplit(text)
            except ValueError as exc:
                raise ValueError("主机名格式错误") from exc
            scheme = parts.scheme.lower()
            if scheme not in {"http", "https"}:
                raise ValueError("仅支持 http 或 https 链接")
            if parts.username is not None or parts.password is not None:
                raise ValueError("不支持包含凭据的链接")
            try:
                port = parts.port
            except ValueError as exc:
                raise ValueError("链接端口无效") from exc
            if port not in {None, 80, 443}:
                raise ValueError("不支持非 80/443 端口")
            host = parts.hostname or ""
        else:
            if text.startswith("/"):
                raise ValueError("主机名格式错误")
            try:
                parts = urlsplit("//" + text)
            except ValueError as exc:
                raise ValueError("主机名格式错误") from exc
            if parts.username is not None or parts.password is not None:
                raise ValueError("不支持包含凭据的链接")
            try:
                port = parts.port
            except ValueError as exc:
                raise ValueError("端口无效") from exc
            if port not in {None, 80, 443}:
                raise ValueError("不支持非 80/443 端口")
            host = parts.hostname or ""
    except ValueError:
        raise
    except Exception as exc:  # noqa: BLE001 - urlsplit 对异常输入的兜底
        raise ValueError("主机名格式错误") from exc

    return _validate_host(host)


def normalize_probe_path(raw: str) -> str:
    """规范化单站探测路径覆盖；空字符串表示跟随默认路径。"""
    text = str(raw or "").strip()
    if not text:
        return ""
    if len(text) > MAX_PROBE_PATH_CHARS:
        raise ValueError(f"探测路径最多 {MAX_PROBE_PATH_CHARS} 个字符")
    if not text.startswith("/") or text.startswith("//"):
        raise ValueError("探测路径必须以单个 / 开头")
    if "?" in text or "#" in text or "\\" in text:
        raise ValueError("探测路径不能包含查询串、片段或反斜杠")
    if not _PROBE_PATH_RE.match(text):
        raise ValueError("探测路径包含不支持的字符")
    if any(segment == ".." for segment in text.split("/")):
        raise ValueError("探测路径不能包含 .. 段")
    return text


def _first_non_empty(cells: list[str]) -> str:
    for cell in cells:
        value = cell.strip()
        if value:
            return value
    return ""


def parse_bulk_content(content: str) -> BulkParseResult:
    """解析批量粘贴文本或 CSV；格式与数量超限时抛 ValueError。"""
    text = str(content or "")
    if not text.strip():
        raise ValueError("导入内容为空")
    if len(text.encode("utf-8")) > MAX_BULK_BYTES:
        raise ValueError("导入内容超过 2 MB 限制")

    result = BulkParseResult()
    host_column: int | None = None
    header_checked = False
    entry_index = 0

    try:
        reader = csv.reader(io.StringIO(text))
        for cells in reader:
            if not any(str(cell).strip() for cell in cells):
                continue
            if not header_checked:
                header_checked = True
                lowered = [str(cell).strip().lower() for cell in cells]
                for idx, cell in enumerate(lowered):
                    if cell in _HEADER_KEYS:
                        host_column = idx
                        break
                if host_column is not None:
                    continue
            entry_index += 1
            if entry_index > MAX_BULK_SITES:
                raise ValueError(f"单次最多导入 {MAX_BULK_SITES} 条站点")
            if host_column is not None:
                raw = (
                    str(cells[host_column]).strip()
                    if host_column < len(cells)
                    else ""
                )
            else:
                raw = _first_non_empty([str(cell) for cell in cells])
            try:
                host = normalize_host(raw)
            except ValueError as exc:
                result.invalid.append(
                    {
                        "index": entry_index,
                        "raw": raw[:MAX_RAW_DISPLAY],
                        "reason": str(exc) or "主机名格式错误",
                    }
                )
                continue
            result.hosts.append(host)
    except csv.Error as exc:
        raise ValueError(f"CSV 解析失败：{exc}") from exc

    if entry_index == 0:
        raise ValueError("导入内容为空")
    return result
