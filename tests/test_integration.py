"""
End-to-End Integration Tests for SHOEX REST APIs, Security (X-API-Key, Session, CSRF),
BackgroundTasks -> OrderLogs lifecycle, and Web SSR pages against live SHOEX_DB.
Guarantees zero residue: any test order created during testing is deleted in tearDown
so the 10-table sample dataset counts remain 100% unchanged.
"""
from __future__ import annotations

import re
import unittest

from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app


class TestShoexIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(app)
        cls.api_headers = {"X-API-Key": settings.APP_API_KEY}

    def test_01_health_and_public_catalog_apis(self) -> None:
        health = self.client.get("/api/v1/health")
        self.assertEqual(health.status_code, 200)
        body = health.json()
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["database_status"], "connected")

        cats = self.client.get("/api/v1/categories")
        self.assertEqual(cats.status_code, 200)
        self.assertEqual(len(cats.json()), 5)

        prods = self.client.get("/api/v1/products")
        self.assertEqual(prods.status_code, 200)
        self.assertEqual(len(prods.json()), 10)

    def test_02_api_key_security_enforcement(self) -> None:
        # Missing X-API-Key must be rejected with 401
        unauth = self.client.get("/api/v1/orders")
        self.assertEqual(unauth.status_code, 401)

        wrong_key = self.client.get("/api/v1/orders", headers={"X-API-Key": "wrong-key"})
        self.assertEqual(wrong_key.status_code, 401)

        # Valid X-API-Key succeeds
        auth_ok = self.client.get("/api/v1/orders", headers=self.api_headers)
        self.assertEqual(auth_ok.status_code, 200)
        self.assertGreaterEqual(len(auth_ok.json()), 4)

    def test_03_high_priority_order_triggers_background_task_and_order_logs(self) -> None:
        created_order_id: int | None = None
        try:
            payload = {
                "customer_name": "Khách VIP Kiểm Thử Tự Động",
                "product_description": (
                    "Air Jordan 1 Retro High OG Chicago (Size 42) x2 đôi - Tổng 11.000.000đ. "
                    "Khách VIP yêu cầu giao gấp hỏa tốc trong ngày kịp sự kiện sinh nhật!"
                ),
                "status": "Pending",
                "customer_email": "vip.autotest@shoex.vn",
                "total_amount": "11000000.00",
            }
            resp = self.client.post("/api/v1/orders", json=payload, headers=self.api_headers)
            self.assertEqual(resp.status_code, 201, resp.text)
            order_data = resp.json()
            created_order_id = order_data["order_id"]

            # 1. Verify ML .pkl classified priority as High
            self.assertEqual(order_data["priority"], "High")

            # 2. Fetch order detail after BackgroundTasks finishes and verify OrderLogs is COMPLETED
            detail_resp = self.client.get(f"/api/v1/orders/{created_order_id}", headers=self.api_headers)
            self.assertEqual(detail_resp.status_code, 200)
            detail_data = detail_resp.json()
            self.assertTrue(len(detail_data["logs"]) >= 1)
            latest_log = detail_data["logs"][0]
            self.assertEqual(latest_log["log_status"], "COMPLETED")
            self.assertIn(latest_log["email_source"], {"OPENAI", "FALLBACK"})
            self.assertTrue(bool(latest_log["email_subject"]))
            self.assertTrue(bool(latest_log["email_content"]))
            self.assertGreaterEqual(latest_log["attempt_count"], 1)

            # 3. Test PUT update order status
            upd_resp = self.client.put(
                f"/api/v1/orders/{created_order_id}",
                json={"status": "Confirmed"},
                headers=self.api_headers,
            )
            self.assertEqual(upd_resp.status_code, 200)
            self.assertEqual(upd_resp.json()["status"], "Confirmed")

        finally:
            if created_order_id is not None:
                del_resp = self.client.delete(f"/api/v1/orders/{created_order_id}", headers=self.api_headers)
                self.assertEqual(del_resp.status_code, 200)

    def test_04_web_ssr_pages_csrf_and_zero_secret_exposure(self) -> None:
        # 1. Storefront home & product detail pages render 200 and contain zero API keys
        home = self.client.get("/")
        self.assertEqual(home.status_code, 200)
        self.assertNotIn(settings.APP_API_KEY, home.text)

        prod_page = self.client.get("/products/1")
        self.assertEqual(prod_page.status_code, 200)
        self.assertIn("Nike Air Zoom Pegasus 40", prod_page.text)
        self.assertNotIn(settings.APP_API_KEY, prod_page.text)

        # 2. CSRF protection blocks POST /login without csrf_token
        no_csrf = self.client.post("/login", data={"email": "admin@shoex.vn", "password": "admin123"})
        self.assertEqual(no_csrf.status_code, 403)

        # 3. Valid login with CSRF token grants access to Admin Portal
        login_get = self.client.get("/login")
        self.assertEqual(login_get.status_code, 200)
        match = re.search(r'name="csrf_token"\s+value="([^"]+)"', login_get.text)
        self.assertIsNotNone(match)
        csrf_token = match.group(1)  # type: ignore[union-attr]

        login_post = self.client.post(
            "/login",
            data={
                "csrf_token": csrf_token,
                "email": "admin@shoex.vn",
                "password": "admin123",
                "next_url": "/admin",
            },
            follow_redirects=True,
        )
        self.assertEqual(login_post.status_code, 200)
        self.assertIn("SHOEX ADMIN", login_post.text)
        self.assertNotIn(settings.APP_API_KEY, login_post.text)

        # 4. Admin sub-pages render properly
        for path in ("/admin/orders", "/admin/order-logs", "/admin/products", "/admin/categories", "/admin/customers"):
            r = self.client.get(path)
            self.assertEqual(r.status_code, 200, f"Failed on {path}")
            self.assertNotIn(settings.APP_API_KEY, r.text)


if __name__ == "__main__":
    unittest.main()
