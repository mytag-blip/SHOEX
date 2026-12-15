"""
New AI features (Isolated In-Memory SQLite ONLY - zero writes on real SHOEX_DB):
 1. Hybrid recommender: similar products stay in the same category, personal picks, LOO evaluation.
 2. Review sentiment model: clear positive / negative / neutral texts, summary vs star ratings.
 3. Size advisor fit profile derived from buyers' comments.
 4. Admin pages: /admin/ml (playgrounds), /admin/reviews?sentiment=..., dashboard charts, roadmap.
 5. Product page shows "Giày Tương Tự" and the size advisor.
"""
from __future__ import annotations

import random
import re
import unittest
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.ai import recommender, sentiment
from app.core.database import Base, get_db
from app.core.security import hash_password
from app.main import app
from app.models import Category, Product, ProductVariant, User
from scripts.seed_demo_data import seed


class TestAIFeatures(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(cls.engine)
        cls.Session = sessionmaker(bind=cls.engine, autoflush=False, expire_on_commit=False)
        with cls.Session() as db:
            for i, slug in enumerate(["giay-chay-bo", "giay-sneaker-lifestyle", "giay-bong-ro", "giay-da-bong",
                                      "giay-cong-so-casual"]):
                db.add(Category(name=f"Danh mục {i}", slug=slug, is_active=True))
            db.add(User(full_name="Admin AI", email="admin_ai@shoex.vn", password_hash=hash_password("admin123"),
                        role="admin", is_active=True))
            db.commit()
            seed(db, random.Random(11))  # 16 products, customers, orders, reviews
        recommender.clear_cache()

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
        recommender.clear_cache()
        cls.engine.dispose()

    def _login_admin(self, client: TestClient) -> None:
        page = client.get("/login")
        csrf = re.search(r'name="csrf_token"\s+value="([^"]+)"', page.text).group(1)
        resp = client.post("/login", data={"csrf_token": csrf, "email": "admin_ai@shoex.vn", "password": "admin123"},
                           follow_redirects=False)
        self.assertEqual(resp.status_code, 303)

    # 1. Recommender ---------------------------------------------------------------------
    def test_01_similar_products_prefer_same_category(self) -> None:
        with self.Session() as db:
            products = db.query(Product).all()
            same = total = 0
            for p in products:
                recs = recommender.similar_products(db, p.product_id, k=3)
                self.assertNotIn(p.product_id, [r.product_id for r in recs])
                same += sum(r.category_id == p.category_id for r in recs)
                total += len(recs)
            self.assertGreaterEqual(same / total, 0.75)

    def test_02_personal_picks_and_evaluation(self) -> None:
        with self.Session() as db:
            model = recommender.get_model(db)
            user_id, bought = next((u, b) for u, b in model.baskets.items() if b)
            picks = recommender.recommend_for_user(db, user_id, k=4)
            self.assertTrue(picks)
            self.assertFalse({p.product_id for p in picks} & bought, "already bought products are not recommended")
            ev = recommender.evaluate(db)
            self.assertGreater(ev["trials"], 0)
            self.assertTrue(0 <= ev["hit_rate"] <= 1)
            self.assertEqual(ev["coverage"] <= 1, True)

    # 2. Sentiment -----------------------------------------------------------------------
    def test_03_sentiment_model_on_clear_texts(self) -> None:
        self.assertTrue(sentiment.is_available())
        cases = {
            "Giày đi rất êm, đóng gói cẩn thận, quá đáng tiền!": "positive",
            "Giao sai màu, keo bị hở, quá thất vọng": "negative",
            "giay binh thuong, tam on": "neutral",
        }
        for text, expected in cases.items():
            self.assertEqual(sentiment.analyze_one(text)["label"], expected, text)

    def test_04_sentiment_summary_against_stars(self) -> None:
        from app.models import ProductReview

        with self.Session() as db:
            reviews = db.query(ProductReview).all()
            summary = sentiment.summarize(reviews)
        self.assertEqual(summary["total"], len(reviews))
        self.assertGreaterEqual(summary["agreement_with_stars"], 0.8)
        self.assertEqual(sum(summary["counts"].values()), len(reviews))

    # 3. Size advisor fit profile ----------------------------------------------------------
    def test_05_fit_profile_from_reviews(self) -> None:
        from app.routers.web.store import _fit_profile

        class R:
            def __init__(self, comment):
                self.comment, self.is_visible = comment, True

        class P:
            category = None

            def __init__(self, comments):
                self.visible_reviews = [R(c) for c in comments]

        self.assertEqual(_fit_profile(P(["Form hơi ôm", "Size hơi nhỏ", "Đẹp"]))["fit_adjust"], 1)
        self.assertEqual(_fit_profile(P(["Hơi rộng so với chân", "rộng"]))["fit_adjust"], -1)
        self.assertEqual(_fit_profile(P(["Đúng size, êm"]))["fit_adjust"], 0)

    # 4-5. Pages ----------------------------------------------------------------------------
    def test_06_admin_ml_page_and_playgrounds(self) -> None:
        with TestClient(app) as client:
            self._login_admin(client)
            page = client.get("/admin/ml", params={"priority_text": "Cần gấp trong ngày, giao hỏa tốc!",
                                                   "review_text": "giao hang cham, that vong"})
            self.assertEqual(page.status_code, 200)
            self.assertIn("Giám Sát Model AI", page.text)
            self.assertIn("Ma trận nhầm lẫn", page.text)
            self.assertIn("Tiêu cực", page.text)
            self.assertIn("HitRate@5", page.text)
            reviews = client.get("/admin/reviews", params={"sentiment": "negative"})
            self.assertEqual(reviews.status_code, 200)
            self.assertIn("Phân tích cảm xúc", reviews.text)
            dashboard = client.get("/admin")
            self.assertEqual(dashboard.status_code, 200)
            self.assertIn("DOANH THU 30 NGÀY", dashboard.text)
            roadmap = client.get("/admin/roadmap")
            self.assertIn("Vừa hoàn thành", roadmap.text)

    def test_07_product_page_similar_and_size_advisor(self) -> None:
        with self.Session() as db:
            pid = db.query(Product).filter(Product.sku == "SHX-RUN-011").one().product_id
        with TestClient(app) as client:
            page = client.get(f"/products/{pid}")
        self.assertEqual(page.status_code, 200)
        self.assertIn("Giày Tương Tự Mẫu Này", page.text)
        self.assertIn("Gợi ý size cho bạn", page.text)
        self.assertIn('"is_running": true', page.text)


if __name__ == "__main__":
    unittest.main()
