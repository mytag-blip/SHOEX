"""
Seed a richer demo catalogue for SHOEX (for demos / the project defence).

Adds, only when missing (idempotent, never edits or deletes existing rows):
  1. 16 new shoe models across the 5 categories, each colourway with the full size run 38-44.
  2. The full size run for every existing colourway (scripts/seed_more_sizes.py).
  3. 24 demo customers (email @demo.shoex.vn, password: customer123).
  4. ~100 historical orders over the last 120 days (priority predicted by the real ML model,
     High orders get a COMPLETED OrderLog with the fallback VIP email).
  5. Verified reviews (1-5 stars, <=250 chars, would-buy-again) for products in Completed orders.

Historical orders do not deduct stock (they are already delivered); sold_count is increased.

Usage:
    python scripts/seed_demo_data.py              # configured database (SHOEX_DB / DATABASE_URL)
    python scripts/seed_demo_data.py --dry-run    # roll back at the end, print what would be added
Then generate the studio images for the new colourways:
    python scripts/generate_color_shoe_images.py --from-db
"""
from __future__ import annotations

import random
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

DEMO_EMAIL_DOMAIN = "demo.shoex.vn"
DEMO_PASSWORD = "customer123"

CATEGORY_SLUG_BY_PREFIX = {
    "RUN": "giay-chay-bo",
    "SNK": "giay-sneaker-lifestyle",
    "BSK": "giay-bong-ro",
    "FTB": "giay-da-bong",
    "CSL": "giay-cong-so-casual",
}

