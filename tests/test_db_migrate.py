# -*- coding: utf-8 -*-
"""旧库 schema 迁移回归测试：audit_log 缺 kind 列的旧 cf_web.db 不得挂接口。

回归用户报障：sqlite3.OperationalError: no such column: kind。
"""

from __future__ import annotations

import os
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from webui.backend import db  # noqa: E402


def make_old_db() -> str:
    tmp = tempfile.mkdtemp(prefix="cf_oldb_test_")
    cfg = os.path.join(tmp, "cf_config.json")
    with open(cfg, "w", encoding="utf-8") as fh:
        fh.write('{"accounts":{"u":{"cf_api_token":"dummy"}}}')
    c = sqlite3.connect(os.path.join(tmp, "cf_web.db"))
    c.execute(
        "CREATE TABLE audit_log(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, account TEXT)"
    )
    c.execute("INSERT INTO audit_log(ts, account) VALUES('t0', 'u')")
    c.execute("CREATE TABLE jobs_history(id TEXT PRIMARY KEY, mode TEXT, status TEXT)")
    c.commit()
    c.close()
    return cfg


def make_legacy_jobs_db() -> str:
    tmp = tempfile.mkdtemp(prefix="cf_oldjobs_test_")
    cfg = os.path.join(tmp, "cf_config.json")
    with open(cfg, "w", encoding="utf-8") as fh:
        fh.write('{"accounts":{"u":{"cf_api_token":"dummy"}}}')
    c = sqlite3.connect(os.path.join(tmp, "cf_web.db"))
    c.execute(
        "CREATE TABLE jobs_history("
        "job_id TEXT PRIMARY KEY, label TEXT, kind TEXT, status TEXT,"
        " exit_code INTEGER, created_at TEXT, finished_at TEXT,"
        " id TEXT, mode TEXT, accounts TEXT)"
    )
    c.execute(
        "INSERT INTO jobs_history(job_id, label, kind, status, exit_code, created_at, finished_at)"
        " VALUES('job-old', 'legacy', 'preview', 'done', 0, 't0', 't1')"
    )
    c.commit()
    c.close()
    return cfg


