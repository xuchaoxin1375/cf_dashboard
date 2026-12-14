# -*- coding: utf-8 -*-
"""WebUI 访问口令修改回归测试（标准库 unittest + FastAPI TestClient）。"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from webui.backend import deps  # noqa: E402
from webui.backend.app import create_app  # noqa: E402
from webui.backend.auth_store import (  # noqa: E402
    AuthFileError,
    load_record,
    save_record,
    validate_password,
)

CONFIG_JSON = '{"accounts":{"t1":{"cf_api_token":"secret-token-1234567890"}}}'


def make_config(directory: str) -> str:
    path = os.path.join(directory, "cf_config.json")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(CONFIG_JSON)
    return path


class PasswordChangeTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="cf_web_auth_")
        self.cfg = make_config(self.tmp.name)
        self.auth_file = os.path.join(self.tmp.name, "auth.json")
        deps.configure(self.cfg, password="old-pass", auth_file=self.auth_file)
        from fastapi.testclient import TestClient

        self.client = TestClient(create_app(""))

    def tearDown(self) -> None:
        deps.configure(self.cfg)
        self.tmp.cleanup()

    def test_requires_auth_and_rejects_wrong_current(self) -> None:
        self.assertEqual(self.client.get("/api/v1/meta").status_code, 401)
        headers = {"X-Auth-Token": "old-pass"}
        self.assertEqual(
            self.client.get("/api/v1/meta", headers=headers).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(
                "/api/v1/auth/password",
                json={
                    "current_password": "wrong-pass",
                    "new_password": "new-pass-123",
                },
                headers=headers,
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.get("/api/v1/meta", headers=headers).status_code,
            200,
        )

    def test_rejects_short_or_same_password(self) -> None:
        headers = {"X-Auth-Token": "old-pass"}
        response = self.client.post(
            "/api/v1/auth/password",
            json={"current_password": "old-pass", "new_password": "short"},
            headers=headers,
        )
        self.assertEqual(response.status_code, 400)
        response = self.client.post(
            "/api/v1/auth/password",
            json={
                "current_password": "old-pass",
                "new_password": "old-pass",
            },
            headers=headers,
        )
        self.assertEqual(response.status_code, 400)

    def test_change_persists_and_invalidates_old_token(self) -> None:
        headers = {"X-Auth-Token": "old-pass"}
        new_password = "new-pass-123"
        response = self.client.post(
            "/api/v1/auth/password",
            json={
                "current_password": "old-pass",
                "new_password": new_password,
            },
            headers=headers,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["ok"], True)
        self.assertTrue(os.path.exists(self.auth_file))

        with open(self.auth_file, encoding="utf-8") as handle:
            content = handle.read()
        self.assertIn("pbkdf2_sha256", content)
        self.assertNotIn("old-pass", content)
        self.assertNotIn(new_password, content)
        record = load_record(self.auth_file)
        self.assertIsNotNone(record)
        assert record is not None
        self.assertTrue(record.verify(new_password))
        self.assertFalse(record.verify("old-pass"))

        self.assertEqual(
            self.client.get("/api/v1/meta", headers=headers).status_code,
            401,
        )
        new_headers = {"X-Auth-Token": new_password}
        self.assertEqual(
            self.client.get("/api/v1/meta", headers=new_headers).status_code,
            200,
        )

        deps.configure(self.cfg, auth_file=self.auth_file)
        from fastapi.testclient import TestClient

        client = TestClient(create_app(""))
        self.assertEqual(
            client.get("/api/v1/meta", headers=headers).status_code, 401
        )
        self.assertEqual(
            client.get("/api/v1/meta", headers=new_headers).status_code, 200
        )

    def test_auth_file_is_required_to_be_valid(self) -> None:
        bad_file = os.path.join(self.tmp.name, "bad-auth.json")
        with open(bad_file, "w", encoding="utf-8") as handle:
            handle.write("{not-json")
        with self.assertRaises(AuthFileError):
            deps.configure(self.cfg, auth_file=bad_file)

    def test_validate_password(self) -> None:
        self.assertEqual(validate_password("1234567"), "口令至少 8 个字符")
        self.assertIsNone(validate_password("12345678"))
        self.assertIsNone(validate_password("  12345678  "))
        with self.assertRaises(ValueError):
            save_record(os.path.join(self.tmp.name, "short.json"), "short")

    def test_auth_file_does_not_store_plaintext(self) -> None:
        path = os.path.join(self.tmp.name, "saved.json")
        save_record(path, "saved-pass-123")
        with open(path, encoding="utf-8") as handle:
            content = handle.read()
        data = json.loads(content)
        self.assertEqual(data["algorithm"], "pbkdf2_sha256")
        self.assertNotIn("saved-pass-123", content)


if __name__ == "__main__":
    unittest.main()
