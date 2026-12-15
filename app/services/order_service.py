"""
Order Service for SHOEX (ASM Module 1, Module 2 ML .pkl, and Module 3 BackgroundTasks + OrderLogs).
Supports both:
  1. Direct ASM Order Creation/Update (via REST API or Admin Quick AI Test Form).
  2. E-Commerce Customer Cart Checkout (atomic stock deduction, immutable unit_price snapshot,
     automatic product_description synthesis, ML priority classification, and BackgroundTasks trigger).
"""
from __future__ import annotations

from decimal import Decimal
import threading
from fastapi import BackgroundTasks
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, selectinload

from app.ai.ml_classifier import predict_order_priority
from app.ai.preprocessor import build_product_description_from_items
from app.core import cache, validators
from app.core.config import settings
from app.core.logging_config import logger
from app.models.order import Order, OrderDetail
from app.models.order_log import OrderLog
from app.models.product import Product, ProductVariant
from app.schemas.order_schema import EMAIL_REGEX, MAX_ORDER_AMOUNT
from app.services import promotion_service
from app.services.cart_service import compute_cart_summary, get_or_create_user_cart
from app.tasks.order_background import (
    process_high_priority_order_task,
    process_high_priority_order_task_async,
)

VALID_PRIORITIES = {"High", "Medium", "Low"}
VALID_STATUSES = {"Pending", "Confirmed", "Shipping", "Completed", "Cancelled"}
# Orders only move forward (Pending -> Confirmed -> Shipping -> Completed) or get Cancelled before completion.
STATUS_RANK = {"Pending": 0, "Confirmed": 1, "Shipping": 2, "Completed": 3}
FINAL_STATUSES = {"Completed", "Cancelled"}
STATUS_VI = {"Pending": "Chờ xác nhận", "Confirmed": "Đã xác nhận", "Shipping": "Đang giao",
             "Completed": "Hoàn thành", "Cancelled": "Đã hủy"}


def check_status_transition(current: str, new: str) -> None:
    """Raise ValueError for transitions that would corrupt stock or the order history."""
    if new == current:
        return
    if current in FINAL_STATUSES:
        raise ValueError(
            f"Đơn đã {STATUS_VI.get(current, current).lower()}, không thể chuyển sang {STATUS_VI.get(new, new)}."
        )
    if new == "Cancelled":
        return
    if STATUS_RANK.get(new, -1) < STATUS_RANK.get(current, 0):
        raise ValueError(
            f"Không thể chuyển ngược trạng thái từ {STATUS_VI.get(current, current)} về {STATUS_VI.get(new, new)}."
        )


def release_stock(db: Session, order: Order) -> int:
    """Put the order's pairs back in stock and undo sold_count (used when an order is cancelled / deleted)."""
    released = 0
    for detail in order.details:
        if not detail.variant_id:
            continue
        db.execute(
            update(ProductVariant)
            .where(ProductVariant.variant_id == detail.variant_id)
            .values(stock=ProductVariant.stock + detail.quantity)
        )
        variant = db.get(ProductVariant, detail.variant_id)
        product = db.get(Product, variant.product_id) if variant is not None else None
        if product is not None:
            product.sold_count = max(0, (product.sold_count or 0) - detail.quantity)
        released += detail.quantity
    promotion_service.release_coupon(db, order)  # the coupon slot goes back with the pairs
    return released
VALID_PAYMENT_METHODS = {"COD", "BANK_TRANSFER", "VNPAY"}

# Per-order in-process mutex complementing DB row-level locks (PostgreSQL FOR UPDATE / SQL Server UPDLOCK)
# so concurrent threads in the same worker (including SQLite tests) serialize High-priority log decisions.
_ORDER_LOCKS_GUARD = threading.Lock()
_ORDER_LOCKS: dict[int, threading.Lock] = {}


def _get_order_lock(order_id: int) -> threading.Lock:
    with _ORDER_LOCKS_GUARD:
        lock = _ORDER_LOCKS.get(order_id)
        if lock is None:
            lock = threading.Lock()
            _ORDER_LOCKS[order_id] = lock
        return lock


