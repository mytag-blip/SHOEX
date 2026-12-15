"""
Demand forecast, COD risk scoring and VNPay payment (Isolated In-Memory SQLite ONLY - zero writes on SHOEX_DB).
"""
from __future__ import annotations

import random
import re
import unittest
from datetime import datetime, timedelta
from decimal import Decimal
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.ai import cod_risk, forecast
from app.core.database import Base, get_db
from app.core.security import hash_password
from app.main import app
from app.models import Category, Order, OrderDetail, PaymentTransaction, ProductVariant, User
from app.services import payment_service
from scripts.seed_demo_data import seed


class TestNextFeatures(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(cls.engine)
        cls.Session = sessionmaker(bind=cls.engine, autoflush=False, expire_on_commit=False)
        with cls.Session() as db:
            for i, slug in enumerate(["giay-chay-bo", "giay-sneaker-lifestyle", "giay-bong-ro", "giay-da-bong",
                                      "giay-cong-so-casual"]):
                db.add(Category(name=f"Danh mục {i}", slug=slug, is_active=True))
            db.add_all([
                User(full_name="Admin Next", email="admin_next@shoex.vn", password_hash=hash_password("admin123"),
                     role="admin", is_active=True),
                User(full_name="Khách Thanh Toán", email="payer@shoex.vn", password_hash=hash_password("customer123"),
                     phone="0909000111", default_address="1 Lê Lợi, Q1, TP.HCM", role="customer", is_active=True),
            ])
            db.commit()
            seed(db, random.Random(5))
        cod_risk.clear_cache()

        def override_get_db():
            db = cls.Session()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db

    @classmethod
    def tearDownClass(cls) -> None:
        app.dependency_overrides.pop(get_db, None)
        cod_risk.clear_cache()
        cls.engine.dispose()

    @staticmethod
    def _csrf(html: str) -> str:
        return re.search(r'name="csrf_token"\s+value="([^"]+)"', html).group(1)

    def _login(self, client: TestClient, email: str, password: str) -> None:
        resp = client.post("/login", data={"csrf_token": self._csrf(client.get("/login").text), "email": email,
                                           "password": password}, follow_redirects=False)
        self.assertEqual(resp.status_code, 303)

    # ---- Forecast ------------------------------------------------------------------------
    def test_01_forecast_helpers(self) -> None:
        self.assertEqual(forecast.holt_forecast([]), 0.0)
        self.assertAlmostEqual(forecast.holt_forecast([4, 4, 4, 4]), 4.0, places=1)
        self.assertGreater(forecast.holt_forecast([1, 2, 3, 4, 5]), 4.0)  # follows an upward trend
        self.assertEqual(forecast.clip_outliers([1, 2, 1, 40])[-1], 6.0)  # bulk order capped at 3x median week (2)

    def test_02_forecast_flags_sold_out_variant(self) -> None:
        with self.Session() as db:
            sold = db.execute(
                select(OrderDetail.variant_id).join(Order, Order.order_id == OrderDetail.order_id)
                .where(Order.status != "Cancelled").limit(1)
            ).scalar_one()
            variant = db.get(ProductVariant, sold)
            variant.stock = 0
            db.commit()
            data = forecast.build_forecast(db)
        row = next(r for r in data["variants"] if r["variant"].variant_id == sold)
        self.assertEqual(row["label"], "Hết hàng")
        self.assertGreaterEqual(row["reorder"], 2)
        self.assertIn(data["params"]["method"], forecast.METHODS)
        self.assertIn("mae_naive", data["backtest"])

    # ---- COD risk ------------------------------------------------------------------------
    def test_03_rule_score_factors(self) -> None:
        base = {"new_customer": 0.0, "amount": 1_000_000, "prior_cancels": 0.0, "prior_orders": 4.0,
                "prior_cancel_rate": 0.0, "pairs": 1.0, "night": 0.0, "missing_contact": 0.0, "prior_completed": 4.0}
        low, reasons = cod_risk.rule_score(base)
        self.assertEqual(low, 0)
        self.assertTrue(any("Khách quen" in r for r in reasons))
        risky = dict(base, prior_cancels=2.0, prior_cancel_rate=0.5, prior_completed=2.0, missing_contact=1.0, night=1.0)
        score, reasons = cod_risk.rule_score(risky)
        self.assertGreaterEqual(score, cod_risk.HIGH)
        self.assertEqual(cod_risk.level_of(score)[0], "high")

    def test_04_score_uses_only_earlier_orders(self) -> None:
        with self.Session() as db:
            user = User(full_name="Khách Hay Hủy", email="cancel@shoex.vn", password_hash="x", phone="0911222333",
                        role="customer", is_active=True)
            db.add(user)
            db.flush()
            t0 = datetime(2026, 11, 1, 10, 0)
            for i in range(2):
                db.add(Order(customer_name=user.full_name, product_description="Giày x1 đôi", priority="Low",
                             status="Cancelled", user_id=user.user_id, customer_phone=user.phone,
                             shipping_address="HN", payment_method="COD", total_amount=Decimal("900000"),
                             created_at=t0 + timedelta(days=i)))
            new = Order(customer_name=user.full_name, product_description="Giày x1 đôi", priority="Low",
                        status="Pending", user_id=user.user_id, customer_phone=user.phone, shipping_address="HN",
                        payment_method="COD", total_amount=Decimal("900000"), created_at=t0 + timedelta(days=5))
            first = Order(customer_name="Người mới", product_description="Giày x1 đôi", priority="Low",
                          status="Pending", customer_phone="0999888777", shipping_address="HCM",
                          payment_method="COD", total_amount=Decimal("900000"), created_at=t0)
            db.add_all([new, first])
            db.commit()
            scores = cod_risk.score_orders(db, [new, first])
        self.assertTrue(any("Đã từng hủy 2 đơn" in r for r in scores[new.order_id]["reasons"]))
        self.assertGreater(scores[new.order_id]["score"], scores[first.order_id]["score"])

    # ---- VNPay ---------------------------------------------------------------------------
    def test_05_signature_roundtrip_and_tamper(self) -> None:
        self.assertEqual(payment_service.mode(), "demo")
        params = {"vnp_Amount": "150000000", "vnp_TxnRef": "1-abc", "vnp_OrderInfo": "Thanh toan don #1"}
        _tmn, secret = payment_service._credentials()
        signed = dict(params, vnp_SecureHash=payment_service.sign(params, secret))
        self.assertTrue(payment_service.verify(signed))
        self.assertFalse(payment_service.verify(dict(signed, vnp_Amount="100")))
        self.assertFalse(payment_service.verify(params))

    def _checkout_vnpay(self, client: TestClient) -> tuple[int, dict[str, str]]:
        with self.Session() as db:
            variant = db.scalars(select(ProductVariant).where(ProductVariant.stock > 2)).first()
        page = client.get(f"/products/{variant.product_id}")
        client.post("/cart/add", data={"csrf_token": self._csrf(page.text), "variant_id": str(variant.variant_id),
                                       "quantity": "1"}, follow_redirects=False)
        checkout = client.get("/checkout")
        resp = client.post("/checkout", data={
            "csrf_token": self._csrf(checkout.text), "customer_name": "Khách Thanh Toán", "customer_email": "payer@shoex.vn",
            "customer_phone": "0909000111", "shipping_address": "1 Lê Lợi, Q1, TP.HCM", "payment_method": "VNPAY",
        }, follow_redirects=False)
        self.assertEqual(resp.status_code, 303)
        url = urlparse(resp.headers["location"])
        self.assertEqual(url.path, "/payment/demo-gateway")
        params = {k: v[0] for k, v in parse_qs(url.query).items()}
        return int(params["vnp_TxnRef"].split("-")[0]), params

    def test_06_vnpay_demo_flow_success_replay_and_tamper(self) -> None:
        with TestClient(app) as client:
            self._login(client, "payer@shoex.vn", "customer123")
            order_id, params = self._checkout_vnpay(client)
            gateway = client.get("/payment/demo-gateway", params=params)
            self.assertIn("Chữ ký HMAC-SHA512 hợp lệ", gateway.text)
            tampered = client.get("/payment/demo-gateway", params=dict(params, vnp_Amount="100"))
            self.assertIn("Yêu cầu thanh toán không hợp lệ", tampered.text)

            done = client.get("/payment/demo-gateway/complete", params=dict(params, outcome="success", bank_code="NCB"),
                              follow_redirects=False)
            ret = urlparse(done.headers["location"])
            self.assertEqual(ret.path, "/payment/vnpay/return")
            back = {k: v[0] for k, v in parse_qs(ret.query).items()}
            final = client.get("/payment/vnpay/return", params=back, follow_redirects=False)
            self.assertEqual(final.headers["location"], f"/my-orders/{order_id}")
            with self.Session() as db:
                order = db.get(Order, order_id)
                self.assertEqual(order.status, "Confirmed")
                self.assertTrue(order.is_paid_online)
            page = client.get(f"/my-orders/{order_id}")
            self.assertIn("Đã thanh toán", page.text)

            replay = client.get("/payment/vnpay/ipn", params=back)
            self.assertEqual(replay.json()["RspCode"], "02")
            forged = client.get("/payment/vnpay/ipn", params=dict(back, vnp_SecureHash="00" * 64))
            self.assertEqual(forged.json()["RspCode"], "97")

    def test_07_vnpay_failed_payment_can_be_retried(self) -> None:
        with TestClient(app) as client:
            self._login(client, "payer@shoex.vn", "customer123")
            order_id, params = self._checkout_vnpay(client)
            done = client.get("/payment/demo-gateway/complete", params=dict(params, outcome="insufficient"),
                              follow_redirects=False)
            back = {k: v[0] for k, v in parse_qs(urlparse(done.headers["location"]).query).items()}
            client.get("/payment/vnpay/return", params=back, follow_redirects=False)
            with self.Session() as db:
                order = db.get(Order, order_id)
                self.assertEqual(order.status, "Pending")
                self.assertEqual(order.latest_payment.status, "FAILED")
            page = client.get(f"/my-orders/{order_id}")
            self.assertIn("qua VNPay", page.text)  # pay-again button
            retry = client.post(f"/my-orders/{order_id}/pay", data={"csrf_token": self._csrf(page.text)},
                                follow_redirects=False)
            self.assertEqual(urlparse(retry.headers["location"]).path, "/payment/demo-gateway")
            with self.Session() as db:
                self.assertEqual(len(db.scalars(select(PaymentTransaction).where(
                    PaymentTransaction.order_id == order_id)).all()), 2)

    def test_08_amount_mismatch_rejected(self) -> None:
        with self.Session() as db:
            txn = db.scalars(select(PaymentTransaction).where(PaymentTransaction.status == "PENDING")).first()
            if txn is None:
                self.skipTest("no pending transaction")
            _tmn, secret = payment_service._credentials()
            params = {"vnp_TxnRef": txn.txn_ref, "vnp_Amount": str(int(txn.amount) * 100 - 100),
                      "vnp_ResponseCode": "00", "vnp_TransactionStatus": "00"}
            params["vnp_SecureHash"] = payment_service.sign(params, secret)
            code, _t, _m = payment_service.settle(db, params)
        self.assertEqual(code, "04")

    # ---- Admin pages -------------------------------------------------------------------------
    def test_09_admin_pages(self) -> None:
        with TestClient(app) as client:
            self._login(client, "admin_next@shoex.vn", "admin123")
            fc = client.get("/admin/inventory-forecast")
            self.assertEqual(fc.status_code, 200)
            self.assertIn("Phương pháp dự báo được chọn tự động", fc.text)
            risk = client.get("/admin/cod-risk")
            self.assertEqual(risk.status_code, 200)
            self.assertIn("ROC-AUC", risk.text)
            orders = client.get("/admin/orders")
            self.assertEqual(orders.status_code, 200)


if __name__ == "__main__":
    unittest.main()
