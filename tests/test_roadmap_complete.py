"""
Final roadmap features (Isolated In-Memory SQLite ONLY): exports, wishlist/compare/coupons/flash sale,
staff roles + audit log, live order status + SMTP email, natural-language ordering, cache/rate limit,
Alembic + Docker files.
"""
from __future__ import annotations

import io
import random
import re
import unittest
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core import cache, login_guard
from app.core.database import Base, get_db
from app.core.security import hash_password
from app.main import app
from datetime import datetime, timedelta
from decimal import Decimal

from app.models import AdminAuditLog, CartItem, Category, Coupon, CouponRedemption, Order, Product, ProductVariant, User, Wishlist
from app.core.config import settings
from app.ai import chatbot
from app.routers.web import chat as chat_router
from app.services import email_service, order_service, promotion_service
from scripts.seed_demo_data import seed


class RoadmapCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(cls.engine)
        cls.S = sessionmaker(bind=cls.engine, autoflush=False, expire_on_commit=False)
        with cls.S() as db:
            for i, slug in enumerate(["giay-chay-bo", "giay-sneaker-lifestyle", "giay-bong-ro", "giay-da-bong",
                                      "giay-cong-so-casual"]):
                db.add(Category(name=f"Danh mục {i}", slug=slug, is_active=True))
            db.add_all([
                User(full_name="RM Admin", email="rm_admin@shoex.vn", password_hash=hash_password("Admin2026x"),
                     role="admin", is_active=True),
                User(full_name="=HYPERLINK(\"http://evil\")", email="evil@shoex.vn",
                     password_hash=hash_password("Khach2026x"), phone="0902222222",
                     default_address="2 Lê Lợi, Quận 1, HCM", role="customer", is_active=True),
                User(full_name="Khách B", email="b@shoex.vn", password_hash=hash_password("Khach2026x"),
                     phone="0903333333", default_address="3 Lê Lợi, Quận 1, HCM", role="customer", is_active=True),
            ])
            db.commit()
            seed(db, random.Random(5))
            cls.evil_id = db.scalars(select(User).where(User.email == "evil@shoex.vn")).one().user_id
            cls.b_id = db.scalars(select(User).where(User.email == "b@shoex.vn")).one().user_id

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

    @staticmethod
    def csrf(html: str) -> str:
        return re.search(r'name="csrf_token"\s+value="([^"]+)"', html).group(1)

    def client(self, email: str | None = None, password: str = "Khach2026x") -> TestClient:
        c = TestClient(app, raise_server_exceptions=False)
        if email:
            r = c.post("/login", data={"csrf_token": self.csrf(c.get("/login").text), "email": email,
                                       "password": password}, follow_redirects=False)
            self.assertEqual(r.status_code, 303, r.text[:300])
        return c

    def admin(self) -> TestClient:
        return self.client("rm_admin@shoex.vn", "Admin2026x")

    def variant(self, min_stock: int = 5) -> ProductVariant:
        with self.S() as db:
            return db.scalars(select(ProductVariant).join(Product).where(
                ProductVariant.stock >= min_stock, Product.is_active == True)).first()  # noqa: E712

    def add_to_cart(self, c: TestClient, variant_id: int, qty: int = 1):
        return c.post("/cart/add", data={"csrf_token": self.csrf(c.get("/cart").text), "variant_id": str(variant_id),
                                         "quantity": str(qty)}, follow_redirects=False)

    def checkout(self, c: TestClient, **overrides):
        data = {"csrf_token": self.csrf(c.get("/checkout").text), "customer_name": "Khách B",
                "customer_email": "b@shoex.vn", "customer_phone": "0903333333",
                "shipping_address": "3 Lê Lợi, Quận 1, HCM", "payment_method": "COD", "customer_note": ""}
        data.update(overrides)
        return c.post("/checkout", data=data, follow_redirects=False)

    def coupon(self, **kw) -> Coupon:
        defaults = dict(description="test", discount_type="percent", discount_value=Decimal("10"),
                        min_order_amount=Decimal("0"), per_user_limit=1, is_active=True, is_flash_sale=False)
        defaults.update(kw)
        with self.S() as db:
            c = Coupon(**defaults)
            db.add(c)
            db.commit()
            return c


