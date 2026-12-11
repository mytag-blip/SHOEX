"""
End-to-End Integration Tests for SHOEX REST APIs, Security (X-API-Key, Session, CSRF, RBAC),
Async BackgroundTasks -> OrderLogs lifecycle, and Web SSR pages against live SHOEX_DB.
Guarantees zero residue: any test records created during testing are deleted in finally blocks
so existing database data remains 100% untouched.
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

    def _get_csrf(self, client: TestClient, path: str = "/login") -> str:
        resp = client.get(path)
        self.assertEqual(resp.status_code, 200)
        match = re.search(r'name="csrf_token"\s+value="([^"]+)"', resp.text)
        self.assertIsNotNone(match, f"CSRF token not found on {path}")
        return match.group(1)  # type: ignore[union-attr]

    def test_01_health_and_public_catalog_apis(self) -> None:
        health = self.client.get("/api/v1/health")
        self.assertEqual(health.status_code, 200)
        body = health.json()
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["database_status"], "connected")
        self.assertIn(body["ml_model"], {"RandomForestClassifier", "LogisticRegression", "DecisionTreeClassifier"})

        cats = self.client.get("/api/v1/categories")
        self.assertEqual(cats.status_code, 200)
        self.assertGreaterEqual(len(cats.json()), 5)

        prods = self.client.get("/api/v1/products")
        self.assertEqual(prods.status_code, 200)
        self.assertGreaterEqual(len(prods.json()), 10)

    def test_02_api_key_security_and_ml_predict_endpoint(self) -> None:
        # Missing X-API-Key must be rejected with 401
        unauth = self.client.get("/api/v1/orders")
        self.assertEqual(unauth.status_code, 401)

        wrong_key = self.client.get("/api/v1/orders", headers={"X-API-Key": "wrong-key"})
        self.assertEqual(wrong_key.status_code, 401)

        # Valid X-API-Key succeeds
        auth_ok = self.client.get("/api/v1/orders", headers=self.api_headers)
        self.assertEqual(auth_ok.status_code, 200)
        self.assertGreaterEqual(len(auth_ok.json()), 4)

        # Async ML predict-priority endpoint
        pred = self.client.post(
            "/api/v1/ai/predict-priority",
            json={"product_description": "Khách VIP yêu cầu giao gấp hỏa tốc trong ngày kịp sự kiện!"},
            headers=self.api_headers,
        )
        self.assertEqual(pred.status_code, 200)
        pred_body = pred.json()
        self.assertEqual(pred_body["priority"], "High")
        self.assertGreater(pred_body["confidence"], 0.5)

    def test_03_high_priority_order_triggers_async_background_task_and_retry(self) -> None:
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

            # 2. Fetch order detail after Async BackgroundTasks finishes and verify OrderLogs is COMPLETED
            detail_resp = self.client.get(f"/api/v1/orders/{created_order_id}", headers=self.api_headers)
            self.assertEqual(detail_resp.status_code, 200)
            detail_data = detail_resp.json()
            self.assertTrue(len(detail_data["logs"]) >= 1)
            latest_log = detail_data["logs"][0]
            log_id = latest_log["log_id"]
            self.assertEqual(latest_log["log_status"], "COMPLETED")
            self.assertIn(latest_log["email_source"], {"OPENAI", "FALLBACK"})
            self.assertTrue(bool(latest_log["email_subject"]))
            self.assertTrue(bool(latest_log["email_content"]))
            self.assertGreaterEqual(latest_log["attempt_count"], 1)

            # 3. Verify Retry OrderLog endpoint increments attempt_count cleanly
            retry_resp = self.client.post(f"/api/v1/order-logs/{log_id}/retry", headers=self.api_headers)
            self.assertEqual(retry_resp.status_code, 200)
            after_retry = self.client.get(f"/api/v1/orders/{created_order_id}", headers=self.api_headers).json()
            self.assertGreaterEqual(after_retry["logs"][0]["attempt_count"], 2)
            self.assertEqual(after_retry["logs"][0]["log_status"], "COMPLETED")

            # 4. Test PUT update order status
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

    def test_04_web_ssr_pages_csrf_admin_and_zero_secret_exposure(self) -> None:
        admin_client = TestClient(app)

        # 1. Storefront home, product listing with price filters, & product detail pages
        home = admin_client.get("/")
        self.assertEqual(home.status_code, 200)
        self.assertNotIn(settings.APP_API_KEY, home.text)

        listing = admin_client.get("/products?min_price=1000000&max_price=6000000&page_size=4")
        self.assertEqual(listing.status_code, 200)
        self.assertIn("min_price=1000000", listing.text)
        self.assertIn("max_price=6000000", listing.text)

        prod_page = admin_client.get("/products/1")
        self.assertEqual(prod_page.status_code, 200)
        self.assertIn("Nike Air Zoom Pegasus 40", prod_page.text)
        self.assertNotIn(settings.APP_API_KEY, prod_page.text)

        # 2. CSRF protection blocks POST /login without csrf_token
        no_csrf = admin_client.post("/login", data={"email": "admin@shoex.vn", "password": "admin123"})
        self.assertEqual(no_csrf.status_code, 403)

        # 3. Valid admin login with CSRF token grants access to Admin Portal
        csrf_token = self._get_csrf(admin_client, "/login")
        login_post = admin_client.post(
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
            r = admin_client.get(path)
            self.assertEqual(r.status_code, 200, f"Failed on {path}")
            self.assertNotIn(settings.APP_API_KEY, r.text)

    def test_05_customer_rbac_open_redirect_and_profile_page(self) -> None:
        cust_client = TestClient(app)
        csrf_token = self._get_csrf(cust_client, "/login")

        # Open redirect attempt with //evil.com must redirect to "/" instead of external URL
        login_resp = cust_client.post(
            "/login",
            data={
                "csrf_token": csrf_token,
                "email": "minh.nguyen@gmail.com",
                "password": "customer123",
                "next_url": "//evil.com/steal",
            },
            follow_redirects=False,
        )
        self.assertEqual(login_resp.status_code, 303)
        self.assertEqual(login_resp.headers["location"], "/")

        # Customer accessing /admin must receive 403 Forbidden HTML error page
        forbidden = cust_client.get("/admin")
        self.assertEqual(forbidden.status_code, 403)
        self.assertIn("Không Có Quyền Truy Cập", forbidden.text)

        # Customer can view /my-orders and /cart
        my_orders = cust_client.get("/my-orders")
        self.assertEqual(my_orders.status_code, 200)
        self.assertIn("SHOEX MEMBER PROFILE", my_orders.text)

        cart_page = cust_client.get("/cart")
        self.assertEqual(cart_page.status_code, 200)

    def test_06_api_error_handling_duplicate_and_not_found(self) -> None:
        # Non-existent order returns 404
        r404 = self.client.get("/api/v1/orders/999999", headers=self.api_headers)
        self.assertEqual(r404.status_code, 404)

        # Duplicate SKU returns 400/409 (not 500)
        dup_prod = self.client.post(
            "/api/v1/products",
            json={
                "category_id": 1,
                "sku": "SHX-RUN-001",
                "name": "Duplicate Test Shoe",
                "brand": "Nike",
                "base_price": "2000000.00",
                "description": "Test duplicate SKU protection",
            },
            headers=self.api_headers,
        )
        self.assertIn(dup_prod.status_code, (400, 409))


if __name__ == "__main__":
    unittest.main()
