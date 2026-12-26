# -*- coding: utf-8 -*-
"""WebUI 增量端点回归（全部功能补齐部分，不碰黄金 test_webui）。

覆盖：resume-upload、find 参数校验、单条 PATCH/DELETE 参数校验、
provision SSL 校验、zones 未知账号 400、meta 含 version/proxy。
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from webui.backend import deps  # noqa: E402
from webui.backend.app import create_app  # noqa: E402

CONFIG_JSON = '{"accounts":{"t1":{"cf_api_token":"secret-token-1234567890"}}}'


def make_client():
    tmp = tempfile.mkdtemp(prefix="cf_web_extra_")
    cfg = os.path.join(tmp, "cf_config.json")
    with open(cfg, "w", encoding="utf-8") as fh:
        fh.write(CONFIG_JSON)
    deps.configure(cfg)
    app = create_app("")
    from fastapi.testclient import TestClient

    return TestClient(app)


class ExtraContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = make_client()

    def test_meta_has_version_and_proxy(self):
        body = self.c.get("/api/v1/meta").json()
        self.assertIn("version", body)
        self.assertIn("proxy", body)
        for key in ("mode", "count", "total", "enabled", "enabled_count"):
            self.assertIn(key, body["proxy"])

    def test_zones_unknown_account_400(self):
        r = self.c.get("/api/v1/zones", params={"account": "no-such"})
        self.assertEqual(r.status_code, 400)

    def test_find_garbage_domain_rejected(self):
        r = self.c.post("/api/v1/find/scans", json={"domain": "not a domain !!!"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("域名无效", r.json()["detail"])

    def test_patch_missing_id_400(self):
        r = self.c.post(
            "/api/v1/jobs",
            json={
                "mode": "provision",
                "accounts": ["t1"],
                "domains": ["example.com"],
                "ssl_mode": "bogus",
            },
        )
        self.assertEqual(r.status_code, 400)
        r = self.c.request(
            "PATCH",
            "/api/v1/records",
            json={"account": "t1", "zone": "example.com", "id": ""},
        )
        self.assertEqual(r.status_code, 400)

    def test_delete_missing_id_400(self):
        r = self.c.delete(
            "/api/v1/records",
            params={"account": "t1", "zone": "example.com", "id": " "},
        )
        self.assertEqual(r.status_code, 400)

    def test_resume_upload_roundtrip_and_limit(self):
        ok = self.c.post(
            "/api/v1/resume-upload",
            files={"file": ("f.csv", b"account,zone\nt1,example.com\n")},
        )
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.json()["rows"], 1)
        try:
            os.unlink(ok.json()["path"])
        except OSError:
            pass
        big = b"a" * (2 * 1024 * 1024 + 1)
        r = self.c.post("/api/v1/resume-upload", files={"file": ("big.csv", big)})
        self.assertEqual(r.status_code, 400)

    def test_whitelist_upload_roundtrip(self):
        ok = self.c.post(
            "/api/v1/whitelist-upload",
            files={"file": ("w.txt", b"example.com\nhttps://www.example.net/x\n")},
        )
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.json()["count"], 2)
        try:
            os.unlink(ok.json()["path"])
        except OSError:
            pass
        bad = self.c.post(
            "/api/v1/whitelist-upload", files={"file": ("w.txt", b"not a domain !!!\n")}
        )
        self.assertEqual(bad.status_code, 200)
        self.assertEqual(bad.json()["count"], 0)
        try:
            os.unlink(bad.json()["path"])
        except OSError:
            pass

    def test_zones_csv_unknown_account_400(self):
        r = self.c.get("/api/v1/zones.csv", params={"account": "no-such"})
        self.assertEqual(r.status_code, 400)

    def test_history_and_audit_page_shape(self):
        hist = self.c.get("/api/v1/history", params={"limit": 10, "offset": 0})
        self.assertEqual(hist.status_code, 200)
        self.assertIn("items", hist.json())
        self.assertIn("total", hist.json())
        audit = self.c.get("/api/v1/audit", params={"limit": 10})
        self.assertEqual(audit.status_code, 200)
        self.assertIn("items", audit.json())
        self.assertIn("total", audit.json())

    def test_explicit_workers_validation(self):
        base = {"accounts": ["t1"], "domains": ["example.com"], "dry_run": True}
        r = self.c.post(
            "/api/v1/jobs",
            json={
                **base,
                "mode": "update",
                "new_content": "1.2.3.4",
                "account_workers": 99,
            },
        )
        self.assertEqual(r.status_code, 400)
        r = self.c.post(
            "/api/v1/jobs",
            json={**base, "mode": "update", "new_content": "1.2.3.4", "retry_base": -1},
        )
        self.assertEqual(r.status_code, 400)

    def test_job_rerun_and_anomalies_missing_job(self):
        self.assertEqual(self.c.post("/api/v1/jobs/no-such/rerun").status_code, 404)
        self.assertEqual(self.c.post("/api/v1/jobs/no-such/execute").status_code, 404)
        self.assertEqual(
            self.c.get("/api/v1/jobs/no-such/anomalies").status_code, 404
        )
        self.assertEqual(
            self.c.get("/api/v1/jobs/no-such/anomalies.csv").status_code, 404
        )

    def test_job_snapshot_scope(self):
        from webui.backend.jobs import Job

        job = Job(
            id="job-test",
            label="preview",
            kind="preview",
            mode="update",
            account_names=["t1"],
            params={
                "mode": "update",
                "domains": ["example.com"],
                "whitelist": ["a.example", "b.example"],
                "record_ids": ["r1", "r2"],
            },
            dry_run=True,
        )
        snapshot = job.snapshot()
        self.assertTrue(snapshot["dry_run"])
        self.assertEqual(snapshot["scope"]["domains"], ["example.com"])
        self.assertEqual(snapshot["scope"]["whitelist_count"], 2)
        self.assertEqual(snapshot["scope"]["record_ids_count"], 2)
        self.assertEqual(snapshot["anomaly_count"], 0)

    def test_job_record_ids_validation_and_normalization(self):
        from webui.backend.jobs.contracts import JobSubmit
        from webui.backend.services import jobs as svc

        base = {
            "accounts": ["t1"],
            "domains": ["example.com"],
            "dry_run": True,
            "mode": "update",
            "new_content": "198.51.100.10",
        }
        # 仅记录级动作允许 record_ids。
        r = self.c.post(
            "/api/v1/jobs",
            json={
                **base,
                "mode": "delete_zone",
                "delete_zone_mode": "dns",
                "backup_dir": "C:/tmp/backup",
                "confirm": "DELETE",
                "record_ids": ["r1"],
            },
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn("record_ids", r.json()["detail"])
        # 携带 record_ids 必须指定域名范围。
        r = self.c.post(
            "/api/v1/jobs",
            json={**base, "domains": [], "record_ids": ["r1"]},
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn("域名", r.json()["detail"])
        # 去重后最多 500 条。
        r = self.c.post(
            "/api/v1/jobs",
            json={
                **base,
                "record_ids": [f"r{i}" for i in range(501)],
            },
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn("500", r.json()["detail"])
        # 空项忽略、重复去重并保持顺序。
        params = svc.build_job_params(
            JobSubmit(
                **base,
                record_ids=[" r2 ", "r1", "r2", " "],
            ),
            [{"name": "t1"}],
        )
        self.assertEqual(params["record_ids"], ["r2", "r1"])
        # 合法请求可提交，快照返回去重后的数量。
        r = self.c.post(
            "/api/v1/jobs",
            json={**base, "record_ids": [" r1 ", "r1", "r2"]},
        )
        self.assertEqual(r.status_code, 200)
        job_id = r.json()["job_id"]
        snapshot = self.c.get(f"/api/v1/jobs/{job_id}").json()
        self.assertEqual(snapshot["scope"]["record_ids_count"], 2)

    def test_job_zone_targets_validation_and_normalization(self):
        from webui.backend.jobs import Job
        from webui.backend.jobs.contracts import JobSubmit
        from webui.backend.services import jobs as svc

        base = {
            "accounts": ["t1"],
            "dry_run": True,
            "mode": "update",
            "new_content": "198.51.100.10",
        }
        # 仅记录级动作允许 zone_targets。
        r = self.c.post(
            "/api/v1/jobs",
            json={
                **base,
                "mode": "delete_zone",
                "delete_zone_mode": "dns",
                "backup_dir": "C:/tmp/backup",
                "confirm": "DELETE",
                "zone_targets": [{"account": "t1", "zone": "example.com"}],
            },
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn("zone_targets", r.json()["detail"])
        # zone_targets 与 domains 不可同时使用。
        r = self.c.post(
            "/api/v1/jobs",
            json={
                **base,
                "domains": ["example.com"],
                "zone_targets": [{"account": "t1", "zone": "example.com"}],
            },
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn("domains", r.json()["detail"])
        # zone_targets 与 record_ids 不可同时使用。
        r = self.c.post(
            "/api/v1/jobs",
            json={
                **base,
                "record_ids": ["r1"],
                "zone_targets": [{"account": "t1", "zone": "example.com"}],
            },
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn("record_ids", r.json()["detail"])
        # 目标账号必须与 accounts 一致。
        r = self.c.post(
            "/api/v1/jobs",
            json={
                **base,
                "zone_targets": [{"account": "t2", "zone": "example.com"}],
            },
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn("accounts", r.json()["detail"])
        # 同一账号不能混用账号级与具体域名目标。
        r = self.c.post(
            "/api/v1/jobs",
            json={
                **base,
                "zone_targets": [
                    {"account": "t1", "zone": ""},
                    {"account": "t1", "zone": "example.com"},
                ],
            },
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn("同一账号", r.json()["detail"])
        # 空账号返回 400；缺少必填字段返回 422 且 detail 为字符串。
        r = self.c.post(
            "/api/v1/jobs",
            json={
                **base,
                "zone_targets": [{"account": " ", "zone": "example.com"}],
            },
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn("账号", r.json()["detail"])
        r = self.c.post(
            "/api/v1/jobs",
            json={
                **base,
                "zone_targets": [{"zone": "example.com"}],
            },
        )
        self.assertEqual(r.status_code, 422)
        self.assertIsInstance(r.json()["detail"], str)
        # 去重后最多 1000 项。
        r = self.c.post(
            "/api/v1/jobs",
            json={
                **base,
                "zone_targets": [
                    {"account": "t1", "zone": f"z{i}.example.com"}
                    for i in range(1001)
                ],
            },
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn("1000", r.json()["detail"])
        # 删除类在合法 zone_targets 下具备范围；旧请求无范围仍拒绝。
        r = self.c.post(
            "/api/v1/jobs",
            json={
                "mode": "delete_wildcard",
                "accounts": ["t1"],
                "zone_targets": [{"account": "t1", "zone": ""}],
                "dry_run": True,
            },
        )
        self.assertEqual(r.status_code, 200)
        r = self.c.post(
            "/api/v1/jobs",
            json={
                "mode": "delete_wildcard",
                "accounts": ["t1"],
                "dry_run": True,
            },
        )
        self.assertEqual(r.status_code, 400)
        # 规范化去重保序、zone 小写，账号级目标保留空 zone。
        params = svc.build_job_params(
            JobSubmit(
                **base,
                zone_targets=[
                    {"account": " t1 ", "zone": " Example.COM "},
                    {"account": "t1", "zone": "example.com"},
                    {"account": "t1", "zone": "www.example.com"},
                ],
            ),
            [{"name": "t1"}],
        )
        self.assertEqual(
            params["zone_targets"],
            [
                {"account": "t1", "zone": "example.com"},
                {"account": "t1", "zone": "www.example.com"},
            ],
        )
        # 合法账号级请求可提交，快照返回目标数量。
        r = self.c.post(
            "/api/v1/jobs",
            json={
                **base,
                "zone_targets": [{"account": "t1", "zone": ""}],
            },
        )
        self.assertEqual(r.status_code, 200)
        job_id = r.json()["job_id"]
        snapshot = self.c.get(f"/api/v1/jobs/{job_id}").json()
        self.assertEqual(snapshot["scope"]["zone_targets_count"], 1)
        # 直接构造快照也返回归一化计数。
        job = Job(
            id="job-zone-targets",
            label="preview",
            kind="preview",
            mode="update",
            account_names=["t1"],
            params={
                "mode": "update",
                "zone_targets": [
                    {"account": "t1", "zone": ""},
                    {"account": "t1", "zone": "example.com"},
                ],
            },
            dry_run=True,
        )
        self.assertEqual(job.snapshot()["scope"]["zone_targets_count"], 2)

    def test_rerun_job_reuses_params_and_overrides_dry_run(self):
        from unittest import mock

        from webui.backend.jobs import Job
        from webui.backend.services import jobs as svc

        class FakeManager:
            def __init__(self):
                self.call = None

            def submit(self, *args, **kwargs):
                self.call = (args, kwargs)
                return "job-new"

        manager = FakeManager()
        job = Job(
            id="job-old",
            label="preview",
            kind="preview",
            mode="update",
            account_names=["t1"],
            params={
                "mode": "update",
                "domains": ["example.com"],
                "new_content": "198.51.100.10",
            },
            speed={"workers": 2, "interval": 0.5, "max_retries": 5},
            dry_run=True,
            status="done",
        )
        with mock.patch.object(svc, "lookup_accounts", return_value=[{"name": "t1"}]):
            with mock.patch.object(svc.deps, "get_manager", return_value=manager):
                with mock.patch.object(svc.deps, "get_proxy_pool", return_value=None):
                    new_id = svc.rerun_job(job, failed_only=False, dry_run=False)
        self.assertEqual(new_id, "job-new")
        args, kwargs = manager.call
        self.assertEqual(args[1], "execute")
        self.assertFalse(kwargs["dry_run"])
        self.assertEqual(kwargs["params"]["domains"], ["example.com"])
        self.assertEqual(kwargs["params"]["new_content"], "198.51.100.10")

    def test_rerun_failed_only_keeps_failed_scope(self):
        from unittest import mock

        from webui.backend.jobs import Job
        from webui.backend.services import jobs as svc

        class FakeManager:
            def __init__(self):
                self.call = None

            def submit(self, *args, **kwargs):
                self.call = (args, kwargs)
                return "job-rerun"

        manager = FakeManager()
        job = Job(
            id="job-failed",
            label="execute",
            kind="execute",
            mode="update",
            account_names=["t1", "t2"],
            params={"mode": "update", "domains": ["all.example"]},
            speed={"workers": 2, "interval": 0.5, "max_retries": 5},
            dry_run=False,
            status="failed",
            failure_rows=[
                {"account": "t2", "zone": "failed.example", "status": "error"},
            ],
        )
        with mock.patch.object(
            svc, "lookup_accounts", return_value=[{"name": "t2"}]
        ) as lookup:
            with mock.patch.object(svc.deps, "get_manager", return_value=manager):
                with mock.patch.object(svc.deps, "get_proxy_pool", return_value=None):
                    new_id = svc.rerun_job(job, failed_only=True)
        self.assertEqual(new_id, "job-rerun")
        lookup.assert_called_once_with(["t2"])
        _args, kwargs = manager.call
        self.assertEqual(kwargs["params"]["domains"], ["failed.example"])
        self.assertFalse(kwargs["dry_run"])

    def test_rerun_failed_only_narrows_zone_targets(self):
        from unittest import mock

        from webui.backend import errors
        from webui.backend.jobs import Job
        from webui.backend.services import jobs as svc

        class FakeManager:
            def __init__(self):
                self.call = None

            def submit(self, *args, **kwargs):
                self.call = (args, kwargs)
                return "job-zone-rerun"

        manager = FakeManager()
        job = Job(
            id="job-zone-failed",
            label="execute",
            kind="execute",
            mode="update",
            account_names=["t1", "t2"],
            params={
                "mode": "update",
                "zone_targets": [
                    {"account": "t1", "zone": ""},
                    {"account": "t2", "zone": "a.example"},
                    {"account": "t2", "zone": "keep.example"},
                ],
            },
            speed={"workers": 2, "interval": 0.5, "max_retries": 5},
            dry_run=False,
            status="failed",
            failure_rows=[
                {"account": "t1", "zone": "failed.example", "status": "error"},
                {"account": "t2", "zone": "a.example", "status": "error"},
            ],
        )
        with mock.patch.object(
            svc, "lookup_accounts", return_value=[{"name": "t1"}, {"name": "t2"}]
        ) as lookup:
            with mock.patch.object(svc.deps, "get_manager", return_value=manager):
                with mock.patch.object(svc.deps, "get_proxy_pool", return_value=None):
                    new_id = svc.rerun_job(job, failed_only=True)
        self.assertEqual(new_id, "job-zone-rerun")
        lookup.assert_called_once_with(["t1", "t2"])
        _args, kwargs = manager.call
        self.assertEqual(
            kwargs["params"]["zone_targets"],
            [
                {"account": "t1", "zone": "failed.example"},
                {"account": "t2", "zone": "a.example"},
            ],
        )
        self.assertEqual(kwargs["params"]["domains"], [])
        self.assertEqual(kwargs["params"]["record_ids"], [])
        # 账号级失败保留该账号全部原始目标，不缩成失败行里的空 zone。
        job_account_failed = Job(
            id="job-zone-account-failed",
            label="execute",
            kind="execute",
            mode="update",
            account_names=["t1", "t2"],
            params={
                "mode": "update",
                "zone_targets": [
                    {"account": "t1", "zone": "one.example"},
                    {"account": "t1", "zone": "two.example"},
                    {"account": "t2", "zone": "only.example"},
                ],
            },
            speed={"workers": 2, "interval": 0.5, "max_retries": 5},
            dry_run=False,
            status="failed",
            failure_rows=[{"account": "t1", "zone": "", "status": "error"}],
        )
        manager = FakeManager()
        with mock.patch.object(
            svc, "lookup_accounts", return_value=[{"name": "t1"}]
        ) as lookup:
            with mock.patch.object(svc.deps, "get_manager", return_value=manager):
                with mock.patch.object(svc.deps, "get_proxy_pool", return_value=None):
                    svc.rerun_job(job_account_failed, failed_only=True)
        lookup.assert_called_once_with(["t1"])
        _args, kwargs = manager.call
        self.assertEqual(
            kwargs["params"]["zone_targets"],
            [
                {"account": "t1", "zone": "one.example"},
                {"account": "t1", "zone": "two.example"},
            ],
        )
        # 失败行无匹配目标时拒绝重跑。
        job_unmatched = Job(
            id="job-zone-unmatched",
            label="execute",
            kind="execute",
            mode="update",
            account_names=["t1"],
            params={
                "mode": "update",
                "zone_targets": [{"account": "t1", "zone": "a.example"}],
            },
            dry_run=False,
            status="failed",
            failure_rows=[{"account": "t1", "zone": "other.example", "status": "error"}],
        )
        with self.assertRaises(errors.InvalidInputError):
            svc.rerun_job(job_unmatched, failed_only=True)

    def test_job_exports_empty_404(self):
        body = {
            "accounts": ["t1"],
            "domains": ["example.com"],
            "dry_run": True,
            "mode": "update",
            "new_content": "1.2.3.4",
        }
        job = self.c.post("/api/v1/jobs", json=body).json()["job_id"]
        self.assertEqual(self.c.get(f"/api/v1/jobs/{job}/exports").json()["total"], 0)
        self.assertEqual(self.c.get(f"/api/v1/jobs/{job}/exports/0").status_code, 404)

    def test_services_raise_domain_errors_without_http_exception(self):
        from unittest import mock

        from webui.backend import errors
        from webui.backend.jobs import Job
        from webui.backend.jobs.contracts import JobSubmit
        from webui.backend.services import accounts, jobs, zones

        with self.assertRaises(errors.InvalidInputError) as ctx:
            accounts.lookup_accounts(["no-such"])
        self.assertIn("未知账号", str(ctx.exception))

        with mock.patch.object(zones, "get_zones", return_value=[]):
            with self.assertRaises(errors.NotFoundError) as ctx:
                zones.resolve_zone({"name": "t1"}, "missing.example")
        self.assertIn("域名不在该账号中", str(ctx.exception))

        with self.assertRaises(errors.InvalidInputError) as ctx:
            jobs.build_speed(JobSubmit(speed="bogus"))
        self.assertIn("不支持的速度档位", str(ctx.exception))

        execute_job = Job(id="job-x", label="x", kind="execute", status="done")
        with self.assertRaises(errors.InvalidInputError):
            jobs.execute_preview(execute_job)

        running_preview = Job(id="job-y", label="y", kind="preview", status="running")
        with self.assertRaises(errors.StateConflictError):
            jobs.execute_preview(running_preview)

    def test_domain_and_engine_errors_map_to_api_responses(self):
        from unittest import mock

        from webui.backend import deps, engine_adapter, errors

        r = self.c.get("/api/v1/zones", params={"account": "no-such"})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["detail"], "未知账号: ['no-such']")

        r = self.c.post(
            "/api/v1/jobs",
            json={
                "accounts": ["t1"],
                "domains": ["example.com"],
                "mode": "update",
                "new_content": "1.2.3.4",
                "speed": "bogus",
            },
        )
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["detail"], "不支持的速度档位: bogus")

        with mock.patch("webui.backend.services.zones.get_zones", return_value=[]):
            r = self.c.post(
                "/api/v1/zones/activation-check",
                json={"account": "t1", "zone": "missing.example"},
            )
        self.assertEqual(r.status_code, 404)
        self.assertEqual(r.json()["detail"], "域名不在该账号中: missing.example")

        with mock.patch.object(
            deps,
            "get_accounts",
            side_effect=engine_adapter.EngineError("配置读取失败"),
        ):
            r = self.c.get("/api/v1/accounts")
        self.assertEqual(r.status_code, 502)
        self.assertEqual(r.json(), {"detail": "配置读取失败"})

        # 409 状态冲突映射由应用层统一处理，防止以后删除对应 handler。
        from fastapi.testclient import TestClient

        from webui.backend.app import create_app

        app = create_app("")

        @app.get("/__test_state_conflict")
        def _raise_conflict() -> dict:
            raise errors.StateConflictError("状态冲突")

        conflict = TestClient(app).get("/__test_state_conflict")
        self.assertEqual(conflict.status_code, 409)
        self.assertEqual(conflict.json(), {"detail": "状态冲突"})

    def test_engine_log_listener_and_job_log_capture(self):
        import tempfile

        from webui.backend import engine_adapter
        from webui.backend.jobs import Job, JobManager
        from webui.backend.jobs.context import _job_local

        received: list[str] = []
        engine_adapter.add_log_listener(received.append)
        manager = JobManager()
        job = Job(id="job-log-test", label="log", kind="preview")
        _job_local.current = job
        try:
            with tempfile.TemporaryDirectory() as tmp:
                path = os.path.join(tmp, "whitelist.txt")
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write("example.com\n")
                self.assertEqual(engine_adapter.load_whitelist_strict(path), ["example.com"])
        finally:
            _job_local.current = None
            manager._pool.shutdown(wait=False)
        self.assertTrue(
            any("解析到白名单域名: example.com" in line for line in received)
        )
        total, entries = job.read_log_entries(0, 50)
        self.assertGreater(total, 0)
        self.assertTrue(
            any("解析到白名单域名: example.com" in item["text"] for item in entries)
        )


if __name__ == "__main__":
    unittest.main()
