"""
Add 15 more shoe models (25 colourways, full size run 38-44) with exactly 500 pairs of stock in total.

Idempotent: a model whose SKU already exists is skipped, nothing existing is edited or deleted.
Stock is split like a real shop: sizes 40-42 get the most pairs, 38 and 44 the fewest, and a few
sizes start sold out (so the "hết hàng" states stay visible in the demo).

Usage:
    python scripts/seed_more_products.py              # configured database (SHOEX_DB / DATABASE_URL)
    python scripts/seed_more_products.py --dry-run    # roll back, print what would be added
Then draw the studio images for the new colourways:
    python scripts/generate_color_shoe_images.py --from-db
"""
from __future__ import annotations

import random
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

TOTAL_PAIRS = 500
SIZE_WEIGHT = {"38": 0.55, "39": 0.85, "40": 1.2, "41": 1.35, "42": 1.3, "43": 0.95, "44": 0.6}
CATEGORY_SLUG_BY_PREFIX = {
    "RUN": "giay-chay-bo",
    "SNK": "giay-sneaker-lifestyle",
    "BSK": "giay-bong-ro",
    "FTB": "giay-da-bong",
    "CSL": "giay-cong-so-casual",
}

MORE_PRODUCTS: list[dict] = [
    {"sku": "SHX-RUN-027", "name": "Nike Pegasus Trail 5", "brand": "Nike", "price": 3590000, "orig": 3990000,
     "colors": ["Xanh Rêu", "Đen Cam"],
     "desc": "Phiên bản chạy địa hình của Pegasus: đế ReactX êm, gai bám đường mòn, chạy cả đường nhựa lẫn đường đất."},
    {"sku": "SHX-RUN-028", "name": "Adidas Ultraboost 5", "brand": "Adidas", "price": 4890000, "orig": 5200000,
     "colors": ["Trắng Tinh", "Đen Tuyền"],
     "desc": "Đệm Light BOOST nhẹ hơn thế hệ trước, thân Primeknit ôm chân, đế Continental bám đường khi trời mưa."},
    {"sku": "SHX-RUN-029", "name": "Brooks Ghost 16", "brand": "Brooks", "price": 3690000, "orig": 3990000,
     "colors": ["Đen Trắng"],
     "desc": "Giày chạy hằng ngày êm và ổn định với đệm DNA Loft v3, hợp người mới chạy và chạy phục hồi."},
    {"sku": "SHX-SNK-030", "name": "Nike Air Max 90", "brand": "Nike", "price": 3390000, "orig": 3690000,
     "colors": ["Trắng Xám", "Đen Đỏ"],
     "desc": "Biểu tượng thập niên 90 với túi khí Max Air lộ ở gót, phối da và lưới thoáng, dễ phối đồ đi học đi chơi."},
    {"sku": "SHX-SNK-031", "name": "Adidas Gazelle Indoor", "brand": "Adidas", "price": 2790000, "orig": None,
     "colors": ["Xanh Ngọc", "Đỏ Rượu"],
     "desc": "Da lộn mềm, đế gum nâu cổ điển và ba sọc nổi bật — mẫu sneaker thấp cổ đang được săn nhiều nhất."},
    {"sku": "SHX-SNK-032", "name": "New Balance 530", "brand": "New Balance", "price": 2590000, "orig": 2890000,
     "colors": ["Trắng Bạc"],
     "desc": "Dáng chạy bộ retro những năm 2000, đế ABZORB êm, lưới thoáng khí — mang cả ngày không mỏi."},
    {"sku": "SHX-SNK-033", "name": "Onitsuka Tiger Mexico 66", "brand": "Onitsuka Tiger", "price": 2990000, "orig": None,
     "colors": ["Kem Vintage", "Vàng Chanh"],
     "desc": "Thiết kế Nhật Bản từ 1966 với sọc Tiger đặc trưng, đế mỏng ôm chân, đậm chất thời trang đường phố."},
    {"sku": "SHX-BSK-034", "name": "Nike LeBron Witness 8", "brand": "Nike", "price": 2490000, "orig": 2790000,
     "colors": ["Tím Lakers", "Trắng Đỏ Đô"],
     "desc": "Giày bóng rổ tầm trung của LeBron: đệm Air Zoom ở mũi, cổ thấp linh hoạt, bám sân trong nhà tốt."},
    {"sku": "SHX-BSK-035", "name": "Curry Flow 11", "brand": "Under Armour", "price": 4290000, "orig": None,
     "colors": ["Xanh Mint"],
     "desc": "Đế UA Flow không cao su bám sân cực tốt, siêu nhẹ — dành cho lối chơi đổi hướng nhanh như Stephen Curry."},
    {"sku": "SHX-BSK-036", "name": "Jordan Luka 3", "brand": "Jordan", "price": 3590000, "orig": 3990000,
     "colors": ["Đen Đỏ", "Trắng Hồng"],
     "desc": "Đệm Formula 23 và khung IsoPlate giữ chân chắc khi lùi bước ném, mẫu chữ ký của Luka Dončić."},
    {"sku": "SHX-FTB-037", "name": "Nike Phantom GX 2 Academy TF", "brand": "Nike", "price": 2590000, "orig": 2890000,
     "colors": ["Hồng Volt", "Đen Tuyền"],
     "desc": "Giày đá bóng sân cỏ nhân tạo với vân Gripknit tăng cảm giác bóng, đế TF bám sân 5 và sân 7."},
    {"sku": "SHX-FTB-038", "name": "Kamito TA11 Pro TF", "brand": "Kamito", "price": 899000, "orig": 990000,
     "colors": ["Xanh Dương"],
     "desc": "Thương hiệu Việt được cầu thủ phong trào tin dùng: da PU mềm, đế TF khâu chắc, giá dễ chịu."},
    {"sku": "SHX-CSL-039", "name": "Clarks Desert Boot", "brand": "Clarks", "price": 3490000, "orig": 3890000,
     "colors": ["Nâu Bò", "Be Cát"],
     "desc": "Boot cổ lửng da lộn kinh điển từ 1950, đế crepe êm, hợp đi làm lẫn đi chơi cuối tuần."},
    {"sku": "SHX-CSL-040", "name": "Timberland 6-Inch Premium Boot", "brand": "Timberland", "price": 4990000, "orig": None,
     "colors": ["Đen Bóng"],
     "desc": "Da nubuck chống thấm, cổ đệm êm, đế cao su chắc chắn — đôi boot bền bỉ cho mọi thời tiết."},
    {"sku": "SHX-CSL-041", "name": "Biti's Hunter X LiteDash", "brand": "Biti's", "price": 1090000, "orig": 1290000,
     "colors": ["Xám Khói", "Xanh Rêu"],
     "desc": "Đế LiteFoam nhẹ, quai dệt thoáng khí — giày thể thao Việt mang đi học, đi làm cả ngày."},
]


