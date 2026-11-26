"""
Order Service for SHOEX (ASM Module 1, Module 2 ML .pkl, and Module 3 BackgroundTasks + OrderLogs).
Supports both:
  1. Direct ASM Order Creation/Update (via REST API or Admin Quick AI Test Form).
  2. E-Commerce Customer Cart Checkout (atomic stock deduction, immutable unit_price snapshot,
     automatic product_description synthesis, ML priority classification, and BackgroundTasks trigger).
"""
from __future__ import annotations

from decimal import Decimal
from fastapi import BackgroundTasks
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.ai.ml_classifier import predict_order_priority
from app.ai.preprocessor import build_product_description_from_items
from app.core.logging_config import logger
from app.models.order import Order, OrderDetail
from app.models.order_log import OrderLog
from app.models.product import ProductVariant
from app.services.cart_service import compute_cart_summary, get_or_create_user_cart
from app.tasks.order_background import process_high_priority_order_task


def list_orders(
    db: Session,
    priority: str | None = None,
    status: str | None = None,
    user_id: int | None = None,
) -> list[Order]:
    stmt = (
        select(Order)
        .options(
            selectinload(Order.details),
            selectinload(Order.logs),
        )
    )
    if priority and priority in {"High", "Medium", "Low"}:
        stmt = stmt.where(Order.priority == priority)
    if status and status in {"Pending", "Confirmed", "Shipping", "Completed", "Cancelled"}:
        stmt = stmt.where(Order.status == status)
    if user_id is not None:
        stmt = stmt.where(Order.user_id == user_id)

    stmt = stmt.order_by(Order.order_id.desc())
    return list(db.scalars(stmt).unique().all())


def get_order_by_id(db: Session, order_id: int) -> Order | None:
    stmt = (
        select(Order)
        .options(
            selectinload(Order.details),
            selectinload(Order.logs),
        )
        .where(Order.order_id == order_id)
    )
    return db.scalars(stmt).first()


def create_asm_order(
    db: Session,
    customer_name: str,
    product_description: str,
    background_tasks: BackgroundTasks | None = None,
    status: str = "Pending",
    priority_override: str | None = None,
    user_id: int | None = None,
    customer_email: str | None = None,
    customer_phone: str | None = None,
    shipping_address: str | None = None,
    payment_method: str = "COD",
    total_amount: Decimal = Decimal("0.00"),
) -> Order:
    """
    Create an order using the ML .pkl classifier on `product_description`.
    If `priority == 'High'`, inserts an initial OrderLog(log_status='PENDING') in the same transaction
    and schedules `process_high_priority_order_task` in FastAPI BackgroundTasks.
    """
    clean_desc = product_description.strip()
    if priority_override in {"High", "Medium", "Low"}:
        predicted_priority = priority_override
    else:
        predicted_priority = predict_order_priority(clean_desc)

    order = Order(
        customer_name=customer_name.strip(),
        product_description=clean_desc,
        priority=predicted_priority,
        status=status if status in {"Pending", "Confirmed", "Shipping", "Completed", "Cancelled"} else "Pending",
        user_id=user_id,
        customer_email=customer_email.strip() if customer_email else None,
        customer_phone=customer_phone.strip() if customer_phone else None,
        shipping_address=shipping_address.strip() if shipping_address else None,
        payment_method=payment_method if payment_method in {"COD", "BANK_TRANSFER"} else "COD",
        total_amount=total_amount,
    )
    db.add(order)
    db.flush()

    pending_log_id: int | None = None
    if predicted_priority == "High":
        order_log = OrderLog(
            order_id=order.order_id,
            priority_level="High",
            log_status="PENDING",
            attempt_count=0,
            ai_model_used="gpt-4o-mini",
        )
        db.add(order_log)
        db.flush()
        pending_log_id = order_log.log_id

    db.commit()

    if predicted_priority == "High":
        if background_tasks is not None:
            logger.info("Scheduling BackgroundTask for High-priority Order #%s (log_id=%s)", order.order_id, pending_log_id)
            background_tasks.add_task(process_high_priority_order_task, order.order_id, pending_log_id)
        else:
            # Synchronous fallback if called outside a request with BackgroundTasks
            process_high_priority_order_task(order.order_id, pending_log_id)

    return get_order_by_id(db, order.order_id)  # type: ignore[return-value]


