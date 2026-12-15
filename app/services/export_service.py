"""
Admin exports: Excel workbooks (openpyxl) for orders, inventory, customers and reviews, plus the data
for the printable summary report (saved as PDF from the browser's print dialog, so Vietnamese text
renders with the page's own fonts).

Every text cell goes through `_safe()`: a value that starts with = + - @ (or a tab / CR) is prefixed
with an apostrophe so Excel shows it as text instead of running it as a formula (CSV/Excel injection —
customer names, addresses and review comments are user input).
"""
from __future__ import annotations

import io
from datetime import datetime
from decimal import Decimal
from typing import Any, Iterable

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core import cache
from app.models import Order, Product, ProductReview, ProductVariant, User
from app.services import dashboard_service

EXPORT_KINDS = {
    "orders": "Đơn hàng",
    "inventory": "Tồn kho theo size-màu",
    "customers": "Khách hàng",
    "reviews": "Đánh giá",
}
LOW_STOCK = 3
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
_HEADER_FILL = PatternFill("solid", fgColor="FFD60A")
_MONEY = '#,##0" ₫"'


def _safe(value: Any) -> Any:
    if isinstance(value, str):
        value = value.replace("\x00", "")
        if value.startswith(_FORMULA_PREFIXES):
            return "'" + value
    return value


def _sheet(wb: Workbook, title: str, headers: list[str], rows: Iterable[list[Any]], money_cols: set[int] = frozenset()):
    ws = wb.active if wb.active.max_row == 1 and wb.active.title == "Sheet" else wb.create_sheet()
    ws.title = title[:31]
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.fill = _HEADER_FILL
        cell.alignment = Alignment(vertical="center")
    widths = [len(h) + 2 for h in headers]
    for row in rows:
        clean = [float(v) if isinstance(v, Decimal) else _safe(v) for v in row]
        ws.append(clean)
        for i, v in enumerate(clean):
            widths[i] = min(60, max(widths[i], len(str(v)) + 2 if v is not None else 0))
    for idx, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(idx)].width = width
        if idx in money_cols:
            for (cell,) in ws.iter_rows(min_row=2, min_col=idx, max_col=idx):
                cell.number_format = _MONEY
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    return ws


def _fmt_dt(value: datetime | None) -> str:
    return value.strftime("%d/%m/%Y %H:%M") if value else ""