def _lock_order_for_update(db: Session, order_id: int) -> Order | None:
    """Acquire a dialect-appropriate row lock on orders(order_id) without schema changes."""
    stmt = select(Order).where(Order.order_id == order_id)
    bind = db.get_bind()
    dialect_name = bind.dialect.name if bind is not None else ""
    if dialect_name == "postgresql":
        stmt = stmt.with_for_update()
    elif dialect_name == "mssql":
        stmt = stmt.with_hint(Order, "WITH (UPDLOCK, ROWLOCK)")
    return db.scalars(stmt).first()


def list_orders(
    db: Session,
    priority: str | None = None,
    status: str | None = None,
    user_id: int | None = None,
    limit: int | None = None,
    offset: int = 0,
) -> list[Order]:
    if offset < 0:
        raise ValueError("Giá trị offset không được là số âm.")
    if limit is not None and limit < 1:
        raise ValueError("Giá trị limit phải lớn hơn hoặc bằng 1.")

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
    if offset > 0:
        stmt = stmt.offset(offset)
    if limit is not None:
        stmt = stmt.limit(limit)
    return list(db.scalars(stmt).unique().all())


def count_orders(
    db: Session,
    priority: str | None = None,
    status: str | None = None,
    user_id: int | None = None,
) -> int:
    stmt = select(func.count(Order.order_id))
    if priority and priority in {"High", "Medium", "Low"}:
        stmt = stmt.where(Order.priority == priority)
    if status and status in {"Pending", "Confirmed", "Shipping", "Completed", "Cancelled"}:
        stmt = stmt.where(Order.status == status)
    if user_id is not None:
        stmt = stmt.where(Order.user_id == user_id)
    return int(db.scalar(stmt) or 0)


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
    clean_name = (customer_name or "").strip()
    if not clean_name:
        raise ValueError("Tên khách hàng không được để trống hoặc chỉ chứa khoảng trắng.")
    if len(clean_name) > 150:
        raise ValueError("Tên khách hàng không được vượt quá 150 ký tự.")

    clean_desc = (product_description or "").strip()
    if len(clean_desc) < 3:
        raise ValueError("Mô tả sản phẩm và yêu cầu đơn hàng phải có ít nhất 3 ký tự hợp lệ.")

    if status not in VALID_STATUSES:
        raise ValueError("Trạng thái đơn hàng không hợp lệ. Chỉ chấp nhận: Pending, Confirmed, Shipping, Completed, Cancelled.")

    if priority_override is not None:
        if priority_override not in VALID_PRIORITIES:
            raise ValueError("Mức độ ưu tiên không hợp lệ. Chỉ chấp nhận: High, Medium, Low.")
        predicted_priority = priority_override
    else:
        predicted_priority = predict_order_priority(clean_desc)

    if payment_method not in VALID_PAYMENT_METHODS:
        raise ValueError("Phương thức thanh toán không hợp lệ. Chỉ chấp nhận: COD, BANK_TRANSFER, VNPAY.")

    if total_amount < Decimal("0.00") or total_amount > MAX_ORDER_AMOUNT:
        raise ValueError("Tổng tiền đơn hàng phải nằm trong khoảng từ 0 đến 9.999.999.999,99 VNĐ.")

    clean_email: str | None = None
    if customer_email and customer_email.strip():
        clean_email = customer_email.strip()
        if len(clean_email) > 150 or ".." in clean_email or not EMAIL_REGEX.match(clean_email):
            raise ValueError("Địa chỉ email khách hàng không đúng định dạng hợp lệ.")

    order = Order(
        customer_name=clean_name,
        product_description=clean_desc,
        priority=predicted_priority,
        status=status,
        user_id=user_id,
        customer_email=clean_email,
        customer_phone=customer_phone.strip() if customer_phone and customer_phone.strip() else None,
        shipping_address=shipping_address.strip() if shipping_address and shipping_address.strip() else None,
        payment_method=payment_method,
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
            ai_model_used=settings.OPENAI_MODEL or "gpt-4o-mini",
        )
        db.add(order_log)
        db.flush()
        pending_log_id = order_log.log_id

    db.commit()
    cache.invalidate("dash:")  # dashboard / report aggregates changed

    if predicted_priority == "High":
        if background_tasks is not None:
            logger.info("Scheduling Async BackgroundTask for High-priority Order #%s (log_id=%s)", order.order_id, pending_log_id)
            background_tasks.add_task(process_high_priority_order_task_async, order.order_id, pending_log_id)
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
    coupon_code: str | None = None,
) -> Order:
    """
    Convert a customer's shopping cart into an Order inside a single atomic transaction:
    1. Validate stock for every variant in the cart and deduct stock.
    2. Create immutable OrderDetail records with unit_price at purchase time.
    3. Synthesize `product_description` and run the ML .pkl classifier to assign `priority`.
    4. If `priority == 'High'`, create a PENDING OrderLog and trigger BackgroundTasks for OpenAI email.
    5. Clear the customer's cart.
    """
    customer_name = validators.required_text(customer_name, "Họ tên người nhận", 150)
    customer_phone = validators.phone(customer_phone)
    shipping_address = validators.required_text(shipping_address, "Địa chỉ giao hàng", 500, min_len=10)
    customer_email = validators.email(customer_email, required=False)
    customer_note = validators.optional_text(customer_note, "Ghi chú", 500)
    if payment_method not in VALID_PAYMENT_METHODS:
        raise ValueError("Phương thức thanh toán không hợp lệ. Vui lòng chọn lại.")

    cart = get_or_create_user_cart(db, user_id)
    if not cart.items:
        raise ValueError("Giỏ hàng của bạn đang trống. Vui lòng chọn giày trước khi đặt hàng.")

    summary = compute_cart_summary(cart)
    items_for_desc = summary["items"]
    subtotal: Decimal = summary["total_amount"]
    coupon = None
    discount = Decimal("0.00")
    if promotion_service.normalize_code(coupon_code):
        # re-checked here: the code shown on the checkout page is never trusted
        coupon, discount = promotion_service.evaluate_coupon(db, coupon_code, user_id, subtotal)
    total_amount: Decimal = (subtotal - discount).quantize(Decimal("0.01"))

    for cart_item in cart.items:
        product = cart_item.variant.product if cart_item.variant else None
        if not product or not product.is_active:
            name = product.name if product else "Một sản phẩm"
            raise ValueError(f"{name} đã ngừng kinh doanh. Vui lòng xóa khỏi giỏ hàng trước khi đặt.")

    # Verify stock and deduct atomically via conditional UPDATE (prevents overselling race conditions)
    for cart_item in cart.items:
        res = db.execute(
            update(ProductVariant)
            .where(
                ProductVariant.variant_id == cart_item.variant_id,
                ProductVariant.is_active == True,
                ProductVariant.stock >= cart_item.quantity,
            )
            .values(stock=ProductVariant.stock - cart_item.quantity)
        )
        if res.rowcount != 1:
            db.rollback()
            variant = db.get(ProductVariant, cart_item.variant_id)
            if not variant or not variant.is_active:
                raise ValueError("Một sản phẩm trong giỏ đã ngừng kinh doanh.")
            prod_name = variant.product.name if variant.product else "Giày SHOEX"
            raise ValueError(
                f"Sản phẩm {prod_name} (Size {variant.shoe_size}, {variant.color}) "
                f"chỉ còn {variant.stock} đôi trong kho."
            )
        if cart_item.variant and cart_item.variant.product_id:
            db.execute(
                update(Product)
                .where(Product.product_id == cart_item.variant.product_id)
                .values(sold_count=Product.sold_count + cart_item.quantity)
            )

    if coupon is not None:
        try:
            promotion_service.claim_coupon(db, coupon)
        except ValueError:
            db.rollback()
            raise

    synthesized_description = build_product_description_from_items(
        items=items_for_desc,
        total_amount=float(total_amount),
        customer_note=customer_note,
    )
    predicted_priority = predict_order_priority(synthesized_description)

    order = Order(
        customer_name=customer_name,
        product_description=synthesized_description,
        priority=predicted_priority,
        status="Pending",
        user_id=user_id,
        customer_email=customer_email,
        customer_phone=customer_phone,
        shipping_address=shipping_address,
        payment_method=payment_method,
        coupon_code=coupon.code if coupon else None,
        discount_amount=discount,
        total_amount=total_amount,
    )
    db.add(order)
    db.flush()
    if coupon is not None:
        db.add(promotion_service.CouponRedemption(
            coupon_id=coupon.coupon_id, user_id=user_id, order_id=order.order_id, discount_amount=discount))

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
            ai_model_used=settings.OPENAI_MODEL or "gpt-4o-mini",
        )
        db.add(order_log)
        db.flush()
        pending_log_id = order_log.log_id

    # Clear cart items
    for cart_item in list(cart.items):
        db.delete(cart_item)

    db.commit()
    cache.invalidate("dash:")  # dashboard / report aggregates changed

    if predicted_priority == "High":
        if background_tasks is not None:
            background_tasks.add_task(process_high_priority_order_task_async, order.order_id, pending_log_id)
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
    # Validate pure input constraints before acquiring locks
    clean_name: str | None = None
    if customer_name is not None:
        clean_name = customer_name.strip()
        if not clean_name:
            raise ValueError("Tên khách hàng không được để trống hoặc chỉ chứa khoảng trắng.")
        if len(clean_name) > 150:
            raise ValueError("Tên khách hàng không được vượt quá 150 ký tự.")

    clean_desc: str | None = None
    if product_description is not None:
        clean_desc = product_description.strip()
        if len(clean_desc) < 3:
            raise ValueError("Mô tả sản phẩm và yêu cầu đơn hàng phải có ít nhất 3 ký tự hợp lệ.")

    if not reclassify_priority and priority is not None and priority not in VALID_PRIORITIES:
        raise ValueError("Mức độ ưu tiên không hợp lệ. Chỉ chấp nhận: High, Medium, Low.")

    if status is not None and status not in VALID_STATUSES:
        raise ValueError("Trạng thái đơn hàng không hợp lệ. Chỉ chấp nhận: Pending, Confirmed, Shipping, Completed, Cancelled.")

    pending_log_id: int | None = None
    with _get_order_lock(order_id):
        order = _lock_order_for_update(db, order_id)
        if not order:
            raise ValueError("Không tìm thấy đơn hàng.")

        if clean_name is not None:
            order.customer_name = clean_name

        if clean_desc is not None:
            order.product_description = clean_desc

        if reclassify_priority:
            order.priority = predict_order_priority(order.product_description)
        elif priority is not None:
            order.priority = priority

        if status is not None and status != order.status:
            check_status_transition(order.status, status)
            if status == "Cancelled":
                release_stock(db, order)
            order.status = status

        if order.priority == "High":
            # Always query latest OrderLogs fresh inside the locked transaction to prevent duplicate inserts
            existing_logs = list(
                db.scalars(
                    select(OrderLog)
                    .where(OrderLog.order_id == order.order_id)
                    .order_by(OrderLog.log_id.desc())
                ).all()
            )
            if not existing_logs:
                new_log = OrderLog(
                    order_id=order.order_id,
                    priority_level="High",
                    log_status="PENDING",
                    attempt_count=0,
                    ai_model_used=settings.OPENAI_MODEL or "gpt-4o-mini",
                )
                db.add(new_log)
                db.flush()
                pending_log_id = new_log.log_id
            else:
                has_active_or_completed = any(
                    log.log_status in {"COMPLETED", "PROCESSING", "PENDING"} for log in existing_logs
                )
                if not has_active_or_completed and all(log.log_status == "FAILED" for log in existing_logs):
                    latest_failed_log = existing_logs[0]
                    latest_failed_log.priority_level = "High"
                    latest_failed_log.log_status = "PENDING"
                    latest_failed_log.error_message = None
                    pending_log_id = latest_failed_log.log_id

        db.commit()
        cache.invalidate("dash:")  # dashboard / report aggregates changed
        db.expire(order, ["logs"])

    if pending_log_id is not None:
        if background_tasks is not None:
            background_tasks.add_task(process_high_priority_order_task_async, order.order_id, pending_log_id)
        else:
            process_high_priority_order_task(order.order_id, pending_log_id)

    return get_order_by_id(db, order_id)  # type: ignore[return-value]


