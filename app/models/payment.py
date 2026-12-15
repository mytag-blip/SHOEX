"""
SQLAlchemy 2.0 model for 'payment_transactions': one row per online payment attempt (VNPay).
An order can have several attempts (failed / cancelled, then paid); txn_ref is what the gateway sees.
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, Unicode, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.order import Order

PAYMENT_STATUS_VI = {
    "PENDING": "Chờ thanh toán",
    "PAID": "Đã thanh toán",
    "FAILED": "Thanh toán thất bại",
    "CANCELLED": "Đã hủy thanh toán",
}


class PaymentTransaction(Base):
    __tablename__ = "payment_transactions"

    txn_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(Integer, ForeignKey("orders.order_id", ondelete="CASCADE"), nullable=False)
    provider: Mapped[str] = mapped_column(Unicode(20), nullable=False, default="VNPAY")
    mode: Mapped[str] = mapped_column(Unicode(20), nullable=False, default="demo")  # sandbox | demo
    txn_ref: Mapped[str] = mapped_column(Unicode(50), nullable=False, unique=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    status: Mapped[str] = mapped_column(Unicode(20), nullable=False, default="PENDING")
    bank_code: Mapped[str | None] = mapped_column(Unicode(30), nullable=True)
    response_code: Mapped[str | None] = mapped_column(Unicode(10), nullable=True)
    provider_txn_no: Mapped[str | None] = mapped_column(Unicode(50), nullable=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())

    order: Mapped["Order"] = relationship("Order", back_populates="payments")

    @property
    def status_vi(self) -> str:
        return PAYMENT_STATUS_VI.get(self.status, self.status)