class TestExports(RoadmapCase):
    def test_excel_exports_need_admin(self) -> None:
        self.assertIn(self.client().get("/admin/export/orders", follow_redirects=False).status_code, (303, 401, 403))
        self.assertEqual(self.client("b@shoex.vn").get("/admin/export/orders", follow_redirects=False).status_code, 403)

    def test_every_workbook_opens_and_blocks_formula_injection(self) -> None:
        c = self.admin()
        for kind, header in (("orders", "Mã đơn"), ("inventory", "SKU"), ("customers", "Mã KH"), ("reviews", "Mã")):
            r = c.get(f"/admin/export/{kind}")
            self.assertEqual(r.status_code, 200, kind)
            self.assertIn("spreadsheetml", r.headers["content-type"])
            self.assertIn(f"shoex-{kind}-", r.headers["content-disposition"])
            ws = load_workbook(io.BytesIO(r.content)).active
            self.assertEqual(ws["A1"].value, header)
            self.assertGreater(ws.max_row, 1, kind)
        ws = load_workbook(io.BytesIO(c.get("/admin/export/customers").content)).active
        names = [row[1] for row in ws.iter_rows(min_row=2, values_only=True)]
        self.assertIn("'=HYPERLINK(\"http://evil\")", names)
        self.assertFalse(any(isinstance(n, str) and n.startswith("=") for n in names))
        self.assertEqual(c.get("/admin/export/passwords").status_code, 404)

    def test_printable_report(self) -> None:
        html = self.admin().get("/admin/reports").text
        self.assertIn("Báo cáo tổng hợp kinh doanh", html)
        self.assertIn("@media print", html)
        self.assertIn("/admin/export/inventory", html)


