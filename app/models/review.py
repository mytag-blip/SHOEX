"""
SQLAlchemy 2.0 model for 'product_reviews' (đánh giá sản phẩm sau khi mua).
Matches the table already deployed to SHOEX_DB / Supabase (MIGRATION_2026_12_REVIEWS_COLOR_IMAGES):
- 1-5 stars, required comment of at most 250 characters, "would buy again?" answer.
- One review per customer per product (UNIQUE product_id + user_id); submitting again updates it.
- order_id only references the Completed order that made the customer eligible (no FK on purpose,
  so deleting an order keeps the review and SQL Server avoids multiple cascade paths).
"""
from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, SmallInteger, Unicode, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.order import Order
    from app.models.product import Product
    from app.models.user import User

REVIEW_COMMENT_MAX_CHARS = 250


class ProductReview(Base):
    __tablename__ = "product_reviews"
    __table_args__ = (UniqueConstraint("product_id", "user_id", name="uq_product_reviews_product_user"),)

    review_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("products.product_id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False)
    order_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rating: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    comment: Mapped[str] = mapped_column(Unicode(REVIEW_COMMENT_MAX_CHARS), nullable=False)
    would_buy_again: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    image_url: Mapped[str | None] = mapped_column(Unicode(500), nullable=True)
    storage_path: Mapped[str | None] = mapped_column(Unicode(255), nullable=True)
    mime_type: Mapped[str | None] = mapped_column(Unicode(50), nullable=True)
    file_size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_visible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )

    product: Mapped["Product"] = relationship("Product", back_populates="reviews")
    user: Mapped["User"] = relationship("User", lazy="joined")
    # Read-only link to the order the review came from (no FK in the database).
    order: Mapped["Order | None"] = relationship(
        "Order",
        primaryjoin="foreign(ProductReview.order_id) == Order.order_id",
        viewonly=True,
    )

    @property
    def reviewer_display_name(self) -> str:
        """'Nguyễn Văn Minh' -> 'Minh N.' so customers' full names are not published."""
        parts = (self.user.full_name if self.user else "").split()
        if not parts:
            return "Khách hàng SHOEX"
        if len(parts) == 1:
            return parts[0]
        return f"{parts[-1]} {parts[0][0]}."

    @property
    def purchased_variant(self) -> str:
        """'Size 42 · Cam Neon' from the order line of this product, or '' if unknown."""
        if not self.order:
            return ""
        for d in self.order.details:
            if d.variant and d.variant.product_id == self.product_id:
                return f"Size {d.shoe_size_snapshot} · {d.color_snapshot}"
        return ""
