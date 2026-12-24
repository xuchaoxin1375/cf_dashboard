# -*- coding: utf-8 -*-
"""只读核验运行中的 WebUI 接口与 SPA 是否与当前代码一致。

供 tools/verify.ps1 的 live-service 步骤调用：不访问 Cloudflare，不修改服务状态。
退出码：0 一致；1 运行实例不可达、接口集合不一致或首页异常；2 参数错误。
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HTTP_METHODS = {"get", "post", "put", "patch", "delete", "head", "options"}


def route_keys(spec: dict) -> set[tuple[str, str]]:
    """提取 OpenAPI 中 /api/v1 的 (METHOD, path) 集合（忽略 SPA 回退路由）。"""
    keys: set[tuple[str, str]] = set()
    paths = spec.get("paths")
    if not isinstance(paths, dict):
        return keys
    for path, methods in paths.items():
        if (
            not isinstance(path, str)
            or not path.startswith("/api/v1/")
            or not isinstance(methods, dict)
        ):
            continue
        for method, operation in methods.items():
            if method.lower() in HTTP_METHODS and isinstance(operation, dict):
                keys.add((method.upper(), path))
    return keys


def format_routes(routes: set[tuple[str, str]]) -> str:
    return ", ".join(f"{method} {path}" for method, path in sorted(routes))


def fetch_text(url: str, timeout: float) -> str:
    request = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        status = getattr(response, "status", 200)
        if status != 200:
            raise urllib.error.HTTPError(
                url, status, f"HTTP {status}", response.headers, None
            )
        return response.read().decode("utf-8", errors="replace")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="只读比较运行中 WebUI 的 OpenAPI 路由与当前代码，并检查首页 SPA。"
    )
    parser.add_argument("--host", default="127.0.0.1", help="运行实例主机，默认 127.0.0.1")
    parser.add_argument("--port", type=int, default=8600, help="运行实例端口，默认 8600")
    parser.add_argument(
        "--timeout", type=float, default=5.0, help="单次 HTTP 超时秒数，默认 5"
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.port < 1 or args.port > 65535:
        parser.error("端口必须在 1~65535 之间")
    if args.timeout <= 0:
        parser.error("超时秒数必须大于 0")

    base_url = f"http://{args.host}:{args.port}"
    try:
        live_spec = json.loads(
            fetch_text(f"{base_url}/openapi.json", args.timeout)
        )
        html = fetch_text(f"{base_url}/", args.timeout)
    except (urllib.error.HTTPError, urllib.error.URLError, OSError, ValueError) as exc:
        print(f"运行实例探测失败: {exc}", file=sys.stderr)
        return 1

    if not isinstance(live_spec, dict):
        print("运行实例 OpenAPI 结构无效", file=sys.stderr)
        return 1
    if 'id="root"' not in html and "id='root'" not in html:
        print("运行实例首页缺少 SPA 根节点", file=sys.stderr)
        return 1

    sys.path.insert(0, str(ROOT))
    from webui.backend.app import create_app  # noqa: PLC0415

    local_spec = create_app("").openapi()
    local_routes = route_keys(local_spec)
    live_routes = route_keys(live_spec)
    missing = local_routes - live_routes
    extra = live_routes - local_routes
    if missing or extra:
        details: list[str] = []
        if missing:
            details.append(f"缺少={format_routes(missing)}")
        if extra:
            details.append(f"多余={format_routes(extra)}")
        print(
            "运行实例接口与当前代码不一致：" + "；".join(details)
            + "。请重启服务加载最新后端（.\\serve-webui.ps1 -Restart）。",
            file=sys.stderr,
        )
        return 1

    print(f"运行实例路由一致（{len(local_routes)} 个 METHOD/path），SPA 首页正常")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