class OldDbMigrateTest(unittest.TestCase):
    def test_missing_columns_migrated_and_data_kept(self):
        db.init_db(make_old_db())
        rows = db.list_audit(10)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["account"], "u")
        self.assertIn("kind", rows[0])
        self.assertEqual(db.list_history(10), [])
        db.audit("execute", account="u")
        self.assertEqual(len(db.list_audit(10)), 2)

    def test_legacy_job_id_primary_key_migrated(self):
        db.init_db(make_legacy_jobs_db())
        rows = db.list_history(10)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["id"], "job-old")
        self.assertEqual(rows[0]["mode"], "preview")
        db.upsert_history(
            {
                "id": "job-new",
                "mode": "execute",
                "status": "done",
                "label": "new",
                "accounts": "u",
                "exit_code": 0,
                "created_at": "t2",
                "finished_at": "t3",
            }
        )
        db.upsert_history(
            {
                "id": "job-new",
                "mode": "execute",
                "status": "failed",
                "label": "new",
                "accounts": "u",
                "exit_code": 1,
                "created_at": "t2",
                "finished_at": "t4",
            }
        )
        rows = db.list_history(10)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["id"], "job-new")
        self.assertEqual(rows[0]["status"], "failed")

    def test_legacy_zone_directory_settings_get_sync_speed_defaults(self):
        tmp = tempfile.mkdtemp(prefix="cf_oldsyncspeed_test_")
        cfg = os.path.join(tmp, "cf_config.json")
        with open(cfg, "w", encoding="utf-8") as fh:
            fh.write('{"accounts":{"u":{"cf_api_token":"dummy"}}}')
        path = os.path.join(tmp, "cf_web.db")
        conn = sqlite3.connect(path)
        try:
            conn.execute(
                "CREATE TABLE zone_directory_settings("
                "id INTEGER PRIMARY KEY CHECK (id = 1),"
                " auto_sync_enabled INTEGER NOT NULL DEFAULT 0,"
                " auto_sync_interval_minutes INTEGER NOT NULL DEFAULT 60,"
                " updated_at TEXT NOT NULL DEFAULT '')"
            )
            conn.execute(
                "INSERT INTO zone_directory_settings("
                "id, auto_sync_enabled, auto_sync_interval_minutes, updated_at)"
                " VALUES(1, 1, 15, 't0')"
            )
            conn.commit()
        finally:
            conn.close()
        db.init_db(cfg)
        restored = db.get_zone_directory_settings()
        self.assertIsNotNone(restored)
        self.assertTrue(restored["auto_sync_enabled"])
        self.assertEqual(restored["auto_sync_interval_minutes"], 15)
        self.assertEqual(restored["sync_account_workers"], 8)
        self.assertEqual(restored["sync_request_interval"], 0.5)
        updated = db.upsert_zone_directory_settings(
            auto_sync_enabled=True,
            auto_sync_interval_minutes=15,
            sync_account_workers=12,
            sync_request_interval=0.25,
            updated_at="t1",
        )
        self.assertEqual(updated["sync_account_workers"], 12)
        self.assertEqual(updated["sync_request_interval"], 0.25)

    def test_site_probe_tables_created_on_old_db(self):
        cfg = make_old_db()
        path = db.init_db(cfg)
        conn = sqlite3.connect(path)
        try:
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
        finally:
            conn.close()
        self.assertTrue(
            {
                "site_probe_sites",
                "site_probe_runs",
                "site_probe_results",
                "site_probe_settings",
                "site_probe_proxies",
                "audit_log",
                "jobs_history",
            }.issubset(tables)
        )
        # 旧表数据保留，拨测表可正常写入。
        self.assertEqual(len(db.list_audit(10)), 1)
        site = db.insert_site_probe_site(
            "example.com", "旧库迁移", True, "t0", "t0"
        )
        self.assertIsNotNone(site)
        self.assertEqual(
            db.get_site_probe_settings(), None
        )
        saved = db.upsert_site_probe_settings(
            schedule_enabled=True,
            schedule_interval_minutes=30,
            egress_mode="proxy",
            doh_provider="google",
            probe_mode="minimal",
            probe_concurrency=24,
            updated_at="t1",
        )
        self.assertTrue(saved["schedule_enabled"])
        self.assertEqual(saved["probe_mode"], "minimal")
        self.assertEqual(saved["probe_concurrency"], 24)
        stored = db.get_site_probe_settings()
        self.assertIsNotNone(stored)
        self.assertEqual(stored["doh_provider"], "google")
        self.assertEqual(stored["probe_concurrency"], 24)
        self.assertEqual(site["probe_path_override"], "")

    def test_existing_site_probe_tables_add_probe_mode_and_proxies(self):
        tmp = tempfile.mkdtemp(prefix="cf_oldprobe_test_")
        cfg = os.path.join(tmp, "cf_config.json")
        with open(cfg, "w", encoding="utf-8") as fh:
            fh.write('{"accounts":{"u":{"cf_api_token":"dummy"}}}')
        path = os.path.join(tmp, "cf_web.db")
        conn = sqlite3.connect(path)
        try:
            conn.execute(
                "CREATE TABLE site_probe_runs("
                "id TEXT PRIMARY KEY, trigger TEXT NOT NULL, status TEXT NOT NULL,"
                " scope TEXT NOT NULL, egress_mode TEXT NOT NULL, doh_provider TEXT NOT NULL,"
                " total INTEGER NOT NULL, counts_json TEXT NOT NULL,"
                " started_at TEXT NOT NULL, finished_at TEXT NOT NULL,"
                " elapsed_ms INTEGER NOT NULL, error TEXT NOT NULL DEFAULT '')"
            )
            conn.execute(
                "INSERT INTO site_probe_runs("
                "id, trigger, status, scope, egress_mode, doh_provider, total,"
                " counts_json, started_at, finished_at, elapsed_ms, error)"
                " VALUES('sp-old','manual','done','all','direct','cloudflare',1,"
                "'{}','t0','t1',1,'')"
            )
            conn.execute(
                "CREATE TABLE site_probe_settings("
                "id INTEGER PRIMARY KEY CHECK (id = 1),"
                " schedule_enabled INTEGER NOT NULL DEFAULT 0,"
                " schedule_interval_minutes INTEGER NOT NULL DEFAULT 60,"
                " egress_mode TEXT NOT NULL DEFAULT 'direct',"
                " doh_provider TEXT NOT NULL DEFAULT 'cloudflare',"
                " probe_mode TEXT NOT NULL DEFAULT 'head',"
                " updated_at TEXT NOT NULL DEFAULT '')"
            )
            conn.execute(
                "INSERT INTO site_probe_settings("
                "id, schedule_enabled, schedule_interval_minutes, egress_mode,"
                " doh_provider, probe_mode, updated_at)"
                " VALUES(1,1,30,'direct','google','head','t0')"
            )
            conn.commit()
        finally:
            conn.close()
        db.init_db(cfg)
        restored = db.get_site_probe_settings()
        self.assertIsNotNone(restored)
        self.assertTrue(restored["schedule_enabled"])
        self.assertEqual(restored["probe_mode"], "minimal")
        self.assertEqual(restored["probe_concurrency"], 32)
        self.assertEqual(restored["single_probe_concurrency"], 4)
        latest = db.get_latest_site_probe_run()
        self.assertIsNotNone(latest)
        self.assertEqual(latest["probe_mode"], "minimal")
        self.assertEqual(latest["concurrency"], 4)
        self.assertEqual(latest["lane"], "batch")
        self.assertEqual(db.list_site_probe_proxies(), [])
        # 一次性迁移后用户再次显式选择 head 不会被后续初始化重置。
        db.upsert_site_probe_settings(
            schedule_enabled=True,
            schedule_interval_minutes=30,
            egress_mode="direct",
            doh_provider="google",
            probe_mode="head",
            probe_concurrency=16,
            single_probe_concurrency=7,
            updated_at="t2",
        )
        db.init_db(cfg)
        restored_again = db.get_site_probe_settings()
        self.assertIsNotNone(restored_again)
        self.assertEqual(restored_again["probe_mode"], "head")
        self.assertEqual(restored_again["probe_concurrency"], 16)
        self.assertEqual(restored_again["single_probe_concurrency"], 7)


if __name__ == "__main__":
    unittest.main()
