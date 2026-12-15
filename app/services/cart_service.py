"""
Shopping Cart Service for SHOEX (1-1 User Cart with Unique Variant Enforcement).
"""
from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.cart import Cart, CartItem
from app.models.product import Product, ProductVariant


def get_or_create_user_cart(db: Session, user_id: int) -> Cart:
    stmt = (
        select(Cart)
        .options(
            selectinload(Cart.items)
            .selectinload(CartItem.variant)
            .selectinload(ProductVariant.product)
            .selectinload(Product.images)
        )
        .where(Cart.user_id == user_id)
    )
    cart = db.scalars(stmt).first()
    if not cart:
        cart = Cart(user_id=user_id)
        db.add(cart)
        db.commit()
        cart = db.scalars(stmt).first()  # type: ignore[assignment]
    return cart  # type: ignore[return-value]


def add_item_to_cart(db: Session, user_id: int, variant_id: int, quantity: int = 1) -> Cart:
    if quantity <= 0:
        raise ValueError("Số lượng thêm vào giỏ phải lớn hơn 0.")

    variant = db.get(ProductVariant, variant_id)
    if not variant or not variant.is_active or not (variant.product and variant.product.is_active):
        raise ValueError("Biến thể giày (Size/Màu) không tồn tại hoặc đã ngừng bán.")
    if variant.stock < quantity:
        raise ValueError(f"Tồn kho không đủ (chỉ còn {variant.stock} đôi cho Size {variant.shoe_size} - {variant.color}).")

    cart = get_or_create_user_cart(db, user_id)
    existing_item = next((item for item in cart.items if item.variant_id == variant_id), None)

    if existing_item:
        new_qty = existing_item.quantity + quantity
        if new_qty > variant.stock:
            raise ValueError(f"Tổng số lượng trong giỏ vượt quá tồn kho ({variant.stock} đôi).")
        existing_item.quantity = new_qty
    else:
        db.add(CartItem(cart_id=cart.cart_id, variant_id=variant_id, quantity=quantity))

    db.commit()
    return get_or_create_user_cart(db, user_id)


def update_cart_item_quantity(db: Session, user_id: int, cart_item_id: int, quantity: int) -> Cart:
    cart = get_or_create_user_cart(db, user_id)
    item = next((i for i in cart.items if i.cart_item_id == cart_item_id), None)
    if not item:
        raise ValueError("Không tìm thấy sản phẩm trong giỏ hàng.")

    if quantity <= 0:
        db.delete(item)
    else:
        if item.variant and quantity > item.variant.stock:
            raise ValueError(f"Số lượng vượt quá tồn kho hiện có ({item.variant.stock} đôi).")
        item.quantity = quantity

    db.commit()
    return get_or_create_user_cart(db, user_id)


def remove_cart_item(db: Session, user_id: int, cart_item_id: int) -> Cart:
    return update_cart_item_quantity(db, user_id, cart_item_id, 0)


def compute_cart_summary(cart: Cart) -> dict[str, Any]:
    total_amount = Decimal("0.00")
    total_quantity = 0
    detailed_items: list[dict[str, Any]] = []

    for item in cart.items:
        variant = item.variant
        product = variant.product if variant else None
        unit_price = variant.effective_price if variant else Decimal("0.00")
        subtotal = (unit_price * item.quantity).quantize(Decimal("0.01"))
        total_amount += subtotal
        total_quantity += item.quantity

        detailed_items.append(
            {
                "cart_item_id": item.cart_item_id,
                "variant_id": item.variant_id,
                "product_id": product.product_id if product else None,
                "product_name": product.name if product else "Giày SHOEX",
                "brand": product.brand if product else "SHOEX",
                "image_url": product.image_for_color(variant.color) if product else "/static/images/default-shoe.svg",
                "shoe_size": variant.shoe_size if variant else "",
                "color": variant.color if variant else "",
                "stock": variant.stock if variant else 0,
                "unit_price": unit_price,
                "quantity": item.quantity,
                "subtotal": subtotal,
            }
        )

    return {
        "cart_id": cart.cart_id,
        "items": detailed_items,
        "total_quantity": total_quantity,
        "total_amount": total_amount,
    }