DEMO_PRODUCTS: list[dict] = [
    {"sku": "SHX-RUN-011", "name": "Nike Vomero 17", "brand": "Nike", "price": 3890000, "orig": 4290000,
     "colors": ["Trắng Bạc", "Xanh Navy"],
     "desc": "Giày chạy bộ êm ái nhất nhà Nike với lớp đệm ZoomX kết hợp Cushlon, phù hợp chạy dài và tập luyện hằng ngày."},
    {"sku": "SHX-RUN-012", "name": "Asics Gel-Kayano 30", "brand": "Asics", "price": 4590000, "orig": 4990000,
     "colors": ["Xanh Dương", "Đen Cam"],
     "desc": "Dòng giày chạy ổn định của Asics với đệm FF BLAST PLUS ECO và công nghệ 4D Guidance hỗ trợ bàn chân bẹt."},
    {"sku": "SHX-RUN-013", "name": "Hoka Clifton 9", "brand": "Hoka", "price": 3990000, "orig": None,
     "colors": ["Cam Neon", "Trắng Xanh Dương", "Xanh Mint"],
     "desc": "Đế dày siêu nhẹ đặc trưng Hoka, đệm êm và độ nảy tốt, lựa chọn yêu thích của runner chạy phục hồi."},
    {"sku": "SHX-RUN-014", "name": "Adidas Adizero Boston 12", "brand": "Adidas", "price": 4290000, "orig": 4800000,
     "colors": ["Vàng Chanh", "Đen Tuyền"],
     "desc": "Giày chạy tempo với thanh EnergyRods và đệm Lightstrike Pro, giúp tăng tốc ở các bài chạy nhanh."},
    {"sku": "SHX-SNK-015", "name": "Adidas Samba OG", "brand": "Adidas", "price": 2690000, "orig": 2990000,
     "colors": ["Trắng Xanh Lá", "Đen Tuyền", "Be Cát"],
     "desc": "Huyền thoại sân futsal trở thành biểu tượng thời trang đường phố với thân da mềm và đế gum cổ điển."},
    {"sku": "SHX-SNK-016", "name": "Nike Dunk Low Retro Panda", "brand": "Nike", "price": 2890000, "orig": 3190000,
     "colors": ["Đen Trắng", "Xám Khói"],
     "desc": "Phối màu Panda đen trắng dễ phối đồ, thân da bền, đế cupsole êm, phù hợp đi học và đi chơi hằng ngày."},
    {"sku": "SHX-SNK-017", "name": "Converse Chuck 70 Vintage Canvas", "brand": "Converse", "price": 1890000, "orig": 2100000,
     "colors": ["Kem Vintage", "Đen Tuyền", "Đỏ Rượu"],
     "desc": "Phiên bản cao cấp của Chuck Taylor với vải canvas dày, đế OrthoLite êm và mũi giày bóng cổ điển."},
    {"sku": "SHX-SNK-018", "name": "Vans Old Skool Classic", "brand": "Vans", "price": 1690000, "orig": None,
     "colors": ["Đen Trắng", "Xanh Navy", "Tím Lavender"],
     "desc": "Đôi giày skate với sọc Sidestripe huyền thoại, đế waffle bám tốt, bền bỉ cho mọi hoạt động đường phố."},
    {"sku": "SHX-BSK-019", "name": "Nike Giannis Immortality 3", "brand": "Nike", "price": 2390000, "orig": 2690000,
     "colors": ["Xanh Dương", "Hồng Volt"],
     "desc": "Giày bóng rổ nhẹ, linh hoạt dành cho lối chơi tốc độ, đế bám sân tốt và giá dễ tiếp cận."},
    {"sku": "SHX-BSK-020", "name": "Puma MB.03 LaMelo Ball", "brand": "Puma", "price": 3690000, "orig": 4190000,
     "colors": ["Tím Lakers", "Cam Neon", "Xanh Ngọc"],
     "desc": "Thiết kế ngoài hành tinh của LaMelo Ball với đệm NITRO nảy, cổ giày ôm chân và màu sắc cực nổi bật."},
    {"sku": "SHX-FTB-021", "name": "Puma Future 7 Play TF", "brand": "Puma", "price": 1790000, "orig": 2090000,
     "colors": ["Hồng Volt", "Trắng Xanh Neon"],
     "desc": "Giày đá bóng sân cỏ nhân tạo với cổ thun FUZIONFIT ôm chân, phù hợp cầu thủ kỹ thuật và tốc độ."},
    {"sku": "SHX-FTB-022", "name": "Mizuno Morelia Neo IV Pro AS", "brand": "Mizuno", "price": 3290000, "orig": 3590000,
     "colors": ["Trắng Đỏ Đô", "Đen Cam"],
     "desc": "Da Kangaroo mềm mại, cảm giác bóng chân thật, đế AS bám sân cỏ nhân tạo của thương hiệu Nhật Bản."},
    {"sku": "SHX-FTB-023", "name": "Adidas Copa Pure 2 League TF", "brand": "Adidas", "price": 1990000, "orig": None,
     "colors": ["Kem Ánh Kim", "Đen Tuyền"],
     "desc": "Thân da cổ điển, đệm gót êm, đế TF bám tốt, mang lại cảm giác chạm bóng mềm và chính xác."},
    {"sku": "SHX-CSL-024", "name": "Dr. Martens 1461 Smooth Leather", "brand": "Dr. Martens", "price": 3990000, "orig": 4390000,
     "colors": ["Đen Bóng", "Đỏ Rượu"],
     "desc": "Giày da Oxford 3 lỗ biểu tượng với đường chỉ vàng, đế AirWair đệm khí, bền bỉ nhiều năm."},
    {"sku": "SHX-CSL-025", "name": "Ananas Vintas Mister Low Top", "brand": "Ananas", "price": 690000, "orig": 790000,
     "colors": ["Kem Vintage", "Xanh Rêu", "Be Cát"],
     "desc": "Thương hiệu Việt với chất liệu canvas phủ màu vintage, đế cao su lưu hóa, giá sinh viên."},
    {"sku": "SHX-CSL-026", "name": "Biti's Hunter Core Brown", "brand": "Biti's", "price": 899000, "orig": 999000,
     "colors": ["Nâu Bò", "Xám Khói"],
     "desc": "Biti's Hunter phiên bản Core êm nhẹ với đế LiteFlex, thân lưới thoáng khí cho người đi bộ nhiều."},
]

