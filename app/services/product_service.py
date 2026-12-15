"""
Product, Category, Image, and Variant Inventory Service for SHOEX.
"""
from __future__ import annotations

import re

from decimal import Decimal
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.models.cart import CartItem
from app.models.category import Category
from app.models.order import Order, OrderDetail
from app.models.product import Product, ProductImage, ProductVariant
from app.models.review import ProductReview
from app.core import validators

SKU_RE = re.compile(r"^[A-Z0-9][A-Z0-9-]{2,49}$")


def list_categories(db: Session, active_only: bool = False) -> list[Category]:
    stmt = select(Category).options(selectinload(Category.products))
    if active_only:
        stmt = stmt.where(Category.is_active == True)
    stmt = stmt.order_by(Category.category_id.asc())
    return list(db.scalars(stmt).all())


def get_category(db: Session, category_id: int) -> Category | None:
    return db.get(Category, category_id)


def create_category(
    db: Session,
    name: str,
    slug: str,
    description: str | None = None,
    is_active: bool = True,
) -> Category:
    cat = Category(
        name=name.strip(),
        slug=slug.strip().lower(),
        description=description.strip() if description else None,
        is_active=is_active,
    )
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return cat


def update_category(
    db: Session,
    category_id: int,
    name: str | None = None,
    slug: str | None = None,
    description: str | None = None,
    is_active: bool | None = None,
) -> Category:
    cat = db.get(Category, category_id)
    if not cat:
        raise ValueError("Không tìm thấy danh mục.")
    if name is not None:
        cat.name = name.strip()
    if slug is not None:
        cat.slug = slug.strip().lower()
    if description is not None:
        cat.description = description.strip() or None
    if is_active is not None:
        cat.is_active = is_active
    db.commit()
    db.refresh(cat)
    return cat


def delete_category(db: Session, category_id: int) -> None:
    cat = db.get(Category, category_id)
    if not cat:
        raise ValueError("Không tìm thấy danh mục.")
    has_products = db.scalars(select(Product).where(Product.category_id == category_id)).first()
    if has_products:
        raise ValueError("Không thể xóa danh mục đang chứa sản phẩm giày.")
    db.delete(cat)
    db.commit()


def list_products(
    db: Session,
    q: str | None = None,
    category_id: int | None = None,
    brand: str | None = None,
    shoe_size: str | None = None,
    color: str | None = None,
    min_price: Decimal | None = None,
    max_price: Decimal | None = None,
    sort: str = "popular",
    active_only: bool = True,
) -> list[Product]:
    stmt = (
        select(Product)
        .options(
            selectinload(Product.category),
            selectinload(Product.images),
            selectinload(Product.variants),
        )
    )
    if active_only:
        stmt = stmt.where(Product.is_active == True)
    if category_id:
        stmt = stmt.where(Product.category_id == category_id)
    if brand and brand.strip():
        stmt = stmt.where(Product.brand.ilike(f"%{brand.strip()}%"))
    if min_price is not None:
        stmt = stmt.where(Product.base_price >= min_price)
    if max_price is not None:
        stmt = stmt.where(Product.base_price <= max_price)
    if q and q.strip():
        kw = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Product.name.ilike(kw),
                Product.brand.ilike(kw),
                Product.sku.ilike(kw),
                Product.description.ilike(kw),
            )
        )
    if shoe_size and shoe_size.strip():
        stmt = stmt.where(
            Product.variants.any(
                (ProductVariant.shoe_size == shoe_size.strip()) & (ProductVariant.stock > 0)
            )
        )
    if color and color.strip():
        stmt = stmt.where(
            Product.variants.any(
                ProductVariant.color.ilike(f"%{color.strip()}%")
            )
        )

    if sort == "price_asc":
        stmt = stmt.order_by(Product.base_price.asc(), Product.product_id.asc())
    elif sort == "price_desc":
        stmt = stmt.order_by(Product.base_price.desc(), Product.product_id.asc())
    elif sort == "newest":
        stmt = stmt.order_by(Product.product_id.desc())
    else:
        stmt = stmt.order_by(Product.sold_count.desc(), Product.product_id.asc())

    return list(db.scalars(stmt).unique().all())