class TestPromotions(RoadmapCase):
    def test_wishlist_toggle_and_page(self) -> None:
        anon = self.client()
        r = anon.post("/wishlist/1/toggle", data={"csrf_token": self.csrf(anon.get("/login").text)}, follow_redirects=False)
        self.assertEqual(r.status_code, 303)
        self.assertIn("/login", r.headers["location"])
        c = self.client("b@shoex.vn")
        pid = self.variant().product_id
        token = self.csrf(c.get(f"/products/{pid}").text)
        self.assertEqual(c.post(f"/wishlist/{pid}/toggle", data={"next": "/wishlist"}, follow_redirects=False).status_code, 403)
        r = c.post(f"/wishlist/{pid}/toggle", data={"csrf_token": token, "next": "//evil.example"}, follow_redirects=False)
        self.assertEqual(r.headers["location"], f"/products/{pid}")  # open redirect blocked
        page = c.get("/wishlist").text
        self.assertIn(f"/products/{pid}", page)
        self.assertIn("♥ Đã yêu thích", c.get(f"/products/{pid}").text)
        c.post(f"/wishlist/{pid}/toggle", data={"csrf_token": token}, follow_redirects=False)
        with self.S() as db:
            self.assertEqual(db.scalar(select(Wishlist).where(Wishlist.user_id == self.b_id)), None)
        self.assertEqual(c.post("/wishlist/999999/toggle", data={"csrf_token": token}, follow_redirects=False).status_code, 303)

    def test_compare_page(self) -> None:
        with self.S() as db:
            ids = [p.product_id for p in db.scalars(select(Product).where(Product.is_active == True)).all()[:4]]  # noqa: E712
        self.assertEqual(promotion_service.parse_compare_ids("3,x,3,-1,5, 7 ,9"), [3, 5, 7])
        html = self.client().get(f"/compare?ids={ids[0]},{ids[1]},{ids[2]},{ids[3]}").text
        self.assertIn("Size còn hàng", html)
        self.assertEqual(html.count('href="/products/'), 6)  # 3 products x (header link + button), 4th dropped
        self.assertIn("Chọn ít nhất 2 đôi", self.client().get(f"/compare?ids={ids[0]}").text)
        self.assertNotEqual(self.client().get("/compare?ids=" + "9" * 80).status_code, 200)  # over max_length

    def test_coupon_rules(self) -> None:
        now = datetime.now()
        self.coupon(code="PCT20", discount_value=Decimal("20"), max_discount=Decimal("100000"), min_order_amount=Decimal("500000"))
        self.coupon(code="FIX50", discount_type="fixed", discount_value=Decimal("50000"))
        self.coupon(code="OLD", ends_at=now - timedelta(minutes=1))
        self.coupon(code="SOON", starts_at=now + timedelta(hours=1))
        self.coupon(code="OFF", is_active=False)
        self.coupon(code="GONE", usage_limit=3, used_count=3)
        with self.S() as db:
            ev = promotion_service.evaluate_coupon
            self.assertEqual(ev(db, " pct20 ", self.b_id, Decimal("400000") + Decimal("200000"))[1], Decimal("100000"))
            self.assertEqual(ev(db, "PCT20", self.b_id, Decimal("600000"))[1], Decimal("100000"))  # capped
            self.assertEqual(ev(db, "FIX50", self.b_id, Decimal("30000"))[1], Decimal("30000"))  # never above subtotal
            for code, msg in (("PCT20", "từ 500.000"), ("OLD", "hết hạn"), ("SOON", "chưa đến"), ("OFF", "không tồn tại"),
                              ("GONE", "hết lượt"), ("NOPE", "không tồn tại"), ("", "Vui lòng")):
                with self.assertRaises(ValueError) as ctx:
                    ev(db, code, self.b_id, Decimal("100000"))
                self.assertIn(msg, str(ctx.exception), code)

    def test_checkout_with_coupon_limits_and_release_on_cancel(self) -> None:
        self.coupon(code="ONCE10", discount_value=Decimal("10"), usage_limit=5)
        c = self.client("b@shoex.vn")
        v = self.variant()
        self.add_to_cart(c, v.variant_id)
        page = c.get("/checkout?coupon=once10").text
        self.assertIn("✔ ONCE10", page)
        self.assertIn('name="coupon_code" value="ONCE10"', page)
        r = self.checkout(c, coupon_code="ONCE10")
        self.assertEqual(r.status_code, 303)
        order_id = int(r.headers["location"].rsplit("/", 1)[1])
        with self.S() as db:
            order = db.get(Order, order_id)
            self.assertEqual(order.coupon_code, "ONCE10")
            self.assertEqual(order.discount_amount + order.total_amount, db.get(ProductVariant, v.variant_id).effective_price)
            self.assertGreater(order.discount_amount, 0)
            self.assertEqual(db.scalars(select(Coupon).where(Coupon.code == "ONCE10")).one().used_count, 1)
        self.assertIn("−", c.get(f"/my-orders/{order_id}").text)
        # same customer cannot use it twice; the cart is kept and the code shown again
        self.add_to_cart(c, v.variant_id)
        r = self.checkout(c, coupon_code="ONCE10")
        self.assertEqual(r.headers["location"], "/checkout?coupon=ONCE10")
        with self.S() as db:
            self.assertEqual(len(db.scalars(select(CartItem)).all()), 1)
            order_service.update_order(db, order_id, status="Cancelled")
            self.assertEqual(db.scalars(select(Coupon).where(Coupon.code == "ONCE10")).one().used_count, 0)
            self.assertIsNone(db.scalars(select(CouponRedemption).where(CouponRedemption.order_id == order_id)).first())
        self.assertEqual(self.checkout(c, coupon_code="ONCE10").status_code, 303)  # usable again after cancel

    def test_last_coupon_slot_cannot_be_taken_twice(self) -> None:
        coupon = self.coupon(code="LAST1", usage_limit=1)
        with self.S() as db1, self.S() as db2:
            promotion_service.claim_coupon(db1, coupon)
            db1.commit()
            with self.assertRaises(ValueError):
                promotion_service.claim_coupon(db2, coupon)

    def test_flash_sale_band_and_admin_coupons(self) -> None:
        self.assertNotIn("flash-sale-band", self.client().get("/").text)
        admin = self.admin()
        token = self.csrf(admin.get("/admin/coupons").text)
        end = (datetime.now() + timedelta(hours=5)).strftime("%Y-%m-%dT%H:%M")
        r = admin.post("/admin/coupons/create", data={"csrf_token": token, "code": "flash-30", "discount_value": "30",
                                                       "max_discount": "400000", "ends_at": end, "usage_limit": "10",
                                                       "is_flash_sale": "1"}, follow_redirects=False)
        self.assertEqual(r.status_code, 303)
        home = self.client().get("/").text
        self.assertIn("flash-sale-band", home)
        self.assertIn("FLASH-30", home)
        for bad in ({"code": "x", "discount_value": "10"}, {"code": "BAD CODE!", "discount_value": "10"},
                    {"code": "TOOBIG", "discount_value": "95"}, {"code": "FLASHNOEND", "discount_value": "10", "is_flash_sale": "1"},
                    {"code": "FLASH-30", "discount_value": "10"}):
            admin.post("/admin/coupons/create", data={"csrf_token": token, **bad}, follow_redirects=False)
        with self.S() as db:
            codes = {c.code for c in db.scalars(select(Coupon)).all()}
            self.assertNotIn("TOOBIG", codes)
            self.assertNotIn("FLASHNOEND", codes)
            cid = db.scalars(select(Coupon).where(Coupon.code == "FLASH-30")).one().coupon_id
        admin.post(f"/admin/coupons/{cid}/active", data={"csrf_token": token, "active": "0"}, follow_redirects=False)
        self.assertNotIn("flash-sale-band", self.client().get("/").text)
        self.assertEqual(self.client("b@shoex.vn").get("/admin/coupons", follow_redirects=False).status_code, 403)