FIRST_NAMES = ["An", "Bình", "Chi", "Dũng", "Giang", "Hà", "Hải", "Hiếu", "Hoa", "Huy", "Khánh", "Lan",
               "Linh", "Long", "Mai", "Nam", "Ngọc", "Phong", "Quân", "Tâm", "Thảo", "Trang", "Tú", "Vy"]
LAST_NAMES = ["Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Võ", "Đặng", "Bùi", "Đỗ", "Huỳnh", "Phan", "Vũ"]
MIDDLE_NAMES = ["Văn", "Thị", "Minh", "Ngọc", "Thanh", "Quốc", "Gia", "Hoàng"]
ADDRESSES = [
    "12 Lê Lợi, Quận 1, TP. Hồ Chí Minh", "88 Võ Văn Tần, Quận 3, TP. Hồ Chí Minh",
    "45 Nguyễn Trãi, Thanh Xuân, Hà Nội", "102 Cầu Giấy, Cầu Giấy, Hà Nội",
    "7 Bạch Đằng, Hải Châu, Đà Nẵng", "230 Trần Hưng Đạo, Ninh Kiều, Cần Thơ",
    "56 Lê Duẩn, TP. Huế", "19 Hùng Vương, Nha Trang, Khánh Hòa",
    "301 Phan Đình Phùng, Phú Nhuận, TP. Hồ Chí Minh", "15 Trần Phú, Ba Đình, Hà Nội",
]
NOTES = [
    None, None, None, "Giao giờ hành chính giúp mình.", "Gọi trước khi giao 15 phút.",
    "Cần gấp trong ngày để kịp đi thi đấu cuối tuần!", "Khách VIP, giao hỏa tốc trước 17h hôm nay.",
    "Gói quà giúp mình, tặng sinh nhật.", "Để ở bảo vệ tòa nhà nếu không liên hệ được.",
]
REVIEW_TEXTS = {
    5: ["Giày đẹp y hình, mang cực êm, đúng size. Sẽ ủng hộ shop tiếp!",
        "Đóng gói 2 lớp cẩn thận, giao nhanh hơn dự kiến. Màu ngoài đời đẹp hơn ảnh.",
        "Chạy 10km không bị đau chân, đệm rất êm. Quá đáng tiền!",
        "Hàng chính hãng, có tem và hộp đầy đủ. Nhân viên tư vấn size rất nhiệt tình.",
        "Mua lần thứ hai ở SHOEX, vẫn hài lòng như lần đầu."],
    4: ["Giày đẹp, êm chân. Form hơi ôm nên ai chân bè nên lên nửa size.",
        "Chất lượng tốt, giao hàng nhanh. Trừ 1 sao vì hộp hơi móp góc.",
        "Mang đi học cả ngày vẫn thoải mái, phối đồ dễ. Màu hơi đậm hơn ảnh chút.",
        "Ổn trong tầm giá, đế bám tốt. Dây giày hơi ngắn."],
    3: ["Giày ổn nhưng hơi cứng lúc đầu, mang vài hôm mới mềm.",
        "Màu thực tế khác ảnh một chút, chất lượng tạm được.",
        "Giao hàng chậm hơn dự kiến 1 ngày, giày thì bình thường."],
    2: ["Size hơi nhỏ so với bảng quy đổi, phải đổi size mới vừa.",
        "Đế hơi trơn khi đi trời mưa, chưa ưng lắm."],
    1: ["Giày bị lệch đường keo ở mũi, đã liên hệ shop đổi hàng."],
}


def _stock(rng: random.Random) -> int:
    roll = rng.random()
    if roll < 0.07:
        return 0
    if roll < 0.18:
        return rng.randint(1, 3)
    return rng.randint(6, 32)


