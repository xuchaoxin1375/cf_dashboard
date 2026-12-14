# -*- coding: utf-8 -*-
"""WebUI 访问口令文件：PBKDF2 哈希、原子写入与用户配置目录。

口令只以 PBKDF2-HMAC-SHA256 哈希保存，不写明文、日志或进程命令行。
文件默认位于当前用户的本地配置目录，仓库内不保存任何真实口令。
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import hmac
import json
import os
import secrets
import tempfile
from dataclasses import dataclass

AUTH_FILE_VERSION = 1
ALGORITHM = "pbkdf2_sha256"
ITERATIONS = 600_000
SALT_BYTES = 16
DIGEST_BYTES = 32
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128


class AuthFileError(RuntimeError):
    """口令文件不存在、内容损坏或无法读写。"""


@dataclass(frozen=True)
class PasswordRecord:
    """一条可校验的口令记录；只保存盐和摘要。"""

    salt: bytes
    digest: bytes
    iterations: int = ITERATIONS

    def verify(self, password: str) -> bool:
        value = password.strip()
        if not value:
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256",
            value.encode("utf-8"),
            self.salt,
            self.iterations,
        )
        return hmac.compare_digest(digest, self.digest)


def default_auth_file() -> str:
    """返回当前用户的口令文件路径；不创建目录或文件。"""
    override = os.getenv("CF_WEB_AUTH_FILE", "").strip()
    if override:
        return override
    if os.name == "nt":
        base = os.getenv("LOCALAPPDATA") or os.path.join(
            os.path.expanduser("~"), "AppData", "Local"
        )
    else:
        base = os.getenv("XDG_CONFIG_HOME") or os.path.join(
            os.path.expanduser("~"), ".config"
        )
    return os.path.join(base, "cf_dashboard", "auth.json")


def validate_password(password: str, *, allow_empty: bool = False) -> str | None:
    """返回中文错误信息；None 表示通过。首尾空格按规范忽略。"""
    value = password.strip()
    if not value:
        return None if allow_empty else "口令不能为空"
    if len(value) < MIN_PASSWORD_LENGTH:
        return f"口令至少 {MIN_PASSWORD_LENGTH} 个字符"
    if len(value) > MAX_PASSWORD_LENGTH:
        return f"口令不能超过 {MAX_PASSWORD_LENGTH} 个字符"
    return None


def _encode(value: bytes) -> str:
    return base64.b64encode(value).decode("ascii")


def _decode(value: object, field: str, expected_len: int) -> bytes:
    if not isinstance(value, str) or not value:
        raise AuthFileError(f"口令文件缺少 {field}")
    try:
        raw = base64.b64decode(value, validate=True)
    except (ValueError, TypeError) as exc:
        raise AuthFileError(f"口令文件 {field} 编码无效") from exc
    if len(raw) != expected_len:
        raise AuthFileError(f"口令文件 {field} 长度无效")
    return raw


def load_record(path: str) -> PasswordRecord | None:
    """读取口令文件；不存在返回 None，损坏则抛出 AuthFileError。"""
    if not path or not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AuthFileError(f"无法读取口令文件：{exc}") from exc
    if not isinstance(data, dict):
        raise AuthFileError("口令文件格式无效")
    if data.get("version") != AUTH_FILE_VERSION:
        raise AuthFileError("口令文件版本不受支持")
    if data.get("algorithm") != ALGORITHM:
        raise AuthFileError("口令文件算法不受支持")
    iterations = data.get("iterations")
    if (
        not isinstance(iterations, int)
        or iterations < 100_000
        or iterations > 2_000_000
    ):
        raise AuthFileError("口令文件迭代次数无效")
    salt = _decode(data.get("salt"), "salt", SALT_BYTES)
    digest = _decode(data.get("hash"), "hash", DIGEST_BYTES)
    return PasswordRecord(salt=salt, digest=digest, iterations=iterations)


def save_record(path: str, password: str) -> PasswordRecord:
    """原子写入口令文件；失败时保留原文件。"""
    error = validate_password(password)
    if error:
        raise ValueError(error)
    value = password.strip()
    salt = secrets.token_bytes(SALT_BYTES)
    digest = hashlib.pbkdf2_hmac(
        "sha256", value.encode("utf-8"), salt, ITERATIONS
    )
    record = PasswordRecord(salt=salt, digest=digest, iterations=ITERATIONS)
    payload = {
        "version": AUTH_FILE_VERSION,
        "algorithm": ALGORITHM,
        "iterations": ITERATIONS,
        "salt": _encode(salt),
        "hash": _encode(digest),
        "updated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }

    directory = os.path.dirname(os.path.abspath(path)) or "."
    try:
        os.makedirs(directory, exist_ok=True)
    except OSError as exc:
        raise AuthFileError(f"无法创建口令目录：{exc}") from exc

    tmp_path = ""
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=directory,
            prefix=".cf-auth-",
            suffix=".tmp",
            delete=False,
        ) as handle:
            tmp_path = handle.name
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.chmod(tmp_path, 0o600)
        except OSError:
            pass
        os.replace(tmp_path, path)
        tmp_path = ""
    except OSError as exc:
        raise AuthFileError(f"无法写入口令文件：{exc}") from exc
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
    return record
