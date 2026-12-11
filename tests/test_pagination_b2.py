"""
Group B2 – Pagination Verification Suite (Isolated In-Memory SQLite ONLY).
Zero writes/deletes on real SHOEX_DB.

Covers all 11 mandatory B2 scenarios + full regression:
 1. API default limit = 50 (returns 50 of 65 seeded orders + X-Total-Count: 65).
 2. API limit = 10.
 3. API offset = 10 (no overlap, descending order, tail page works).
 4. API limit > 200 rejected (HTTP 422).
 5. API limit = 0 (and negative) rejected (HTTP 422).
 6. API negative offset rejected (HTTP 422).
 7. Accurate total count (X-Total-Count & count_orders / count_order_logs, both unfiltered and filtered).
 8. Service backward compatibility when limit/offset omitted (returns all 65 orders & all logs).
 9. Admin Dashboard queries only needed rows (SQL LIMIT 6 for orders, SQL LIMIT 5 for logs).
10. Priority & Status filters continue to work alone and combined with pagination.
11. Full regression: Auth, Authz, Cart, Checkout, Order Tracking, Admin Orders/Logs, CRUD, ML, OrderLogs, BackgroundTasks, Multi-Dialect SQL.
"""
from __future__ import annotations

import re
import unittest
from decimal import Decimal
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.dialects import mssql, postgresql, sqlite
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.database import Base, get_db
from app.core.security import hash_password
from app.main import app
from app.models import Category, Order, OrderLog, Product, ProductVariant, User
from app.services import order_service


