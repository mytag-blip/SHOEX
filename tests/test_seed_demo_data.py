"""
Demo data seeding (scripts/seed_demo_data.py) on an isolated in-memory SQLite DB.
Checks it adds a consistent catalogue / customers / orders / reviews and is idempotent.
"""
from __future__ import annotations

import random
import unittest
from decimal import Decimal

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.models import Category, Order, OrderDetail, Product, ProductReview, ProductVariant, User
from scripts.seed_demo_data import DEMO_PRODUCTS, seed
from scripts.seed_more_sizes import SIZE_RUN


class TestSeedDemoData(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, autoflush=False, expire_on_commit=False)
        with self.Session() as db:
            for i, slug in enumerate(["giay-chay-bo", "giay-sneaker-lifestyle", "giay-bong-ro", "giay-da-bong",
                                      "giay-cong-so-casual"]):
                db.add(Category(name=f"Cat {i}", slug=slug, is_active=True))
            db.flush()
            p = Product(category_id=1, sku="SHX-RUN-001", name="Existing Runner", brand="Nike",
                        base_price=Decimal("3000000"), description="Có sẵn", is_active=True)
            db.add(p)
            db.flush()
            db.add(ProductVariant(product_id=p.product_id, variant_sku="SHX-RUN-001-41-BLK", shoe_size="41",
                                  color="Cam Neon", stock=5, price_override=Decimal("3500000"), is_active=True))
            db.commit()

    def tearDown(self) -> None:
        self.engine.dispose()

    def test_seed_is_consistent_and_idempotent(self) -> None:
        with self.Session() as db:
            first = seed(db, random.Random(7))
        self.assertEqual(first["products"], len(DEMO_PRODUCTS))
        self.assertEqual(first["customers"], 24)
        self.assertGreater(first["orders"], 40)
        self.assertGreater(first["reviews"], 20)

        with self.Session() as db:
            # every colourway of every product now has the full size run
            for product in db.scalars(select(Product)).all():
                sizes_by_color: dict[str, set[str]] = {}
                for v in product.variants:
                    sizes_by_color.setdefault(v.color, set()).add(v.shoe_size)
                for color, sizes in sizes_by_color.items():
                    self.assertEqual(sizes, set(SIZE_RUN), f"{product.sku} {color}")
            # the existing variant is untouched and new sizes inherit its colourway price
            cam = db.scalars(select(ProductVariant).where(ProductVariant.variant_sku == "SHX-RUN-001-41-BLK")).one()
            self.assertEqual(cam.stock, 5)
            new_cam = db.scalars(select(ProductVariant).where(ProductVariant.color == "Cam Neon",
                                                              ProductVariant.shoe_size == "38",
                                                              ProductVariant.product_id == cam.product_id)).one()
            self.assertEqual(new_cam.price_override, Decimal("3500000"))
            # reviews only come from customers whose order with that product is Completed
            for r in db.scalars(select(ProductReview)).all():
                order = db.get(Order, r.order_id)
                self.assertEqual(order.status, "Completed")
                self.assertEqual(order.user_id, r.user_id)
                self.assertTrue(any(d.variant.product_id == r.product_id for d in
                                    db.scalars(select(OrderDetail).where(OrderDetail.order_id == order.order_id))))
                self.assertLessEqual(len(r.comment), 250)
            self.assertTrue(all(o.priority in {"High", "Medium", "Low"} for o in db.scalars(select(Order))))

        with self.Session() as db:
            counts = [db.scalar(select(func.count()).select_from(m)) for m in (Product, ProductVariant, User, Order)]
        with self.Session() as db:
            second = seed(db, random.Random(7))
        self.assertEqual(second, {"products": 0, "variants": 0, "customers": 0, "orders": 0, "reviews": 0})
        with self.Session() as db:
            again = [db.scalar(select(func.count()).select_from(m)) for m in (Product, ProductVariant, User, Order)]
        self.assertEqual(counts, again)


if __name__ == "__main__":
    unittest.main()
