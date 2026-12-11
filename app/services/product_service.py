"""
Product, Category, Image, and Variant Inventory Service for SHOEX.
"""
from __future__ import annotations

from decimal import Decimal
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.models.cart import CartItem
from app.models.category import Category
from app.models.product import Product, ProductImage, ProductVariant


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
    if original_price is not None and original_price < base_price:
        original_price = base_price

    product = Product(
        category_id=category_id,
        sku=sku.strip().upper(),
        name=name.strip(),
        brand=brand.strip(),
        base_price=base_price,
        original_price=original_price,
        description=description.strip(),
        is_active=is_active,
    )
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


def update_product(
    db: Session,
    product_id: int,
    **updates,
) -> Product:
    product = get_product(db, product_id)
    if not product:
        raise ValueError("Không tìm thấy sản phẩm giày.")

    for field in ("category_id", "sku", "name", "brand", "base_price", "original_price", "description", "is_active"):
        if field in updates and updates[field] is not None:
            val = updates[field]
            if isinstance(val, str):
                val = val.strip()
            setattr(product, field, val)

    if product.original_price is not None and product.original_price < product.base_price:
        product.original_price = product.base_price

    new_image_url = updates.get("primary_image_url")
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
    clean_size = shoe_size.strip()
    clean_color = color.strip()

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
