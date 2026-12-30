# -*- coding: utf-8 -*-
"""拨测历史分析接口测试：口径过滤、可用率、时间桶、分页与站点明细。"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from webui.backend import db, deps  # noqa: E402
from webui.backend.app import create_app  # noqa: E402
from webui.backend.site_probes import analytics  # noqa: E402
from webui.backend.site_probes.contracts import VERDICTS  # noqa: E402
from webui.backend.site_probes.manager import SiteProbeManager  # noqa: E402

CONFIG_JSON = '{"accounts":{"t1":{"cf_api_token":"secret-token-1234567890"}}}'
NOW = datetime(2026, 12, 24, 12, 0, 0, tzinfo=timezone.utc)


def setup_config() -> str:
    tmp = tempfile.mkdtemp(prefix="cf_site_probe_analytics_test_")
    cfg = os.path.join(tmp, "cf_config.json")
    with open(cfg, "w", encoding="utf-8") as handle:
        handle.write(CONFIG_JSON)
    deps.configure(cfg)
    return cfg


def iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="milliseconds")


def counts_payload(**values: int) -> dict[str, int]:
    return {key: int(values.get(key, 0)) for key in VERDICTS}


def item_row(
    position: int,
    host: str,
    *,
    site_id: Optional[int] = None,
    status: str = "done",
    verdict: str = "",
    result: Optional[dict[str, Any]] = None,
    incomplete_reason: str = "",
) -> dict[str, Any]:
    return {
        "position": position,
        "site_id": site_id,
        "host": host,
        "status": status,
        "verdict": verdict,
        "result_json": json.dumps(result, ensure_ascii=False) if result is not None else "",
        "egress_mode": "direct",
        "probe_mode": "minimal",
        "probe_path": "/robots.txt",
        "proxy_url": "http://user:pass@127.0.0.1:7897",
        "incomplete_reason": incomplete_reason,
    }


def seed_run(
    run_id: str,
    started_at: datetime,
    *,
    counts: Optional[dict[str, int]] = None,
    total: Optional[int] = None,
    trigger: str = "scheduled",
    status: str = "done",
    scope: str = "all",
    lane: str = "batch",
    retry_of: str = "",
    items: Optional[list[dict[str, Any]]] = None,
    finished_at: Optional[datetime] = None,
    elapsed_ms: int = 800,
) -> None:
    counts_value = counts if counts is not None else counts_payload(ok=1)
    full_counts = counts_payload(**counts_value)
    run = {
        "id": run_id,
        "trigger": trigger,
        "status": status,
        "scope": scope,
        "lane": lane,
        "egress_mode": "direct",
        "egress_override": "inherit",
        "retry_of": retry_of,
        "doh_provider": "cloudflare",
        "probe_mode": "minimal",
        "concurrency": 32,
        "proxy_urls_json": "[]",
        "total": total if total is not None else sum(full_counts.values()),
        "counts_json": json.dumps(full_counts, separators=(",", ":")),
        "started_at": iso(started_at),
        "finished_at": iso(finished_at or started_at + timedelta(seconds=5)),
        "elapsed_ms": elapsed_ms,
        "error": "",
    }
    item_rows = list(items or [])
    if item_rows:
        db.create_site_probe_run(
            run,
            [{**row, "run_id": run_id} for row in item_rows],
        )
    cutoff = iso(NOW - timedelta(days=30))
    db.finalize_site_probe_run(run, item_rows, [], cutoff)


class SiteProbeAnalyticsTest(unittest.TestCase):
    def setUp(self):
        self.cfg = setup_config()
        self.manager = SiteProbeManager(now_fn=lambda: NOW)
        self.patcher = mock.patch.object(
            deps, "get_site_probe_manager", return_value=self.manager
        )
        self.patcher.start()
        from fastapi.testclient import TestClient

        self.client = TestClient(create_app(""))

    def tearDown(self):
        self.patcher.stop()
        self.manager.shutdown()
        deps.reset_site_probe_manager()

    def test_scope_filter_availability_math_and_summary(self):
        seed_run(
            "sp-r1",
            NOW - timedelta(hours=1),
            trigger="scheduled",
            counts=counts_payload(
                ok=8, suspected_suspended=1, web_unreachable=1, probe_error=2
            ),
            total=12,
        )
        seed_run(
            "sp-r2",
            NOW - timedelta(hours=2),
            trigger="manual",
            counts=counts_payload(probe_error=5),
            total=5,
        )
        seed_run(
            "sp-r3",
            NOW - timedelta(hours=3),
            trigger="scheduled",
            counts=counts_payload(ok=3, dns_error=1),
            total=4,
        )
        # 以下轮次均不符合分析口径，必须被排除。
        seed_run("sp-selected", NOW - timedelta(hours=4), scope="selected")
        seed_run("sp-hosts", NOW - timedelta(hours=4), scope="hosts")
        seed_run("sp-single", NOW - timedelta(hours=4), lane="single")
        seed_run("sp-retry", NOW - timedelta(hours=4), retry_of="sp-r1")
        for status in ("cancelled", "failed", "interrupted", "running"):
            seed_run(f"sp-{status}", NOW - timedelta(hours=4), status=status)
        seed_run("sp-old", NOW - timedelta(days=2), counts=counts_payload(ok=100))
        seed_run("sp-future", NOW + timedelta(minutes=1), counts=counts_payload(ok=50))

        response = self.client.get(
            "/api/v1/site-probes/analytics/availability",
            params={"range": "24h", "trigger": "all", "tz_offset_minutes": "480"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["range"], "24h")
        self.assertEqual(body["trigger"], "all")
        self.assertEqual(body["granularity"], "run")
        self.assertEqual(body["bucket_seconds"], 0)
        self.assertEqual(body["retention_days"], 30)
        self.assertEqual(body["timezone_offset_minutes"], 480)
        self.assertEqual(body["generated_at"], iso(NOW))
        self.assertEqual(body["window_end"], iso(NOW))
        self.assertEqual(body["window_start"], iso(NOW - timedelta(hours=24)))
        self.assertEqual(
            [point["run_id"] for point in body["points"]],
            ["sp-r3", "sp-r2", "sp-r1"],
        )
        first, second, third = body["points"]
        self.assertEqual(first["trigger"], "scheduled")
        self.assertEqual(first["run_count"], 1)
        self.assertEqual(first["counts"], counts_payload(ok=3, dns_error=1))
        self.assertEqual(first["completed"], 4)
        self.assertEqual(first["total"], 4)
        self.assertEqual(first["site_abnormal"], 1)
        self.assertEqual(first["availability"], 0.75)
        self.assertEqual(first["start"], iso(NOW - timedelta(hours=3)))
        self.assertEqual(
            first["end"], iso(NOW - timedelta(hours=3) + timedelta(seconds=5))
        )
        # probe_error 也计入完成样本分母：仅探测失败的轮次可用率为 0，不是无样本。
        self.assertEqual(second["availability"], 0.0)
        self.assertEqual(second["site_abnormal"], 0)
        self.assertEqual(second["counts"], counts_payload(probe_error=5))
        self.assertEqual(third["availability"], round(8 / 12, 4))
        self.assertEqual(third["site_abnormal"], 2)
        summary = body["summary"]
        self.assertEqual(summary["run_count"], 3)
        self.assertEqual(summary["valid_run_count"], 3)
        self.assertEqual(summary["total"], 21)
        self.assertEqual(summary["completed"], 21)
        self.assertEqual(
            summary["counts"],
            counts_payload(
                ok=11,
                suspected_suspended=1,
                dns_error=1,
                web_unreachable=1,
                probe_error=7,
            ),
        )
        self.assertEqual(summary["site_abnormal"], 3)
        self.assertEqual(summary["availability"], round(11 / 21, 4))
        self.assertEqual(summary["latest_run_id"], "sp-r1")
        self.assertEqual(summary["latest_run_at"], iso(NOW - timedelta(hours=1)))
        self.assertEqual(summary["latest_availability"], round(8 / 12, 4))

        scheduled = self.client.get(
            "/api/v1/site-probes/analytics/availability",
            params={"range": "24h", "trigger": "scheduled"},
        ).json()
        self.assertEqual(
            [point["run_id"] for point in scheduled["points"]],
            ["sp-r3", "sp-r1"],
        )
        self.assertEqual(scheduled["summary"]["run_count"], 2)
        manual = self.client.get(
            "/api/v1/site-probes/analytics/availability",
            params={"range": "24h", "trigger": "manual"},
        ).json()
        self.assertEqual([point["run_id"] for point in manual["points"]], ["sp-r2"])
        self.assertEqual(manual["summary"]["availability"], 0.0)
        self.assertEqual(manual["summary"]["latest_availability"], 0.0)
        self.assertEqual(manual["summary"]["valid_run_count"], 1)

        week = self.client.get(
            "/api/v1/site-probes/analytics/availability",
            params={"range": "7d", "trigger": "all"},
        ).json()
        self.assertEqual(week["summary"]["run_count"], 4)
        self.assertIn("sp-old", [point["run_id"] for point in week["points"]])

    def test_empty_database_response(self):
        response = self.client.get("/api/v1/site-probes/analytics/availability")
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["range"], "24h")
        self.assertEqual(body["trigger"], "all")
        self.assertEqual(body["points"], [])
        self.assertEqual(body["granularity"], "run")
        self.assertEqual(body["bucket_seconds"], 0)
        self.assertIsInstance(body["timezone_offset_minutes"], int)
        summary = body["summary"]
        self.assertEqual(summary["run_count"], 0)
        self.assertEqual(summary["valid_run_count"], 0)
        self.assertEqual(summary["total"], 0)
        self.assertEqual(summary["completed"], 0)
        self.assertEqual(summary["counts"], counts_payload())
        self.assertIsNone(summary["availability"])
        self.assertEqual(summary["latest_run_id"], "")
        self.assertEqual(summary["latest_run_at"], "")
        self.assertIsNone(summary["latest_availability"])

    def test_parameter_validation_and_limit_clamping(self):
        for params in (
            {"range": "1y"},
            {"range": "48h"},
            {"trigger": "weekly"},
            {"trigger": "retry"},
        ):
            with self.subTest(params=params):
                response = self.client.get(
                    "/api/v1/site-probes/analytics/availability", params=params
                )
                self.assertEqual(response.status_code, 400, response.text)
                self.assertIsInstance(response.json()["detail"], str)
                runs_response = self.client.get(
                    "/api/v1/site-probes/analytics/runs", params=params
                )
                self.assertEqual(runs_response.status_code, 400, runs_response.text)
                self.assertIsInstance(runs_response.json()["detail"], str)
        for tz_value in ("abc", "480.5", "840.1", "841", "-721", "1e3", " "):
            params = {"tz_offset_minutes": tz_value}
            if tz_value == " ":
                # 空白视为省略，使用服务端本地偏移。
                ok_response = self.client.get(
                    "/api/v1/site-probes/analytics/availability", params=params
                )
                self.assertEqual(ok_response.status_code, 200, ok_response.text)
                continue
            with self.subTest(params=params):
                response = self.client.get(
                    "/api/v1/site-probes/analytics/availability", params=params
                )
                self.assertEqual(response.status_code, 400, response.text)
                self.assertIsInstance(response.json()["detail"], str)
        for index in range(3):
            seed_run(
                f"sp-{index}",
                NOW - timedelta(hours=index + 1),
                counts=counts_payload(ok=1),
            )
        clamped = self.client.get(
            "/api/v1/site-probes/analytics/runs",
            params={"range": "24h", "limit": "0", "offset": "-10"},
        )
        self.assertEqual(clamped.status_code, 200, clamped.text)
        body = clamped.json()
        self.assertEqual(body["limit"], 1)
        self.assertEqual(body["offset"], 0)
        self.assertEqual(len(body["items"]), 1)
        self.assertEqual(body["total"], 3)
        upper = self.client.get(
            "/api/v1/site-probes/analytics/runs",
            params={"limit": "999", "offset": "0"},
        ).json()
        self.assertEqual(upper["limit"], 100)
        self.assertEqual(len(upper["items"]), 3)

    def test_bucket_aggregation_over_240_runs_weighted_and_timezone(self):
        started = datetime(2026, 12, 24, 2, 7, 30, tzinfo=timezone.utc)
        for index in range(241):
            if index < 200:
                counts = counts_payload(ok=10)
                total = 10
            elif index < 220:
                counts = counts_payload(web_unreachable=1)
                total = 1
            else:
                # 探测失败计入完成样本分母：若仍排除，本用例可用率会偏高。
                counts = counts_payload(probe_error=1)
                total = 1
            seed_run(
                f"sp-b{index:03d}",
                started,
                counts=counts,
                total=total,
                trigger="scheduled" if index % 2 == 0 else "manual",
            )
        response = self.client.get(
            "/api/v1/site-probes/analytics/availability",
            params={"range": "24h", "trigger": "all", "tz_offset_minutes": "490"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["granularity"], "bucket")
        self.assertEqual(body["bucket_seconds"], 900)
        self.assertEqual(body["timezone_offset_minutes"], 490)
        self.assertGreater(len(body["points"]), 90)
        self.assertLessEqual(len(body["points"]), 250)
        active = [
            point
            for point in body["points"]
            if point["start"] <= iso(started) < point["end"]
        ]
        self.assertEqual(len(active), 1)
        bucket = active[0]
        # UTC 02:07:30 + 490 分钟 = 本地 10:17:30，15 分钟桶为 10:15–10:30，即 UTC 02:05–02:20。
        self.assertEqual(bucket["start"], iso(datetime(2026, 12, 24, 2, 5, tzinfo=timezone.utc)))
        self.assertEqual(bucket["end"], iso(datetime(2026, 12, 24, 2, 20, tzinfo=timezone.utc)))
        self.assertEqual(bucket["run_id"], "")
        self.assertEqual(bucket["trigger"], "")
        self.assertEqual(bucket["run_count"], 241)
        self.assertEqual(
            bucket["counts"],
            counts_payload(ok=2000, web_unreachable=20, probe_error=21),
        )
        self.assertEqual(bucket["total"], 2000 + 20 + 21)
        self.assertEqual(bucket["completed"], 2041)
        self.assertEqual(bucket["site_abnormal"], 20)
        self.assertEqual(bucket["availability"], round(2000 / 2041, 4))
        empties = [
            point
            for point in body["points"]
            if point is not bucket and point["run_count"] == 0
        ]
        self.assertTrue(empties)
        self.assertTrue(
            all(point["availability"] is None for point in empties)
        )
        self.assertTrue(all(point["run_id"] == "" for point in empties))
        summary = body["summary"]
        self.assertEqual(summary["run_count"], 241)
        self.assertEqual(summary["valid_run_count"], 241)
        self.assertEqual(summary["availability"], round(2000 / 2041, 4))

        shifted = self.client.get(
            "/api/v1/site-probes/analytics/availability",
            params={"range": "24h", "trigger": "all", "tz_offset_minutes": "480"},
        ).json()
        shifted_bucket = next(
            point
            for point in shifted["points"]
            if point["start"] <= iso(started) < point["end"]
        )
        self.assertEqual(
            shifted_bucket["start"],
            iso(datetime(2026, 12, 24, 2, 0, tzinfo=timezone.utc)),
        )
        self.assertEqual(
            shifted_bucket["end"],
            iso(datetime(2026, 12, 24, 2, 15, tzinfo=timezone.utc)),
        )

    def test_bucket_width_selection_and_run_threshold(self):
        self.assertEqual(analytics._bucket_seconds_for_window(86400), 900)
        self.assertEqual(analytics._bucket_seconds_for_window(604800), 3600)
        self.assertEqual(analytics._bucket_seconds_for_window(2592000), 21600)
        # 恰好 240 轮仍逐轮返回；241 轮进入桶模式（使用轻量伪造行验证边界）。
        fake_rows = [
            {
                "id": f"sp-{index:03d}",
                "trigger": "scheduled",
                "status": "done",
                "scope": "all",
                "lane": "batch",
                "retry_of": "",
                "total": 2,
                "counts_json": json.dumps(counts_payload(ok=2)),
                "started_at": iso(NOW - timedelta(minutes=240 - index)),
                "finished_at": iso(NOW - timedelta(minutes=240 - index) + timedelta(seconds=2)),
                "elapsed_ms": 2000,
            }
            for index in range(240)
        ]
        with mock.patch.object(
            db, "list_site_probe_analytics_run_rows", return_value=fake_rows
        ):
            at_limit = analytics.availability(now=NOW)
            self.assertEqual(at_limit["granularity"], "run")
            self.assertEqual(len(at_limit["points"]), 240)
            fake_rows.append(
                {
                    **fake_rows[-1],
                    "id": "sp-240",
                    "started_at": iso(NOW - timedelta(seconds=10)),
                }
            )
            over_limit = analytics.availability(now=NOW)
            self.assertEqual(over_limit["granularity"], "bucket")
            self.assertEqual(over_limit["bucket_seconds"], 900)
            self.assertLessEqual(len(over_limit["points"]), 250)
            week = analytics.availability(
                range_value="7d", trigger="scheduled", now=NOW
            )
            self.assertEqual(week["granularity"], "bucket")
            self.assertEqual(week["bucket_seconds"], 3600)
            month = analytics.availability(range_value="30d", now=NOW)
            self.assertEqual(month["granularity"], "bucket")
            self.assertEqual(month["bucket_seconds"], 21600)
        # 不足 240 轮的 30 天窗口保持逐轮返回。
        seed_run("sp-d1", NOW - timedelta(days=2))
        seed_run("sp-d2", NOW - timedelta(days=10))
        month_runs = self.client.get(
            "/api/v1/site-probes/analytics/availability",
            params={"range": "30d"},
        ).json()
        self.assertEqual(month_runs["granularity"], "run")
        self.assertEqual(
            [point["run_id"] for point in month_runs["points"]],
            ["sp-d2", "sp-d1"],
        )

    def test_runs_order_pagination_and_filters(self):
        seed_run(
            "sp-old",
            NOW - timedelta(hours=8),
            counts=counts_payload(ok=5),
            total=5,
        )
        seed_run(
            "sp-bbb",
            NOW - timedelta(hours=2),
            trigger="manual",
            counts=counts_payload(ok=4, web_unreachable=1),
            total=5,
        )
        seed_run(
            "sp-aaa",
            NOW - timedelta(hours=2),
            trigger="manual",
            counts=counts_payload(ok=1, dns_error=1),
            total=2,
        )
        seed_run(
            "sp-new",
            NOW - timedelta(minutes=30),
            trigger="scheduled",
            counts=counts_payload(probe_error=3),
            total=3,
        )
        seed_run("sp-other", NOW - timedelta(hours=1), lane="single")

        first_page = self.client.get(
            "/api/v1/site-probes/analytics/runs",
            params={"range": "24h", "limit": "2", "offset": "0"},
        )
        self.assertEqual(first_page.status_code, 200, first_page.text)
        body = first_page.json()
        self.assertEqual(body["total"], 4)
        self.assertEqual(body["limit"], 2)
        self.assertEqual(body["offset"], 0)
        self.assertEqual(body["window_start"], iso(NOW - timedelta(hours=24)))
        self.assertEqual(body["window_end"], iso(NOW))
        self.assertEqual(
            [item["run_id"] for item in body["items"]],
            ["sp-new", "sp-bbb"],
        )
        item = body["items"][1]
        self.assertEqual(
            set(item.keys()),
            {
                "run_id",
                "trigger",
                "started_at",
                "finished_at",
                "ok_standard",
                "elapsed_ms",
                "total",
                "completed",
                "counts",
                "site_abnormal",
                "availability",
            },
        )
        self.assertEqual(item["ok_standard"], "any_http")
        self.assertEqual(item["trigger"], "manual")
        self.assertEqual(item["elapsed_ms"], 800)
        self.assertEqual(item["completed"], 5)
        self.assertEqual(item["site_abnormal"], 1)
        self.assertEqual(item["availability"], 0.8)
        self.assertEqual(body["items"][0]["availability"], 0.0)
        self.assertEqual(body["items"][0]["counts"], counts_payload(probe_error=3))

        second_page = self.client.get(
            "/api/v1/site-probes/analytics/runs",
            params={"range": "24h", "limit": "2", "offset": "2"},
        ).json()
        self.assertEqual(
            [item["run_id"] for item in second_page["items"]],
            ["sp-aaa", "sp-old"],
        )
        manual = self.client.get(
            "/api/v1/site-probes/analytics/runs",
            params={"range": "24h", "trigger": "manual"},
        ).json()
        self.assertEqual(manual["total"], 2)
        self.assertEqual(
            [item["run_id"] for item in manual["items"]],
            ["sp-bbb", "sp-aaa"],
        )
        scheduled = self.client.get(
            "/api/v1/site-probes/analytics/runs",
            params={"range": "24h", "trigger": "scheduled"},
        ).json()
        self.assertEqual(
            [item["run_id"] for item in scheduled["items"]],
            ["sp-new", "sp-old"],
        )

    def test_run_sites_order_fields_in_sites_and_sensitive_filtering(self):
        db.insert_site_probe_sites(
            ["a.example.com", "b.example.com"], iso(NOW), iso(NOW)
        )
        sites = {site["host"]: int(site["id"]) for site in db.list_site_probe_sites()}
        result_a = {
            "verdict": "ok",
            "reasons": [],
            "elapsed_ms": 120,
            "dns": {"status": "skipped", "elapsed_ms": 0},
            "robots": {"elapsed_ms": 120},
        }
        result_b = {
            "verdict": "web_unreachable",
            "reasons": [
                {
                    "code": "web_unreachable",
                    "message": "目标站点无响应",
                    "secret_extra": "do-not-leak",
                }
            ],
            "elapsed_ms": 500,
            "proxy_url": "http://user:pass@127.0.0.1:7897",
            "robots": {"body": "SECRET_BODY"},
        }
        result_c = {
            "verdict": "probe_error",
            "reasons": [{"code": "doh_unavailable", "message": "DoH 不可用"}],
            "dns": {"status": "unavailable", "elapsed_ms": 30},
            "robots": {"skipped": False, "elapsed_ms": 70},
            "home": {"skipped": True, "elapsed_ms": 0},
        }
        seed_run(
            "sp-detail",
            NOW - timedelta(hours=1),
            counts=counts_payload(
                ok=1, web_unreachable=1, probe_error=1
            ),
            total=4,
            items=[
                item_row(
                    0,
                    "a.example.com",
                    site_id=sites["a.example.com"],
                    verdict="ok",
                    result=result_a,
                ),
                item_row(
                    1,
                    "b.example.com",
                    site_id=sites["b.example.com"],
                    verdict="web_unreachable",
                    result=result_b,
                ),
                item_row(
                    2,
                    "gone.example.com",
                    site_id=None,
                    verdict="probe_error",
                    result=result_c,
                ),
                item_row(
                    3,
                    "cancel.example.com",
                    site_id=None,
                    status="cancelled",
                    verdict="ok",
                    incomplete_reason="已取消，未执行",
                ),
            ],
        )
        # 删除 b.example.com 后，轮次快照仍保留且标记为已移出清单。
        db.delete_site_probe_sites([sites["b.example.com"]])

        response = self.client.get(
            "/api/v1/site-probes/analytics/runs/sp-detail/sites"
        )
        self.assertEqual(response.status_code, 200, response.text)
        text = response.text
        self.assertNotIn("proxy_url", text)
        self.assertNotIn("SECRET_BODY", text)
        self.assertNotIn("do-not-leak", text)
        self.assertNotIn("secret_extra", text)
        body = response.json()
        self.assertEqual(body["run"]["run_id"], "sp-detail")
        self.assertEqual(body["run"]["total"], 4)
        self.assertEqual(body["run"]["completed"], 3)
        self.assertEqual(body["run"]["site_abnormal"], 1)
        self.assertEqual(body["run"]["availability"], round(1 / 3, 4))
        items = body["items"]
        self.assertEqual(
            [item["host"] for item in items],
            [
                "a.example.com",
                "b.example.com",
                "gone.example.com",
                "cancel.example.com",
            ],
        )
        self.assertEqual(
            set(items[0].keys()),
            {
                "site_id",
                "host",
                "in_sites",
                "status",
                "verdict",
                "ok_standard",
                "reasons",
                "elapsed_ms",
            },
        )
        self.assertEqual(items[0]["ok_standard"], "any_http")
        self.assertEqual(items[0]["site_id"], sites["a.example.com"])
        self.assertTrue(items[0]["in_sites"])
        self.assertEqual(items[0]["status"], "done")
        self.assertEqual(items[0]["verdict"], "ok")
        self.assertEqual(items[0]["reasons"], [])
        self.assertEqual(items[0]["elapsed_ms"], 120)
        self.assertFalse(items[1]["in_sites"])
        self.assertEqual(items[1]["verdict"], "web_unreachable")
        self.assertEqual(
            items[1]["reasons"],
            [{"code": "web_unreachable", "message": "目标站点无响应"}],
        )
        self.assertEqual(items[1]["elapsed_ms"], 500)
        self.assertIsNone(items[2]["site_id"])
        self.assertFalse(items[2]["in_sites"])
        self.assertEqual(items[2]["verdict"], "probe_error")
        self.assertEqual(
            items[2]["reasons"],
            [{"code": "doh_unavailable", "message": "DoH 不可用"}],
        )
        self.assertEqual(items[2]["elapsed_ms"], 100)
        self.assertEqual(items[3]["status"], "cancelled")
        self.assertEqual(items[3]["verdict"], "")
        self.assertEqual(items[3]["reasons"], [])
        self.assertEqual(items[3]["elapsed_ms"], 0)

        missing = self.client.get(
            "/api/v1/site-probes/analytics/runs/sp-missing/sites"
        )
        self.assertEqual(missing.status_code, 404)
        self.assertIsInstance(missing.json()["detail"], str)
        seed_run("sp-selected", NOW - timedelta(hours=1), scope="selected")
        seed_run("sp-cancelled", NOW - timedelta(hours=1), status="cancelled")
        seed_run("sp-retry", NOW - timedelta(hours=1), retry_of="sp-detail")
        for run_id in ("sp-selected", "sp-cancelled", "sp-retry"):
            excluded = self.client.get(
                f"/api/v1/site-probes/analytics/runs/{run_id}/sites"
            )
            self.assertEqual(excluded.status_code, 404, excluded.text)
            self.assertIsInstance(excluded.json()["detail"], str)

        # 只读：分析请求不新增审计记录。
        audit_before = len(db.list_audit(limit=200))
        self.client.get("/api/v1/site-probes/analytics/availability")
        self.client.get("/api/v1/site-probes/analytics/runs")
        self.client.get("/api/v1/site-probes/analytics/runs/sp-detail/sites")
        self.assertEqual(len(db.list_audit(limit=200)), audit_before)


if __name__ == "__main__":
    unittest.main()