def plan_stock(variants: list[tuple[str, str, str]], rng: random.Random, total: int = TOTAL_PAIRS) -> list[int]:
    """Split exactly `total` pairs over (sku, colour, size) variants; a few sizes start sold out."""
    colour_factor = {(sku, colour): rng.uniform(0.75, 1.3) for sku, colour, _ in variants}
    weights = [SIZE_WEIGHT[size] * colour_factor[(sku, colour)] for sku, colour, size in variants]
    sold_out = set(rng.sample(range(len(variants)), k=max(1, len(variants) // 20)))
    for i in sold_out:
        weights[i] = 0.0
    scale = total / sum(weights)
    raw = [w * scale for w in weights]
    stock = [int(x) for x in raw]
    for i in sorted(range(len(raw)), key=lambda i: raw[i] - stock[i], reverse=True)[: total - sum(stock)]:
        stock[i] += 1  # largest remainders -> the sum is exactly `total`
    return stock


def seed_more_products(db: Session, rng: random.Random | None = None) -> dict[str, int]:
    from app.models import Category, Product, ProductVariant
    from scripts.seed_more_sizes import SIZE_RUN, _color_code

    rng = rng or random.Random(500)
    cats = {c.slug: c for c in db.scalars(select(Category)).all()}
    existing = set(db.scalars(select(Product.sku)).all())
    new_specs = [s for s in MORE_PRODUCTS if s["sku"] not in existing]
    variants = [(s["sku"], c, size) for s in new_specs for c in s["colors"] for size in SIZE_RUN]
    if not variants:
        return {"products": 0, "variants": 0, "pairs": 0}
    stock = iter(plan_stock(variants, rng))
    taken = {v for v in db.scalars(select(ProductVariant.variant_sku)).all() if v}
    stats = {"products": 0, "variants": 0, "pairs": 0}
    for spec in new_specs:
        cat = cats.get(CATEGORY_SLUG_BY_PREFIX[spec["sku"].split("-")[1]]) or next(iter(cats.values()))
        product = Product(
            category_id=cat.category_id, sku=spec["sku"], name=spec["name"], brand=spec["brand"],
            base_price=Decimal(spec["price"]), original_price=Decimal(spec["orig"]) if spec["orig"] else None,
            description=spec["desc"], sold_count=rng.randint(12, 140), is_active=True,
        )
        db.add(product)
        db.flush()
        stats["products"] += 1
        for colour in spec["colors"]:
            for size in SIZE_RUN:
                vsku = f"{spec['sku']}-{size}-{_color_code(colour)}"
                while vsku in taken:
                    vsku += "X"
                taken.add(vsku)
                qty = next(stock)
                db.add(ProductVariant(product_id=product.product_id, variant_sku=vsku, shoe_size=size,
                                      color=colour, stock=qty, is_active=True))
                stats["variants"] += 1
                stats["pairs"] += qty
    db.commit()
    return stats


def main() -> None:
    from app.core.database import SessionLocal

    dry = "--dry-run" in sys.argv[1:]
    with SessionLocal() as db:
        if dry:
            db.commit = db.flush  # type: ignore[method-assign]
        stats = seed_more_products(db)
        if dry:
            db.rollback()
    print(("[dry-run] " if dry else "") + f"Thêm {stats['products']} mẫu giày, {stats['variants']} biến thể size/màu, "
          f"tổng {stats['pairs']} đôi tồn kho.")


if __name__ == "__main__":
    main()