def get_product(db: Session, product_id: int) -> Product | None:
    stmt = (
        select(Product)
        .options(
            selectinload(Product.category),
            selectinload(Product.images),
            selectinload(Product.variants),
            selectinload(Product.reviews)
            .selectinload(ProductReview.order)
            .selectinload(Order.details)
            .selectinload(OrderDetail.variant),
        )
        .where(Product.product_id == product_id)
    )
    return db.scalars(stmt).first()


def create_product(
    db: Session,
    category_id: int,
    sku: str,
    name: str,
    brand: str,
    base_price: Decimal,
    description: str,
    original_price: Decimal | None = None,
    primary_image_url: str | None = None,
    image_metadata: dict | None = None,
    is_active: bool = True,
) -> Product:
    fields = _validated_product_fields(sku=sku, name=name, brand=brand, base_price=base_price,
                                       original_price=original_price, description=description)
    if primary_image_url:
        primary_image_url = validators.image_url(primary_image_url)

    product = Product(category_id=category_id, is_active=is_active, **fields)
    db.add(product)
    db.flush()

    img_url = (primary_image_url or "").strip()
    if img_url or image_metadata:
        meta = image_metadata or {}
        img = ProductImage(
            product_id=product.product_id,
            image_url=meta.get("image_url") or img_url,
            storage_path=meta.get("storage_path"),
            mime_type=meta.get("mime_type", "image/jpeg"),
            file_size_bytes=meta.get("file_size_bytes"),
            is_primary=True,
            sort_order=0,
        )
        db.add(img)

    db.commit()
    return get_product(db, product.product_id)  # type: ignore[return-value]


def _validated_product_fields(**raw) -> dict:
    """Normalise + validate product fields; only keys present in `raw` are returned."""
    out: dict = {}
    if "sku" in raw:
        sku = (raw["sku"] or "").strip().upper()
        if not SKU_RE.match(sku):
            raise ValueError("Mã SKU chỉ gồm chữ in hoa, số và dấu gạch ngang (3–50 ký tự), ví dụ SHX-RUN-030.")
        out["sku"] = sku
    if "name" in raw:
        out["name"] = validators.required_text(raw["name"], "Tên sản phẩm", 200)
    if "brand" in raw:
        out["brand"] = validators.required_text(raw["brand"], "Thương hiệu", 100)
    if "description" in raw:
        out["description"] = validators.required_text(raw["description"], "Mô tả sản phẩm", 4000)
    if "base_price" in raw:
        out["base_price"] = validators.money(raw["base_price"], "giá bán")
    if "original_price" in raw:
        out["original_price"] = validators.money(raw["original_price"], "giá gốc", allow_empty=True)
    base = out.get("base_price", raw.get("_current_base_price"))
    if out.get("original_price") is not None and base is not None and out["original_price"] < base:
        raise ValueError("Giá gốc (giá trước giảm) phải lớn hơn hoặc bằng giá bán.")
    return out


def update_product(
    db: Session,
    product_id: int,
    **updates,
) -> Product:
    product = get_product(db, product_id)
    if not product:
        raise ValueError("Không tìm thấy sản phẩm giày.")

    present = {k: v for k, v in updates.items()
               if k in ("sku", "name", "brand", "base_price", "original_price", "description") and v is not None}
    fields = _validated_product_fields(_current_base_price=product.base_price, **present)
    if "original_price" in updates and updates["original_price"] is None:
        fields["original_price"] = None
    new_base = fields.get("base_price", product.base_price)
    if "original_price" not in updates and product.original_price is not None and product.original_price < new_base:
        fields["original_price"] = None  # price raised above the old "was" price: the discount no longer exists
    for field, val in fields.items():
        setattr(product, field, val)
    for field in ("category_id", "is_active"):
        if field in updates and updates[field] is not None:
            setattr(product, field, updates[field])

    new_image_url = validators.image_url(updates.get("primary_image_url"))
    image_meta = updates.get("image_metadata")
    if new_image_url or image_meta:
        meta = image_meta or {}
        url_to_set = meta.get("image_url") or str(new_image_url).strip()
        primary_img = next((img for img in product.images if img.is_primary), None)
        if primary_img:
            primary_img.image_url = url_to_set
            if meta.get("storage_path"):
                primary_img.storage_path = meta["storage_path"]
            if meta.get("mime_type"):
                primary_img.mime_type = meta["mime_type"]
            if meta.get("file_size_bytes"):
                primary_img.file_size_bytes = meta["file_size_bytes"]
        else:
            db.add(
                ProductImage(
                    product_id=product.product_id,
                    image_url=url_to_set,
                    storage_path=meta.get("storage_path"),
                    mime_type=meta.get("mime_type", "image/jpeg"),
                    file_size_bytes=meta.get("file_size_bytes"),
                    is_primary=True,
                    sort_order=0,
                )
            )

    db.commit()
    return get_product(db, product_id)  # type: ignore[return-value]


