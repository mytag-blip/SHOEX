"""
SQLAlchemy 2.0 models for 'orders' and 'order_details'.
Preserves 100% of the 5 mandatory ASM fields in table 'orders':
  1. order_id
  2. customer_name
  3. product_description
  4. priority ('High' | 'Medium' | 'Low')
  5. status ('Pending' | 'Confirmed' | 'Shipping' | 'Completed' | 'Cancelled')
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import Computed, DateTime, ForeignKey, Integer, Numeric, Unicode, UnicodeText, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.order_log import OrderLog
    from app.models.payment import PaymentTransaction
    from app.models.product import ProductVariant
    from app.models.user import User


class Order(Base):
    __tablename__ = "orders"

    # 5 Mandatory ASM ITA203 Fields
    order_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    customer_name: Mapped[str] = mapped_column(Unicode(150), nullable=False)
    product_description: Mapped[str] = mapped_column(UnicodeText, nullable=False)
    priority: Mapped[str] = mapped_column(Unicode(20), nullable=False, default="Low")
    status: Mapped[str] = mapped_column(Unicode(30), nullable=False, default="Pending")

    # Extended E-Commerce Fields (all nullable or defaulted for ASM direct compatibility)
    user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True
    )
    customer_email: Mapped[str | None] = mapped_column(Unicode(150), nullable=True)
    customer_phone: Mapped[str | None] = mapped_column(Unicode(20), nullable=True)
    shipping_address: Mapped[str | None] = mapped_column(Unicode(500), nullable=True)
    payment_method: Mapped[str] = mapped_column(Unicode(30), nullable=False, default="COD")
    coupon_code: Mapped[str | None] = mapped_column(Unicode(30), nullable=True)
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())

    user: Mapped["User | None"] = relationship("User", back_populates="orders")
    details: Mapped[list["OrderDetail"]] = relationship(
        "OrderDetail",
        back_populates="order",
        cascade="all, delete-orphan",
    )
    logs: Mapped[list["OrderLog"]] = relationship(
        "OrderLog",
        back_populates="order",
        cascade="all, delete-orphan",
        order_by="desc(OrderLog.log_id)",
    )
    payments: Mapped[list["PaymentTransaction"]] = relationship(
        "PaymentTransaction",
        back_populates="order",
        cascade="all, delete-orphan",
        order_by="desc(PaymentTransaction.txn_id)",
    )

    @property
    def can_review(self) -> bool:
        return self.status == "Completed"

    @property
    def latest_payment(self) -> "PaymentTransaction | None":
        return self.payments[0] if self.payments else None

    @property
    def is_paid_online(self) -> bool:
        return any(p.status == "PAID" for p in self.payments)

    @property
    def awaiting_online_payment(self) -> bool:
        return self.payment_method == "VNPAY" and not self.is_paid_online and self.status in ("Pending", "Confirmed")

    @property
    def reviewable_items(self) -> list["OrderDetail"]:
        """First order line of each distinct product still on sale (one review per product per order)."""
        seen: set[int] = set()
        items: list[OrderDetail] = []
        for d in self.details:
            if d.variant and d.variant.product_id not in seen:
                seen.add(d.variant.product_id)
                items.append(d)
        return items

    def pending_review_count(self, reviewed_product_ids) -> int:
        """Products in this completed order the customer has not reviewed yet (reviews are per customer+product)."""
        if not self.can_review:
            return 0
        return sum(1 for d in self.reviewable_items if d.variant.product_id not in reviewed_product_ids)


class OrderDetail(Base):
    __tablename__ = "order_details"

    order_detail_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("orders.order_id", ondelete="CASCADE"), nullable=False
    )
    variant_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("product_variants.variant_id", ondelete="SET NULL"), nullable=True
    )
    product_name_snapshot: Mapped[str] = mapped_column(Unicode(200), nullable=False)
    shoe_size_snapshot: Mapped[str] = mapped_column(Unicode(20), nullable=False)
    color_snapshot: Mapped[str] = mapped_column(Unicode(50), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    line_total: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        Computed("ROUND(unit_price * quantity, 2)", persisted=True),
    )

    order: Mapped["Order"] = relationship("Order", back_populates="details")
    variant: Mapped["ProductVariant | None"] = relationship("ProductVariant")
