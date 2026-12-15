"""
Web SSR Storefront Router for SHOEX Customers:
- Home page, Product listing with search & filters, Product detail with Size/Color selector,
  Cart management, Checkout (triggers ML .pkl & OpenAI BackgroundTasks), and Order tracking.
"""
from __future__ import annotations

from decimal import Decimal
from urllib.parse import quote, urlparse
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Query, Request, UploadFile, status
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.ai import recommender, sentiment
from app.core.database import get_db
from app.core.logging_config import logger
from app.core.security import (
    get_current_session_user,
    require_customer_session,
    sanitize_redirect_url,
    verify_csrf_token,
)
from app.models.user import User
from app.routers.web.helpers import add_flash, format_vnd, render_page
from app.services import (
    auth_service,
    cart_service,
    email_service,
    order_service,
    payment_service,
    product_service,
    promotion_service,
    review_service,
    storage_service,
)

router = APIRouter(tags=["Web Storefront"])


@router.get("/")
def home_page(request: Request, db: Session = Depends(get_db)):
    categories = product_service.list_categories(db, active_only=True)
    all_active = product_service.list_products(db, sort="popular", active_only=True)
    featured_products = all_active[:8]
    best_sellers = sorted(all_active, key=lambda x: x.sold_count, reverse=True)[:4]
    newest_products = product_service.list_products(db, sort="newest", active_only=True)[:4]
    hero_product = next((p for p in all_active if p.sku == "SHX-BSK-005"), all_active[0] if all_active else None)
    personal_picks: list = []
    session_user = get_current_session_user(request)
    if session_user:
        try:
            personal_picks = recommender.recommend_for_user(db, session_user["user_id"], k=4)
        except Exception:  # recommendations must never break the home page
            logger.exception("Recommender failed on home page")
    return render_page(
        request,
        "store/home.html",
        {
            "categories": categories,
            "featured_products": featured_products,
            "best_sellers": best_sellers,
            "newest_products": newest_products,
            "hero_product": hero_product,
            "personal_picks": personal_picks,
            "flash_sale": promotion_service.active_flash_sale(db),
        },
        db=db,
    )


