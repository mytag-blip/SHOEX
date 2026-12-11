"""
Bulk Seed & Cleanup Utility for SHOEX_DB (10,000 Realistic Synthetic Orders + ~2,000 OrderLogs).

Features:
- Strictly APPEND-ONLY: preserves 100% of existing data in SHOEX_DB.
- Tags every generated record with `customer_email = demo10k.<n>@demo10k.shoex.vn` and
  `[DEMO-10K]` in `shipping_address` for instant filtering or one-command cleanup.
- Generates realistic Vietnamese customer names, shoe models, sizes, colors, prices,
  priorities (20% High, 35% Medium, 45% Low), statuses, timestamps over the last 90 days,
  and corresponding OrderLogs (COMPLETED / PENDING / FAILED) for every High-priority order.

Usage:
  # Import 10,000 orders (+ ~2,000 High-priority OrderLogs):
  python database/sqlserver/seed_10k_orders.py --count 10000

  # Remove ONLY the seeded [DEMO-10K] records (keeps all original SHOEX_DB data intact):
  python database/sqlserver/seed_10k_orders.py --cleanup
"""
from __future__ import annotations

import argparse
import random
import sys
import time
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from sqlalchemy import delete, func, insert, select

from app.core.database import SessionLocal
from app.models.order import Order
from app.models.order_log import OrderLog
from app.models.product import Product

DEMO_EMAIL_DOMAIN = "@demo10k.shoex.vn"
DEMO_TAG = "[DEMO-10K]"

SURNAMES = [
    "Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Huỳnh", "Phan", "Vũ",
    "Võ", "Đặng", "Bùi", "Đỗ", "Hồ", "Ngô", "Dương", "Lý",
]
MIDDLE_NAMES = [
    "Văn", "Thị", "Minh", "Quốc", "Gia", "Anh", "Hoàng", "Đức",
    "Thanh", "Ngọc", "Phương", "Hữu", "Tuấn", "Khánh", "Bảo",
]
GIVEN_NAMES = [
    "An", "Bình", "Châu", "Dũng", "Duy", "Giang", "Hà", "Hải",
    "Hân", "Hiếu", "Hùng", "Huy", "Khang", "Khoa", "Khôi", "Linh",
    "Long", "Mai", "Nam", "Nga", "Ngân", "Nhung", "Phát", "Phong",
    "Phúc", "Quân", "Quỳnh", "Sơn", "Tâm", "Thảo", "Thịnh", "Trang",
    "Trung", "Tú", "Vy",
]

STREETS = [
    "Lê Lợi", "Nguyễn Huệ", "Đồng Khởi", "Hai Bà Trưng", "Cách Mạng Tháng 8",
    "Điện Biên Phủ", "Võ Văn Tần", "Nguyễn Trãi", "Trần Hưng Đạo", "Lý Thường Kiệt",
    "Phạm Văn Đồng", "Nguyễn Văn Linh", "Hoàng Diệu", "Phan Xích Long", "Cầu Giấy",
]
DISTRICTS_CITIES = [
    "Quận 1, TP. Hồ Chí Minh", "Quận 3, TP. Hồ Chí Minh", "Quận 7, TP. Hồ Chí Minh",
    "TP. Thủ Đức, TP. Hồ Chí Minh", "Quận Bình Thạnh, TP. Hồ Chí Minh",
    "Quận Hoàn Kiếm, Hà Nội", "Quận Cầu Giấy, Hà Nội", "Quận Đống Đa, Hà Nội",
    "Quận Hải Châu, Đà Nẵng", "Quận Ninh Kiều, Cần Thơ",
]

FALLBACK_SHOES = [
    ("Air Jordan 1 Retro High OG", Decimal("4890000.00")),
    ("Nike Air Force 1 '07 Classic", Decimal("2790000.00")),
    ("Nike Pegasus 41 Running", Decimal("3450000.00")),
    ("Adidas Ultraboost Light", Decimal("4190000.00")),
    ("Adidas Samba OG", Decimal("2650000.00")),
    ("New Balance 530 Retro", Decimal("2590000.00")),
    ("New Balance 9060 Premium", Decimal("4290000.00")),
    ("Puma Velocity Nitro 3", Decimal("3150000.00")),
    ("ASICS Gel-Kayano 31", Decimal("4490000.00")),
    ("Converse Chuck 70 High", Decimal("1950000.00")),
    ("Vans Old Skool Classic", Decimal("1650000.00")),
]

SIZES = ["38", "39", "40", "41", "42", "43", "44"]
COLORS = ["Đen", "Trắng", "Đỏ Đen", "Xanh Navy", "Kem", "Xám Bạc", "Trắng Xanh"]

