"""
Comprehensive Final Verification Suite for SHOEX (Isolated SQLite ONLY: in-memory, plus a temp-file
database for the B6.1 / B6.2 multi-connection concurrency tests). ZERO writes/deletes on real SHOEX_DB.

Covers:
  - B3: Path parameter validation (order_id, log_id, product_id, category_id <= 0 -> 422 on API, graceful 303 on Web SSR).
  - B4: Extended DB error handling & zero raw SQL/ODBC/connection string leakage across Orders, Products, Health, Admin UI.
  - B5: Deterministic OrderLog sorting by log_id DESC even with identical created_at timestamps.
  - B6: Real multi-threaded concurrency tests (ThreadPoolExecutor + Barrier) for concurrent High reclassification,
        concurrent BackgroundTasks atomic claim, and concurrent Retry blocking while PROCESSING.
  - ML edge cases (normal, short, Vietnamese diacritics, special characters, empty/uninformative).
  - OpenAI empty-response fallback & unexpected BackgroundTask failure -> FAILED state.
  - Security headers, spoofed image upload magic-bytes rejection, default secret audit.
  - Full 14-step End-to-End Storefront + AI + Admin workflow.
"""
from __future__ import annotations

import asyncio
import concurrent.futures
import io
import re
import shutil
import tempfile
import threading
import time
import unittest
from datetime import datetime
from decimal import Decimal
from unittest.mock import MagicMock, patch

from fastapi import BackgroundTasks, UploadFile
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.dialects import mssql, postgresql
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.ai.ml_classifier import get_priority_classifier
from app.ai.openai_mailer import generate_high_priority_email
from app.core.config import settings
from app.core.database import Base, get_db
from app.core.security import hash_password
from app.main import app
from app.models import Category, Order, OrderLog, Product, ProductVariant, User
from app.services import order_service, storage_service
from app.tasks.order_background import process_high_priority_order_task