def checkout_cart_to_order(
    db: Session,
    user_id: int,
    customer_name: str,
    customer_email: str | None,
    customer_phone: str,
    shipping_address: str,
    payment_method: str,
    customer_note: str | None = None,
    background_tasks: BackgroundTasks | None = None,
) -> Order:
    """
    Convert a customer's shopping cart into an Order inside a single atomic transaction:
    1. Validate stock for every variant in the cart and deduct stock.
    2. Create immutable OrderDetail records with unit_price at purchase time.
    3. Synthesize `product_description` and run the ML .pkl classifier to assign `priority`.
    4. If `priority == 'High'`, create a PENDING OrderLog and trigger BackgroundTasks for OpenAI email.
    5. Clear the customer's cart.
    """
    cart = get_or_create_user_cart(db, user_id)
    if not cart.items:
        raise ValueError("Giỏ hàng của bạn đang trống. Vui lòng chọn giày trước khi đặt hàng.")

    summary = compute_cart_summary(cart)
    items_for_desc = summary["items"]
    total_amount: Decimal = summary["total_amount"]

    # Verify stock and deduct
    for cart_item in cart.items:
        variant = db.get(ProductVariant, cart_item.variant_id)
        if not variant or not variant.is_active:
            raise ValueError("Một sản phẩm trong giỏ đã ngừng kinh doanh.")
        if variant.stock < cart_item.quantity:
            raise ValueError(
                f"Sản phẩm {variant.product.name} (Size {variant.shoe_size}, {variant.color}) "
                f"chỉ còn {variant.stock} đôi trong kho."
            )
        variant.stock -= cart_item.quantity
        if variant.product:
            variant.product.sold_count = (variant.product.sold_count or 0) + cart_item.quantity

    synthesized_description = build_product_description_from_items(
        items=items_for_desc,
        total_amount=float(total_amount),
        customer_note=customer_note,
    )
    predicted_priority = predict_order_priority(synthesized_description)

    order = Order(
        customer_name=customer_name.strip(),
        product_description=synthesized_description,
        priority=predicted_priority,
        status="Pending",
        user_id=user_id,
        customer_email=customer_email.strip() if customer_email else None,
        customer_phone=customer_phone.strip(),
        shipping_address=shipping_address.strip(),
        payment_method=payment_method if payment_method in {"COD", "BANK_TRANSFER"} else "COD",
        total_amount=total_amount,
    )
    db.add(order)
    db.flush()

    for item_info in items_for_desc:
        detail = OrderDetail(
            order_id=order.order_id,
            variant_id=item_info["variant_id"],
            product_name_snapshot=item_info["product_name"],
            shoe_size_snapshot=item_info["shoe_size"],
            color_snapshot=item_info["color"],
            unit_price=item_info["unit_price"],
            quantity=item_info["quantity"],
        )
        db.add(detail)

    pending_log_id: int | None = None
    if predicted_priority == "High":
        order_log = OrderLog(
            order_id=order.order_id,
            priority_level="High",
            log_status="PENDING",
            attempt_count=0,
            ai_model_used="gpt-4o-mini",
        )
        db.add(order_log)
        db.flush()
        pending_log_id = order_log.log_id

    # Clear cart items
    for cart_item in list(cart.items):
        db.delete(cart_item)

    db.commit()

    if predicted_priority == "High":
        if background_tasks is not None:
            background_tasks.add_task(process_high_priority_order_task, order.order_id, pending_log_id)
        else:
            process_high_priority_order_task(order.order_id, pending_log_id)

    return get_order_by_id(db, order.order_id)  # type: ignore[return-value]


def update_order(
    db: Session,
    order_id: int,
    customer_name: str | None = None,
    product_description: str | None = None,
    status: str | None = None,
    priority: str | None = None,
    reclassify_priority: bool = False,
    background_tasks: BackgroundTasks | None = None,
) -> Order:
    order = get_order_by_id(db, order_id)
    if not order:
        raise ValueError("Không tìm thấy đơn hàng.")

    previous_priority = order.priority

    if customer_name is not None and customer_name.strip():
        order.customer_name = customer_name.strip()
    if product_description is not None and product_description.strip():
        order.product_description = product_description.strip()
        if reclassify_priority:
            order.priority = predict_order_priority(order.product_description)
    if priority in {"High", "Medium", "Low"} and not reclassify_priority:
        order.priority = priority
    if status in {"Pending", "Confirmed", "Shipping", "Completed", "Cancelled"}:
        order.status = status

    pending_log_id: int | None = None
    if order.priority == "High" and (previous_priority != "High" or not order.logs):
        new_log = OrderLog(
            order_id=order.order_id,
            priority_level="High",
            log_status="PENDING",
            attempt_count=0,
            ai_model_used="gpt-4o-mini",
        )
        db.add(new_log)
        db.flush()
        pending_log_id = new_log.log_id

    db.commit()

    if pending_log_id is not None:
        if background_tasks is not None:
            background_tasks.add_task(process_high_priority_order_task, order.order_id, pending_log_id)
        else:
            process_high_priority_order_task(order.order_id, pending_log_id)

    return get_order_by_id(db, order_id)  # type: ignore[return-value]


def delete_order(db: Session, order_id: int) -> None:
    order = db.get(Order, order_id)
    if not order:
        raise ValueError("Không tìm thấy đơn hàng.")
    db.delete(order)
    db.commit()


def list_order_logs(db: Session, log_status: str | None = None) -> list[OrderLog]:
    stmt = select(OrderLog).options(selectinload(OrderLog.order))
    if log_status and log_status in {"PENDING", "PROCESSING", "COMPLETED", "FAILED"}:
        stmt = stmt.where(OrderLog.log_status == log_status)
    stmt = stmt.order_by(OrderLog.log_id.desc())
    return list(db.scalars(stmt).all())


def retry_order_log(
    db: Session,
    log_id: int,
    background_tasks: BackgroundTasks | None = None,
) -> OrderLog:
    order_log = db.get(OrderLog, log_id)
    if not order_log:
        raise ValueError("Không tìm thấy bản ghi OrderLog.")

    if background_tasks is not None:
        background_tasks.add_task(process_high_priority_order_task, order_log.order_id, order_log.log_id)
    else:
        process_high_priority_order_task(order_log.order_id, order_log.log_id)

    db.refresh(order_log)
    return order_log