HIGH_NOTES = [
    "Khách VIP yêu cầu giao gấp hỏa tốc trong ngày trước 17h để kịp làm quà tặng sự kiện!",
    "Đơn khẩn cấp — cần giao ngay trong 2 giờ, đóng gói double-box cẩn thận cho khách VIP.",
    "Khách đặt hỏa tốc kịp chuyến bay tối nay, vui lòng ưu tiên xuất kho ngay lập tức!",
    "Cần giao gấp trong ngày sinh nhật, khách VIP thanh toán chuyển khoản trước.",
    "Urgent VIP order: cần giao hỏa tốc nội thành ngay hôm nay để kịp chụp lookbook.",
]
MEDIUM_NOTES = [
    "Vui lòng giao trong giờ hành chính từ 9h đến 16h tại văn phòng, gọi trước 15 phút.",
    "Giao trong 1-2 ngày tới, kiểm tra kỹ đúng size giày và hộp không móp méo.",
    "Đơn quà tặng bạn bè, vui lòng bọc chống sốc cẩn thận và giao vào buổi sáng.",
    "Nhờ shop tư vấn kỹ size và giao trong tuần này theo lịch làm việc hành chính.",
]
LOW_NOTES = [
    "Giao hàng tiêu chuẩn tiết kiệm, không cần gấp, giao lúc nào tiện cuối tuần cũng được.",
    "Đặt mua dùng dần, giao tiêu chuẩn 3-5 ngày không vội.",
    "Giao thường nội địa, để tại quầy lễ tân chung cư nếu không nghe máy.",
    "Đơn phổ thông không gấp, giao hàng tiêu chuẩn theo tuyến cố định.",
]


def _load_shoe_catalog(db) -> list[tuple[str, Decimal]]:
    rows = db.execute(select(Product.name, Product.base_price)).all()
    if rows:
        return [(str(r[0]), Decimal(r[1])) for r in rows]
    return FALLBACK_SHOES


def seed_orders(count: int = 10000, batch_size: int = 500, seed: int = 20261210) -> None:
    rng = random.Random(seed)
    t0 = time.perf_counter()

    with SessionLocal() as db:
        before_orders = int(db.scalar(select(func.count(Order.order_id))) or 0)
        before_logs = int(db.scalar(select(func.count(OrderLog.log_id))) or 0)
        max_existing_id = int(db.scalar(select(func.coalesce(func.max(Order.order_id), 0))) or 0)
        shoes = _load_shoe_catalog(db)

        print(f"[BEFORE] orders={before_orders}, order_logs={before_logs}, max_order_id={max_existing_id}")
        print(f"[SEED] Generating and inserting {count:,} orders in batches of {batch_size}...")

        now = datetime.now()
        statuses = ["Completed", "Shipping", "Confirmed", "Pending", "Cancelled"]
        status_weights = [45, 20, 15, 15, 5]
        priorities = ["High", "Medium", "Low"]
        priority_weights = [20, 35, 45]

        order_batch: list[dict] = []
        inserted_orders = 0

        for idx in range(1, count + 1):
            full_name = f"{rng.choice(SURNAMES)} {rng.choice(MIDDLE_NAMES)} {rng.choice(GIVEN_NAMES)}"
            shoe_name, unit_price = rng.choice(shoes)
            size = rng.choice(SIZES)
            color = rng.choice(COLORS)
            qty = rng.choices([1, 2, 3], weights=[75, 20, 5])[0]
            priority = rng.choices(priorities, weights=priority_weights)[0]

            if priority == "High":
                note = rng.choice(HIGH_NOTES)
            elif priority == "Medium":
                note = rng.choice(MEDIUM_NOTES)
            else:
                note = rng.choice(LOW_NOTES)

            product_description = f"{shoe_name} (Size {size}, Màu {color}) x{qty} đôi. {note}"
            status_val = rng.choices(statuses, weights=status_weights)[0]
            payment_method = rng.choices(["COD", "BANK_TRANSFER"], weights=[65, 35])[0]
            total_amount = (unit_price * qty).quantize(Decimal("0.01"))
            created_at = now - timedelta(
                days=rng.randint(0, 89),
                hours=rng.randint(0, 23),
                minutes=rng.randint(0, 59),
                seconds=rng.randint(0, 59),
            )
            phone = f"09{rng.randint(10000000, 99999999)}"
            address = f"{rng.randint(1, 999)} {rng.choice(STREETS)}, {rng.choice(DISTRICTS_CITIES)} {DEMO_TAG}"

            order_batch.append(
                {
                    "customer_name": full_name,
                    "product_description": product_description,
                    "priority": priority,
                    "status": status_val,
                    "user_id": None,
                    "customer_email": f"demo10k.{idx}{DEMO_EMAIL_DOMAIN}",
                    "customer_phone": phone,
                    "shipping_address": address,
                    "payment_method": payment_method,
                    "total_amount": total_amount,
                    "created_at": created_at,
                    "updated_at": created_at,
                }
            )

            if len(order_batch) >= batch_size:
                db.execute(insert(Order), order_batch)
                db.commit()
                inserted_orders += len(order_batch)
                order_batch.clear()

        if order_batch:
            db.execute(insert(Order), order_batch)
            db.commit()
            inserted_orders += len(order_batch)
            order_batch.clear()

        t_orders = time.perf_counter() - t0
        print(f"[ORDERS DONE] Inserted {inserted_orders:,} orders in {t_orders:.2f}s")

        # Fetch newly inserted High-priority demo orders and generate corresponding OrderLogs
        high_rows = db.execute(
            select(Order.order_id, Order.customer_name, Order.product_description, Order.created_at)
            .where(
                Order.order_id > max_existing_id,
                Order.priority == "High",
                Order.customer_email.like(f"%{DEMO_EMAIL_DOMAIN}"),
            )
            .order_by(Order.order_id.asc())
        ).all()

        log_batch: list[dict] = []
        inserted_logs = 0
        for order_id, customer_name, product_desc, created_at in high_rows:
            log_status = rng.choices(["COMPLETED", "PENDING", "FAILED"], weights=[85, 10, 5])[0]
            if log_status == "COMPLETED":
                email_source = "FALLBACK"
                ai_model = "fallback-template"
                attempt_count = 1
                subject = f"[SHOEX VIP - Đơn #{order_id}] Xác nhận ưu tiên xử lý & giao hàng hỏa tốc"
                content = (
                    f"Kính gửi Quý khách {customer_name},\n\n"
                    f"Hệ thống AI SHOEX đã tiếp nhận đơn hàng #{order_id} ở mức ĐỘ ƯU TIÊN CAO (High Priority).\n"
                    f"Chi tiết: {product_desc}\n\n"
                    "Kho Ưu Tiên SHOEX đang đóng gói Double-Box và điều phối giao hỏa tốc.\n"
                    "Trân trọng,\nĐội ngũ CSKH VIP SHOEX"
                )
                err_msg = "Dữ liệu mẫu 10K (chế độ FALLBACK — chưa gọi OpenAI API thật)."
            elif log_status == "PENDING":
                email_source = None
                ai_model = "gpt-4o-mini"
                attempt_count = 0
                subject = None
                content = None
                err_msg = None
            else:
                email_source = None
                ai_model = "gpt-4o-mini"
                attempt_count = 2
                subject = None
                content = None
                err_msg = "Simulated transient timeout (demo 10K — sẵn sàng test nút Retry)."

            log_batch.append(
                {
                    "order_id": order_id,
                    "priority_level": "High",
                    "log_status": log_status,
                    "attempt_count": attempt_count,
                    "email_source": email_source,
                    "ai_model_used": ai_model,
                    "email_subject": subject,
                    "email_content": content,
                    "error_message": err_msg,
                    "created_at": created_at,
                    "updated_at": created_at,
                }
            )

            if len(log_batch) >= batch_size:
                db.execute(insert(OrderLog), log_batch)
                db.commit()
                inserted_logs += len(log_batch)
                log_batch.clear()

        if log_batch:
            db.execute(insert(OrderLog), log_batch)
            db.commit()
            inserted_logs += len(log_batch)
            log_batch.clear()

        after_orders = int(db.scalar(select(func.count(Order.order_id))) or 0)
        after_logs = int(db.scalar(select(func.count(OrderLog.log_id))) or 0)
        high_cnt = int(db.scalar(select(func.count(Order.order_id)).where(Order.priority == "High")) or 0)
        med_cnt = int(db.scalar(select(func.count(Order.order_id)).where(Order.priority == "Medium")) or 0)
        low_cnt = int(db.scalar(select(func.count(Order.order_id)).where(Order.priority == "Low")) or 0)
        total_elapsed = time.perf_counter() - t0

        print(f"[LOGS DONE] Inserted {inserted_logs:,} OrderLogs")
        print(
            f"[AFTER] orders={after_orders:,} (High={high_cnt:,}, Medium={med_cnt:,}, Low={low_cnt:,}), "
            f"order_logs={after_logs:,} | Total time: {total_elapsed:.2f}s"
        )