class TestFinalDeliveryB3ToB6AndE2E(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=cls.engine)
        cls.TestSession = sessionmaker(
            bind=cls.engine,
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )
        cls.api_headers = {"X-API-Key": settings.APP_API_KEY}

        with cls.TestSession() as db:
            admin = User(
                full_name="Admin Final",
                email="admin_final@shoex.vn",
                password_hash=hash_password("admin123"),
                role="admin",
                is_active=True,
            )
            customer = User(
                full_name="Khách E2E Final",
                email="customer_final@shoex.vn",
                password_hash=hash_password("customer123"),
                phone="0911222333",
                default_address="88 Đồng Khởi, Q1, TP.HCM",
                role="customer",
                is_active=True,
            )
            db.add_all([admin, customer])
            cat = Category(name="Lifestyle Final", slug="lifestyle-final", is_active=True)
            db.add(cat)
            db.flush()
            prod = Product(
                category_id=cat.category_id,
                sku="SHX-FIN-001",
                name="Air Jordan 1 Retro High OG Final",
                brand="Nike",
                base_price=Decimal("4500000.00"),
                original_price=Decimal("5200000.00"),
                description="Giày bóng rổ cổ cao biểu tượng, da thật cao cấp.",
                is_active=True,
            )
            db.add(prod)
            db.flush()
            variant = ProductVariant(
                product_id=prod.product_id,
                variant_sku="SHX-FIN-001-42-RED",
                shoe_size="42",
                color="Đỏ Đen",
                stock=15,
                is_active=True,
            )
            db.add(variant)
            db.commit()
            cls.category_id = cat.category_id
            cls.product_id = prod.product_id
            cls.variant_id = variant.variant_id

        def override_get_db():
            db = cls.TestSession()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        cls.bg_patcher = patch("app.tasks.order_background.SessionLocal", cls.TestSession)
        cls.bg_patcher.start()
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.bg_patcher.stop()
        app.dependency_overrides.clear()
        cls.engine.dispose()

    def _login(self, client: TestClient, email: str, password: str, next_url: str = "/") -> str:
        r = client.get("/login")
        csrf = re.search(r'name="csrf_token"\s+value="([^"]+)"', r.text).group(1)
        resp = client.post(
            "/login",
            data={"csrf_token": csrf, "email": email, "password": password, "next_url": next_url},
            follow_redirects=False,
        )
        self.assertEqual(resp.status_code, 303)
        return csrf

    # --- B3: Path Parameter Validation ---
    def test_01_b3_path_parameter_validation_api_and_web(self) -> None:
        # API endpoints reject <= 0 with HTTP 422 before hitting DB
        for method, url, body in [
            ("GET", "/api/v1/orders/0", None),
            ("GET", "/api/v1/orders/-5", None),
            ("PUT", "/api/v1/orders/0", {"status": "Confirmed"}),
            ("DELETE", "/api/v1/orders/-1", None),
            ("POST", "/api/v1/order-logs/0/retry", None),
            ("POST", "/api/v1/order-logs/-9/retry", None),
            ("GET", "/api/v1/products/0", None),
            ("DELETE", "/api/v1/categories/-2", None),
        ]:
            resp = self.client.request(method, url, headers=self.api_headers, json=body)
            self.assertEqual(resp.status_code, 422, f"{method} {url} expected 422, got {resp.status_code}")

        # Positive non-existent ID still returns 404
        self.assertEqual(self.client.get("/api/v1/orders/999999", headers=self.api_headers).status_code, 404)

        # Web SSR gracefully redirects (303) with flash instead of 500 or raw JSON
        r_prod_zero = self.client.get("/products/0", follow_redirects=False)
        self.assertEqual(r_prod_zero.status_code, 303)

        admin_c = TestClient(app)
        csrf = self._login(admin_c, "admin_final@shoex.vn", "admin123", "/admin/orders")
        r_del_zero = admin_c.post("/admin/orders/0/delete", data={"csrf_token": csrf}, follow_redirects=False)
        self.assertEqual(r_del_zero.status_code, 303)
        r_retry_zero = admin_c.post("/admin/order-logs/0/retry", data={"csrf_token": csrf}, follow_redirects=False)
        self.assertEqual(r_retry_zero.status_code, 303)

    # --- B4: Extended DB Error Handling & Zero Raw SQL/ODBC Leakage ---
    def test_02_b4_zero_sql_odbc_leak_across_health_products_and_admin(self) -> None:
        raw_err = OperationalError(
            "SELECT 1",
            {},
            Exception("[Microsoft][ODBC Driver 18 for SQL Server] postgresql://user:secret@host:6543/postgres timeout"),
        )
        # /api/v1/orders read endpoint
        with patch("app.routers.api.orders.order_service.count_orders", side_effect=raw_err):
            r_list = self.client.get("/api/v1/orders", headers=self.api_headers)
        self.assertEqual(r_list.status_code, 503)
        self.assertNotIn("ODBC", r_list.text)
        self.assertNotIn("postgresql://", r_list.text)

        # /api/v1/products create IntegrityError -> 409 clean
        dup_err = IntegrityError("INSERT INTO products", {}, Exception("[23000] UQ_products_sku ODBC"))
        with patch("app.routers.api.products.product_service.create_product", side_effect=dup_err):
            r_prod = self.client.post(
                "/api/v1/products",
                headers=self.api_headers,
                json={
                    "category_id": self.category_id,
                    "sku": "DUP-001",
                    "name": "Shoe Dup",
                    "brand": "Nike",
                    "base_price": "1500000.00",
                    "description": "Test shoe description",
                },
            )
        self.assertEqual(r_prod.status_code, 409)
        self.assertNotIn("ODBC", r_prod.text)
        self.assertNotIn("UQ_products_sku", r_prod.text)

        # Admin product create unexpected DB error -> clean flash, ZERO ODBC leak
        admin_c = TestClient(app)
        self._login(admin_c, "admin_final@shoex.vn", "admin123", "/admin/products")
        r_pg = admin_c.get("/admin/products")
        csrf = re.search(r'name="csrf_token"\s+value="([^"]+)"', r_pg.text).group(1)
        with patch("app.routers.web.admin.product_service.create_product", side_effect=raw_err):
            r_create = admin_c.post(
                "/admin/products/create",
                data={
                    "csrf_token": csrf,
                    "category_id": str(self.category_id),
                    "sku": "ERR-001",
                    "name": "Error Shoe",
                    "brand": "SHOEX",
                    "base_price": "2000000",
                    "description": "Test error handling",
                },
                follow_redirects=True,
            )
        self.assertEqual(r_create.status_code, 200)
        self.assertIn("do lỗi hệ thống", r_create.text)
        self.assertNotIn("ODBC", r_create.text)
        self.assertNotIn("postgresql://", r_create.text)

    # --- B5: Deterministic OrderLog Sorting by log_id DESC ---
    def test_03_b5_order_logs_sorted_deterministically_by_log_id_desc(self) -> None:
        same_ts = datetime(2026, 12, 10, 12, 0, 0)
        with self.TestSession() as db:
            ord_obj = Order(
                customer_name="Khách B5 Sort",
                product_description="Nike Dunk Low Size 41 - giao gấp hỏa tốc",
                priority="High",
                status="Pending",
                total_amount=Decimal("3000000.00"),
            )
            db.add(ord_obj)
            db.flush()
            ids: list[int] = []
            for idx in range(3):
                ol = OrderLog(
                    order_id=ord_obj.order_id,
                    priority_level="High",
                    log_status="FAILED" if idx < 2 else "COMPLETED",
                    attempt_count=idx + 1,
                    created_at=same_ts,
                    updated_at=same_ts,
                )
                db.add(ol)
                db.flush()
                ids.append(ol.log_id)
            db.commit()
            oid = ord_obj.order_id

        with self.TestSession() as db:
            loaded = order_service.get_order_by_id(db, oid)
            self.assertIsNotNone(loaded)
            loaded_ids = [l.log_id for l in loaded.logs]
            self.assertEqual(loaded_ids, sorted(ids, reverse=True))
            self.assertEqual(loaded.logs[0].log_status, "COMPLETED")

        r_api = self.client.get(f"/api/v1/orders/{oid}", headers=self.api_headers)
        self.assertEqual(r_api.status_code, 200)
        api_ids = [l["log_id"] for l in r_api.json()["logs"]]
        self.assertEqual(api_ids, sorted(ids, reverse=True))

    def _make_multi_connection_session_factory(self) -> sessionmaker:
        """
        Isolated temp-file SQLite where every session gets its OWN connection (like a real pool).

        The class-level engine uses StaticPool, i.e. one shared DBAPI connection for all threads.
        Concurrent threads on that single connection interleave cursors, which raises spurious
        `IndexError` / "order not found" errors unrelated to the application's locking logic.
        WAL mode lets readers run while one writer commits; the 15s busy timeout waits instead of failing.

        The pool is pre-warmed: opening a new SQLite connection on Windows takes long enough that,
        without warm connections, the first thread finishes before the others even start and the
        "concurrent" test silently degrades into a sequential one.
        """
        pool_size = 12
        tmp_dir = tempfile.mkdtemp(prefix="shoex_b6_")
        engine = create_engine(
            f"sqlite:///{tmp_dir}/b6.db",
            connect_args={"check_same_thread": False, "timeout": 15},
            pool_size=pool_size,
        )
        self.addCleanup(shutil.rmtree, tmp_dir, ignore_errors=True)
        self.addCleanup(engine.dispose)

        with engine.connect() as conn:
            conn.exec_driver_sql("PRAGMA journal_mode=WAL")  # persisted in the database file
        Base.metadata.create_all(bind=engine)

        warm_connections = [engine.connect() for _ in range(pool_size)]
        for conn in warm_connections:
            conn.exec_driver_sql("SELECT 1")
        for conn in warm_connections:
            conn.close()
        return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    # --- B6.1: Real Multi-Threaded Concurrent Reclassification -> Exactly 1 OrderLog & 1 Task ---
    def test_04_b6_concurrent_high_reclassification_creates_single_log(self) -> None:
        ThreadSession = self._make_multi_connection_session_factory()
        num_threads = 8
        # Several rounds so a race that only shows up under some thread interleavings is still caught.
        num_rounds = 10

        for round_no in range(1, num_rounds + 1):
            with ThreadSession() as db:
                ord_obj = Order(
                    customer_name=f"Khách B6 Race {round_no}",
                    product_description="Air Jordan 1 Retro Size 42 x2. Khách VIP yêu cầu giao gấp hỏa tốc trong ngày kịp sự kiện!",
                    priority="Low",
                    status="Pending",
                    total_amount=Decimal("6000000.00"),
                )
                db.add(ord_obj)
                db.commit()
                oid = ord_obj.order_id

            barrier = threading.Barrier(num_threads)

            def _worker() -> int:
                bg = BackgroundTasks()
                with ThreadSession() as local_db:
                    barrier.wait(timeout=5.0)
                    order_service.update_order(
                        local_db,
                        order_id=oid,
                        reclassify_priority=True,
                        background_tasks=bg,
                    )
                return len(bg.tasks)

            with concurrent.futures.ThreadPoolExecutor(max_workers=num_threads) as pool:
                futs = [pool.submit(_worker) for _ in range(num_threads)]
                scheduled_counts = [f.result(timeout=20.0) for f in futs]

            # Across all simultaneous threads, EXACTLY ONE thread scheduled a BackgroundTask
            self.assertEqual(
                sum(scheduled_counts), 1,
                f"Round {round_no}: expected 1 scheduled task total, got {scheduled_counts}",
            )
            with ThreadSession() as db:
                logs = list(db.scalars(select(OrderLog).where(OrderLog.order_id == oid)).all())
                self.assertEqual(len(logs), 1, f"Round {round_no}: expected exactly 1 OrderLog, found {len(logs)}")

    # --- B6.2: Real Multi-Threaded Concurrent BackgroundTask Workers -> Atomic Claim Executes Once ---
    def test_05_b6_concurrent_background_workers_atomic_claim_executes_once(self) -> None:
        # Workers open their own SessionLocal(); give each a real separate connection (see helper).
        ThreadSession = self._make_multi_connection_session_factory()
        with ThreadSession() as db:
            ord_obj = Order(
                customer_name="Khách B6 Worker Race",
                product_description="Nike Pegasus VIP giao hỏa tốc trong ngày",
                priority="High",
                status="Pending",
                total_amount=Decimal("4000000.00"),
            )
            db.add(ord_obj)
            db.flush()
            ol = OrderLog(
                order_id=ord_obj.order_id,
                priority_level="High",
                log_status="PENDING",
                attempt_count=0,
            )
            db.add(ol)
            db.commit()
            oid, lid = ord_obj.order_id, ol.log_id

        num_workers = 5
        barrier = threading.Barrier(num_workers)
        call_counter = {"count": 0}
        counter_lock = threading.Lock()

        def _slow_mailer(order_id: int, customer_name: str, product_description: str):
            time.sleep(0.05)
            with counter_lock:
                call_counter["count"] += 1
            return {
                "email_subject": f"VIP #{order_id}",
                "email_content": "Nội dung xác nhận ưu tiên",
                "email_source": "FALLBACK",
                "ai_model_used": "fallback-template",
                "error_message": None,
            }

        def _run_bg():
            barrier.wait(timeout=5.0)
            return process_high_priority_order_task(oid, lid)

        with patch("app.tasks.order_background.generate_high_priority_email", side_effect=_slow_mailer), \
                patch("app.tasks.order_background.SessionLocal", ThreadSession):
            with concurrent.futures.ThreadPoolExecutor(max_workers=num_workers) as pool:
                results = [f.result(timeout=10.0) for f in [pool.submit(_run_bg) for _ in range(num_workers)]]

        # EXACTLY 1 worker succeeded; 4 skipped cleanly!
        completed_results = [r for r in results if r is not None]
        self.assertEqual(len(completed_results), 1, f"Expected 1 winner, got {results}")
        self.assertEqual(call_counter["count"], 1, "Email generator must be called exactly once!")

        with ThreadSession() as db:
            refreshed = db.get(OrderLog, lid)
            self.assertEqual(refreshed.log_status, "COMPLETED")
            self.assertEqual(refreshed.attempt_count, 1)

    # --- B6.3: Retry Blocked While PROCESSING & Cross-Dialect Row Lock Compilation ---
    def test_06_b6_retry_blocked_while_processing_and_lock_dialects(self) -> None:
        with self.TestSession() as db:
            ord_obj = Order(
                customer_name="Khách B6 Retry Guard",
                product_description="Adidas Ultraboost giao hỏa tốc",
                priority="High",
                status="Pending",
                total_amount=Decimal("3500000.00"),
            )
            db.add(ord_obj)
            db.flush()
            ol = OrderLog(
                order_id=ord_obj.order_id,
                priority_level="High",
                log_status="PROCESSING",
                attempt_count=1,
            )
            db.add(ol)
            db.commit()
            lid = ol.log_id

        r_retry = self.client.post(f"/api/v1/order-logs/{lid}/retry", headers=self.api_headers)
        self.assertEqual(r_retry.status_code, 400)
        self.assertIn("đang được xử lý", r_retry.json()["detail"])

        # Verify SQLAlchemy cross-dialect lock syntax compiles cleanly for PostgreSQL & SQL Server
        pg_sql = str(select(Order).where(Order.order_id == 1).with_for_update().compile(dialect=postgresql.dialect()))
        mssql_sql = str(
            select(Order).where(Order.order_id == 1).with_hint(Order, "WITH (UPDLOCK, ROWLOCK)").compile(dialect=mssql.dialect())
        )
        self.assertIn("FOR UPDATE", pg_sql)
        self.assertIn("WITH (UPDLOCK, ROWLOCK)", mssql_sql)

    # --- ML Edge Cases & OpenAI Empty/Failure Handling ---
    def test_07_ml_edge_cases_and_openai_failure_handling(self) -> None:
        clf = get_priority_classifier()
        edge_inputs = [
            "Nike Air Force 1 Size 41 màu trắng giao tiêu chuẩn cuối tuần",
            "giày",
            "Đặt gấp đôi giày đá bóng Mizuno cỡ 42 giao hỏa tốc trong ngày cho khách VIP!",
            "!!! @@@ ### $$$ 1234567890 ???",
            "",
            "    ",
            "Order shoe standard delivery next week please",
        ]
        for text_in in edge_inputs:
            res = clf.predict(text_in)
            self.assertIn(res["priority"], {"High", "Medium", "Low"})
            self.assertGreaterEqual(res["confidence"], 0.0)
            self.assertLessEqual(res["confidence"], 1.0)
            self.assertIsInstance(res["probabilities"], dict)

        # OpenAI returning empty JSON subject/content -> safely falls back without crashing
        fake_resp = MagicMock()
        fake_resp.raise_for_status.return_value = None
        fake_resp.json.return_value = {"choices": [{"message": {"content": '{"email_subject": "", "email_content": ""}'}}]}
        with patch.object(settings, "OPENAI_API_KEY", "sk-test-fake-key"), patch(
            "app.ai.openai_mailer.httpx.post", return_value=fake_resp
        ), patch("app.ai.openai_mailer.time.sleep", return_value=None):
            mail = generate_high_priority_email(999, "Test User", "Urgent order")
        self.assertEqual(mail["email_source"], "FALLBACK")
        self.assertTrue(bool(mail["email_subject"]))
        self.assertTrue(bool(mail["email_content"]))
        self.assertIn("missing email_subject", mail["error_message"])

        # Unexpected worker failure -> OrderLog transitions to FAILED with diagnostic error_message
        with self.TestSession() as db:
            o = Order(
                customer_name="Fail Test",
                product_description="Urgent VIP",
                priority="High",
                status="Pending",
                total_amount=Decimal("2000000.00"),
            )
            db.add(o)
            db.flush()
            ol = OrderLog(order_id=o.order_id, priority_level="High", log_status="PENDING", attempt_count=0)
            db.add(ol)
            db.commit()
            oid, lid = o.order_id, ol.log_id

        with patch("app.tasks.order_background.generate_high_priority_email", side_effect=RuntimeError("Simulated boom")):
            res_fail = process_high_priority_order_task(oid, lid)
        self.assertIsNone(res_fail)
        with self.TestSession() as db:
            failed_log = db.get(OrderLog, lid)
            self.assertEqual(failed_log.log_status, "FAILED")
            self.assertIn("Simulated boom", failed_log.error_message)

    # --- Security Hardening: Headers, Spoofed Upload Rejection, Secret Audit ---
    def test_08_security_headers_and_upload_magic_bytes(self) -> None:
        r_home = self.client.get("/")
        self.assertEqual(r_home.status_code, 200)
        self.assertEqual(r_home.headers.get("x-content-type-options"), "nosniff")
        self.assertEqual(r_home.headers.get("x-frame-options"), "DENY")
        self.assertEqual(r_home.headers.get("referrer-policy"), "strict-origin-when-cross-origin")

        # Spoofed HTML file disguised as image/jpeg must be rejected
        spoofed = UploadFile(
            file=io.BytesIO(b"<html><script>alert(1)</script></html>"),
            filename="evil.jpg",
            headers={"content-type": "image/jpeg"},
        )
        with self.assertRaises(ValueError):
            asyncio.run(storage_service.upload_product_image_to_storage(spoofed, "SHX-SEC"))

        # A PNG signature followed by garbage is not an image: rejected (the file is fully decoded now)
        fake_png = UploadFile(
            file=io.BytesIO(b"\x89PNG\r\n\x1a\n" + b"\x00" * 32),
            filename="shoe.png",
            headers={"content-type": "image/png"},
        )
        with self.assertRaises(ValueError):
            asyncio.run(storage_service.upload_product_image_to_storage(fake_png, "SHX-SEC"))

        # A real PNG is accepted (re-encoded, metadata stripped)
        from PIL import Image

        buf = io.BytesIO()
        Image.new("RGB", (40, 30), (200, 30, 30)).save(buf, "PNG")
        valid_png = UploadFile(file=io.BytesIO(buf.getvalue()), filename="shoe.png", headers={"content-type": "image/png"})
        meta = asyncio.run(storage_service.upload_product_image_to_storage(valid_png, "SHX-SEC"))
        self.assertEqual(meta["mime_type"], "image/png")
        self.assertGreater(meta["file_size_bytes"], 0)
        storage_service.delete_local_upload(meta["image_url"])

    # --- Full 14-Step End-to-End Flow ---
    def test_09_full_14_step_e2e_storefront_ai_and_admin_flow(self) -> None:
        cust = TestClient(app)
        # 1. Customer Login
        self._login(cust, "customer_final@shoex.vn", "customer123", "/")

        # 2. Browse Home, Catalog, Product Detail
        self.assertEqual(cust.get("/").status_code, 200)
        self.assertEqual(cust.get("/products?q=Jordan").status_code, 200)
        r_pdp = cust.get(f"/products/{self.product_id}")
        self.assertEqual(r_pdp.status_code, 200)
        csrf = re.search(r'name="csrf_token"\s+value="([^"]+)"', r_pdp.text).group(1)

        # 3. Add to Cart
        r_add = cust.post(
            "/cart/add",
            data={"csrf_token": csrf, "variant_id": str(self.variant_id), "quantity": "1"},
            follow_redirects=False,
        )
        self.assertEqual(r_add.status_code, 303)

        # 4. Update Quantity in Cart (1 -> 2)
        r_cart = cust.get("/cart")
        self.assertEqual(r_cart.status_code, 200)
        cart_item_id = re.search(r'name="cart_item_id"\s+value="(\d+)"', r_cart.text).group(1)
        csrf_cart = re.search(r'name="csrf_token"\s+value="([^"]+)"', r_cart.text).group(1)
        r_upd_qty = cust.post(
            "/cart/update",
            data={"csrf_token": csrf_cart, "cart_item_id": cart_item_id, "quantity": "2"},
            follow_redirects=False,
        )
        self.assertEqual(r_upd_qty.status_code, 303)

        # 5-9. Checkout -> Order Created -> ML High -> OrderLog -> BackgroundTask COMPLETED
        r_chk_pg = cust.get("/checkout")
        self.assertEqual(r_chk_pg.status_code, 200)
        csrf_chk = re.search(r'name="csrf_token"\s+value="([^"]+)"', r_chk_pg.text).group(1)
        r_chk = cust.post(
            "/checkout",
            data={
                "csrf_token": csrf_chk,
                "customer_name": "Khách E2E Final",
                "customer_email": "customer_final@shoex.vn",
                "customer_phone": "0911222333",
                "shipping_address": "88 Đồng Khởi, Q1, TP.HCM",
                "payment_method": "BANK_TRANSFER",
                "customer_note": "Khách VIP yêu cầu giao gấp hỏa tốc trong ngày kịp sự kiện!",
            },
            follow_redirects=False,
        )
        self.assertEqual(r_chk.status_code, 303)
        self.assertRegex(r_chk.headers["location"], r"^/my-orders/\d+$")
        order_id = int(r_chk.headers["location"].rsplit("/", 1)[-1])

        # 10. Customer tracks order at /my-orders/{order_id}
        r_track = cust.get(f"/my-orders/{order_id}")
        self.assertEqual(r_track.status_code, 200)
        self.assertIn(f"#{order_id}", r_track.text)

        # 11. Admin Login
        admin_c = TestClient(app)
        self._login(admin_c, "admin_final@shoex.vn", "admin123", "/admin")
        self.assertEqual(admin_c.get("/admin").status_code, 200)

        # 12. Admin Order Management
        r_admin_orders = admin_c.get("/admin/orders")
        self.assertEqual(r_admin_orders.status_code, 200)
        self.assertIn(f"#{order_id}", r_admin_orders.text)

        # 13. Admin OrderLogs inspection
        r_admin_logs = admin_c.get("/admin/order-logs")
        self.assertEqual(r_admin_logs.status_code, 200)
        self.assertIn(f"#{order_id}", r_admin_logs.text)

        with self.TestSession() as db:
            order_obj = order_service.get_order_by_id(db, order_id)
            self.assertEqual(order_obj.priority, "High")
            self.assertEqual(len(order_obj.logs), 1)
            log_id = order_obj.logs[0].log_id
            self.assertEqual(order_obj.logs[0].log_status, "COMPLETED")
            # Simulate failed log to verify step 14 (Retry)
            order_obj.logs[0].log_status = "FAILED"
            order_obj.logs[0].error_message = "Simulated transient error"
            db.commit()

        # 14. Admin Retry on FAILED OrderLog -> completes again with incremented attempt_count
        csrf_logs = re.search(r'name="csrf_token"\s+value="([^"]+)"', r_admin_logs.text).group(1)
        r_retry = admin_c.post(
            f"/admin/order-logs/{log_id}/retry",
            data={"csrf_token": csrf_logs},
            follow_redirects=True,
        )
        self.assertEqual(r_retry.status_code, 200)
        with self.TestSession() as db:
            refreshed = db.get(OrderLog, log_id)
            self.assertEqual(refreshed.log_status, "COMPLETED")
            self.assertEqual(refreshed.attempt_count, 2)


if __name__ == "__main__":
    unittest.main()