def delete_product(db: Session, product_id: int) -> None:
    product = get_product(db, product_id)
    if not product:
        raise ValueError("Không tìm thấy sản phẩm giày.")
    variant_ids = [v.variant_id for v in product.variants]
    if variant_ids:
        in_cart = db.scalars(select(CartItem).where(CartItem.variant_id.in_(variant_ids))).first()
        if in_cart:
            raise ValueError(
                "Không thể xóa sản phẩm vì đang tồn tại trong giỏ hàng của khách hàng. "
                "Vui lòng ngừng kinh doanh (is_active = False) thay vì xóa cứng."
            )
    db.delete(product)
    db.commit()


def add_color_image(
    db: Session,
    product_id: int,
    color: str,
    image_url: str = "",
    image_metadata: dict | None = None,
) -> ProductImage:
    """Attach a photo to one color of a product so the storefront swaps images when that color is picked."""
    product = get_product(db, product_id)
    if not product:
        raise ValueError("Không tìm thấy sản phẩm giày.")
    clean_color = (color or "").strip()
    if not clean_color:
        raise ValueError("Vui lòng chọn phối màu cho ảnh.")
    if clean_color not in {v.color for v in product.variants}:
        raise ValueError(f"Sản phẩm chưa có phối màu '{clean_color}'. Hãy thêm biến thể màu này trước.")
    meta = image_metadata or {}
    url = (meta.get("image_url") or image_url or "").strip()
    if not url:
        raise ValueError("Vui lòng tải lên ảnh hoặc nhập URL ảnh.")
    if not (url.startswith("https://") or url.startswith("http://") or url.startswith("/static/")):
        raise ValueError("URL ảnh phải bắt đầu bằng http(s):// hoặc /static/.")
    next_order = max((img.sort_order for img in product.images), default=0) + 1
    img = ProductImage(
        product_id=product_id,
        image_url=url,
        storage_path=meta.get("storage_path"),
        mime_type=meta.get("mime_type"),
        file_size_bytes=meta.get("file_size_bytes"),
        is_primary=False,
        sort_order=next_order,
        color=clean_color,
    )
    db.add(img)
    db.commit()
    db.refresh(img)
    return img


def delete_color_image(db: Session, product_id: int, image_id: int) -> None:
    img = db.get(ProductImage, image_id)
    if not img or img.product_id != product_id or not img.color:
        raise ValueError("Không tìm thấy ảnh theo màu cần xóa.")
    db.delete(img)
    db.commit()


def add_or_update_variant(
    db: Session,
    product_id: int,
    shoe_size: str,
    color: str,
    stock: int,
    variant_sku: str | None = None,
    price_override: Decimal | None = None,
) -> ProductVariant:
    if stock < 0:
        raise ValueError("Số lượng tồn kho không được âm.")
    clean_size = validators.required_text(shoe_size, "Size giày", 20)
    clean_color = validators.required_text(color, "Màu sắc", 50)

    existing = db.scalars(
        select(ProductVariant).where(
            ProductVariant.product_id == product_id,
            ProductVariant.shoe_size == clean_size,
            ProductVariant.color == clean_color,
        )
    ).first()

    if existing:
        existing.stock = stock
        if variant_sku:
            existing.variant_sku = variant_sku.strip()
        if price_override is not None:
            existing.price_override = price_override
        db.commit()
        db.refresh(existing)
        return existing

    variant = ProductVariant(
        product_id=product_id,
        variant_sku=variant_sku.strip() if variant_sku else None,
        shoe_size=clean_size,
        color=clean_color,
        stock=stock,
        price_override=price_override,
        is_active=True,
    )
    db.add(variant)
    db.commit()
    db.refresh(variant)
    return variant
