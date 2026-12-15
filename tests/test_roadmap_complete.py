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

from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core import login_guard
from app.core.database import Base, get_db
from app.core.security import hash_password
from app.main import app
from app.models import CartItem, Category, Order, Product, ProductVariant, User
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


if __name__ == "__main__":
    unittest.main()
