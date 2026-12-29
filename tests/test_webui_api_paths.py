# -*- coding: utf-8 -*-
"""前端 API 路径与后端路由一致性。

浏览器验收会拦截全部 `/api/v1/**` 并返回固定 JSON，前端路径写错、后端路由漏挂
也会通过；这里直接比对前端源码里写出的路径与 FastAPI 路由表，补上这一层。

只校验路径，不校验方法、参数与响应形状；这些由 `test_webui*.py` 的契约测试覆盖。
"""

from __future__ import annotations

import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from webui.backend.app import create_app  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UI_SRC = os.path.join(ROOT, "webui", "frontend", "src")

# 源码里的调用写法：双引号、单引号或模板字符串；遇到 ? 即截断查询串。
PATH_RE = re.compile(r"""["'`](/api/v1/[^"'`?\s]*)""")
# 前端模板参数 ${jobId} 与 FastAPI 的 {job_id} 归一成同一个占位符。
FRONT_TEMPLATE_RE = re.compile(r"\$\{[^/{}]+\}")
BACKEND_PARAM_RE = re.compile(r"\{[^/{}]+\}")


def normalize(path: str) -> str:
    """去掉查询串和末尾斜杠，把两边不同的参数名归一成 `{}`。"""
    path = path.split("?", 1)[0].rstrip("/")
    path = FRONT_TEMPLATE_RE.sub("{}", path)
    path = BACKEND_PARAM_RE.sub("{}", path)
    return path or "/"


def frontend_paths() -> set[str]:
    paths: set[str] = set()
    for dirpath, dirnames, filenames in os.walk(UI_SRC):
        dirnames[:] = [name for name in dirnames if name != "node_modules"]
        for name in sorted(filenames):
            if not name.endswith((".ts", ".tsx")):
                continue
            with open(os.path.join(dirpath, name), encoding="utf-8") as handle:
                text = handle.read()
            for match in PATH_RE.finditer(text):
                paths.add(normalize(match.group(1)))
    return paths


def backend_paths() -> set[str]:
    # 新版 FastAPI 的 include_router 是惰性的，app.routes 里只有 _IncludedRouter；
    # OpenAPI 路径表会展开到具体路由，且不受内部实现变化影响。
    paths = create_app("").openapi()["paths"]
    return {normalize(path) for path in paths if path.startswith("/api/v1/")}


class FrontendApiPathTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.front = frontend_paths()
        cls.back = backend_paths()

    def test_frontend_paths_were_found(self):
        # 防止正则或目录变化导致空集合静默通过。
        self.assertGreaterEqual(len(self.front), 20)
        self.assertIn("/api/v1/email-routing/addresses", self.front)
        self.assertIn("/api/v1/email-routing/status", self.front)
        self.assertIn("/api/v1/email-routing/complete", self.front)
        self.assertIn("/api/v1/email-routing/disable", self.front)
        self.assertIn("/api/v1/email-routing/settings", self.front)
        self.assertIn("/api/v1/email-routing/catch-all", self.front)
        self.assertIn("/api/v1/email-routing/rules", self.front)
        self.assertIn("/api/v1/email-routing/rules/{}", self.front)
        self.assertIn("/api/v1/records/selection", self.front)
        self.assertIn("/api/v1/site-probes/sites", self.front)
        self.assertIn("/api/v1/site-probes/sites/bulk", self.front)
        self.assertIn("/api/v1/site-probes/sites/bulk-status", self.front)
        self.assertIn("/api/v1/site-probes/sites/bulk-delete", self.front)
        self.assertIn("/api/v1/site-probes/runs", self.front)
        self.assertIn("/api/v1/site-probes/runs/{}/retry", self.front)
        self.assertIn("/api/v1/site-probes/settings", self.front)
        self.assertIn("/api/v1/site-probes/proxy", self.front)
        self.assertIn("/api/v1/site-probes/proxy/test", self.front)
        self.assertIn("/api/v1/site-probes/proxy/discover", self.front)
        self.assertIn("/api/v1/proxy/test", self.front)
        self.assertIn("/api/v1/settings/zone-directory", self.front)
        self.assertIn("/api/v1/find/domains-preview", self.front)
        self.assertIn("/api/v1/find/batch-scans", self.front)
        self.assertIn("/api/v1/find/batch-scans/{}", self.front)
        self.assertIn("/api/v1/find/batch-scans/{}/cancel", self.front)
        self.assertIn("/api/v1/find/batch-scans/{}/continue", self.front)
        self.assertIn("/api/v1/zones/directory/refresh-tasks", self.front)
        self.assertIn("/api/v1/zones/directory/match", self.front)
        self.assertIn(
            "/api/v1/zones/directory/refresh-tasks/{}", self.front
        )
        self.assertIn(
            "/api/v1/zones/directory/refresh-tasks/{}/cancel", self.front
        )
        self.assertIn(
            "/api/v1/zones/directory/refresh-tasks/{}/retry", self.front
        )
        self.assertIn("/api/v1/zones/directory/export-tasks", self.front)
        self.assertIn(
            "/api/v1/zones/directory/export-tasks/{}", self.front
        )
        self.assertIn(
            "/api/v1/zones/directory/export-tasks/{}/cancel", self.front
        )
        self.assertIn(
            "/api/v1/zones/directory/export-tasks/{}/retry", self.front
        )
        self.assertIn(
            "/api/v1/zones/directory/export-tasks/{}/download", self.front
        )
        self.assertIn("/api/v1/zones/directory/export-offline.csv", self.front)
        self.assertIn(
            "/api/v1/zones/directory/export-offline-selected.csv", self.front
        )

    def test_every_frontend_path_has_backend_route(self):
        missing = sorted(self.front - self.back)
        self.assertEqual(
            missing,
            [],
            "前端调用了后端未注册的接口: " + ", ".join(missing),
        )


class BackendOpenApiContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = create_app("").openapi()

    def test_only_v1_paths_are_published(self):
        legacy = sorted(
            path for path in self.spec["paths"] if not path.startswith("/api/v1/")
        )
        self.assertEqual(legacy, [])

    def test_records_selection_route_published(self):
        paths = self.spec["paths"]
        self.assertIn("get", paths["/api/v1/records/selection"])
        responses = paths["/api/v1/records/selection"]["get"]["responses"]
        self.assertIn("200", responses)
        self.assertIn("schema", responses["200"]["content"]["application/json"])

    def test_zone_directory_settings_and_refresh_routes_published(self):
        paths = self.spec["paths"]
        settings = paths["/api/v1/settings/zone-directory"]
        self.assertIn("get", settings)
        self.assertIn("put", settings)
        base = "/api/v1/zones/directory/refresh-tasks"
        self.assertIn("post", paths[base])
        self.assertIn("get", paths[base + "/{task_id}"])
        self.assertIn("post", paths[base + "/{task_id}/cancel"])
        self.assertIn("post", paths[base + "/{task_id}/retry"])
        self.assertIn("post", paths["/api/v1/zones/directory/match"])
        export_base = "/api/v1/zones/directory/export-tasks"
        self.assertIn("post", paths[export_base])
        self.assertIn("get", paths[export_base + "/{task_id}"])
        self.assertIn("post", paths[export_base + "/{task_id}/cancel"])
        self.assertIn("post", paths[export_base + "/{task_id}/retry"])
        self.assertIn("get", paths[export_base + "/{task_id}/download"])
        self.assertIn(
            "get", paths["/api/v1/zones/directory/export-offline.csv"]
        )
        self.assertIn(
            "post",
            paths["/api/v1/zones/directory/export-offline-selected.csv"],
        )

    def test_find_batch_routes_published(self):
        paths = self.spec["paths"]
        self.assertIn(
            "post", paths["/api/v1/find/domains-preview"]
        )
        base = "/api/v1/find/batch-scans"
        self.assertIn("post", paths[base])
        self.assertIn("get", paths[base + "/{scan_id}"])
        self.assertIn("post", paths[base + "/{scan_id}/cancel"])
        self.assertIn("post", paths[base + "/{scan_id}/continue"])

    def test_email_routing_routes_published(self):
        paths = self.spec["paths"]
        base = "/api/v1/email-routing"
        self.assertIn("get", paths[base + "/addresses"])
        self.assertIn("post", paths[base + "/addresses"])
        self.assertIn("get", paths[base + "/status"])
        self.assertIn("post", paths[base + "/complete"])
        self.assertIn("post", paths[base + "/disable"])
        self.assertIn("put", paths[base + "/settings"])
        self.assertIn("put", paths[base + "/catch-all"])
        self.assertIn("post", paths[base + "/rules"])
        self.assertIn("put", paths[base + "/rules/{rule_id}"])
        self.assertIn("delete", paths[base + "/rules/{rule_id}"])

    def test_every_json_response_declares_a_schema(self):
        missing: list[str] = []
        for path, methods in sorted(self.spec["paths"].items()):
            for method, operation in methods.items():
                if method not in {"get", "post", "put", "patch", "delete"}:
                    continue
                for code, response in operation.get("responses", {}).items():
                    content = response.get("content", {})
                    for content_type, media in content.items():
                        if "json" in content_type and "schema" not in media:
                            missing.append(f"{method.upper()} {path} {code}")
        self.assertEqual(missing, [])



if __name__ == "__main__":
    unittest.main()