@router.get("/products")
def product_list_page(
    request: Request,
    q: str | None = Query(default=None),
    category_id: str | None = Query(default=None),
    brand: str | None = Query(default=None),
    shoe_size: str | None = Query(default=None),
    color: str | None = Query(default=None),
    min_price: str | None = Query(default=None),
    max_price: str | None = Query(default=None),
    sort: str = Query(default="popular"),
    page: int = Query(default=1),
    page_size: int = Query(default=9),
    db: Session = Depends(get_db),
):
    page = max(1, page)
    page_size = min(max(1, page_size), 24)
    cat_id_int = int(category_id) if category_id and category_id.isdigit() else None
    min_p = Decimal(min_price) if min_price and min_price.replace(".", "", 1).isdigit() else None
    max_p = Decimal(max_price) if max_price and max_price.replace(".", "", 1).isdigit() else None

    categories = product_service.list_categories(db, active_only=True)
    all_filtered = product_service.list_products(
        db=db,
        q=q,
        category_id=cat_id_int,
        brand=brand,
        shoe_size=shoe_size,
        color=color,
        min_price=min_p,
        max_price=max_p,
        sort=sort,
        active_only=True,
    )
    total_items = len(all_filtered)
    total_pages = max(1, (total_items + page_size - 1) // page_size)
    current_page = min(page, total_pages)
    start_idx = (current_page - 1) * page_size
    paginated_products = all_filtered[start_idx : start_idx + page_size]

    catalog_all = product_service.list_products(db, active_only=True)
    all_brands = sorted({p.brand for p in catalog_all})
    all_sizes = ["38", "39", "40", "41", "42", "43", "44"]
    all_colors = ["Đen", "Trắng", "Đỏ", "Xanh", "Kem", "Nâu", "Vàng", "Tím"]

    return render_page(
        request,
        "store/product_list.html",
        {
            "categories": categories,
            "products": paginated_products,
            "total_items": total_items,
            "pagination": {
                "page": current_page,
                "page_size": page_size,
                "total_pages": total_pages,
                "has_prev": current_page > 1,
                "has_next": current_page < total_pages,
            },
            "brands": all_brands,
            "sizes": all_sizes,
            "colors": all_colors,
            "filters": {
                "q": q or "",
                "category_id": cat_id_int,
                "brand": brand or "",
                "shoe_size": shoe_size or "",
                "color": color or "",
                "min_price": min_price or "",
                "max_price": max_price or "",
                "sort": sort,
            },
        },
        db=db,
    )


def _expire_unpaid(db: Session) -> None:
    try:
        payment_service.expire_unpaid_orders(db)
    except Exception:  # housekeeping must never break a page
        db.rollback()
        logger.exception("Expiring unpaid VNPay orders failed")


TIGHT_WORDS = ("ôm", "chật", "nhỏ", "bó", "cấn")
LOOSE_WORDS = ("rộng", "to so", "lỏng", "dư")


def _fit_profile(product) -> dict:
    """How the shoe fits according to buyers' comments: +1 runs small, -1 runs large, 0 true to size."""
    tight = loose = 0
    for r in product.visible_reviews:
        text = (r.comment or "").lower()
        tight += any(w in text for w in TIGHT_WORDS)
        loose += any(w in text for w in LOOSE_WORDS)
    adjust = 1 if tight >= 2 and tight > loose else -1 if loose >= 2 and loose > tight else 0
    reason = {
        1: f"{tight} người mua nhận xét form hơi ôm/chật",
        -1: f"{loose} người mua nhận xét form hơi rộng",
        0: "người mua nhận xét form đúng size" if product.visible_reviews else "",
    }[adjust]
    category_slug = product.category.slug if product.category else ""
    return {"fit_adjust": adjust, "fit_reason": reason, "is_running": "chay-bo" in category_slug}


def _safe_sentiment(reviews: list) -> dict | None:
    try:
        return sentiment.summarize(reviews) if reviews else None
    except Exception:  # never break the product page because of the ML model
        logger.exception("Sentiment summary failed")
        return None


def _variant_payload(product) -> dict:
    """Data for the separate Size / Color pickers on the product page (embedded as JSON)."""
    return {
        "variants": [
            {
                "id": v.variant_id,
                "size": v.shoe_size,
                "color": v.color,
                "stock": v.stock,
                "price": format_vnd(v.effective_price),
                "sku": v.variant_sku or product.sku,
            }
            for v in product.variants
            if v.is_active
        ],
        "gallery": product.color_gallery,
        "fit": _fit_profile(product),
    }


@router.get("/products/{product_id}")
def product_detail_page(request: Request, product_id: int, db: Session = Depends(get_db)):
    if product_id <= 0:
        add_flash(request, "Mã sản phẩm không hợp lệ.", "error")
        return RedirectResponse(url="/products", status_code=status.HTTP_303_SEE_OTHER)
    product = product_service.get_product(db, product_id)
    viewer = get_current_session_user(request)
    if not product or (not product.is_active and not (viewer and viewer.get("role") == "admin")):
        add_flash(request, "Không tìm thấy sản phẩm giày hoặc sản phẩm đã ngừng kinh doanh.", "error")
        return RedirectResponse(url="/products", status_code=status.HTTP_303_SEE_OTHER)

    try:
        related = recommender.similar_products(db, product.product_id, k=4)
    except Exception:  # fall back to same-category products if the recommender fails
        logger.exception("Recommender failed for product #%s", product_id)
        related = [
            p
            for p in product_service.list_products(db, category_id=product.category_id, active_only=True)
            if p.product_id != product.product_id
        ][:4]
    return render_page(
        request,
        "store/product_detail.html",
        {
            "product": product,
            "variant_payload": _variant_payload(product),
            "review_sentiment": _safe_sentiment(product.visible_reviews),
            "related_products": related,
            "is_wishlisted": product.product_id in promotion_service.wishlist_product_ids(
                db, viewer["user_id"] if viewer else None),
        },
        db=db,
    )


@router.get("/cart")
def cart_page(
    request: Request,
    session_user: dict = Depends(require_customer_session),
    db: Session = Depends(get_db),
):
    cart = cart_service.get_or_create_user_cart(db, session_user["user_id"])
    summary = cart_service.compute_cart_summary(cart)
    return render_page(request, "store/cart.html", {"cart": summary}, db=db)


@router.post("/cart/add", dependencies=[Depends(verify_csrf_token)])
def cart_add_submit(
    request: Request,
    variant_id: int = Form(...),
    quantity: int = Form(default=1),
    buy_now: str = Form(default="0"),
    session_user: dict = Depends(require_customer_session),
    db: Session = Depends(get_db),
):
    try:
        cart_service.add_item_to_cart(
            db=db,
            user_id=session_user["user_id"],
            variant_id=variant_id,
            quantity=quantity,
        )
        add_flash(request, "Đã thêm sản phẩm vào giỏ hàng!", "success")
        if buy_now == "1":
            return RedirectResponse(url="/checkout", status_code=status.HTTP_303_SEE_OTHER)
        return RedirectResponse(url="/cart", status_code=status.HTTP_303_SEE_OTHER)
    except ValueError as exc:
        db.rollback()
        add_flash(request, str(exc), "error")
        referer = request.headers.get("referer") or ""
        parsed_ref = urlparse(referer)
        safe_path = sanitize_redirect_url(parsed_ref.path, fallback="/products") if (not parsed_ref.netloc or parsed_ref.netloc == request.url.netloc) else "/products"
        return RedirectResponse(url=safe_path, status_code=status.HTTP_303_SEE_OTHER)
    except SQLAlchemyError:
        db.rollback()
        logger.exception("Database error in cart_add_submit for user #%s", session_user["user_id"])
        add_flash(request, "Không thể thêm sản phẩm vào giỏ hàng do lỗi hệ thống. Vui lòng thử lại.", "error")
        return RedirectResponse(url="/products", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/cart/update", dependencies=[Depends(verify_csrf_token)])
def cart_update_submit(
    request: Request,
    cart_item_id: int = Form(...),
    quantity: int = Form(...),
    session_user: dict = Depends(require_customer_session),
    db: Session = Depends(get_db),
):
    try:
        cart_service.update_cart_item_quantity(
            db=db,
            user_id=session_user["user_id"],
            cart_item_id=cart_item_id,
            quantity=quantity,
        )
        add_flash(request, "Đã cập nhật số lượng trong giỏ hàng.", "success")
    except ValueError as exc:
        db.rollback()
        add_flash(request, str(exc), "error")
    except SQLAlchemyError:
        db.rollback()
        logger.exception("Database error in cart_update_submit for user #%s", session_user["user_id"])
        add_flash(request, "Không thể cập nhật giỏ hàng do lỗi hệ thống. Vui lòng thử lại.", "error")
    return RedirectResponse(url="/cart", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/cart/remove", dependencies=[Depends(verify_csrf_token)])
def cart_remove_submit(
    request: Request,
    cart_item_id: int = Form(...),
    session_user: dict = Depends(require_customer_session),
    db: Session = Depends(get_db),
):
    try:
        cart_service.remove_cart_item(
            db=db,
            user_id=session_user["user_id"],
            cart_item_id=cart_item_id,
        )
        add_flash(request, "Đã xóa sản phẩm khỏi giỏ hàng.", "success")
    except ValueError as exc:
        db.rollback()
        add_flash(request, str(exc), "error")
    except SQLAlchemyError:
        db.rollback()
        logger.exception("Database error in cart_remove_submit for user #%s", session_user["user_id"])
        add_flash(request, "Không thể xóa sản phẩm khỏi giỏ hàng do lỗi hệ thống.", "error")
    return RedirectResponse(url="/cart", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/checkout")
def checkout_page(
    request: Request,
    coupon: str = Query(default="", max_length=40),
    session_user: dict = Depends(require_customer_session),
    db: Session = Depends(get_db),
):
    _expire_unpaid(db)
    cart = cart_service.get_or_create_user_cart(db, session_user["user_id"])
    summary = cart_service.compute_cart_summary(cart)
    if not summary["items"]:
        add_flash(request, "Giỏ hàng trống. Hãy chọn một đôi giày trước khi thanh toán.", "error")
        return RedirectResponse(url="/products", status_code=status.HTTP_303_SEE_OTHER)

    user_obj = db.get(User, session_user["user_id"])
    coupon_code = promotion_service.normalize_code(coupon)
    coupon_obj, discount, coupon_error = None, Decimal("0"), None
    if coupon_code:
        try:
            coupon_obj, discount = promotion_service.evaluate_coupon(
                db, coupon_code, session_user["user_id"], summary["total_amount"])
        except ValueError as exc:
            coupon_error = str(exc)
    return render_page(
        request,
        "store/checkout.html",
        {
            "cart": summary,
            "user_profile": user_obj,
            "vnpay_available": _vnpay_usable(request),
            "coupon_code": coupon_code,
            "coupon": coupon_obj,
            "coupon_error": coupon_error,
            "discount": discount,
            "grand_total": summary["total_amount"] - discount,
            "flash_sale": promotion_service.active_flash_sale(db),
        },
        db=db,
    )


def _vnpay_usable(request: Request) -> bool:
    if not payment_service.is_available():
        return False
    try:
        payment_service.public_base_url(str(request.base_url))
        return True
    except ValueError:
        return False


@router.post("/checkout", dependencies=[Depends(verify_csrf_token)])
def checkout_submit(
    request: Request,
    background_tasks: BackgroundTasks,
    customer_name: str = Form(...),
    customer_email: str = Form(default=""),
    customer_phone: str = Form(...),
    shipping_address: str = Form(...),
    payment_method: str = Form(default="COD"),
    customer_note: str = Form(default=""),
    coupon_code: str = Form(default="", max_length=40),
    session_user: dict = Depends(require_customer_session),
    db: Session = Depends(get_db),
):
    code = promotion_service.normalize_code(coupon_code)
    back = "/checkout" + (f"?coupon={quote(code, safe='')}" if code else "")
    if payment_method == "VNPAY" and not _vnpay_usable(request):
        add_flash(request, "Thanh toán online VNPay hiện chưa khả dụng. Vui lòng chọn COD hoặc chuyển khoản.", "error")
        return RedirectResponse(url="/checkout", status_code=status.HTTP_303_SEE_OTHER)
    try:
        order = order_service.checkout_cart_to_order(
            db=db,
            user_id=session_user["user_id"],
            customer_name=customer_name,
            customer_email=customer_email,
            customer_phone=customer_phone,
            shipping_address=shipping_address,
            payment_method=payment_method,
            customer_note=customer_note,
            background_tasks=background_tasks,
            coupon_code=coupon_code,
        )
        if order.priority != "High":  # High-priority orders get the AI-written VIP e-mail instead
            background_tasks.add_task(email_service.send_order_confirmation, email_service.order_snapshot(order))
        if order.payment_method == "VNPAY":
            try:
                url = payment_service.create_payment(db, order, request.client.host if request.client else "",
                                                     str(request.base_url))
                return RedirectResponse(url=url, status_code=status.HTTP_303_SEE_OTHER)
            except ValueError as exc:
                db.rollback()
                add_flash(request, f"Đã tạo đơn #{order.order_id} nhưng chưa mở được cổng thanh toán: {exc}", "error")
                return RedirectResponse(url=f"/my-orders/{order.order_id}", status_code=status.HTTP_303_SEE_OTHER)
        add_flash(
            request,
            f"Đặt hàng thành công! Cảm ơn bạn — đơn hàng #{order.order_id} đang chờ SHOEX xác nhận.",
            "success",
        )
        return RedirectResponse(url=f"/my-orders/{order.order_id}", status_code=status.HTTP_303_SEE_OTHER)
    except ValueError as exc:
        db.rollback()
        add_flash(request, str(exc), "error")
        return RedirectResponse(url=back, status_code=status.HTTP_303_SEE_OTHER)
    except SQLAlchemyError:
        db.rollback()
        logger.exception("Database error in checkout_submit for user #%s", session_user["user_id"])
        add_flash(
            request,
            "Hệ thống cơ sở dữ liệu đang gặp sự cố khi xử lý đặt hàng. Giỏ hàng của bạn vẫn được giữ nguyên, vui lòng thử lại sau.",
            "error",
        )
        return RedirectResponse(url="/checkout", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/wishlist/{product_id}/toggle", dependencies=[Depends(verify_csrf_token)])
def wishlist_toggle(
    request: Request,
    product_id: int,
    next_url: str = Form(default="", alias="next"),
    session_user: dict = Depends(require_customer_session),
    db: Session = Depends(get_db),
):
    target = sanitize_redirect_url(next_url, fallback=f"/products/{product_id}")
    try:
        saved = promotion_service.toggle_wishlist(db, session_user["user_id"], product_id)
        add_flash(request, "Đã lưu vào danh sách yêu thích ♥" if saved else "Đã bỏ khỏi danh sách yêu thích.", "success")
    except ValueError as exc:
        db.rollback()
        add_flash(request, str(exc), "error")
    return RedirectResponse(url=target, status_code=status.HTTP_303_SEE_OTHER)


@router.get("/wishlist")
def wishlist_page(
    request: Request,
    session_user: dict = Depends(require_customer_session),
    db: Session = Depends(get_db),
):
    return render_page(
        request,
        "store/wishlist.html",
        {"products": promotion_service.list_wishlist(db, session_user["user_id"])},
        db=db,
    )


@router.get("/compare")
def compare_page(request: Request, ids: str = Query(default="", max_length=60), db: Session = Depends(get_db)):
    rows = promotion_service.compare_rows(db, promotion_service.parse_compare_ids(ids))
    return render_page(request, "store/compare.html", {"rows": rows, "max_compare": promotion_service.MAX_COMPARE}, db=db)


@router.get("/my-orders")
def my_orders_page(
    request: Request,
    session_user: dict = Depends(require_customer_session),
    db: Session = Depends(get_db),
):
    _expire_unpaid(db)
    orders = order_service.list_orders(db, user_id=session_user["user_id"])
    user_obj = db.get(User, session_user["user_id"])
    return render_page(
        request,
        "store/order_tracking.html",
        {
            "orders": orders,
            "selected_order": None,
            "user_profile": user_obj,
            "my_reviews": review_service.reviews_by_product(db, session_user["user_id"]),
        },
        db=db,
    )


@router.post("/my-orders/profile", dependencies=[Depends(verify_csrf_token)])
def update_my_profile(
    request: Request,
    full_name: str = Form(...),
    phone: str = Form(default=""),
    default_address: str = Form(default=""),
    session_user: dict = Depends(require_customer_session),
    db: Session = Depends(get_db),
):
    try:
        updated_user = auth_service.update_user_profile(
            db=db,
            user_id=session_user["user_id"],
            full_name=full_name,
            phone=phone,
            default_address=default_address,
        )
        request.session["full_name"] = updated_user.full_name
        add_flash(request, "Đã cập nhật thông tin hồ sơ thành công!", "success")
    except ValueError as exc:
        db.rollback()
        add_flash(request, str(exc), "error")
    except SQLAlchemyError:
        db.rollback()
        logger.exception("Database error in update_my_profile for user #%s", session_user["user_id"])
        add_flash(request, "Không thể cập nhật hồ sơ do lỗi hệ thống. Vui lòng thử lại.", "error")
    return RedirectResponse(url="/my-orders", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/my-orders/{order_id}/reviews", dependencies=[Depends(verify_csrf_token)])
async def submit_product_review(
    request: Request,
    order_id: int,
    product_id: int = Form(...),
    rating: int = Form(default=0),
    comment: str = Form(default=""),
    would_buy_again: str = Form(default="1"),
    remove_photo: str = Form(default="0"),
    photo: UploadFile | None = File(default=None),
    session_user: dict = Depends(require_customer_session),
    db: Session = Depends(get_db),
):
    if order_id <= 0 or product_id <= 0:
        add_flash(request, "Dữ liệu đánh giá không hợp lệ.", "error")
        return RedirectResponse(url="/my-orders", status_code=status.HTTP_303_SEE_OTHER)
    image_meta = None
    try:
        if photo is not None and photo.filename:
            image_meta = await storage_service.upload_image(photo, f"reviews/{product_id}")
        _review, created = review_service.submit_review(
            db,
            user_id=session_user["user_id"],
            order_id=order_id,
            product_id=product_id,
            rating=rating,
            comment=comment,
            would_buy_again=would_buy_again != "0",
            image_meta=image_meta,
            remove_photo=remove_photo == "1",
        )
        add_flash(
            request,
            "Cảm ơn bạn đã đánh giá! Nhận xét của bạn giúp người mua sau chọn giày dễ hơn."
            if created
            else "Đã cập nhật đánh giá của bạn.",
            "success",
        )
    except ValueError as exc:
        db.rollback()
        storage_service.delete_local_upload(image_meta["image_url"] if image_meta else None)
        add_flash(request, str(exc), "error")
    except SQLAlchemyError:
        db.rollback()
        storage_service.delete_local_upload(image_meta["image_url"] if image_meta else None)
        logger.exception("Database error submitting review for order #%s", order_id)
        add_flash(request, "Không thể lưu đánh giá do lỗi hệ thống. Vui lòng thử lại.", "error")
    return RedirectResponse(url=f"/my-orders/{order_id}#reviews", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/my-orders/{order_id}/status")
def my_order_status(
    order_id: int,
    session_user: dict = Depends(require_customer_session),
    db: Session = Depends(get_db),
):
    """Live status for the order page (polled every few seconds; only the order's owner can read it)."""
    order = order_service.get_order_by_id(db, order_id) if order_id > 0 else None
    if not order or (order.user_id != session_user["user_id"] and session_user.get("role") != "admin"):
        return JSONResponse({"detail": "Không tìm thấy đơn hàng."}, status_code=404,
                            headers={"Cache-Control": "no-store"})
    return JSONResponse(
        {
            "order_id": order.order_id,
            "status": order.status,
            "status_label": email_service.STATUS_VI.get(order.status, order.status),
            "paid_online": order.is_paid_online,
            "updated_at": order.updated_at.isoformat() if order.updated_at else None,
        },
        headers={"Cache-Control": "no-store"},
    )


@router.get("/my-orders/{order_id}")
def my_order_detail_page(
    request: Request,
    order_id: int,
    session_user: dict = Depends(require_customer_session),
    db: Session = Depends(get_db),
):
    if order_id <= 0:
        add_flash(request, "Mã đơn hàng không hợp lệ.", "error")
        return RedirectResponse(url="/my-orders", status_code=status.HTTP_303_SEE_OTHER)
    _expire_unpaid(db)
    order = order_service.get_order_by_id(db, order_id)
    if not order or (order.user_id != session_user["user_id"] and session_user.get("role") != "admin"):
        add_flash(request, "Không tìm thấy đơn hàng.", "error")
        return RedirectResponse(url="/my-orders", status_code=status.HTTP_303_SEE_OTHER)

    orders = order_service.list_orders(db, user_id=session_user["user_id"])
    user_obj = db.get(User, session_user["user_id"])
    return render_page(
        request,
        "store/order_tracking.html",
        {
            "orders": orders,
            "selected_order": order,
            "user_profile": user_obj,
            "my_reviews": review_service.reviews_by_product(db, session_user["user_id"]),
        },
        db=db,
    )
