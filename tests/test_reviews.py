"""
Product reviews after purchase (Isolated In-Memory SQLite ONLY - zero writes on real SHOEX_DB).
Covers:
 1. Reviews are locked until the order is Completed.
 2. Only the order owner can review, and only products inside that order.
 3. Rating 1-5 and a required comment of at most 250 characters.
 4. One review per customer per product: submitting again updates it.
 5. Web flow: customer submits the form, product page shows the review and average.
 6. Admin can hide a review; hidden reviews disappear from the product page.
"""
from __future__ import annotations

import re
import unittest
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.security import hash_password
from app.main import app
from app.models import Category, Order, OrderDetail, Product, ProductReview, ProductVariant, User
from app.services import review_service


class TestProductReviews(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=cls.engine)
        cls.TestSession = sessionmaker(bind=cls.engine, autoflush=False, autocommit=False, expire_on_commit=False)

        with cls.TestSession() as db:
            admin = User(full_name="Admin Review", email="admin_rv@shoex.vn",
                         password_hash=hash_password("admin123"), role="admin", is_active=True)
            buyer = User(full_name="Nguyễn Văn Minh", email="buyer_rv@shoex.vn",
                         password_hash=hash_password("customer123"), role="customer", is_active=True)
            other = User(full_name="Trần Thị Lan", email="other_rv@shoex.vn",
                         password_hash=hash_password("customer123"), role="customer", is_active=True)
            db.add_all([admin, buyer, other])
            cat = Category(name="Running RV", slug="running-rv", is_active=True)
            db.add(cat)
            db.flush()
            bought = Product(category_id=cat.category_id, sku="SHX-RV-001", name="SHOEX Review Runner",
                             brand="SHOEX", base_price=Decimal("2000000.00"), description="Giày test đánh giá",
                             is_active=True)
            not_bought = Product(category_id=cat.category_id, sku="SHX-RV-002", name="SHOEX Not Bought",
                                 brand="SHOEX", base_price=Decimal("1500000.00"), description="Không có trong đơn",
                                 is_active=True)
            db.add_all([bought, not_bought])
            db.flush()
            variant = ProductVariant(product_id=bought.product_id, variant_sku="SHX-RV-001-42", shoe_size="42",
                                     color="Cam Neon", stock=10, is_active=True)
            db.add(variant)
            db.flush()

            def make_order(status: str) -> Order:
                order = Order(customer_name=buyer.full_name, product_description="SHOEX Review Runner x1",
                              priority="Low", status=status, user_id=buyer.user_id,
                              total_amount=Decimal("2000000.00"))
                db.add(order)
                db.flush()
                db.add(OrderDetail(order_id=order.order_id, variant_id=variant.variant_id,
                                   product_name_snapshot=bought.name, shoe_size_snapshot="42",
                                   color_snapshot="Cam Neon", unit_price=Decimal("2000000.00"), quantity=1))
                return order

            completed = make_order("Completed")
            shipping = make_order("Shipping")
            db.commit()
            cls.buyer_id = buyer.user_id
            cls.other_id = other.user_id
            cls.product_id = bought.product_id
            cls.not_bought_id = not_bought.product_id
            cls.completed_id = completed.order_id
            cls.shipping_id = shipping.order_id

        def override_get_db():
            db = cls.TestSession()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db

    @classmethod
    def tearDownClass(cls) -> None:
        app.dependency_overrides.pop(get_db, None)
        cls.engine.dispose()

    def setUp(self) -> None:
        with self.TestSession() as db:
            for r in db.scalars(select(ProductReview)).all():
                db.delete(r)
            db.commit()

    def _submit(self, **overrides):
        args = dict(user_id=self.buyer_id, order_id=self.completed_id, product_id=self.product_id,
                    rating=5, comment="Êm chân, đúng size.", would_buy_again=True)
        args.update(overrides)
        with self.TestSession() as db:
            return review_service.submit_review(db, **args)

    @staticmethod
    def _login(client: TestClient, email: str, password: str) -> None:
        page = client.get("/login")
        csrf = re.search(r'name="csrf_token"\s+value="([^"]+)"', page.text).group(1)
        resp = client.post("/login", data={"csrf_token": csrf, "email": email, "password": password},
                           follow_redirects=False)
        assert resp.status_code == 303, resp.status_code

    def test_01_locked_until_order_completed(self) -> None:
        with self.assertRaisesRegex(ValueError, "Hoàn thành"):
            self._submit(order_id=self.shipping_id)

    def test_02_only_owner_and_products_in_order(self) -> None:
        with self.assertRaisesRegex(ValueError, "Không tìm thấy đơn hàng"):
            self._submit(user_id=self.other_id)
        with self.assertRaisesRegex(ValueError, "không có trong đơn"):
            self._submit(product_id=self.not_bought_id)

    def test_03_rating_and_comment_validation(self) -> None:
        for bad in (0, 6):
            with self.assertRaisesRegex(ValueError, "1 đến 5 sao"):
                self._submit(rating=bad)
        with self.assertRaisesRegex(ValueError, "nhận xét"):
            self._submit(comment="   ")
        with self.assertRaisesRegex(ValueError, "250"):
            self._submit(comment="a" * 251)

    def test_04_one_review_per_customer_product_updates(self) -> None:
        review, created = self._submit(rating=3, comment="Tạm ổn")
        self.assertTrue(created)
        again, created_again = self._submit(rating=5, comment="Mang lâu thấy rất êm", would_buy_again=False)
        self.assertFalse(created_again)
        self.assertEqual(again.review_id, review.review_id)
        with self.TestSession() as db:
            rows = db.scalars(select(ProductReview)).all()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0].rating, 5)
            self.assertFalse(rows[0].would_buy_again)

    def test_05_web_flow_shows_review_on_product_page(self) -> None:
        with TestClient(app) as client:
            self._login(client, "buyer_rv@shoex.vn", "customer123")
            page = client.get(f"/my-orders/{self.completed_id}")
            self.assertEqual(page.status_code, 200)
            self.assertIn("Viết đánh giá", page.text)
            csrf = re.search(r'name="csrf_token"\s+value="([^"]+)"', page.text).group(1)
            resp = client.post(
                f"/my-orders/{self.completed_id}/reviews",
                data={"csrf_token": csrf, "product_id": str(self.product_id), "rating": "4",
                      "comment": "Giày đẹp, màu cam rất nổi", "would_buy_again": "1"},
                follow_redirects=False,
            )
            self.assertEqual(resp.status_code, 303)

            shipping_page = client.get(f"/my-orders/{self.shipping_id}")
            self.assertNotIn("Viết đánh giá", shipping_page.text)

            product_page = client.get(f"/products/{self.product_id}")
            self.assertIn("Giày đẹp, màu cam rất nổi", product_page.text)
            self.assertIn("Minh N.", product_page.text)
            reviews_html = product_page.text.split('id="product-reviews"', 1)[1]
            self.assertNotIn("Nguyễn Văn Minh", reviews_html)  # only the masked name is published
            self.assertIn("Size 42 · Cam Neon", product_page.text)
            self.assertIn("1 đánh giá", product_page.text)

    def test_06_admin_can_hide_review(self) -> None:
        review, _ = self._submit(comment="Nhận xét sẽ bị ẩn")
        with TestClient(app) as client:
            self._login(client, "admin_rv@shoex.vn", "admin123")
            page = client.get("/admin/reviews")
            self.assertEqual(page.status_code, 200)
            self.assertIn("Nhận xét sẽ bị ẩn", page.text)
            csrf = re.search(r'name="csrf_token"\s+value="([^"]+)"', page.text).group(1)
            resp = client.post(f"/admin/reviews/{review.review_id}/visibility",
                               data={"csrf_token": csrf, "visible": "0"}, follow_redirects=False)
            self.assertEqual(resp.status_code, 303)
            product_page = client.get(f"/products/{self.product_id}")
            self.assertNotIn("Nhận xét sẽ bị ẩn", product_page.text)
            self.assertIn("Chưa có đánh giá", product_page.text)


    def test_07_admin_roadmap_page_shows_live_snapshot(self) -> None:
        with TestClient(app) as client:
            anon = client.get("/admin/roadmap", follow_redirects=False)
            self.assertIn(anon.status_code, (302, 303, 401, 403))
            self._login(client, "admin_rv@shoex.vn", "admin123")
            page = client.get("/admin/roadmap")
            self.assertEqual(page.status_code, 200)
            self.assertIn("Đề Xuất Phát Triển", page.text)
            self.assertIn("Đã hoàn thành 100% lộ trình", page.text)  # every roadmap item is done
            self.assertIn("Kịch bản demo", page.text)
            self.assertIn("LogisticRegression", page.text)

if __name__ == "__main__":
    unittest.main()
