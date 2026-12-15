"""SQLAlchemy 2.0 models for 'products', 'product_images', and 'product_variants'."""
from __future__ import annotations

import unicodedata
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, Unicode, UnicodeText, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.category import Category
    from app.models.review import ProductReview


SHOES_STATIC_DIR = Path(__file__).resolve().parent.parent / "static" / "images" / "shoes"
PLACEHOLDER_IMAGE_DOMAIN = "shoex.supabase.co"


def color_slug(color: str) -> str:
    """ASCII slug for a Vietnamese color name, e.g. 'Đỏ Trắng Đen' -> 'do-trang-den'."""
    text = (color or "").strip().lower().replace("đ", "d")
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return "-".join("".join(ch if ch.isalnum() else " " for ch in text).split())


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
    reviews: Mapped[list["ProductReview"]] = relationship(
        "ProductReview",
        back_populates="product",
        cascade="all, delete-orphan",
        order_by="desc(ProductReview.created_at)",
    )

    @property
    def visible_reviews(self) -> list["ProductReview"]:
        return [r for r in self.reviews if r.is_visible]

    @property
    def review_count(self) -> int:
        return len(self.visible_reviews)

    @property
    def average_rating(self) -> float:
        reviews = self.visible_reviews
        if not reviews:
            return 0.0
        return round(sum(r.rating for r in reviews) / len(reviews), 1)

    @property
    def rating_breakdown(self) -> list[dict]:
        """[{stars: 5, count: n, percent: p}, ... down to 1 star] for the rating summary bars."""
        reviews = self.visible_reviews
        total = len(reviews) or 1
        rows = []
        for stars in range(5, 0, -1):
            count = sum(1 for r in reviews if r.rating == stars)
            rows.append({"stars": stars, "count": count, "percent": round(count * 100 / total)})
        return rows

    @property
    def primary_image_url(self) -> str:
        """Real uploaded photo first, then the studio image of the first colourway, then the SKU SVG."""
        local_sku_svg = SHOES_STATIC_DIR / f"{self.sku}.svg"
        real_images = [img for img in self.images if not img.color and PLACEHOLDER_IMAGE_DOMAIN not in img.image_url]
        primary = next((img for img in real_images if img.is_primary), None) or (real_images[0] if real_images else None)
        if primary:
            return primary.image_url
        for color in self.available_colors:
            urls = self.color_image_urls(color)
            if urls:
                return urls[0]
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
            if img.color:
                continue  # color-specific photos are shown through color_gallery
            if not img.is_primary and "shoex.supabase.co" not in img.image_url and img.image_url not in urls:
                urls.append(img.image_url)
        return urls

    def color_image_urls(self, color: str) -> list[str]:
        """Images for one color: admin uploads tagged with that color, then local studio SVGs
        named '{sku}--{color-slug}[_2|_3].svg'. Empty list when the color has no own images."""
        urls = [
            img.image_url
            for img in self.images
            if img.color and img.color.strip() == (color or "").strip()
            and PLACEHOLDER_IMAGE_DOMAIN not in img.image_url
        ]
        slug = color_slug(color)
        if slug:
            for suffix in ("", "_2", "_3", "_4"):
                name = f"{self.sku}--{slug}{suffix}.svg"
                if (SHOES_STATIC_DIR / name).is_file():
                    urls.append(f"/static/images/shoes/{name}")
        return urls

    @property
    def color_gallery(self) -> dict[str, list[str]]:
        """Color name -> gallery URLs, falling back to the generic gallery for colors without images."""
        generic = self.gallery_image_urls
        return {c: (self.color_image_urls(c) or generic) for c in self.available_colors}

    def image_for_color(self, color: str | None) -> str:
        if color:
            urls = self.color_image_urls(color)
            if urls:
                return urls[0]
        return self.primary_image_url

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
    # Phối màu mà ảnh này minh họa (khớp product_variants.color); NULL = ảnh chung của sản phẩm.
    color: Mapped[str | None] = mapped_column(Unicode(50), nullable=True)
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
