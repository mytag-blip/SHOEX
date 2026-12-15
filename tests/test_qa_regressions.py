"""
Regression tests for the 24 issues of docs/QA_REPORT_2026-12-15.md (Isolated In-Memory SQLite ONLY).
Each test name starts with the report's issue number.
"""
from __future__ import annotations

import os
import random
import re
import subprocess
import sys
import unittest
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core import login_guard
from app.core.config import settings
from app.core.database import Base, get_db
from app.core.security import hash_password
from app.main import app
from app.models import Cart, CartItem, Category, Order, Product, ProductReview, ProductVariant, User
from app.services import order_service, payment_service
from scripts.seed_demo_data import seed

ROOT = Path(__file__).resolve().parent.parent


class TestQARegressions(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        cls.queries = 0

        @event.listens_for(cls.engine, "before_cursor_execute")
        def _count(*_a, **_k):
            cls.queries += 1

        Base.metadata.create_all(cls.engine)
        cls.S = sessionmaker(bind=cls.engine, autoflush=False, expire_on_commit=False)
        with cls.S() as db:
            for i, slug in enumerate(["giay-chay-bo", "giay-sneaker-lifestyle", "giay-bong-ro", "giay-da-bong",
                                      "giay-cong-so-casual"]):
                db.add(Category(name=f"Danh mục {i}", slug=slug, is_active=True))
            db.add_all([
                User(full_name="QA Admin", email="qa_admin@shoex.vn", password_hash=hash_password("admin123"),
                     role="admin", is_active=True),
                User(full_name="Khách A", email="a@shoex.vn", password_hash=hash_password("customer123"),
                     phone="0901111111", default_address="1 Lê Lợi, Quận 1, HCM", role="customer", is_active=True),
            ])
            db.commit()
            seed(db, random.Random(9))
            cls.user_a = db.scalars(select(User).where(User.email == "a@shoex.vn")).one().user_id

        def override():
            db = cls.S()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override

    @classmethod
    def tearDownClass(cls) -> None:
        app.dependency_overrides.pop(get_db, None)
        login_guard.reset()
        cls.engine.dispose()

    def setUp(self) -> None:
        login_guard.reset()
        with self.S() as db:
            for item in db.scalars(select(CartItem)).all():
                db.delete(item)
            db.commit()

    # ---- helpers -------------------------------------------------------------------------
    @staticmethod
    def csrf(html: str) -> str:
        return re.search(r'name="csrf_token"\s+value="([^"]+)"', html).group(1)

    def client(self, email: str | None = None, password: str = "customer123") -> TestClient:
        c = TestClient(app, raise_server_exceptions=False)
        if email:
            r = c.post("/login", data={"csrf_token": self.csrf(c.get("/login").text), "email": email,
                                       "password": password}, follow_redirects=False)
            self.assertEqual(r.status_code, 303, r.text[:200])
        return c

    def variant(self, min_stock: int = 5) -> ProductVariant:
        with self.S() as db:
            return db.scalars(select(ProductVariant).join(Product).where(
                ProductVariant.stock >= min_stock, Product.is_active == True)).first()  # noqa: E712

    def add_to_cart(self, c: TestClient, variant_id: int, qty: int = 1):
        return c.post("/cart/add", data={"csrf_token": self.csrf(c.get("/cart").text), "variant_id": str(variant_id),
                                         "quantity": str(qty)}, follow_redirects=False)

    def checkout(self, c: TestClient, **overrides):
        data = {"csrf_token": self.csrf(c.get("/checkout").text), "customer_name": "Khách A",
                "customer_email": "a@shoex.vn", "customer_phone": "0901111111",
                "shipping_address": "1 Lê Lợi, Quận 1, HCM", "payment_method": "COD", "customer_note": ""}
        data.update(overrides)
        return c.post("/checkout", data=data, follow_redirects=False)

    def place_order(self, c: TestClient, qty: int = 2, **overrides) -> tuple[int, int]:
        v = self.variant(qty + 2)
        self.add_to_cart(c, v.variant_id, qty)
        r = self.checkout(c, **overrides)
        self.assertEqual(r.status_code, 303)
        return int(r.headers["location"].rsplit("/", 1)[-1].split("?")[0]) if "my-orders" in r.headers["location"] else -1, v.variant_id

    # ---- 1. default secrets ----------------------------------------------------------------------
    def test_01_production_refuses_default_secrets(self) -> None:
        env = dict(os.environ, APP_ENV="production", SECRET_KEY="", APP_API_KEY="")
        env.pop("VERCEL", None)
        proc = subprocess.run([sys.executable, "-c", "import app.main"], cwd=ROOT, env=env, capture_output=True, text=True,
                              timeout=120)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("Refusing to start in production", proc.stderr)

    # ---- 2 & 5. payment gateway hardening -------------------------------------------------------
    def test_02_demo_gateway_disabled_in_production(self) -> None:
        with patch.object(settings, "APP_ENV", "production"):
            self.assertEqual(payment_service.mode(), "disabled")
            self.assertFalse(payment_service.is_available())
            self.assertFalse(payment_service.verify({"vnp_TxnRef": "1", "vnp_SecureHash": "ab"}))
            c = TestClient(app, raise_server_exceptions=False)
            r = c.get("/payment/demo-gateway", follow_redirects=False)
            self.assertEqual(r.status_code, 303)
        self.assertEqual(payment_service.mode(), "demo")

    def test_05_host_header_cannot_change_return_url(self) -> None:
        c = self.client("a@shoex.vn")
        v = self.variant()
        self.add_to_cart(c, v.variant_id)
        r = c.post("/checkout", data={"csrf_token": self.csrf(c.get("/checkout").text), "customer_name": "Khách A",
                                      "customer_phone": "0901111111", "shipping_address": "1 Lê Lợi, Quận 1, HCM",
                                      "payment_method": "VNPAY"}, headers={"host": "evil.example"}, follow_redirects=False)
        self.assertNotIn("evil.example", r.headers.get("location", ""))
        self.assertIn(r.headers.get("location"), ("/checkout",))
        with self.S() as db:  # no order was created for the rejected payment
            self.assertIsNone(db.scalars(select(Order).where(Order.payment_method == "VNPAY",
                                                             Order.user_id == self.user_a)).first())

    # ---- 3 & 13. cancel restores stock, status rules -------------------------------------------
    def test_03_cancel_restores_stock_and_sold_count(self) -> None:
        c = self.client("a@shoex.vn")
        with self.S() as db:
            v = self.variant(6)
            stock0, sold0 = v.stock, db.get(Product, v.product_id).sold_count
        self.add_to_cart(c, v.variant_id, 2)
        oid = int(self.checkout(c).headers["location"].rsplit("/", 1)[-1])
        with self.S() as db:
            order_service.update_order(db, oid, status="Cancelled")
        with self.S() as db:
            self.assertEqual(db.get(ProductVariant, v.variant_id).stock, stock0)
            self.assertEqual(db.get(Product, v.product_id).sold_count, sold0)

    def test_13_status_transitions(self) -> None:
        check = order_service.check_status_transition
        check("Pending", "Completed")  # forward jumps are allowed (small shop)
        check("Shipping", "Cancelled")
        for current, new in [("Cancelled", "Completed"), ("Completed", "Pending"), ("Shipping", "Pending"),
                             ("Completed", "Cancelled")]:
            with self.assertRaises(ValueError, msg=f"{current}->{new}"):
                check(current, new)

    # ---- 4. inactive products ---------------------------------------------------------------------
    def test_04_inactive_product_hidden_and_not_buyable(self) -> None:
        v = self.variant()
        c = self.client("a@shoex.vn")
        self.add_to_cart(c, v.variant_id)  # in the cart before it is discontinued
        with self.S() as db:
            db.get(Product, v.product_id).is_active = False
            db.commit()
        try:
            self.assertEqual(TestClient(app).get(f"/products/{v.product_id}", follow_redirects=False).status_code, 303)
            r = self.checkout(c)
            self.assertEqual(r.headers["location"], "/checkout")
            with self.S() as db:
                db.query(CartItem).delete()
                db.commit()
            self.add_to_cart(c, v.variant_id)
            with self.S() as db:
                self.assertEqual(db.query(CartItem).count(), 0)
            admin = self.client("qa_admin@shoex.vn", "admin123")
            self.assertEqual(admin.get(f"/products/{v.product_id}").status_code, 200)  # admins can still preview
        finally:
            with self.S() as db:
                db.get(Product, v.product_id).is_active = True
                db.commit()

    # ---- 6. checkout validation ---------------------------------------------------------------------
    def test_06_checkout_rejects_bad_input(self) -> None:
        c = self.client("a@shoex.vn")
        v = self.variant()
        self.add_to_cart(c, v.variant_id)
        with self.S() as db:
            before = db.query(Order).count()
        for field, value in [("customer_phone", "abc"), ("customer_phone", "1"), ("customer_name", "   "),
                             ("shipping_address", "   "), ("customer_email", "bad"), ("payment_method", "BITCOIN"),
                             ("customer_note", "x" * 600)]:
            r = self.checkout(c, **{field: value})
            self.assertEqual(r.headers["location"], "/checkout", f"{field}={value[:10]}")
        with self.S() as db:
            self.assertEqual(db.query(Order).count(), before)
            self.assertEqual(db.query(CartItem).count(), 1)  # the cart is kept

    # ---- 7. login lockout ----------------------------------------------------------------------------
    def test_07_login_lockout_after_repeated_failures(self) -> None:
        c = TestClient(app, raise_server_exceptions=False)
        for _ in range(settings.LOGIN_MAX_FAILURES):
            r = c.post("/login", data={"csrf_token": self.csrf(c.get("/login").text), "email": "a@shoex.vn",
                                       "password": "wrong-pass"}, follow_redirects=False)
            self.assertEqual(r.status_code, 401)
        r = c.post("/login", data={"csrf_token": self.csrf(c.get("/login").text), "email": "a@shoex.vn",
                                   "password": "customer123"}, follow_redirects=False)
        self.assertEqual(r.status_code, 429)
        self.assertIn("quá nhiều lần", r.text)

    # ---- 8. unpaid online orders expire --------------------------------------------------------------
    def test_08_unpaid_vnpay_order_expires_and_releases_stock(self) -> None:
        c = self.client("a@shoex.vn")
        v = self.variant(6)
        self.add_to_cart(c, v.variant_id, 2)
        r = self.checkout(c, payment_method="VNPAY")
        params = {k: x[0] for k, x in parse_qs(urlparse(r.headers["location"]).query).items()}
        oid = int(params["vnp_TxnRef"].split("-")[0])
        with self.S() as db:
            stock_after_order = db.get(ProductVariant, v.variant_id).stock
            db.get(Order, oid).created_at = datetime.utcnow() - timedelta(hours=2)
            db.commit()
            self.assertGreaterEqual(payment_service.expire_unpaid_orders(db), 1)
        with self.S() as db:
            self.assertEqual(db.get(Order, oid).status, "Cancelled")
            self.assertEqual(db.get(ProductVariant, v.variant_id).stock, stock_after_order + 2)
        # a fresh order is not expired
        self.add_to_cart(c, v.variant_id, 1)
        r = self.checkout(c, payment_method="VNPAY")
        fresh = int(parse_qs(urlparse(r.headers["location"]).query)["vnp_TxnRef"][0].split("-")[0])
        with self.S() as db:
            payment_service.expire_unpaid_orders(db)
            self.assertEqual(db.get(Order, fresh).status, "Pending")

    # ---- 9. COD risk never blocks on training --------------------------------------------------------
    def test_09_cod_risk_state_has_training_flag_placeholder(self) -> None:
        from app.ai import cod_risk

        placeholder = cod_risk._placeholder()
        self.assertIsNone(placeholder["model"])
        self.assertTrue(placeholder["training"])
        with self.S() as db:
            self.assertIn("samples", cod_risk.get_state(db))

    # ---- 10. registration validation ------------------------------------------------------------------
    def test_10_register_validation(self) -> None:
        for data in [{"password": "1"}, {"password": "onlyletters"}, {"email": "not-an-email"},
                     {"full_name": "   "}, {"phone": "abcxyz"}]:
            c = TestClient(app, raise_server_exceptions=False)
            body = {"csrf_token": self.csrf(c.get("/register").text), "full_name": "Người Mới",
                    "email": f"new{random.randint(1, 10**9)}@x.vn", "password": "Giay2026Moi", "phone": ""}
            body.update(data)
            r = c.post("/register", data=body, follow_redirects=False)
            self.assertEqual(r.status_code, 400, data)
        c = TestClient(app, raise_server_exceptions=False)
        ok = c.post("/register", data={"csrf_token": self.csrf(c.get("/register").text), "full_name": "Người Mới",
                                       "email": "valid.user@x.vn", "password": "Giay2026Moi", "phone": "0912 345 678"},
                    follow_redirects=False)
        self.assertEqual(ok.status_code, 303)
        with self.S() as db:
            self.assertEqual(db.scalars(select(User).where(User.email == "valid.user@x.vn")).one().phone, "0912345678")

    # ---- 11 & 22. admin product validation -----------------------------------------------------------
    def test_11_admin_product_validation(self) -> None:
        admin = self.client("qa_admin@shoex.vn", "admin123")
        tok = self.csrf(admin.get("/admin/products").text)
        with self.S() as db:
            cat = db.scalars(select(Category)).first().category_id
        cases = {"negative price": {"base_price": "-100"}, "price text": {"base_price": "abc"},
                 "orig < base": {"base_price": "5000000", "original_price": "100"}, "blank name": {"name": "   "},
                 "js image": {"primary_image_url": "javascript:alert(1)"}, "negative stock": {"stock": "-5"},
                 "bad sku": {"sku": "có dấu!"}}
        for label, data in cases.items():
            body = {"csrf_token": tok, "category_id": str(cat), "sku": f"QA-REG-{abs(hash(label)) % 10000}",
                    "name": f"QA {label}", "brand": "QA", "base_price": "1000000", "original_price": "",
                    "description": "Mô tả", "primary_image_url": "", "shoe_size": "41", "color": "Đen", "stock": "3"}
            body.update(data)
            r = admin.post("/admin/products/create", data=body, follow_redirects=True)
            with self.S() as db:
                self.assertIsNone(db.scalars(select(Product).where(Product.sku == body["sku"].upper())).first(), label)
            self.assertNotIn("ConversionSyntax", r.text, label)
            self.assertNotIn("Mã SKU hoặc tên sản phẩm đã tồn tại", r.text, label)

    # ---- 12. friendly error pages -------------------------------------------------------------------
    def test_12_html_error_pages_for_web_json_for_api(self) -> None:
        c = TestClient(app, raise_server_exceptions=False)
        for path in ["/khong-ton-tai", "/products/abc", "/products?page=0", "/products?page_size=1000"]:
            r = c.get(path)
            self.assertIn("text/html", r.headers["content-type"], path)
            self.assertNotIn('{"detail"', r.text, path)
        api = c.get("/api/v1/khong-ton-tai")
        self.assertIn("application/json", api.headers["content-type"])
        self.assertEqual(c.get("/api/v1/orders", params={"limit": 0},
                               headers={"X-API-Key": settings.APP_API_KEY}).status_code, 422)
        key = {"X-API-Key": settings.APP_API_KEY}
        bad = c.post("/api/v1/orders", headers=key, json={"customer_name": "API", "product_description": "x",
                                                            "priority": "Ultra"})
        self.assertEqual(bad.status_code, 422)  # JSON-safe validation errors, not a 500
        self.assertIn("detail", bad.json())
        self.assertEqual(c.post("/api/v1/ai/predict-priority", headers=key, json={"product_description": ""}).status_code, 422)
        self.assertEqual(c.get("/products", params={"page": 0, "page_size": 1000}).status_code, 200)

    # ---- 15. no N+1 on the admin reviews page ---------------------------------------------------------
    def test_15_admin_reviews_query_count(self) -> None:
        admin = self.client("qa_admin@shoex.vn", "admin123")
        type(self).queries = 0
        self.assertEqual(admin.get("/admin/reviews").status_code, 200)
        self.assertLess(type(self).queries, 40)

    # ---- 16 & 17. docs and security headers -----------------------------------------------------------
    def test_16_17_docs_flag_and_security_headers(self) -> None:
        with patch.object(settings, "APP_ENV", "production"):
            self.assertFalse(settings.api_docs_enabled)
            with patch.object(settings, "ENABLE_API_DOCS", True):
                self.assertTrue(settings.api_docs_enabled)
        r = TestClient(app).get("/")
        csp = r.headers.get("content-security-policy", "")
        self.assertIn("frame-ancestors 'none'", csp)
        self.assertIn("object-src 'none'", csp)

    # ---- 18. labels ----------------------------------------------------------------------------------
    def test_18_filter_and_form_labels(self) -> None:
        html = TestClient(app).get("/products").text
        for fid in ["f-q", "f-category", "f-brand", "f-size", "f-color", "f-sort"]:
            self.assertIn(f'for="{fid}"', html)
            self.assertIn(f'id="{fid}"', html)
        self.assertIn('class="filter-toggle"', html)

    # ---- 19. order deletion keeps review evidence ------------------------------------------------------
    def test_19_cannot_delete_order_with_review(self) -> None:
        with self.S() as db:
            review = db.scalars(select(ProductReview).where(ProductReview.order_id.is_not(None))).first()
            with self.assertRaises(ValueError):
                order_service.delete_order(db, review.order_id)
            self.assertIsNotNone(db.get(Order, review.order_id))

    def test_19b_deleting_unfinished_order_releases_stock(self) -> None:
        c = self.client("a@shoex.vn")
        v = self.variant(6)
        stock0 = v.stock
        self.add_to_cart(c, v.variant_id, 2)
        oid = int(self.checkout(c).headers["location"].rsplit("/", 1)[-1])
        with self.S() as db:
            order_service.delete_order(db, oid)
        with self.S() as db:
            self.assertEqual(db.get(ProductVariant, v.variant_id).stock, stock0)

    # ---- 23 & 24. admin pagination, logged-in redirects -------------------------------------------------
    def test_23_admin_products_paginated(self) -> None:
        admin = self.client("qa_admin@shoex.vn", "admin123")
        html = admin.get("/admin/products").text
        self.assertLessEqual(html.count('action="/admin/products/') , 12 * 6)
        self.assertIn("Trang sau", html)
        self.assertIn("SHOEX", admin.get("/admin/products", params={"q": "vomero"}).text)

    def test_24_logged_in_users_skip_login_and_register(self) -> None:
        c = self.client("a@shoex.vn")
        self.assertEqual(c.get("/login", follow_redirects=False).headers["location"], "/my-orders")
        self.assertEqual(c.get("/register", follow_redirects=False).headers["location"], "/my-orders")


if __name__ == "__main__":
    unittest.main()