class TestStaffRolesAndAudit(RoadmapCase):
    def make_staff(self, email: str, role: str) -> None:
        admin = self.admin()
        token = self.csrf(admin.get("/admin/staff").text)
        r = admin.post("/admin/staff/create", data={"csrf_token": token, "full_name": "NV " + role, "email": email,
                                                    "password": "Kho2026abc", "role": role}, follow_redirects=False)
        self.assertEqual(r.status_code, 303)

    def test_create_staff_validation(self) -> None:
        admin = self.admin()
        token = self.csrf(admin.get("/admin/staff").text)
        for bad in ({"password": "short1"}, {"password": "admin123"}, {"email": "b@shoex.vn"}, {"role": "superuser"}):
            data = {"csrf_token": token, "full_name": "X", "email": "x1@shoex.vn", "password": "Kho2026abc",
                    "role": "staff_support", **bad}
            admin.post("/admin/staff/create", data=data, follow_redirects=False)
        with self.S() as db:
            self.assertIsNone(db.scalars(select(User).where(User.email == "x1@shoex.vn")).first())

    def test_role_paths_are_enforced_on_the_server(self) -> None:
        self.make_staff("kho@shoex.vn", "staff_warehouse")
        self.make_staff("cskh@shoex.vn", "staff_support")
        kho = self.client("kho@shoex.vn", "Kho2026abc")
        for url in ("/admin", "/admin/products", "/admin/inventory-forecast", "/admin/categories", "/admin/export/inventory"):
            self.assertEqual(kho.get(url, follow_redirects=False).status_code, 200, url)
        for url in ("/admin/orders", "/admin/staff", "/admin/audit-log", "/admin/coupons", "/admin/export/orders", "/admin/ml"):
            self.assertEqual(kho.get(url, follow_redirects=False).status_code, 403, url)
        page = kho.get("/admin").text
        sidebar = page[page.index("<aside"):page.index("</aside>")]
        self.assertNotIn('href="/admin/orders"', page)  # dashboard buttons to forbidden pages are hidden too
        self.assertIn('href="/admin/products"', sidebar)
        self.assertNotIn('href="/admin/orders"', sidebar)
        self.assertNotIn('href="/admin/staff"', sidebar)
        cskh = self.client("cskh@shoex.vn", "Kho2026abc")
        self.assertEqual(cskh.get("/admin/orders", follow_redirects=False).status_code, 200)
        self.assertEqual(cskh.get("/admin/reviews", follow_redirects=False).status_code, 200)
        token = self.csrf(cskh.get("/admin/orders").text)
        r = cskh.post("/admin/products/create", data={"csrf_token": token, "name": "X"}, follow_redirects=False)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.client("b@shoex.vn").get("/admin", follow_redirects=False).status_code, 403)

    def test_role_change_and_lock_apply_without_relogin(self) -> None:
        self.make_staff("tam@shoex.vn", "staff_support")
        tam = self.client("tam@shoex.vn", "Kho2026abc")
        self.assertEqual(tam.get("/admin/orders", follow_redirects=False).status_code, 200)
        with self.S() as db:
            uid = db.scalars(select(User).where(User.email == "tam@shoex.vn")).one().user_id
            admin_id = db.scalars(select(User).where(User.email == "rm_admin@shoex.vn")).one().user_id
        admin = self.admin()
        token = self.csrf(admin.get("/admin/staff").text)
        admin.post(f"/admin/staff/{uid}/role", data={"csrf_token": token, "role": "staff_warehouse"}, follow_redirects=False)
        self.assertEqual(tam.get("/admin/orders", follow_redirects=False).status_code, 403)
        self.assertEqual(tam.get("/admin/products", follow_redirects=False).status_code, 200)
        admin.post(f"/admin/staff/{uid}/active", data={"csrf_token": token, "active": "0"}, follow_redirects=False)
        r = tam.get("/admin/products", follow_redirects=False)
        self.assertEqual(r.status_code, 303)
        self.assertIn("/login", r.headers["location"])
        # the admin cannot demote or lock themselves (last active admin)
        admin.post(f"/admin/staff/{admin_id}/role", data={"csrf_token": token, "role": "customer"}, follow_redirects=False)
        admin.post(f"/admin/staff/{admin_id}/active", data={"csrf_token": token, "active": "0"}, follow_redirects=False)
        with self.S() as db:
            me = db.get(User, admin_id)
            self.assertEqual((me.role, me.is_active), ("admin", True))

    def test_audit_log_records_success_error_and_denied(self) -> None:
        admin = self.admin()
        token = self.csrf(admin.get("/admin/coupons").text)
        admin.post("/admin/coupons/create", data={"csrf_token": token, "code": "AUDIT1", "discount_value": "5"},
                   follow_redirects=False)
        admin.post("/admin/coupons/create", data={"csrf_token": token, "code": "x", "discount_value": "5"},
                   follow_redirects=False)
        admin.post("/admin/coupons/create", data={"code": "NOCSRF", "discount_value": "5"}, follow_redirects=False)
        self.make_staff("kho2@shoex.vn", "staff_warehouse")
        self.client("kho2@shoex.vn", "Kho2026abc").get("/admin/staff", follow_redirects=False)
        with self.S() as db:
            rows = db.scalars(select(AdminAuditLog).order_by(AdminAuditLog.audit_id)).all()
        by = [(r.path, r.outcome, r.user_email) for r in rows]
        self.assertIn(("/admin/coupons/create", "success", "rm_admin@shoex.vn"), by)
        self.assertIn(("/admin/coupons/create", "error", "rm_admin@shoex.vn"), by)
        self.assertIn(("/admin/coupons/create", "denied", "rm_admin@shoex.vn"), by)
        self.assertIn(("/admin/staff", "denied", "kho2@shoex.vn"), by)
        ok = next(r for r in rows if r.outcome == "success" and r.path == "/admin/coupons/create")
        self.assertIn("AUDIT1", ok.detail)
        self.assertEqual(ok.entity, "coupons")
        self.assertFalse(any("Kho2026abc" in (r.detail or "") for r in rows))  # passwords never logged
        page = admin.get("/admin/audit-log?outcome=denied").text
        self.assertIn("kho2@shoex.vn", page)
        self.assertEqual(self.client("kho2@shoex.vn", "Kho2026abc").get("/admin/audit-log", follow_redirects=False).status_code, 403)


