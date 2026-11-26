"""SQLAlchemy 2.0 models for 'products', 'product_images', and 'product_variants'."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, Unicode, UnicodeText, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.category import Category


class Product(Base):
    __tablename__ = "products"

    product_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    category_id: Mapped[int] = mapped_column(Integer, ForeignKey("categories.category_id"), nullable=False)
    sku: Mapped[str] = mapped_column(Unicode(50), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(Unicode(200), nullable=False)
    brand: Mapped[str] = mapped_column(Unicode(100), nullable=False)
    base_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    original_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    sold_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    description: Mapped[str] = mapped_column(UnicodeText, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())

    category: Mapped["Category"] = relationship("Category", back_populates="products")
    images: Mapped[list["ProductImage"]] = relationship(
        "ProductImage",
        back_populates="product",
        cascade="all, delete-orphan",
        order_by="desc(ProductImage.is_primary), ProductImage.sort_order",
    )
    variants: Mapped[list["ProductVariant"]] = relationship(
        "ProductVariant",
        back_populates="product",
        cascade="all, delete-orphan",
        order_by="ProductVariant.shoe_size, ProductVariant.color",
    )

    @property
    def primary_image_url(self) -> str:
        from pathlib import Path

        static_shoes_dir = Path(__file__).resolve().parent.parent / "static" / "images" / "shoes"
        local_sku_svg = static_shoes_dir / f"{self.sku}.svg"

        for img in self.images:
            if img.is_primary:
                # If the DB URL points to the placeholder demo domain shoex.supabase.co, serve the crisp local studio SVG for that SKU
                if "shoex.supabase.co" in img.image_url and local_sku_svg.is_file():
                    return f"/static/images/shoes/{self.sku}.svg"
                return img.image_url
        if self.images:
            first_url = self.images[0].image_url
            if "shoex.supabase.co" in first_url and local_sku_svg.is_file():
                return f"/static/images/shoes/{self.sku}.svg"
            return first_url
        if local_sku_svg.is_file():
            return f"/static/images/shoes/{self.sku}.svg"
        return "/static/images/default-shoe.svg"

    @property
    def gallery_image_urls(self) -> list[str]:
        from pathlib import Path

        static_shoes_dir = Path(__file__).resolve().parent.parent / "static" / "images" / "shoes"
        urls: list[str] = [self.primary_image_url]
        for suffix in ("_2", "_3"):
            candidate = static_shoes_dir / f"{self.sku}{suffix}.svg"
            if candidate.is_file():
                urls.append(f"/static/images/shoes/{self.sku}{suffix}.svg")
        for img in self.images:
            if not img.is_primary and "shoex.supabase.co" not in img.image_url and img.image_url not in urls:
                urls.append(img.image_url)
        return urls

    @property
    def available_colors(self) -> list[str]:
        return sorted({v.color for v in self.variants if v.is_active})

    @property
    def available_sizes(self) -> list[str]:
        return sorted({v.shoe_size for v in self.variants if v.is_active})

    @property
    def total_stock(self) -> int:
        return sum(v.stock for v in self.variants if v.is_active)

    @property
    def discount_percent(self) -> int:
        if self.original_price and self.original_price > self.base_price:
            return int(round((self.original_price - self.base_price) * 100 / self.original_price))
        return 0


class ProductImage(Base):
    __tablename__ = "product_images"

    image_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("products.product_id", ondelete="CASCADE"), nullable=False
    )
    image_url: Mapped[str] = mapped_column(Unicode(500), nullable=False)
    storage_path: Mapped[str | None] = mapped_column(Unicode(255), nullable=True)
    mime_type: Mapped[str | None] = mapped_column(Unicode(50), nullable=True)
    file_size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())

    product: Mapped["Product"] = relationship("Product", back_populates="images")


class ProductVariant(Base):
    __tablename__ = "product_variants"

    variant_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("products.product_id", ondelete="CASCADE"), nullable=False
    )
    variant_sku: Mapped[str | None] = mapped_column(Unicode(60), nullable=True)
    shoe_size: Mapped[str] = mapped_column(Unicode(20), nullable=False)
    color: Mapped[str] = mapped_column(Unicode(50), nullable=False)
    stock: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    price_override: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())

    product: Mapped["Product"] = relationship("Product", back_populates="variants")

    @property
    def effective_price(self) -> Decimal:
        if self.price_override is not None:
            return self.price_override
        return self.product.base_price if self.product else Decimal("0.00")