def _pick_rating(rng: random.Random) -> int:
    return rng.choices([5, 4, 3, 2, 1], weights=[52, 30, 11, 5, 2])[0]


def seed(db: Session, rng: random.Random | None = None) -> dict[str, int]:
    from app.ai.ml_classifier import predict_order_priority
    from app.ai.openai_mailer import _build_fallback_email
    from app.ai.preprocessor import build_product_description_from_items
    from app.core.security import hash_password
    from app.models import Category, Order, OrderDetail, OrderLog, Product, ProductReview, ProductVariant, User
    from scripts.seed_more_sizes import SIZE_RUN, _color_code, add_missing_sizes

    rng = rng or random.Random(2026)
    stats = {"products": 0, "variants": 0, "customers": 0, "orders": 0, "reviews": 0}

    # 1. New products ---------------------------------------------------------------
    cats = {c.slug: c for c in db.scalars(select(Category)).all()}
    existing_skus = set(db.scalars(select(Product.sku)).all())
    taken_vskus = {v for v in db.scalars(select(ProductVariant.variant_sku)).all() if v}
    for spec in DEMO_PRODUCTS:
        if spec["sku"] in existing_skus:
            continue
        cat = cats.get(CATEGORY_SLUG_BY_PREFIX[spec["sku"].split("-")[1]]) or next(iter(cats.values()))
        product = Product(
            category_id=cat.category_id, sku=spec["sku"], name=spec["name"], brand=spec["brand"],
            base_price=Decimal(spec["price"]),
            original_price=Decimal(spec["orig"]) if spec["orig"] else None,
            description=spec["desc"], sold_count=rng.randint(15, 260), is_active=True,
        )
        db.add(product)
        db.flush()
        stats["products"] += 1
        for color in spec["colors"]:
            for size in SIZE_RUN:
                vsku = f"{spec['sku']}-{size}-{_color_code(color)}"
                if vsku in taken_vskus:
                    vsku = f"{vsku}X"
                taken_vskus.add(vsku)
                db.add(ProductVariant(product_id=product.product_id, variant_sku=vsku, shoe_size=size,
                                      color=color, stock=_stock(rng), is_active=True))
                stats["variants"] += 1
    db.flush()

    # 2. Full size run for every existing colourway ------------------------------------
    db.commit()
    stats["variants"] += len(add_missing_sizes(db))

    # 3. Demo customers ------------------------------------------------------------------
    existing_emails = set(db.scalars(select(User.email)).all())
    password_hash = hash_password(DEMO_PASSWORD)
    customers: list[User] = []
    for i, first in enumerate(FIRST_NAMES):
        last, middle = LAST_NAMES[i % len(LAST_NAMES)], MIDDLE_NAMES[i % len(MIDDLE_NAMES)]
        email = f"{_ascii(first)}.{_ascii(last)}{i + 1:02d}@{DEMO_EMAIL_DOMAIN}"
        if email in existing_emails:
            customers.append(db.scalars(select(User).where(User.email == email)).one())
            continue
        user = User(full_name=f"{last} {middle} {first}", email=email, password_hash=password_hash,
                    phone=f"09{rng.randint(10000000, 99999999)}", default_address=ADDRESSES[i % len(ADDRESSES)],
                    role="customer", is_active=True)
        db.add(user)
        customers.append(user)
        stats["customers"] += 1
    db.flush()

    # 4. Historical orders + 5. reviews -------------------------------------------------
    variants = [v for v in db.scalars(select(ProductVariant).where(ProductVariant.is_active == True)).all()]  # noqa: E712
    products_by_id = {p.product_id: p for p in db.scalars(select(Product)).all()}
    reviewed = {(r.product_id, r.user_id) for r in db.scalars(select(ProductReview)).all()}
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    status_pool = ["Completed"] * 7 + ["Shipping", "Confirmed", "Pending", "Cancelled"]

    for user in customers:
        has_orders = db.scalars(select(Order.order_id).where(Order.user_id == user.user_id)).first()
        if has_orders:
            continue
        for _ in range(rng.randint(2, 6)):
            lines = rng.sample(variants, k=rng.choice([1, 1, 1, 2, 2, 3]))
            items = []
            total = Decimal("0")
            for v in lines:
                p = products_by_id[v.product_id]
                qty = rng.choice([1, 1, 1, 2])
                price = v.price_override if v.price_override is not None else p.base_price
                total += price * qty
                items.append({"product_name": p.name, "shoe_size": v.shoe_size, "color": v.color,
                              "quantity": qty, "unit_price": price, "variant": v, "product": p})
            note = rng.choice(NOTES)
            description = build_product_description_from_items(items=items, total_amount=float(total), customer_note=note)
            priority = predict_order_priority(description)
            status = rng.choice(status_pool)
            created = now - timedelta(days=rng.randint(1, 120), hours=rng.randint(0, 23), minutes=rng.randint(0, 59))
            order = Order(customer_name=user.full_name, product_description=description, priority=priority,
                          status=status, user_id=user.user_id, customer_email=user.email,
                          customer_phone=user.phone, shipping_address=user.default_address,
                          payment_method=rng.choice(["COD", "COD", "BANK_TRANSFER"]), total_amount=total,
                          created_at=created, updated_at=created + timedelta(days=rng.randint(0, 4)))
            db.add(order)
            db.flush()
            stats["orders"] += 1
            for it in items:
                db.add(OrderDetail(order_id=order.order_id, variant_id=it["variant"].variant_id,
                                   product_name_snapshot=it["product_name"], shoe_size_snapshot=it["shoe_size"],
                                   color_snapshot=it["color"], unit_price=it["unit_price"], quantity=it["quantity"]))
                if status != "Cancelled":
                    it["product"].sold_count = (it["product"].sold_count or 0) + it["quantity"]
            if priority == "High":
                mail = _build_fallback_email(order.order_id, user.full_name, description)
                db.add(OrderLog(order_id=order.order_id, priority_level="High", log_status="COMPLETED",
                                attempt_count=1, email_source="FALLBACK", ai_model_used="fallback-template",
                                email_subject=mail["email_subject"], email_content=mail["email_content"],
                                created_at=created, updated_at=created))
            if status == "Completed":
                for it in items:
                    key = (it["product"].product_id, user.user_id)
                    if key in reviewed or rng.random() > 0.8:
                        continue
                    rating = _pick_rating(rng)
                    reviewed.add(key)
                    db.add(ProductReview(product_id=key[0], user_id=user.user_id, order_id=order.order_id,
                                         rating=rating, comment=rng.choice(REVIEW_TEXTS[rating]),
                                         would_buy_again=rating >= 4 or (rating == 3 and rng.random() < 0.4),
                                         is_visible=True,
                                         created_at=created + timedelta(days=rng.randint(3, 10)),
                                         updated_at=created + timedelta(days=rng.randint(3, 10))))
                    stats["reviews"] += 1
    db.commit()
    return stats


def _ascii(text: str) -> str:
    import unicodedata

    text = text.replace("Đ", "D").replace("đ", "d")
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii").lower()


def main() -> None:
    from app.core.database import SessionLocal

    dry_run = "--dry-run" in sys.argv[1:]
    with SessionLocal() as db:
        if dry_run:
            db.commit = db.flush  # type: ignore[method-assign]
        stats = seed(db)
        if dry_run:
            db.rollback()
    prefix = "[dry-run] Sẽ thêm" if dry_run else "Đã thêm"
    print(
        f"{prefix}: {stats['products']} mẫu giày, {stats['variants']} biến thể size/màu, "
        f"{stats['customers']} khách hàng, {stats['orders']} đơn hàng, {stats['reviews']} đánh giá."
    )
    if not dry_run:
        print("Tiếp theo: python scripts/generate_color_shoe_images.py --from-db")


if __name__ == "__main__":
    main()