class TestLiveStatusAndEmail(RoadmapCase):
    SMTP = dict(SMTP_HOST="smtp.test", SMTP_PORT=587, SMTP_USERNAME="shop@test.vn", SMTP_PASSWORD="app-pass",
                SMTP_FROM="shop@test.vn", SMTP_USE_SSL=False)

    def smtp_settings(self):
        return patch.multiple(settings, **self.SMTP)

    def test_send_email_without_smtp_is_a_quiet_noop(self) -> None:
        with patch.object(settings, "SMTP_HOST", ""), patch("app.services.email_service.smtplib.SMTP") as smtp:
            self.assertEqual(email_service.send_email("a@b.vn", "x", "y")["reason"], "smtp-not-configured")
            smtp.assert_not_called()
        self.assertEqual(email_service.send_email("", "x", "y")["reason"], "no-recipient")

    def test_send_email_builds_a_safe_utf8_message(self) -> None:
        server = MagicMock()
        with self.smtp_settings(), patch("app.services.email_service.smtplib.SMTP", return_value=server) as smtp:
            r = email_service.send_email("khach@test.vn\r\nBcc: x@evil.com", "Đơn #1\r\nBcc: x@evil.com", "Xin chào Ánh")
        self.assertTrue(r["sent"])
        smtp.assert_called_once_with("smtp.test", 587, timeout=10)
        server.starttls.assert_called_once()
        server.login.assert_called_once_with("shop@test.vn", "app-pass")
        msg = server.send_message.call_args.args[0]
        self.assertNotIn("\n", msg["Subject"])
        self.assertNotIn("\n", msg["To"])
        self.assertIsNone(msg["Bcc"])
        self.assertIn("Xin chào Ánh", msg.get_content())
        with self.smtp_settings(), patch("app.services.email_service.smtplib.SMTP", side_effect=OSError("down")):
            self.assertFalse(email_service.send_email("a@b.vn", "x", "y")["sent"])  # never raises

    def test_checkout_and_status_change_send_emails(self) -> None:
        sent = []
        with patch("app.services.order_service.predict_order_priority", return_value="Low"), \
                patch("app.services.email_service.send_email", side_effect=lambda to, sub, txt: sent.append((to, sub, txt)) or {"sent": True}):
            c = self.client("b@shoex.vn")
            v = self.variant()
            self.add_to_cart(c, v.variant_id)
            r = self.checkout(c)
            order_id = int(r.headers["location"].rsplit("/", 1)[1])
            self.assertEqual(sent[-1][0], "b@shoex.vn")
            self.assertIn(f"#{order_id}", sent[-1][1])
            self.assertIn("Tổng thanh toán", sent[-1][2])
            admin = self.admin()
            token = self.csrf(admin.get("/admin/orders").text)
            admin.post(f"/admin/orders/{order_id}/update", data={"csrf_token": token, "status": "Confirmed",
                                                                 "priority": "Low"}, follow_redirects=False)
            self.assertIn("Đã xác nhận", sent[-1][1])
            n = len(sent)
            admin.post(f"/admin/orders/{order_id}/update", data={"csrf_token": token, "status": "Confirmed",
                                                                 "priority": "Medium"}, follow_redirects=False)
            self.assertEqual(len(sent), n)  # no e-mail when the status did not change
        live = c.get(f"/my-orders/{order_id}/status")
        self.assertEqual(live.json()["status"], "Confirmed")
        self.assertEqual(live.headers["cache-control"], "no-store")
        self.assertIn(f'data-live-order="{order_id}"', c.get(f"/my-orders/{order_id}").text)
        other = self.client("evil@shoex.vn")
        self.assertEqual(other.get(f"/my-orders/{order_id}/status").status_code, 404)
        self.assertEqual(self.client().get(f"/my-orders/{order_id}/status", follow_redirects=False).status_code, 303)

    def test_admin_test_email_button(self) -> None:
        admin = self.admin()
        token = self.csrf(admin.get("/admin/order-logs").text)
        with patch.object(settings, "SMTP_HOST", ""):
            admin.post("/admin/email/test", data={"csrf_token": token}, follow_redirects=False)
            self.assertIn("Chưa cấu hình SMTP", admin.get("/admin/order-logs").text)
        server = MagicMock()
        with self.smtp_settings(), patch("app.services.email_service.smtplib.SMTP", return_value=server):
            admin.post("/admin/email/test", data={"csrf_token": token}, follow_redirects=False)
        msg = server.send_message.call_args.args[0]
        self.assertEqual(msg["To"], "rm_admin@shoex.vn")


