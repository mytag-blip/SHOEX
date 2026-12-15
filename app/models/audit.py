"""SQLAlchemy 2.0 model for 'admin_audit_logs': who changed what in the /admin portal, and refused attempts."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, Unicode, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class AdminAuditLog(Base):
    __tablename__ = "admin_audit_logs"

    audit_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True)
    user_email: Mapped[str] = mapped_column(Unicode(150), nullable=False, default="")
    role: Mapped[str] = mapped_column(Unicode(20), nullable=False, default="")
    method: Mapped[str] = mapped_column(Unicode(10), nullable=False)
    path: Mapped[str] = mapped_column(Unicode(300), nullable=False)
    entity: Mapped[str | None] = mapped_column(Unicode(40), nullable=True)
    entity_id: Mapped[str | None] = mapped_column(Unicode(40), nullable=True)
    action: Mapped[str | None] = mapped_column(Unicode(40), nullable=True)
    outcome: Mapped[str] = mapped_column(Unicode(20), nullable=False)  # success | error | denied
    status_code: Mapped[int] = mapped_column(Integer, nullable=False)
    detail: Mapped[str | None] = mapped_column(Unicode(500), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(Unicode(45), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