def cleanup_demo_orders() -> None:
    t0 = time.perf_counter()
    with SessionLocal() as db:
        demo_count = int(
            db.scalar(select(func.count(Order.order_id)).where(Order.customer_email.like(f"%{DEMO_EMAIL_DOMAIN}"))) or 0
        )
        if demo_count == 0:
            print("[CLEANUP] No [DEMO-10K] orders found.")
            return
        db.execute(delete(Order).where(Order.customer_email.like(f"%{DEMO_EMAIL_DOMAIN}")))
        db.commit()
        remaining_orders = int(db.scalar(select(func.count(Order.order_id))) or 0)
        remaining_logs = int(db.scalar(select(func.count(OrderLog.log_id))) or 0)
        print(
            f"[CLEANUP DONE] Deleted {demo_count:,} demo orders (and cascaded OrderLogs) in {time.perf_counter() - t0:.2f}s. "
            f"Remaining original data: orders={remaining_orders:,}, order_logs={remaining_logs:,}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="SHOEX 10,000-order synthetic bulk seeder & cleanup tool.")
    parser.add_argument("--count", type=int, default=10000, help="Number of synthetic orders to insert (default: 10000).")
    parser.add_argument("--batch-size", type=int, default=500, help="Insert batch size (default: 500).")
    parser.add_argument("--cleanup", action="store_true", help="Delete ONLY [DEMO-10K] orders (preserves original data).")
    args = parser.parse_args()

    if args.cleanup:
        cleanup_demo_orders()
    else:
        seed_orders(count=args.count, batch_size=args.batch_size)


if __name__ == "__main__":
    main()