class TestNaturalLanguageOrdering(RoadmapCase):
    def pick(self):
        """A product with one colour in stock for some size, and a size that has two colours (if any)."""
        with self.S() as db:
            for p in db.scalars(select(Product).where(Product.is_active == True)).all():  # noqa: E712
                by_size = {}
                for v in p.variants:
                    if v.is_active and v.stock > 2:
                        by_size.setdefault(v.shoe_size, set()).add(v.color)
                single = next((sz for sz, cs in by_size.items() if len(cs) == 1), None)
                if single:
                    return p.name, single, next(iter(by_size[single]))
        self.skipTest("no single-colour size in the seed")

    def ask(self, text: str, user_id: int | None):
        with self.S() as db:
            return chatbot.answer(db, text, [], user_id)

    def cart_qty(self, user_id: int) -> int:
        with self.S() as db:
            return sum(i.quantity for i in db.scalars(select(CartItem)).all() if i.cart.user_id == user_id)

    def test_order_by_sentence_adds_to_the_customers_cart(self) -> None:
        name, size, color = self.pick()
        self.assertIn("đăng nhập", self.ask(f"mua {name} size {size}", None)["reply"])
        r = self.ask(f"mua 2 đôi {name} size {size}", self.b_id)
        self.assertIn("Đã thêm 2 đôi", r["reply"])
        self.assertIn(color, r["reply"])
        self.assertEqual(r["cart_count"], 2)
        self.assertIn("/checkout", [link["url"] for link in r["links"]])
        self.assertEqual(self.cart_qty(self.b_id), 2)
        self.assertEqual(self.cart_qty(self.evil_id), 0)
        with self.S() as db:
            self.assertEqual(db.scalar(select(Order).where(Order.user_id == self.b_id, Order.status == "Pending")), None)  # never ordered

    def test_missing_size_or_colour_is_asked_back(self) -> None:
        name, _size, _color = self.pick()
        r = self.ask(f"mình muốn mua {name}", self.b_id)
        self.assertIn("Bạn muốn lấy size nào", r["reply"])
        self.assertTrue(r["suggestions"])
        self.assertEqual(self.cart_qty(self.b_id), 0)
        self.assertIn("còn", self.ask(f"{name} còn size 42 không", self.b_id)["reply"])  # stock question is not an order
        self.assertEqual(self.cart_qty(self.b_id), 0)

    def test_quantity_is_capped_and_stock_checked(self) -> None:
        name, size, _ = self.pick()
        r = self.ask(f"đặt 99 đôi {name} size {size}", self.b_id)  # "99" is not parsed beyond 2 digits; capped at 5
        self.assertLessEqual(self.cart_qty(self.b_id), 5)
        self.assertIn("reply", r)

    def test_chat_endpoint_returns_cart_count(self) -> None:
        name, size, _ = self.pick()
        chat_router.reset_rate_limit()
        c = self.client("b@shoex.vn")
        token = re.search(r'name="csrf-token" content="([^"]+)"', c.get("/").text).group(1)
        r = c.post("/chat", json={"message": f"thêm {name} size {size} vào giỏ"}, headers={"X-CSRF-Token": token})
        self.assertEqual(r.json()["cart_count"], 1)


