"""
Promotions: wishlist, product comparison, coupons and flash sales.

Coupon rules (checked again inside the checkout transaction, never trusted from the browser):
- active, inside its [starts_at, ends_at] window, order subtotal >= min_order_amount
- global usage_limit: the slot is taken with a conditional UPDATE (used_count < usage_limit), so two
  customers racing for the last use cannot both get it
- per_user_limit: counted from coupon_redemptions of orders that were not cancelled
- discount never exceeds max_discount nor the subtotal
Cancelling an order gives the slot back (release_coupon).
"""
from __future__ import annotations

from datetime import datetime
from decimal import ROUND_DOWN, Decimal
from typing import Any

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from app.core import validators
from app.models import Coupon, CouponRedemption, Order, Product, ProductReview, Wishlist

MAX_COMPARE = 3
CODE_PATTERN_HELP = "Mã chỉ gồm chữ in hoa, số, gạch ngang (3–30 ký tự)."


def _naive(dt: datetime | None) -> datetime | None:
    if dt is not None and dt.tzinfo is not None:
        return dt.astimezone().replace(tzinfo=None)
    return dt


def normalize_code(raw: str | None) -> str:
    return (raw or "").strip().upper()


# ---- Wishlist -------------------------------------------------------------------------------------
def wishlist_product_ids(db: Session, user_id: int | None) -> set[int]:
    if not user_id:
        return set()
    return set(db.scalars(select(Wishlist.product_id).where(Wishlist.user_id == user_id)).all())


def toggle_wishlist(db: Session, user_id: int, product_id: int) -> bool:
    """Add the product to the customer's wishlist, or remove it. Returns True when it is now saved."""
    product = db.get(Product, product_id)
    if product is None or not product.is_active:
        raise ValueError("Sản phẩm không tồn tại hoặc đã ngừng kinh doanh.")
    existing = db.scalars(
        select(Wishlist).where(Wishlist.user_id == user_id, Wishlist.product_id == product_id)
    ).first()
    if existing:
        db.delete(existing)
        db.commit()
        return False
    db.add(Wishlist(user_id=user_id, product_id=product_id))
    db.commit()
    return True


def list_wishlist(db: Session, user_id: int) -> list[Product]:
    rows = db.scalars(
        select(Wishlist).where(Wishlist.user_id == user_id).order_by(Wishlist.created_at.desc(), Wishlist.wishlist_id.desc())
    ).all()
    return [w.product for w in rows if w.product is not None and w.product.is_active]


# ---- Compare --------------------------------------------------------------------------------------
def parse_compare_ids(raw: str | None) -> list[int]:
    ids: list[int] = []
    for part in (raw or "").split(","):
        part = part.strip()
        if part.isdigit() and int(part) not in ids:
            ids.append(int(part))
        if len(ids) == MAX_COMPARE:
            break
    return ids


def compare_rows(db: Session, product_ids: list[int]) -> list[dict[str, Any]]:
    products = {p.product_id: p for p in db.scalars(
        select(Product).where(Product.product_id.in_(product_ids or [-1]), Product.is_active == True)  # noqa: E712
    ).all()}
    stats = {pid: (float(avg or 0), int(n)) for pid, avg, n in db.execute(
        select(ProductReview.product_id, func.avg(ProductReview.rating), func.count())
        .where(ProductReview.product_id.in_(product_ids or [-1]), ProductReview.is_visible == True)  # noqa: E712
        .group_by(ProductReview.product_id)
    ).all()}
    rows = []
    for pid in product_ids:
        p = products.get(pid)
        if p is None:
            continue
        in_stock = [v for v in p.variants if v.is_active and v.stock > 0]
        avg, n = stats.get(pid, (0.0, 0))
        rows.append({
            "product": p,
            "colors": sorted({v.color for v in in_stock}),
            "sizes": sorted({v.shoe_size for v in in_stock}, key=lambda s: (len(s), s)),
            "stock": sum(v.stock for v in in_stock),
            "rating": round(avg, 1) if n else None,
            "reviews": n,
        })
    return rows


# ---- Coupons --------------------------------------------------------------------------------------
def _quantize(value: Decimal) -> Decimal:
    return value.quantize(Decimal("1"), rounding=ROUND_DOWN)  # VND has no decimals


def compute_discount(coupon: Coupon, subtotal: Decimal) -> Decimal:
    if coupon.discount_type == "percent":
        discount = subtotal * coupon.discount_value / Decimal("100")
        if coupon.max_discount is not None:
            discount = min(discount, coupon.max_discount)
    else:
        discount = coupon.discount_value
    return _quantize(max(Decimal("0"), min(discount, subtotal)))


def user_redemptions(db: Session, coupon_id: int, user_id: int) -> int:
    return db.scalar(
        select(func.count()).select_from(CouponRedemption)
        .join(Order, Order.order_id == CouponRedemption.order_id)
        .where(CouponRedemption.coupon_id == coupon_id, CouponRedemption.user_id == user_id,
               Order.status != "Cancelled")
    ) or 0


