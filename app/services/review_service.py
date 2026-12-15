"""
Product review service for SHOEX: khách chấm sao + nhận xét sau khi đơn hàng hoàn thành.
Rules (match the product_reviews table in SHOEX_DB / Supabase):
- Only the customer who owns the order can review, and only once the order is 'Completed'.
- The product must be part of that order.
- One review per customer per product; submitting again updates the existing review.
- Comment is required, at most 250 characters.
"""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.order import Order, OrderDetail
from app.models.review import REVIEW_COMMENT_MAX_CHARS, ProductReview


def submit_review(
    db: Session,
    user_id: int,
    order_id: int,
    product_id: int,
    rating: int,
    comment: str | None,
    would_buy_again: bool = True,
    image_meta: dict | None = None,
    remove_photo: bool = False,
) -> tuple[ProductReview, bool]:
    """Create or update the customer's review of a product. Returns (review, created)."""
    if rating < 1 or rating > 5:
        raise ValueError("Vui lòng chọn từ 1 đến 5 sao.")
    clean_comment = " ".join((comment or "").split())
    if not clean_comment:
        raise ValueError("Vui lòng viết vài dòng nhận xét về đôi giày.")
    if len(clean_comment) > REVIEW_COMMENT_MAX_CHARS:
        raise ValueError(f"Nhận xét tối đa {REVIEW_COMMENT_MAX_CHARS} ký tự.")

    order = db.scalars(
        select(Order)
        .options(selectinload(Order.details).selectinload(OrderDetail.variant))
        .where(Order.order_id == order_id)
    ).first()
    if not order or order.user_id != user_id:
        raise ValueError("Không tìm thấy đơn hàng của bạn.")
    if order.status != "Completed":
        raise ValueError("Bạn có thể đánh giá sau khi đơn hàng đã giao thành công (Hoàn thành).")
    if not any(d.variant and d.variant.product_id == product_id for d in order.details):
        raise ValueError("Sản phẩm này không có trong đơn hàng.")

    existing = db.scalars(
        select(ProductReview).where(ProductReview.product_id == product_id, ProductReview.user_id == user_id)
    ).first()
    if existing:
        existing.rating = rating
        existing.comment = clean_comment
        existing.would_buy_again = would_buy_again
        existing.order_id = order_id
        if image_meta or remove_photo:
            from app.services.storage_service import delete_local_upload

            delete_local_upload(existing.image_url)
            _set_photo(existing, image_meta)
        db.commit()
        db.refresh(existing)
        return existing, False

    review = ProductReview(
        product_id=product_id,
        user_id=user_id,
        order_id=order_id,
        rating=rating,
        comment=clean_comment,
        would_buy_again=would_buy_again,
        is_visible=True,
    )
    _set_photo(review, image_meta)
    db.add(review)
    db.commit()
    db.refresh(review)
    return review, True


def _set_photo(review: ProductReview, meta: dict | None) -> None:
    meta = meta or {}
    review.image_url = meta.get("image_url")
    review.storage_path = meta.get("storage_path")
    review.mime_type = meta.get("mime_type")
    review.file_size_bytes = meta.get("file_size_bytes")


def reviews_by_product(db: Session, user_id: int) -> dict[int, ProductReview]:
    """The customer's own reviews keyed by product_id (for the 'My orders' page)."""
    rows = db.scalars(select(ProductReview).where(ProductReview.user_id == user_id)).unique().all()
    return {r.product_id: r for r in rows}


def list_reviews(db: Session, visible: bool | None = None, limit: int = 200) -> list[ProductReview]:
    stmt = (
        select(ProductReview)
        .options(
            selectinload(ProductReview.product),
            selectinload(ProductReview.order).selectinload(Order.details).selectinload(OrderDetail.variant),
        )
        .order_by(ProductReview.created_at.desc(), ProductReview.review_id.desc())
        .limit(limit)
    )
    if visible is not None:
        stmt = stmt.where(ProductReview.is_visible == visible)
    return list(db.scalars(stmt).unique().all())


def review_stats(db: Session) -> dict:
    total, avg = db.execute(select(func.count(ProductReview.review_id), func.avg(ProductReview.rating))).one()
    hidden = db.scalar(select(func.count(ProductReview.review_id)).where(ProductReview.is_visible == False))  # noqa: E712
    buy_again = db.scalar(
        select(func.count(ProductReview.review_id)).where(ProductReview.would_buy_again == True)  # noqa: E712
    )
    total = int(total or 0)
    return {
        "total": total,
        "average": round(float(avg or 0), 1),
        "hidden": int(hidden or 0),
        "buy_again_percent": round((buy_again or 0) * 100 / total) if total else 0,
    }


def set_review_visibility(db: Session, review_id: int, visible: bool) -> ProductReview:
    review = db.get(ProductReview, review_id)
    if not review:
        raise ValueError("Không tìm thấy đánh giá.")
    review.is_visible = visible
    db.commit()
    db.refresh(review)
    return review
