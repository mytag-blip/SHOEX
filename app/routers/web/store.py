"""
Web SSR Storefront Router for SHOEX Customers:
- Home page, Product listing with search & filters, Product detail with Size/Color selector,
  Cart management, Checkout (triggers ML .pkl & OpenAI BackgroundTasks), and Order tracking.
"""
from __future__ import annotations

from decimal import Decimal
from urllib.parse import urlparse
from fastapi import APIRouter, BackgroundTasks, Depends, Form, Query, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.logging_config import logger
from app.core.security import (
    get_current_session_user,
    require_customer_session,
    sanitize_redirect_url,
    verify_csrf_token,
)
from app.models.user import User
from app.routers.web.helpers import add_flash, render_page
from app.services import auth_service, cart_service, order_service, product_service

router = APIRouter(tags=["Web Storefront"])


@router.get("/")
def home_page(request: Request, db: Session = Depends(get_db)):
    categories = product_service.list_categories(db, active_only=True)
    all_active = product_service.list_products(db, sort="popular", active_only=True)
    featured_products = all_active[:8]
    best_sellers = sorted(all_active, key=lambda x: x.sold_count, reverse=True)[:4]
    newest_products = product_service.list_products(db, sort="newest", active_only=True)[:4]
    hero_product = next((p for p in all_active if p.sku == "SHX-BSK-005"), all_active[0] if all_active else None)
    return render_page(
        request,
        "store/home.html",
        {
            "categories": categories,
            "featured_products": featured_products,
            "best_sellers": best_sellers,
            "newest_products": newest_products,
            "hero_product": hero_product,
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
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=9, ge=1, le=24),
    db: Session = Depends(get_db),
):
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


@router.get("/products/{product_id}")
def product_detail_page(request: Request, product_id: int, db: Session = Depends(get_db)):
    if product_id <= 0:
        add_flash(request, "Mã sản phẩm không hợp lệ.", "error")
        return RedirectResponse(url="/products", status_code=status.HTTP_303_SEE_OTHER)
    product = product_service.get_product(db, product_id)
    if not product:
        add_flash(request, "Không tìm thấy sản phẩm giày.", "error")
        return RedirectResponse(url="/products", status_code=status.HTTP_303_SEE_OTHER)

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
            "related_products": related,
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
    session_user: dict = Depends(require_customer_session),
    db: Session = Depends(get_db),
):
    cart = cart_service.get_or_create_user_cart(db, session_user["user_id"])
    summary = cart_service.compute_cart_summary(cart)
    if not summary["items"]:
        add_flash(request, "Giỏ hàng trống. Hãy chọn một đôi giày trước khi thanh toán.", "error")
        return RedirectResponse(url="/products", status_code=status.HTTP_303_SEE_OTHER)

    user_obj = db.get(User, session_user["user_id"])
    return render_page(
        request,
        "store/checkout.html",
        {
            "cart": summary,
            "user_profile": user_obj,
        },
        db=db,
    )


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
    session_user: dict = Depends(require_customer_session),
    db: Session = Depends(get_db),
):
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
        )
        add_flash(
            request,
            f"Đặt hàng thành công! Mã đơn #{order.order_id} đã được AI phân loại mức ưu tiên: {order.priority}.",
            "success",
        )
        return RedirectResponse(url=f"/my-orders/{order.order_id}", status_code=status.HTTP_303_SEE_OTHER)
    except ValueError as exc:
        db.rollback()
        add_flash(request, str(exc), "error")
        return RedirectResponse(url="/checkout", status_code=status.HTTP_303_SEE_OTHER)
    except SQLAlchemyError:
        db.rollback()
        logger.exception("Database error in checkout_submit for user #%s", session_user["user_id"])
        add_flash(
            request,
            "Hệ thống cơ sở dữ liệu đang gặp sự cố khi xử lý đặt hàng. Giỏ hàng của bạn vẫn được giữ nguyên, vui lòng thử lại sau.",
            "error",
        )
        return RedirectResponse(url="/checkout", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/my-orders")
def my_orders_page(
    request: Request,
    session_user: dict = Depends(require_customer_session),
    db: Session = Depends(get_db),
):
    orders = order_service.list_orders(db, user_id=session_user["user_id"])
    user_obj = db.get(User, session_user["user_id"])
    return render_page(
        request,
        "store/order_tracking.html",
        {"orders": orders, "selected_order": None, "user_profile": user_obj},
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
    order = order_service.get_order_by_id(db, order_id)
    if not order or (order.user_id != session_user["user_id"] and session_user.get("role") != "admin"):
        add_flash(request, "Không tìm thấy đơn hàng.", "error")
        return RedirectResponse(url="/my-orders", status_code=status.HTTP_303_SEE_OTHER)

    orders = order_service.list_orders(db, user_id=session_user["user_id"])
    user_obj = db.get(User, session_user["user_id"])
    return render_page(
        request,
        "store/order_tracking.html",
        {"orders": orders, "selected_order": order, "user_profile": user_obj},
        db=db,
    )