def delete_order(db: Session, order_id: int) -> None:
    from app.models.review import ProductReview

    order = db.get(Order, order_id)
    if not order:
        raise ValueError("Không tìm thấy đơn hàng.")
    if any(p.status == "PAID" for p in order.payments):
        raise ValueError("Đơn đã được thanh toán online — hãy chuyển sang Đã hủy (và hoàn tiền) thay vì xóa.")
    if db.scalars(select(ProductReview.review_id).where(ProductReview.order_id == order_id)).first():
        raise ValueError("Đơn đã có đánh giá của khách — hãy giữ lại đơn để đánh giá còn bằng chứng mua hàng.")
    if order.status not in FINAL_STATUSES:
        release_stock(db, order)  # pairs reserved by an unfinished order go back on sale
    db.delete(order)
    db.commit()
    cache.invalidate("dash:")  # dashboard / report aggregates changed


def list_order_logs(
    db: Session,
    log_status: str | None = None,
    limit: int | None = None,
    offset: int = 0,
) -> list[OrderLog]:
    if offset < 0:
        raise ValueError("Giá trị offset không được là số âm.")
    if limit is not None and limit < 1:
        raise ValueError("Giá trị limit phải lớn hơn hoặc bằng 1.")

    stmt = select(OrderLog).options(selectinload(OrderLog.order))
    if log_status and log_status in {"PENDING", "PROCESSING", "COMPLETED", "FAILED"}:
        stmt = stmt.where(OrderLog.log_status == log_status)
    stmt = stmt.order_by(OrderLog.log_id.desc())
    if offset > 0:
        stmt = stmt.offset(offset)
    if limit is not None:
        stmt = stmt.limit(limit)
    return list(db.scalars(stmt).all())