def build_workbook(db: Session, kind: str) -> bytes:
    if kind not in EXPORT_KINDS:
        raise ValueError("Loại báo cáo không hợp lệ.")
    wb = Workbook()
    if kind == "orders":
        orders = db.scalars(select(Order).options(selectinload(Order.details)).order_by(Order.order_id.desc())).all()
        _sheet(
            wb, "Đơn hàng",
            ["Mã đơn", "Ngày đặt", "Khách hàng", "Email", "SĐT", "Địa chỉ", "Sản phẩm (size/màu x SL)",
             "Thanh toán", "Trạng thái", "Ưu tiên (AI)", "Tổng tiền"],
            (
                [o.order_id, _fmt_dt(o.created_at), o.customer_name, o.customer_email, o.customer_phone,
                 o.shipping_address,
                 "; ".join(f"{d.product_name_snapshot} ({d.shoe_size_snapshot}/{d.color_snapshot}) x{d.quantity}"
                           for d in o.details) or o.product_description,
                 o.payment_method, o.status, o.priority, o.total_amount]
                for o in orders
            ),
            money_cols={11},
        )
    elif kind == "inventory":
        variants = db.execute(
            select(Product.sku, Product.name, Product.brand, ProductVariant.shoe_size, ProductVariant.color,
                   ProductVariant.stock, func.coalesce(ProductVariant.price_override, Product.base_price),
                   ProductVariant.is_active)
            .join(Product, Product.product_id == ProductVariant.product_id)
            .order_by(Product.name, ProductVariant.color, ProductVariant.shoe_size)
        ).all()
        _sheet(
            wb, "Tồn kho",
            ["SKU", "Sản phẩm", "Thương hiệu", "Size", "Màu", "Tồn kho", "Giá bán", "Đang bán", "Cảnh báo"],
            (
                [sku, name, brand, size, color, stock, price, "Có" if active else "Không",
                 "Hết hàng" if stock <= 0 else ("Sắp hết" if stock <= LOW_STOCK else "")]
                for sku, name, brand, size, color, stock, price, active in variants
            ),
            money_cols={7},
        )
    elif kind == "customers":
        stats = dict(
            (uid, (cnt, total))
            for uid, cnt, total in db.execute(
                select(Order.user_id, func.count(Order.order_id), func.coalesce(func.sum(Order.total_amount), 0))
                .where(Order.user_id.is_not(None), Order.status != "Cancelled")
                .group_by(Order.user_id)
            ).all()
        )
        users = db.scalars(select(User).where(User.role == "customer").order_by(User.user_id)).all()
        _sheet(
            wb, "Khách hàng",
            ["Mã KH", "Họ tên", "Email", "SĐT", "Địa chỉ mặc định", "Ngày tạo", "Hoạt động", "Số đơn", "Tổng chi tiêu"],
            (
                [u.user_id, u.full_name, u.email, u.phone, u.default_address, _fmt_dt(u.created_at),
                 "Có" if u.is_active else "Không", stats.get(u.user_id, (0, 0))[0],
                 Decimal(str(stats.get(u.user_id, (0, 0))[1]))]
                for u in users
            ),
            money_cols={9},
        )
    else:
        reviews = db.scalars(
            select(ProductReview).options(selectinload(ProductReview.product)).order_by(ProductReview.review_id.desc())
        ).all()
        _sheet(
            wb, "Đánh giá",
            ["Mã", "Ngày", "Sản phẩm", "Khách hàng", "Số sao", "Nhận xét", "Mua lại", "Có ảnh", "Hiển thị"],
            (
                [r.review_id, _fmt_dt(r.created_at), r.product.name if r.product else "", r.user.full_name if r.user else "",
                 r.rating, r.comment, "Có" if r.would_buy_again else "Không", "Có" if r.image_url else "",
                 "Có" if r.is_visible else "Ẩn"]
                for r in reviews
            ),
        )
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_filename(kind: str) -> str:
    return f"shoex-{kind}-{datetime.now():%Y%m%d-%H%M}.xlsx"


def summary_report(db: Session) -> dict[str, Any]:
    """Data for the printable one-page management report."""
    low_stock = db.execute(
        select(Product.name, ProductVariant.shoe_size, ProductVariant.color, ProductVariant.stock)
        .join(Product, Product.product_id == ProductVariant.product_id)
        .where(ProductVariant.is_active == True, Product.is_active == True,  # noqa: E712
               ProductVariant.stock <= LOW_STOCK)
        .order_by(ProductVariant.stock, Product.name)
        .limit(15)
    ).all()
    status_counts = dict(db.execute(select(Order.status, func.count()).group_by(Order.status)).all())
    rating_avg = db.scalar(
        select(func.avg(ProductReview.rating)).where(ProductReview.is_visible == True)  # noqa: E712
    )
    return {
        "generated_at": datetime.now(),
        "metrics": cache.cached(f"dash:{cache.db_scope(db)}:metrics", 60, lambda: dashboard_service.get_dashboard_metrics(db)),
        "charts": cache.cached(f"dash:{cache.db_scope(db)}:charts30", 60, lambda: dashboard_service.get_sales_charts(db, days=30)),
        "status_counts": status_counts,
        "low_stock": [{"name": n, "size": s, "color": c, "stock": st} for n, s, c, st in low_stock],
        "rating_avg": round(float(rating_avg), 2) if rating_avg is not None else None,
        "review_count": db.scalar(select(func.count()).select_from(ProductReview)) or 0,
    }