def evaluate_coupon(db: Session, raw_code: str | None, user_id: int, subtotal: Decimal,
                    now: datetime | None = None) -> tuple[Coupon, Decimal]:
    """Return (coupon, discount) or raise ValueError with a message for the customer."""
    code = normalize_code(raw_code)
    if not code:
        raise ValueError("Vui lòng nhập mã giảm giá.")
    coupon = db.scalars(select(Coupon).where(Coupon.code == code)).first()
    if coupon is None or not coupon.is_active:
        raise ValueError(f"Mã “{code}” không tồn tại hoặc đã ngừng áp dụng.")
    now = now or datetime.now()
    if coupon.starts_at and now < _naive(coupon.starts_at):
        raise ValueError(f"Mã {code} chưa đến thời gian áp dụng.")
    if coupon.ends_at and now > _naive(coupon.ends_at):
        raise ValueError(f"Mã {code} đã hết hạn.")
    if coupon.usage_limit is not None and (coupon.used_count or 0) >= coupon.usage_limit:
        raise ValueError(f"Mã {code} đã hết lượt sử dụng.")
    if subtotal < (coupon.min_order_amount or Decimal("0")):
        need = int(coupon.min_order_amount)
        raise ValueError(f"Mã {code} áp dụng cho đơn từ {need:,}₫.".replace(",", "."))
    if user_redemptions(db, coupon.coupon_id, user_id) >= max(1, coupon.per_user_limit or 1):
        raise ValueError(f"Bạn đã dùng mã {code} rồi.")
    discount = compute_discount(coupon, subtotal)
    if discount <= 0:
        raise ValueError(f"Mã {code} không giảm được cho đơn này.")
    return coupon, discount


def claim_coupon(db: Session, coupon: Coupon) -> None:
    """Take one usage slot atomically (inside the caller's transaction)."""
    res = db.execute(
        update(Coupon)
        .where(Coupon.coupon_id == coupon.coupon_id,
               or_(Coupon.usage_limit.is_(None), Coupon.used_count < Coupon.usage_limit))
        .values(used_count=Coupon.used_count + 1)
    )
    if res.rowcount != 1:
        raise ValueError(f"Mã {coupon.code} vừa hết lượt sử dụng.")


def release_coupon(db: Session, order: Order) -> None:
    """Give the usage slot back when an order that used a code is cancelled or deleted."""
    if not order.coupon_code:
        return
    redemption = db.scalars(select(CouponRedemption).where(CouponRedemption.order_id == order.order_id)).first()
    if redemption is None:
        return
    db.execute(
        update(Coupon).where(Coupon.coupon_id == redemption.coupon_id, Coupon.used_count > 0)
        .values(used_count=Coupon.used_count - 1)
    )
    db.execute(delete(CouponRedemption).where(CouponRedemption.redemption_id == redemption.redemption_id))


def active_flash_sale(db: Session, now: datetime | None = None) -> Coupon | None:
    now = now or datetime.now()
    for c in db.scalars(
        select(Coupon).where(Coupon.is_flash_sale == True, Coupon.is_active == True)  # noqa: E712
        .order_by(Coupon.ends_at)
    ).all():
        starts, ends = _naive(c.starts_at), _naive(c.ends_at)
        if (starts is None or starts <= now) and ends is not None and now <= ends and (c.remaining is None or c.remaining > 0):
            return c
    return None


def list_coupons(db: Session) -> list[Coupon]:
    return list(db.scalars(select(Coupon).order_by(Coupon.is_active.desc(), Coupon.coupon_id.desc())).all())


def create_coupon(db: Session, *, code: str, description: str, discount_type: str, discount_value: str,
                  max_discount: str, min_order_amount: str, starts_at: str, ends_at: str, usage_limit: str,
                  per_user_limit: str, is_flash_sale: bool) -> Coupon:
    code = normalize_code(code)
    if not (3 <= len(code) <= 30) or not all(ch.isalnum() or ch == "-" for ch in code) or not code.isascii():
        raise ValueError(CODE_PATTERN_HELP)
    if db.scalars(select(Coupon).where(Coupon.code == code)).first():
        raise ValueError(f"Mã {code} đã tồn tại.")
    if discount_type not in ("percent", "fixed"):
        raise ValueError("Loại giảm giá không hợp lệ.")

    def money(raw: str, field: str, required: bool = False) -> Decimal | None:
        raw = (raw or "").strip().replace(".", "").replace(",", "")
        if not raw:
            if required:
                raise ValueError(f"Vui lòng nhập {field}.")
            return None
        if not raw.isdigit():
            raise ValueError(f"{field} phải là số nguyên dương.")
        return Decimal(raw)

    value = money(discount_value, "mức giảm", required=True)
    if value <= 0 or (discount_type == "percent" and value > 90):
        raise ValueError("Mức giảm phải lớn hơn 0 (tối đa 90% với mã giảm theo %).")

    def when(raw: str, field: str) -> datetime | None:
        raw = (raw or "").strip()
        if not raw:
            return None
        try:
            return datetime.fromisoformat(raw)
        except ValueError as exc:
            raise ValueError(f"{field} không hợp lệ.") from exc

    start, end = when(starts_at, "Thời gian bắt đầu"), when(ends_at, "Thời gian kết thúc")
    if start and end and end <= start:
        raise ValueError("Thời gian kết thúc phải sau thời gian bắt đầu.")
    if is_flash_sale and not end:
        raise ValueError("Flash sale cần có thời gian kết thúc.")
    limit = money(usage_limit, "số lượt dùng")
    per_user = money(per_user_limit, "lượt dùng mỗi khách") or Decimal("1")
    coupon = Coupon(
        code=code,
        description=validators.optional_text(description, "Mô tả", 200) or "",
        discount_type=discount_type,
        discount_value=value,
        max_discount=money(max_discount, "giảm tối đa"),
        min_order_amount=money(min_order_amount, "đơn tối thiểu") or Decimal("0"),
        starts_at=start,
        ends_at=end,
        usage_limit=int(limit) if limit is not None else None,
        per_user_limit=max(1, int(per_user)),
        is_flash_sale=bool(is_flash_sale),
        is_active=True,
    )
    db.add(coupon)
    db.commit()
    return coupon


def set_coupon_active(db: Session, coupon_id: int, active: bool) -> Coupon:
    coupon = db.get(Coupon, coupon_id)
    if coupon is None:
        raise ValueError("Không tìm thấy mã giảm giá.")
    coupon.is_active = active
    db.commit()
    return coupon