class TestCacheAndRateLimit(RoadmapCase):
    def setUp(self) -> None:
        super().setUp()
        cache.reset()

    def test_memory_backend_window_and_json_values(self) -> None:
        mem = cache.MemoryBackend()
        self.assertEqual([mem.incr("k", 60)[0] for _ in range(3)], [1, 2, 3])
        mem.set("x", "1", ttl=-1)
        self.assertIsNone(mem.get("x"))  # expired
        calls = []
        producer = lambda: calls.append(1) or {"total": Decimal("12.50"), "n": 3}  # noqa: E731
        first = cache.cached("t:demo", 60, producer)
        second = cache.cached("t:demo", 60, producer)
        self.assertEqual(first, second)
        self.assertEqual(first["total"], "12.50")  # same JSON shape on miss and hit
        self.assertEqual(len(calls), 1)
        cache.invalidate("t:")
        cache.cached("t:demo", 60, producer)
        self.assertEqual(len(calls), 2)

    def test_dashboard_cache_is_invalidated_by_new_orders(self) -> None:
        admin = self.admin()
        with self.S() as db:
            before = db.scalar(select(func.count()).select_from(Order))
        self.assertIn(f"{before} đơn hàng hợp lệ", admin.get("/admin").text)
        with patch("app.services.order_service.predict_order_priority", return_value="Low"), \
                patch("app.services.email_service.send_email", return_value={"sent": False}):
            c = self.client("b@shoex.vn")
            self.add_to_cart(c, self.variant().variant_id)
            self.assertEqual(self.checkout(c).status_code, 303)
        self.assertIn(f"{before + 1} đơn hàng hợp lệ", admin.get("/admin").text)

    def test_api_rate_limit_returns_429_with_retry_after(self) -> None:
        c = TestClient(app)
        with patch.object(settings, "API_RATE_LIMIT_PER_MINUTE", 3):
            codes = [c.get("/api/v1/products", headers={"X-API-Key": settings.APP_API_KEY}) for _ in range(4)]
            other = c.get("/api/v1/products", headers={"X-API-Key": "another-key"})
        self.assertEqual([r.status_code for r in codes[:3]], [200, 200, 200])
        self.assertEqual(codes[2].headers["x-ratelimit-remaining"], "0")
        self.assertEqual(codes[3].status_code, 429)
        self.assertGreater(int(codes[3].headers["retry-after"]), 0)
        self.assertNotEqual(other.status_code, 429)  # separate counter per key
        self.assertNotIn("x-ratelimit-limit", c.get("/").headers)  # web pages are not limited here

    def test_unreachable_redis_falls_back_to_memory(self) -> None:
        old = cache._backend
        try:
            cache._backend = None
            with patch.object(settings, "REDIS_URL", "redis://127.0.0.1:1/0"):
                self.assertEqual(cache.backend().name, "memory")
                self.assertTrue(cache.hit("fallback", 2, 60)[0])
        finally:
            cache._backend = old


