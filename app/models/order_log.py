"""
SQLAlchemy 2.0 model for table 'order_logs' (ASM Module 3: OrderLogs).
Tracks BackgroundTasks states: PENDING -> PROCESSING -> COMPLETED | FAILED.
"""
from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Integer, Unicode, UnicodeText, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.order import Order


class OrderLog(Base):
    __tablename__ = "order_logs"

    log_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("orders.order_id", ondelete="CASCADE"), nullable=False
    )
    priority_level: Mapped[str] = mapped_column(Unicode(20), nullable=False, default="High")
    log_status: Mapped[str] = mapped_column(Unicode(20), nullable=False, default="PENDING")
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    email_source: Mapped[str | None] = mapped_column(Unicode(30), nullable=True)
    ai_model_used: Mapped[str | None] = mapped_column(Unicode(50), nullable=True)
    email_subject: Mapped[str | None] = mapped_column(Unicode(255), nullable=True)
    email_content: Mapped[str | None] = mapped_column(UnicodeText, nullable=True)
    error_message: Mapped[str | None] = mapped_column(UnicodeText, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())

    order: Mapped["Order"] = relationship("Order", back_populates="logs")