def count_order_logs(db: Session, log_status: str | None = None) -> int:
    stmt = select(func.count(OrderLog.log_id))
    if log_status and log_status in {"PENDING", "PROCESSING", "COMPLETED", "FAILED"}:
        stmt = stmt.where(OrderLog.log_status == log_status)
    return int(db.scalar(stmt) or 0)


def retry_order_log(
    db: Session,
    log_id: int,
    background_tasks: BackgroundTasks | None = None,
) -> OrderLog:
    order_log = db.get(OrderLog, log_id)
    if not order_log:
        raise ValueError("Không tìm thấy bản ghi OrderLog.")

    order_id = order_log.order_id
    with _get_order_lock(order_id):
        # Atomic conditional reset: never reset a log that is currently PROCESSING
        reset_stmt = (
            update(OrderLog)
            .where(
                OrderLog.log_id == log_id,
                OrderLog.log_status != "PROCESSING",
            )
            .values(log_status="PENDING", error_message=None)
        )
        res = db.execute(reset_stmt)
        if res.rowcount != 1:
            db.rollback()
            raise ValueError("Bản ghi OrderLog này đang được xử lý bởi tác vụ khác, vui lòng chờ hoàn tất.")
        db.commit()

    if background_tasks is not None:
        background_tasks.add_task(process_high_priority_order_task_async, order_id, log_id)
    else:
        process_high_priority_order_task(order_id, log_id)

    db.expire(order_log)
    refreshed = db.get(OrderLog, log_id)
    return refreshed if refreshed is not None else order_log