class TestAlembicAndDocker(unittest.TestCase):
    ROOT = __import__("pathlib").Path(__file__).resolve().parent.parent

    def test_alembic_builds_the_schema_and_matches_the_models(self) -> None:
        import os
        import tempfile

        from alembic import command
        from alembic.config import Config
        from alembic.util.exc import AutogenerateDiffsDetected

        with tempfile.TemporaryDirectory() as tmp:
            url = f"sqlite:///{tmp}/alembic.db"
            cfg = Config(str(self.ROOT / "alembic.ini"))
            cfg.set_main_option("script_location", str(self.ROOT / "alembic"))
            with patch.dict(os.environ, {"ALEMBIC_DATABASE_URL": url}):
                command.upgrade(cfg, "head")
                try:
                    command.check(cfg)  # models and migrations agree: a model change needs a new revision
                except AutogenerateDiffsDetected as exc:
                    self.fail(f"Models changed without an Alembic revision: {exc}")
                engine = create_engine(url)
                with engine.connect() as conn:
                    tables = set(__import__("sqlalchemy").inspect(conn).get_table_names())
                engine.dispose()
                self.assertTrue({"orders", "coupons", "wishlists", "admin_audit_logs", "alembic_version"} <= tables)
                command.downgrade(cfg, "base")

    def test_docker_files_are_consistent(self) -> None:
        compose = (self.ROOT / "docker-compose.yml").read_text(encoding="utf-8")
        dockerfile = (self.ROOT / "Dockerfile").read_text(encoding="utf-8")
        for needle in ("postgres:16", "redis:7", "SHOEX_DATABASE_SCHEMA.sql", "SHOEX_SAMPLE_DATA_POSTGRES.sql",
                       "DATABASE_URL", "REDIS_URL", "healthcheck", "condition: service_healthy"):
            self.assertIn(needle, compose)
        self.assertIn("uvicorn", dockerfile)
        self.assertIn("USER", dockerfile)  # does not run as root
        self.assertIn(".env", (self.ROOT / ".dockerignore").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
