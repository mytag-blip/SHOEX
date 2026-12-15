"""Dashboard Statistics Service for SHOEX Admin Portal."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.category import Category
from app.models.order import Order
from app.models.order_log import OrderLog
from app.models.product import Product, ProductVariant
from app.models.user import User


def get_dashboard_metrics(db: Session) -> dict[str, Any]:
    total_products = db.scalar(select(func.count()).select_from(Product)) or 0
    total_categories = db.scalar(select(func.count()).select_from(Category)) or 0
    total_customers = db.scalar(select(func.count()).select_from(User).where(User.role == "customer")) or 0
    total_stock = db.scalar(select(func.coalesce(func.sum(ProductVariant.stock), 0))) or 0

    total_orders = db.scalar(select(func.count()).select_from(Order)) or 0
    total_revenue = db.scalar(
        select(func.coalesce(func.sum(Order.total_amount), Decimal("0.00"))).where(Order.status != "Cancelled")
    ) or Decimal("0.00")

    high_orders = db.scalar(select(func.count()).select_from(Order).where(Order.priority == "High")) or 0
    medium_orders = db.scalar(select(func.count()).select_from(Order).where(Order.priority == "Medium")) or 0
    low_orders = db.scalar(select(func.count()).select_from(Order).where(Order.priority == "Low")) or 0

    total_logs = db.scalar(select(func.count()).select_from(OrderLog)) or 0
    completed_logs = db.scalar(select(func.count()).select_from(OrderLog).where(OrderLog.log_status == "COMPLETED")) or 0
    pending_logs = db.scalar(select(func.count()).select_from(OrderLog).where(OrderLog.log_status == "PENDING")) or 0
    failed_logs = db.scalar(select(func.count()).select_from(OrderLog).where(OrderLog.log_status == "FAILED")) or 0

    return {
        "total_products": int(total_products),
        "total_categories": int(total_categories),
        "total_customers": int(total_customers),
        "total_stock": int(total_stock),
        "total_orders": int(total_orders),
        "total_revenue": total_revenue,
        "priority_counts": {
            "High": int(high_orders),
            "Medium": int(medium_orders),
            "Low": int(low_orders),
        },
        "order_log_counts": {
            "total": int(total_logs),
            "COMPLETED": int(completed_logs),
            "PENDING": int(pending_logs),
            "FAILED": int(failed_logs),
        },
    }


def get_sales_charts(db: Session, days: int = 30) -> dict[str, Any]:
    """Revenue per day, best-selling size/colour variants and the size curve, for the dashboard charts."""
    from app.models.order import OrderDetail

    today = datetime.now().date()
    start = today - timedelta(days=days - 1)
    rows = db.execute(
        select(Order.created_at, Order.total_amount)
        .where(Order.status != "Cancelled", Order.created_at >= datetime.combine(start, datetime.min.time()))
    ).all()
    per_day: dict = defaultdict(Decimal)
    orders_per_day: Counter = Counter()
    for created, amount in rows:
        if created is None:
            continue
        per_day[created.date()] += amount or Decimal("0")
        orders_per_day[created.date()] += 1
    revenue = []
    for i in range(days):
        d = start + timedelta(days=i)
        revenue.append({"date": d, "label": d.strftime("%d/%m"), "amount": per_day.get(d, Decimal("0")),
                        "orders": orders_per_day.get(d, 0)})
    peak = max((float(r["amount"]) for r in revenue), default=0) or 1
    for r in revenue:
        r["height"] = round(float(r["amount"]) * 100 / peak, 1)

    since = datetime.combine(today - timedelta(days=90), datetime.min.time())
    detail_rows = db.execute(
        select(OrderDetail.product_name_snapshot, OrderDetail.shoe_size_snapshot, OrderDetail.color_snapshot,
               func.sum(OrderDetail.quantity))
        .join(Order, Order.order_id == OrderDetail.order_id)
        .where(Order.status != "Cancelled", Order.created_at >= since)
        .group_by(OrderDetail.product_name_snapshot, OrderDetail.shoe_size_snapshot, OrderDetail.color_snapshot)
    ).all()
    top_variants = sorted(
        ({"name": n, "size": sz, "color": c, "qty": int(q or 0)} for n, sz, c, q in detail_rows),
        key=lambda x: x["qty"], reverse=True,
    )[:6]
    size_counter: Counter = Counter()
    for _n, sz, _c, q in detail_rows:
        size_counter[sz] += int(q or 0)
    size_curve = [{"size": sz, "qty": size_counter[sz]} for sz in sorted(size_counter, key=lambda x: (len(x), x))]
    size_peak = max((s["qty"] for s in size_curve), default=0) or 1
    for s in size_curve:
        s["height"] = round(s["qty"] * 100 / size_peak, 1)
    top_peak = max((v["qty"] for v in top_variants), default=0) or 1
    for v in top_variants:
        v["width"] = round(v["qty"] * 100 / top_peak, 1)

    return {
        "revenue": revenue,
        "revenue_total": sum((r["amount"] for r in revenue), Decimal("0")),
        "orders_total": sum(r["orders"] for r in revenue),
        "top_variants": top_variants,
        "size_curve": size_curve,
        "days": days,
    }
