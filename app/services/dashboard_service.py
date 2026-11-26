"""Dashboard Statistics Service for SHOEX Admin Portal."""
from __future__ import annotations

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