class TestGroupB2Pagination(unittest.TestCase):
    TOTAL_SEEDED_ORDERS = 65
    TOTAL_SEEDED_LOGS = 12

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

        priorities = ["High", "Medium", "Low"]
        statuses = ["Pending", "Confirmed", "Shipping", "Completed", "Cancelled"]

        with cls.TestSession() as db:
            db.add(
                User(
                    full_name="Admin B2",
                    email="admin_b2@shoex.vn",
                    password_hash=hash_password("admin123"),
                    role="admin",
                    is_active=True,
                )
            )
            seeded_orders: list[Order] = []
            for idx in range(1, cls.TOTAL_SEEDED_ORDERS + 1):
                ord_obj = Order(
                    customer_name=f"Khách Hàng B2 #{idx:03d}",
                    product_description=f"Nike Air Force 1 Size 42 - Đơn test phân trang #{idx:03d}",
                    priority=priorities[(idx - 1) % len(priorities)],
                    status=statuses[(idx - 1) % len(statuses)],
                    total_amount=Decimal(f"{1000000 + idx * 10000}.00"),
                )
                db.add(ord_obj)
                seeded_orders.append(ord_obj)
            db.flush()

            log_statuses = ["COMPLETED", "PENDING", "FAILED"]
            for idx in range(cls.TOTAL_SEEDED_LOGS):
                db.add(
                    OrderLog(
                        order_id=seeded_orders[idx].order_id,
                        priority_level="High",
                        log_status=log_statuses[idx % len(log_statuses)],
                        attempt_count=1,
                        email_source="FALLBACK",
                        email_subject=f"Subject #{idx + 1}",
                        email_content=f"Content #{idx + 1}",
                    )
                )
            db.commit()

            cls.expected_high = sum(1 for o in seeded_orders if o.priority == "High")
            cls.expected_completed = sum(1 for o in seeded_orders if o.status == "Completed")
            cls.expected_medium_completed = sum(
                1 for o in seeded_orders if o.priority == "Medium" and o.status == "Completed"
            )
            cls.first_order_id = seeded_orders[0].order_id
            cls.last_order_id = seeded_orders[-1].order_id

            # Seed customer + catalog + cart for Checkout / Cart / Order Tracking regression
            customer = User(
                full_name="Khách Hàng B2",
                email="customer_b2@shoex.vn",
                password_hash=hash_password("customer123"),
                phone="0909888777",
                default_address="456 Nguyễn Huệ, Q1, TP.HCM",
                role="customer",
                is_active=True,
            )
            db.add(customer)
            cat = Category(name="Running B2", slug="running-b2", is_active=True)
            db.add(cat)
            db.flush()
            prod = Product(
                category_id=cat.category_id,
                sku="SHX-B2-001",
                name="SHOEX Zoom B2",
                brand="SHOEX",
                base_price=Decimal("3200000.00"),
                description="Giày chạy bộ test B2",
                is_active=True,
            )
            db.add(prod)
            db.flush()
            variant = ProductVariant(
                product_id=prod.product_id,
                variant_sku="SHX-B2-001-42-WHT",
                shoe_size="42",
                color="Trắng",
                stock=10,
                is_active=True,
            )
            db.add(variant)
            db.commit()
            cls.customer_id = customer.user_id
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

    def _login_admin(self, client: TestClient) -> None:
        r_login = client.get("/login")
        match = re.search(r'name="csrf_token"\s+value="([^"]+)"', r_login.text)
        self.assertIsNotNone(match)
        csrf = match.group(1)
        resp = client.post(
            "/login",
            data={
                "csrf_token": csrf,
                "email": "admin_b2@shoex.vn",
                "password": "admin123",
                "next_url": "/admin",
            },
            follow_redirects=False,
        )
        self.assertEqual(resp.status_code, 303)

    # 1. API default limit = 50
    def test_01_api_default_limit_50(self) -> None:
        resp = self.client.get("/api/v1/orders", headers=self.api_headers)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIsInstance(data, list)
        self.assertEqual(len(data), 50)
        self.assertEqual(resp.headers.get("x-total-count"), str(self.TOTAL_SEEDED_ORDERS))
        # Ordered newest first (order_id DESC)
        self.assertEqual(data[0]["order_id"], self.last_order_id)
        ids = [item["order_id"] for item in data]
        self.assertEqual(ids, sorted(ids, reverse=True))

    # 2. API limit = 10
    def test_02_api_limit_10(self) -> None:
        resp = self.client.get("/api/v1/orders?limit=10", headers=self.api_headers)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(len(data), 10)
        self.assertEqual(resp.headers.get("x-total-count"), str(self.TOTAL_SEEDED_ORDERS))

    # 3. API offset = 10
    def test_03_api_offset_10_and_tail_page(self) -> None:
        p1 = self.client.get("/api/v1/orders?limit=10&offset=0", headers=self.api_headers)
        p2 = self.client.get("/api/v1/orders?limit=10&offset=10", headers=self.api_headers)
        tail = self.client.get("/api/v1/orders?limit=10&offset=60", headers=self.api_headers)

        self.assertEqual(p1.status_code, 200)
        self.assertEqual(p2.status_code, 200)
        self.assertEqual(tail.status_code, 200)

        ids_p1 = [item["order_id"] for item in p1.json()]
        ids_p2 = [item["order_id"] for item in p2.json()]
        ids_tail = [item["order_id"] for item in tail.json()]

        self.assertEqual(len(ids_p1), 10)
        self.assertEqual(len(ids_p2), 10)
        self.assertEqual(len(ids_tail), 5)
        self.assertTrue(set(ids_p1).isdisjoint(set(ids_p2)))
        self.assertGreater(ids_p1[-1], ids_p2[0])
        self.assertEqual(p2.headers.get("x-total-count"), str(self.TOTAL_SEEDED_ORDERS))
        self.assertEqual(tail.headers.get("x-total-count"), str(self.TOTAL_SEEDED_ORDERS))

    # 4. API limit > 200 rejected
    def test_04_api_limit_over_200_rejected(self) -> None:
        for bad_limit in (201, 500, 10000):
            resp = self.client.get(f"/api/v1/orders?limit={bad_limit}", headers=self.api_headers)
            self.assertEqual(resp.status_code, 422, f"Expected 422 for limit={bad_limit}")

    # 5. API limit = 0 rejected
    def test_05_api_limit_zero_or_negative_rejected(self) -> None:
        for bad_limit in (0, -1, -50):
            resp = self.client.get(f"/api/v1/orders?limit={bad_limit}", headers=self.api_headers)
            self.assertEqual(resp.status_code, 422, f"Expected 422 for limit={bad_limit}")

    # 6. API negative offset rejected
    def test_06_api_negative_offset_rejected(self) -> None:
        for bad_offset in (-1, -10, -999):
            resp = self.client.get(f"/api/v1/orders?offset={bad_offset}", headers=self.api_headers)
            self.assertEqual(resp.status_code, 422, f"Expected 422 for offset={bad_offset}")

    # 7. Accurate total count (unfiltered & filtered)
    def test_07_total_count_accurate_unfiltered_and_filtered(self) -> None:
        resp_high = self.client.get("/api/v1/orders?priority=High&limit=5&offset=0", headers=self.api_headers)
        self.assertEqual(resp_high.status_code, 200)
        self.assertEqual(len(resp_high.json()), 5)
        self.assertEqual(resp_high.headers.get("x-total-count"), str(self.expected_high))

        resp_combo = self.client.get(
            "/api/v1/orders?priority=Medium&status=Completed&limit=2",
            headers=self.api_headers,
        )
        self.assertEqual(resp_combo.status_code, 200)
        self.assertEqual(resp_combo.headers.get("x-total-count"), str(self.expected_medium_completed))

        with self.TestSession() as db:
            self.assertEqual(order_service.count_orders(db), self.TOTAL_SEEDED_ORDERS)
            self.assertEqual(order_service.count_orders(db, priority="High"), self.expected_high)
            self.assertEqual(
                order_service.count_orders(db, priority="Medium", status="Completed"),
                self.expected_medium_completed,
            )
            self.assertEqual(order_service.count_order_logs(db), self.TOTAL_SEEDED_LOGS)
            self.assertEqual(order_service.count_order_logs(db, log_status="COMPLETED"), 4)

    # 8. Service without limit remains backward-compatible
    def test_08_service_backward_compatible_without_limit(self) -> None:
        with self.TestSession() as db:
            all_orders = order_service.list_orders(db)
            self.assertEqual(len(all_orders), self.TOTAL_SEEDED_ORDERS)

            high_orders = order_service.list_orders(db, priority="High")
            self.assertEqual(len(high_orders), self.expected_high)

            all_logs = order_service.list_order_logs(db)
            self.assertEqual(len(all_logs), self.TOTAL_SEEDED_LOGS)

            # Defensive guards at service layer
            with self.assertRaises(ValueError):
                order_service.list_orders(db, offset=-1)
            with self.assertRaises(ValueError):
                order_service.list_orders(db, limit=0)
            with self.assertRaises(ValueError):
                order_service.list_order_logs(db, offset=-1)
            with self.assertRaises(ValueError):
                order_service.list_order_logs(db, limit=0)

    # 9. Admin Dashboard queries only needed rows (SQL LIMIT 6 & LIMIT 5)
    def test_09_admin_dashboard_queries_only_needed_rows(self) -> None:
        admin_client = TestClient(app)
        self._login_admin(admin_client)

        executed_sql: list[tuple[str, object]] = []

        def _capture_sql(conn, cursor, statement, parameters, context, executemany):
            executed_sql.append((statement, parameters))

        event.listen(self.engine, "before_cursor_execute", _capture_sql)
        try:
            with patch(
                "app.routers.web.admin.order_service.list_orders",
                wraps=order_service.list_orders,
            ) as spy_orders, patch(
                "app.routers.web.admin.order_service.list_order_logs",
                wraps=order_service.list_order_logs,
            ) as spy_logs:
                resp = admin_client.get("/admin")
        finally:
            event.remove(self.engine, "before_cursor_execute", _capture_sql)

        self.assertEqual(resp.status_code, 200)
        spy_orders.assert_called_once()
        self.assertEqual(spy_orders.call_args.kwargs.get("limit"), 6)
        spy_logs.assert_called_once()
        self.assertEqual(spy_logs.call_args.kwargs.get("limit"), 5)

        # Verify SQL layer itself contains LIMIT for both orders & order_logs selects
        orders_list_sql = [
            (sql, params)
            for sql, params in executed_sql
            if "FROM orders" in sql and "COUNT(" not in sql.upper() and "SUM(" not in sql.upper()
        ]
        logs_list_sql = [
            (sql, params)
            for sql, params in executed_sql
            if "FROM order_logs" in sql
            and "COUNT(" not in sql.upper()
            and "WHERE order_logs.order_id IN" not in sql
        ]
        self.assertTrue(orders_list_sql, "Expected SELECT FROM orders query on dashboard")
        self.assertTrue(
            any("LIMIT" in sql.upper() and 6 in (params if isinstance(params, (list, tuple)) else []) for sql, params in orders_list_sql),
            f"Expected LIMIT 6 on orders dashboard query, got: {orders_list_sql}",
        )
        self.assertTrue(logs_list_sql, "Expected SELECT FROM order_logs query on dashboard")
        self.assertTrue(
            any("LIMIT" in sql.upper() and 5 in (params if isinstance(params, (list, tuple)) else []) for sql, params in logs_list_sql),
            f"Expected LIMIT 5 on order_logs dashboard query, got: {logs_list_sql}",
        )

    # 10. Priority and status filters continue to work (alone and combined with pagination)
    def test_10_priority_and_status_filters_with_pagination(self) -> None:
        # Filter by priority only
        r_prio = self.client.get("/api/v1/orders?priority=High&limit=100", headers=self.api_headers)
        self.assertEqual(r_prio.status_code, 200)
        high_items = r_prio.json()
        self.assertEqual(len(high_items), self.expected_high)
        self.assertEqual(r_prio.headers.get("x-total-count"), str(self.expected_high))
        self.assertTrue(all(item["priority"] == "High" for item in high_items))

        # Filter by status only
        r_stat = self.client.get("/api/v1/orders?status=Completed&limit=100", headers=self.api_headers)
        self.assertEqual(r_stat.status_code, 200)
        comp_items = r_stat.json()
        self.assertEqual(len(comp_items), self.expected_completed)
        self.assertEqual(r_stat.headers.get("x-total-count"), str(self.expected_completed))
        self.assertTrue(all(item["status"] == "Completed" for item in comp_items))

        # Combined filter + pagination (2 pages with zero overlap)
        r_p1 = self.client.get(
            "/api/v1/orders?priority=Medium&status=Completed&limit=2&offset=0",
            headers=self.api_headers,
        )
        r_p2 = self.client.get(
            "/api/v1/orders?priority=Medium&status=Completed&limit=2&offset=2",
            headers=self.api_headers,
        )
        self.assertEqual(r_p1.status_code, 200)
        self.assertEqual(r_p2.status_code, 200)
        p1_items, p2_items = r_p1.json(), r_p2.json()
        self.assertEqual(len(p1_items), 2)
        self.assertEqual(len(p2_items), 2)
        self.assertEqual(r_p1.headers.get("x-total-count"), str(self.expected_medium_completed))
        self.assertEqual(r_p2.headers.get("x-total-count"), str(self.expected_medium_completed))
        self.assertTrue(all(i["priority"] == "Medium" and i["status"] == "Completed" for i in p1_items + p2_items))
        self.assertTrue({i["order_id"] for i in p1_items}.isdisjoint({i["order_id"] for i in p2_items}))

    # 11. Existing features & full regression (Auth, Authz, Cart, Checkout, Order Tracking, CRUD, ML, OrderLogs, SQL Dialects)
    def test_11_existing_features_and_full_regression(self) -> None:
        # A. Authentication & Authorization
        self.assertIn(self.client.get("/api/v1/orders").status_code, (401, 403))
        self.assertIn(self.client.get("/api/v1/orders", headers={"X-API-Key": "wrong-key"}).status_code, (401, 403))
        anon_client = TestClient(app)
        self.assertEqual(anon_client.get("/admin", follow_redirects=False).status_code, 303)

        # B. Customer Auth, Authz, Cart -> Checkout -> ML + BackgroundTasks -> Order Tracking (/my-orders)
        cust_client = TestClient(app)
        r_login = cust_client.get("/login")
        csrf_login = re.search(r'name="csrf_token"\s+value="([^"]+)"', r_login.text).group(1)
        r_auth = cust_client.post(
            "/login",
            data={"csrf_token": csrf_login, "email": "customer_b2@shoex.vn", "password": "customer123", "next_url": "/cart"},
            follow_redirects=False,
        )
        self.assertEqual(r_auth.status_code, 303)
        # Customer forbidden from /admin (HTTP 403 Forbidden)
        self.assertEqual(cust_client.get("/admin", follow_redirects=False).status_code, 403)

        # Add to cart
        r_cart_page = cust_client.get("/cart")
        csrf_cart = re.search(r'name="csrf_token"\s+value="([^"]+)"', r_cart_page.text).group(1)
        r_add = cust_client.post(
            "/cart/add",
            data={"csrf_token": csrf_cart, "variant_id": str(self.variant_id), "quantity": "2"},
            follow_redirects=False,
        )
        self.assertEqual(r_add.status_code, 303)

        # Checkout with High-priority urgent note -> triggers ML + BackgroundTasks + OrderLog COMPLETED
        r_chk_page = cust_client.get("/checkout")
        self.assertEqual(r_chk_page.status_code, 200)
        csrf_chk = re.search(r'name="csrf_token"\s+value="([^"]+)"', r_chk_page.text).group(1)
        r_chk = cust_client.post(
            "/checkout",
            data={
                "csrf_token": csrf_chk,
                "customer_name": "Khách Hàng B2 VIP",
                "customer_email": "customer_b2@shoex.vn",
                "customer_phone": "0909888777",
                "shipping_address": "456 Nguyễn Huệ, Q1, TP.HCM",
                "payment_method": "COD",
                "customer_note": "Khách VIP cần giao gấp hỏa tốc trong ngày kịp sự kiện!",
            },
            follow_redirects=False,
        )
        self.assertEqual(r_chk.status_code, 303)
        self.assertRegex(r_chk.headers["location"], r"^/my-orders/\d+$")
        created_order_id = int(r_chk.headers["location"].rsplit("/", 1)[-1])

        # Verify Order Tracking (/my-orders uses list_orders(db, user_id=...)) & stock deduction & OrderLog
        r_track = cust_client.get(f"/my-orders/{created_order_id}")
        self.assertEqual(r_track.status_code, 200)
        self.assertIn(f"#{created_order_id}", r_track.text)

        with self.TestSession() as db:
            variant = db.get(ProductVariant, self.variant_id)
            self.assertEqual(variant.stock, 8)
            chk_order = order_service.get_order_by_id(db, created_order_id)
            self.assertIsNotNone(chk_order)
            self.assertEqual(chk_order.priority, "High")
            self.assertGreaterEqual(len(chk_order.logs), 1)
            self.assertEqual(chk_order.logs[0].log_status, "COMPLETED")
            # Clean up checkout order so seeded counts remain deterministic for other tests if reordered
            db.delete(chk_order)
            variant.stock = 10
            db.commit()

        # C. Admin pages with and without filters
        admin_client = TestClient(app)
        self._login_admin(admin_client)
        r_admin_orders = admin_client.get("/admin/orders")
        self.assertEqual(r_admin_orders.status_code, 200)
        self.assertIn(f"Danh Sách Đơn Hàng ({self.TOTAL_SEEDED_ORDERS})", r_admin_orders.text)

        r_admin_filtered = admin_client.get("/admin/orders?priority=High")
        self.assertEqual(r_admin_filtered.status_code, 200)
        self.assertIn(f"Danh Sách Đơn Hàng ({self.expected_high})", r_admin_filtered.text)

        r_admin_logs = admin_client.get("/admin/order-logs")
        self.assertEqual(r_admin_logs.status_code, 200)

        # D. Single order API GET & Order logs API GET
        r_get = self.client.get(f"/api/v1/orders/{self.first_order_id}", headers=self.api_headers)
        self.assertEqual(r_get.status_code, 200)
        self.assertEqual(r_get.json()["order_id"], self.first_order_id)

        r_logs = self.client.get("/api/v1/order-logs", headers=self.api_headers)
        self.assertEqual(r_logs.status_code, 200)
        self.assertEqual(len(r_logs.json()), self.TOTAL_SEEDED_LOGS)

        # E. Create -> Update -> Delete round-trip on isolated SQLite
        r_create = self.client.post(
            "/api/v1/orders",
            headers=self.api_headers,
            json={
                "customer_name": "Khách Hồi Quy B2",
                "product_description": "Adidas Stan Smith Size 41 - giao thường cuối tuần",
                "total_amount": "1950000.00",
            },
        )
        self.assertEqual(r_create.status_code, 201)
        new_id = r_create.json()["order_id"]

        r_upd = self.client.put(
            f"/api/v1/orders/{new_id}",
            headers=self.api_headers,
            json={"status": "Confirmed"},
        )
        self.assertEqual(r_upd.status_code, 200)
        self.assertEqual(r_upd.json()["status"], "Confirmed")

        r_del = self.client.delete(f"/api/v1/orders/{new_id}", headers=self.api_headers)
        self.assertEqual(r_del.status_code, 200)
        self.assertTrue(r_del.json()["success"])

        # F. Multi-dialect SQL compilation compatibility (SQL Server, PostgreSQL, SQLite)
        pag_stmt = select(Order).order_by(Order.order_id.desc()).offset(10).limit(20)
        lim_stmt = select(Order).order_by(Order.order_id.desc()).limit(6)
        for dialect in (mssql.dialect(), postgresql.dialect(), sqlite.dialect()):
            sql_pag = str(pag_stmt.compile(dialect=dialect))
            sql_lim = str(lim_stmt.compile(dialect=dialect))
            self.assertIn("ORDER BY orders.order_id DESC", sql_pag)
            self.assertIn("ORDER BY orders.order_id DESC", sql_lim)


if __name__ == "__main__":
    unittest.main()
