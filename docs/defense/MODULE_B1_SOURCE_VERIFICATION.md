# BÁO CÁO XÁC MINH MÃ NGUỒN GIAI ĐOẠN B1 – SHOEX

- **Chế độ thực hiện:** Chỉ đọc và trích xuất (không chỉnh sửa, không format lại code, không xóa file, không commit Git)
- **Thời điểm trích xuất:** `2026-12-09 13:25 (+07:00)`
- **Phạm vi kiểm tra:** Hai file trong phạm vi B1 ([orders.py](file:///E:/CNTT/SHOEX/app/routers/api/orders.py) và [store.py](file:///E:/CNTT/SHOEX/app/routers/web/store.py)) cùng trạng thái toàn dự án

---

## 1. Toàn bộ source code hiện tại

### 1.1. `app/routers/api/orders.py` (271 dòng)

```python
"""
REST API Router for Orders, OrderLogs, and ML Priority Classification (ASM Modules 1, 2, 3 & Y4).
Protected strictly by API Key Authentication (Header: X-API-Key).
"""
from __future__ import annotations

import anyio
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy.exc import DataError, IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.ai.ml_classifier import get_priority_classifier
from app.core.database import get_db
from app.core.logging_config import logger
from app.core.security import verify_api_key
from app.schemas.order_schema import (
    OrderCreateASM,
    OrderLogResponse,
    OrderResponse,
    OrderUpdateASM,
    PredictPriorityRequest,
    PredictPriorityResponse,
)
from app.services import order_service

router = APIRouter(prefix="/api/v1", tags=["ASM Orders & AI Priority API"])


@router.post(
    "/ai/predict-priority",
    response_model=PredictPriorityResponse,
    summary="Phân loại mức độ ưu tiên đơn hàng bằng mô hình ML (.pkl)",
    dependencies=[Depends(verify_api_key)],
)
async def api_predict_priority(payload: PredictPriorityRequest):
    clf = get_priority_classifier()
    result = await anyio.to_thread.run_sync(clf.predict, payload.product_description)
    return PredictPriorityResponse(
        product_description=payload.product_description,
        **result,
    )


@router.get(
    "/orders",
    response_model=list[OrderResponse],
    summary="Danh sách đơn hàng (Hỗ trợ lọc theo priority và status)",
    dependencies=[Depends(verify_api_key)],
)
def api_list_orders(
    priority: str | None = Query(default=None, description="High | Medium | Low"),
    status_filter: str | None = Query(default=None, alias="status", description="Pending | Confirmed | Shipping | Completed | Cancelled"),
    db: Session = Depends(get_db),
):
    return order_service.list_orders(db, priority=priority, status=status_filter)


@router.get(
    "/orders/{order_id}",
    response_model=OrderResponse,
    summary="Xem chi tiết đơn hàng kèm OrderDetails và OrderLogs",
    dependencies=[Depends(verify_api_key)],
)
def api_get_order(order_id: int, db: Session = Depends(get_db)):
    order = order_service.get_order_by_id(db, order_id)
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy đơn hàng.")
    return order


@router.post(
    "/orders",
    response_model=OrderResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Tạo đơn hàng mới (Tự động gọi ML .pkl phân loại priority & BackgroundTasks tạo OrderLogs khi High)",
    dependencies=[Depends(verify_api_key)],
)
def api_create_order(
    payload: OrderCreateASM,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    try:
        return order_service.create_asm_order(
            db=db,
            customer_name=payload.customer_name,
            product_description=payload.product_description,
            background_tasks=background_tasks,
            status=payload.status,
            priority_override=payload.priority,
            customer_email=payload.customer_email,
            customer_phone=payload.customer_phone,
            shipping_address=payload.shipping_address,
            payment_method=payload.payment_method,
            total_amount=payload.total_amount,
        )
    except HTTPException:
        raise
    except ValueError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except IntegrityError as exc:
        db.rollback()
        logger.warning("IntegrityError in api_create_order: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Dữ liệu đơn hàng vi phạm ràng buộc cơ sở dữ liệu.",
        ) from exc
    except DataError as exc:
        db.rollback()
        logger.warning("DataError in api_create_order: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Dữ liệu đơn hàng không hợp lệ hoặc vượt quá giới hạn cho phép.",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database error in api_create_order")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Hệ thống cơ sở dữ liệu đang gặp sự cố tạm thời. Vui lòng thử lại sau.",
        ) from exc


@router.put(
    "/orders/{order_id}",
    response_model=OrderResponse,
    summary="Cập nhật đơn hàng (Hỗ trợ phân loại lại priority bằng ML .pkl)",
    dependencies=[Depends(verify_api_key)],
)
def api_update_order(
    order_id: int,
    payload: OrderUpdateASM,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    try:
        return order_service.update_order(
            db=db,
            order_id=order_id,
            customer_name=payload.customer_name,
            product_description=payload.product_description,
            status=payload.status,
            priority=payload.priority,
            reclassify_priority=payload.reclassify_priority,
            background_tasks=background_tasks,
        )
    except HTTPException:
        raise
    except ValueError as exc:
        db.rollback()
        code = status.HTTP_404_NOT_FOUND if "Không tìm thấy" in str(exc) else status.HTTP_400_BAD_REQUEST
        raise HTTPException(status_code=code, detail=str(exc)) from exc
    except IntegrityError as exc:
        db.rollback()
        logger.warning("IntegrityError in api_update_order for order #%s: %s", order_id, exc)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Dữ liệu cập nhật đơn hàng vi phạm ràng buộc cơ sở dữ liệu.",
        ) from exc
    except DataError as exc:
        db.rollback()
        logger.warning("DataError in api_update_order for order #%s: %s", order_id, exc)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Dữ liệu cập nhật đơn hàng không hợp lệ hoặc vượt quá giới hạn cho phép.",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database error in api_update_order for order #%s", order_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Hệ thống cơ sở dữ liệu đang gặp sự cố tạm thời. Vui lòng thử lại sau.",
        ) from exc


@router.delete(
    "/orders/{order_id}",
    status_code=status.HTTP_200_OK,
    summary="Xóa đơn hàng",
    dependencies=[Depends(verify_api_key)],
)
def api_delete_order(order_id: int, db: Session = Depends(get_db)):
    try:
        order_service.delete_order(db, order_id)
        return {"success": True, "message": f"Đã xóa đơn hàng #{order_id}."}
    except HTTPException:
        raise
    except ValueError as exc:
        db.rollback()
        code = status.HTTP_404_NOT_FOUND if "Không tìm thấy" in str(exc) else status.HTTP_400_BAD_REQUEST
        raise HTTPException(status_code=code, detail=str(exc)) from exc
    except IntegrityError as exc:
        db.rollback()
        logger.warning("IntegrityError in api_delete_order for order #%s: %s", order_id, exc)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Không thể xóa đơn hàng do ràng buộc toàn vẹn dữ liệu.",
        ) from exc
    except DataError as exc:
        db.rollback()
        logger.warning("DataError in api_delete_order for order #%s: %s", order_id, exc)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Dữ liệu yêu cầu xóa đơn hàng không hợp lệ.",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database error in api_delete_order for order #%s", order_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Hệ thống cơ sở dữ liệu đang gặp sự cố tạm thời. Vui lòng thử lại sau.",
        ) from exc


@router.get(
    "/order-logs",
    response_model=list[OrderLogResponse],
    summary="Xem danh sách bảng OrderLogs (Email tự động do OpenAI / BackgroundTasks tạo)",
    dependencies=[Depends(verify_api_key)],
)
def api_list_order_logs(
    log_status: str | None = Query(default=None, description="PENDING | PROCESSING | COMPLETED | FAILED"),
    db: Session = Depends(get_db),
):
    return order_service.list_order_logs(db, log_status=log_status)


@router.post(
    "/order-logs/{log_id}/retry",
    response_model=OrderLogResponse,
    summary="Thử lại (Retry) tác vụ BackgroundTasks soạn email OpenAI cho bản ghi OrderLog PENDING/FAILED",
    dependencies=[Depends(verify_api_key)],
)
def api_retry_order_log(
    log_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    try:
        return order_service.retry_order_log(db, log_id=log_id, background_tasks=background_tasks)
    except HTTPException:
        raise
    except ValueError as exc:
        db.rollback()
        code = status.HTTP_404_NOT_FOUND if "Không tìm thấy" in str(exc) else status.HTTP_400_BAD_REQUEST
        raise HTTPException(status_code=code, detail=str(exc)) from exc
    except IntegrityError as exc:
        db.rollback()
        logger.warning("IntegrityError in api_retry_order_log for log #%s: %s", log_id, exc)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Không thể thử lại OrderLog do vi phạm ràng buộc cơ sở dữ liệu.",
        ) from exc
    except DataError as exc:
        db.rollback()
        logger.warning("DataError in api_retry_order_log for log #%s: %s", log_id, exc)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Dữ liệu yêu cầu thử lại OrderLog không hợp lệ.",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database error in api_retry_order_log for log #%s", log_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Hệ thống cơ sở dữ liệu đang gặp sự cố tạm thời. Vui lòng thử lại sau.",
        ) from exc
```

---

### 1.2. `app/routers/web/store.py` (358 dòng)

```python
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
        add_flash(request, str(exc), "error")
        referer = request.headers.get("referer") or ""
        parsed_ref = urlparse(referer)
        safe_path = sanitize_redirect_url(parsed_ref.path, fallback="/products") if (not parsed_ref.netloc or parsed_ref.netloc == request.url.netloc) else "/products"
        return RedirectResponse(url=safe_path, status_code=status.HTTP_303_SEE_OTHER)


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
        add_flash(request, str(exc), "error")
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
        add_flash(request, str(exc), "error")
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
        add_flash(request, str(exc), "error")
    return RedirectResponse(url="/my-orders", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/my-orders/{order_id}")
def my_order_detail_page(
    request: Request,
    order_id: int,
    session_user: dict = Depends(require_customer_session),
    db: Session = Depends(get_db),
):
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
```

---

## 2. Git Diff đầy đủ của hai file

### 2.1. Kết quả lệnh `git diff -- app/routers/api/orders.py app/routers/web/store.py`

```text
(output rỗng, GIT_DIFF_EXIT=0)
```

> **Giải thích:** Hai thư mục `app/routers/api/` và `app/routers/web/` đang ở trạng thái **untracked (`??`)** trong Git (do lần di chuyển từ `app/routers/api_orders.py` và `app/routers/web_store.py` trước đợt audit chưa được commit), nên `git diff` theo đường dẫn tracked không sinh ra diff.

### 2.2. Diff chính xác chỉ riêng những thay đổi thực hiện trong B1

#### A. `app/routers/api/orders.py` (B1-only: +108 / -9 dòng)

```diff
--- a/app/routers/api/orders.py (immediately before B1)
+++ b/app/routers/api/orders.py (after B1)
@@ -6,10 +6,12 @@
 
 import anyio
 from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
+from sqlalchemy.exc import DataError, IntegrityError, SQLAlchemyError
 from sqlalchemy.orm import Session
 
 from app.ai.ml_classifier import get_priority_classifier
 from app.core.database import get_db
+from app.core.logging_config import logger
 from app.core.security import verify_api_key
 from app.schemas.order_schema import (
     OrderCreateASM,
@@ -78,19 +80,49 @@
     background_tasks: BackgroundTasks,
     db: Session = Depends(get_db),
 ):
-    return order_service.create_asm_order(
-        db=db,
-        customer_name=payload.customer_name,
-        product_description=payload.product_description,
-        background_tasks=background_tasks,
-        status=payload.status,
-        priority_override=payload.priority,
-        customer_email=payload.customer_email,
-        customer_phone=payload.customer_phone,
-        shipping_address=payload.shipping_address,
-        payment_method=payload.payment_method,
-        total_amount=payload.total_amount,
-    )
+    try:
+        return order_service.create_asm_order(
+            db=db,
+            customer_name=payload.customer_name,
+            product_description=payload.product_description,
+            background_tasks=background_tasks,
+            status=payload.status,
+            priority_override=payload.priority,
+            customer_email=payload.customer_email,
+            customer_phone=payload.customer_phone,
+            shipping_address=payload.shipping_address,
+            payment_method=payload.payment_method,
+            total_amount=payload.total_amount,
+        )
+    except HTTPException:
+        raise
+    except ValueError as exc:
+        db.rollback()
+        raise HTTPException(
+            status_code=status.HTTP_400_BAD_REQUEST,
+            detail=str(exc),
+        ) from exc
+    except IntegrityError as exc:
+        db.rollback()
+        logger.warning("IntegrityError in api_create_order: %s", exc)
+        raise HTTPException(
+            status_code=status.HTTP_400_BAD_REQUEST,
+            detail="Dữ liệu đơn hàng vi phạm ràng buộc cơ sở dữ liệu.",
+        ) from exc
+    except DataError as exc:
+        db.rollback()
+        logger.warning("DataError in api_create_order: %s", exc)
+        raise HTTPException(
+            status_code=status.HTTP_400_BAD_REQUEST,
+            detail="Dữ liệu đơn hàng không hợp lệ hoặc vượt quá giới hạn cho phép.",
+        ) from exc
+    except SQLAlchemyError as exc:
+        db.rollback()
+        logger.exception("Database error in api_create_order")
+        raise HTTPException(
+            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
+            detail="Hệ thống cơ sở dữ liệu đang gặp sự cố tạm thời. Vui lòng thử lại sau.",
+        ) from exc
 
 
 @router.put(
@@ -116,8 +148,33 @@
             reclassify_priority=payload.reclassify_priority,
             background_tasks=background_tasks,
         )
+    except HTTPException:
+        raise
     except ValueError as exc:
-        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
+        db.rollback()
+        code = status.HTTP_404_NOT_FOUND if "Không tìm thấy" in str(exc) else status.HTTP_400_BAD_REQUEST
+        raise HTTPException(status_code=code, detail=str(exc)) from exc
+    except IntegrityError as exc:
+        db.rollback()
+        logger.warning("IntegrityError in api_update_order for order #%s: %s", order_id, exc)
+        raise HTTPException(
+            status_code=status.HTTP_400_BAD_REQUEST,
+            detail="Dữ liệu cập nhật đơn hàng vi phạm ràng buộc cơ sở dữ liệu.",
+        ) from exc
+    except DataError as exc:
+        db.rollback()
+        logger.warning("DataError in api_update_order for order #%s: %s", order_id, exc)
+        raise HTTPException(
+            status_code=status.HTTP_400_BAD_REQUEST,
+            detail="Dữ liệu cập nhật đơn hàng không hợp lệ hoặc vượt quá giới hạn cho phép.",
+        ) from exc
+    except SQLAlchemyError as exc:
+        db.rollback()
+        logger.exception("Database error in api_update_order for order #%s", order_id)
+        raise HTTPException(
+            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
+            detail="Hệ thống cơ sở dữ liệu đang gặp sự cố tạm thời. Vui lòng thử lại sau.",
+        ) from exc
 
 
 @router.delete(
@@ -130,8 +187,33 @@
     try:
         order_service.delete_order(db, order_id)
         return {"success": True, "message": f"Đã xóa đơn hàng #{order_id}."}
+    except HTTPException:
+        raise
     except ValueError as exc:
-        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
+        db.rollback()
+        code = status.HTTP_404_NOT_FOUND if "Không tìm thấy" in str(exc) else status.HTTP_400_BAD_REQUEST
+        raise HTTPException(status_code=code, detail=str(exc)) from exc
+    except IntegrityError as exc:
+        db.rollback()
+        logger.warning("IntegrityError in api_delete_order for order #%s: %s", order_id, exc)
+        raise HTTPException(
+            status_code=status.HTTP_400_BAD_REQUEST,
+            detail="Không thể xóa đơn hàng do ràng buộc toàn vẹn dữ liệu.",
+        ) from exc
+    except DataError as exc:
+        db.rollback()
+        logger.warning("DataError in api_delete_order for order #%s: %s", order_id, exc)
+        raise HTTPException(
+            status_code=status.HTTP_400_BAD_REQUEST,
+            detail="Dữ liệu yêu cầu xóa đơn hàng không hợp lệ.",
+        ) from exc
+    except SQLAlchemyError as exc:
+        db.rollback()
+        logger.exception("Database error in api_delete_order for order #%s", order_id)
+        raise HTTPException(
+            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
+            detail="Hệ thống cơ sở dữ liệu đang gặp sự cố tạm thời. Vui lòng thử lại sau.",
+        ) from exc
 
 
 @router.get(
@@ -160,5 +242,30 @@
 ):
     try:
         return order_service.retry_order_log(db, log_id=log_id, background_tasks=background_tasks)
+    except HTTPException:
+        raise
     except ValueError as exc:
-        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
+        db.rollback()
+        code = status.HTTP_404_NOT_FOUND if "Không tìm thấy" in str(exc) else status.HTTP_400_BAD_REQUEST
+        raise HTTPException(status_code=code, detail=str(exc)) from exc
+    except IntegrityError as exc:
+        db.rollback()
+        logger.warning("IntegrityError in api_retry_order_log for log #%s: %s", log_id, exc)
+        raise HTTPException(
+            status_code=status.HTTP_400_BAD_REQUEST,
+            detail="Không thể thử lại OrderLog do vi phạm ràng buộc cơ sở dữ liệu.",
+        ) from exc
+    except DataError as exc:
+        db.rollback()
+        logger.warning("DataError in api_retry_order_log for log #%s: %s", log_id, exc)
+        raise HTTPException(
+            status_code=status.HTTP_400_BAD_REQUEST,
+            detail="Dữ liệu yêu cầu thử lại OrderLog không hợp lệ.",
+        ) from exc
+    except SQLAlchemyError as exc:
+        db.rollback()
+        logger.exception("Database error in api_retry_order_log for log #%s", log_id)
+        raise HTTPException(
+            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
+            detail="Hệ thống cơ sở dữ liệu đang gặp sự cố tạm thời. Vui lòng thử lại sau.",
+        ) from exc
```

#### B. `app/routers/web/store.py` (B1-only: +13 / -1 dòng)

```diff
--- a/app/routers/web/store.py (immediately before B1)
+++ b/app/routers/web/store.py (after B1)
@@ -9,9 +9,11 @@
 from urllib.parse import urlparse
 from fastapi import APIRouter, BackgroundTasks, Depends, Form, Query, Request, status
 from fastapi.responses import RedirectResponse
+from sqlalchemy.exc import SQLAlchemyError
 from sqlalchemy.orm import Session
 
 from app.core.database import get_db
+from app.core.logging_config import logger
 from app.core.security import (
     get_current_session_user,
     require_customer_session,
@@ -282,8 +284,18 @@
         )
         return RedirectResponse(url=f"/my-orders/{order.order_id}", status_code=status.HTTP_303_SEE_OTHER)
     except ValueError as exc:
+        db.rollback()
         add_flash(request, str(exc), "error")
         return RedirectResponse(url="/checkout", status_code=status.HTTP_303_SEE_OTHER)
+    except SQLAlchemyError:
+        db.rollback()
+        logger.exception("Database error in checkout_submit for user #%s", session_user["user_id"])
+        add_flash(
+            request,
+            "Hệ thống cơ sở dữ liệu đang gặp sự cố khi xử lý đặt hàng. Giỏ hàng của bạn vẫn được giữ nguyên, vui lòng thử lại sau.",
+            "error",
+        )
+        return RedirectResponse(url="/checkout", status_code=status.HTTP_303_SEE_OTHER)
```

### 2.3. Đối chiếu `git diff --no-index` với bản sao lưu đầu phiên (`backup_before_fixes`)

Để đảm bảo minh bạch tuyệt đối, khi chạy `git diff --no-index` từ checkpoint `backup_before_fixes` đến hiện tại, ngoài các hunk B1 ở mục 2.2 chỉ có thêm các hunk **đã tồn tại từ trước B1** (đợt Audit Phase 9 ban đầu):
- Trong `orders.py`: bổ sung `import anyio` và chuyển `api_predict_priority` sang `async def` gọi `await anyio.to_thread.run_sync(...)` (không thay đổi trong B1).
- Trong `store.py`: bổ sung `urlparse` / `sanitize_redirect_url` ở `cart_add_submit` và route `POST /my-orders/profile` (`update_my_profile`) (không thay đổi trong B1).

---

## 3. Kết quả `git status --short`

```text
 D DEVELOPMENT_ROADMAP.md
 D PROJECT_STATUS.md
 M README.md
 D SHOEX_DATABASE_DESIGN.md
 D SHOEX_DATABASE_PLAN.md
 D SHOEX_DATABASE_REVIEW.md
 D SHOEX_DATABASE_SCHEMA.sql
 D SHOEX_DATABASE_SQLSERVER_DEV.sql
 D SHOEX_DATABASE_TEST.sql
 D SHOEX_DATABASE_TEST_REPORT.md
 D SHOEX_IMPLEMENTATION_ROADMAP.md
 D SHOEX_PROJECT_OVERVIEW.md
 D SHOEX_Presentation_Canva_Import.pptx
 D SHOEX_SAMPLE_DATA_SQLSERVER.sql
 D SHOEX_SYSTEM_ARCHITECTURE.md
 D SHOEX_UI_UX_REDESIGN_REPORT.md
 D TASK_TRACKER.md
 D TECHNICAL_DECISIONS.md
 D TEST_REPORT.md
 M app/ai/artifacts/priority_model.pkl
 M app/ai/artifacts/tfidf_vectorizer.pkl
 M app/ai/openai_mailer.py
 M app/core/config.py
 M app/core/database.py
 M app/core/security.py
 M app/main.py
 M app/routers/__init__.py
 D app/routers/api_orders.py
 D app/routers/api_products.py
 D app/routers/web_admin.py
 D app/routers/web_auth.py
 D app/routers/web_helpers.py
 D app/routers/web_store.py
 M app/schemas/order_schema.py
 M app/services/auth_service.py
 M app/services/order_service.py
 M app/services/product_service.py
 M app/static/css/admin.css
 M app/static/css/store.css
 M app/static/js/main.js
 M app/tasks/order_background.py
 M app/templates/admin/categories.html
 M app/templates/admin/dashboard.html
 M app/templates/admin/order_logs.html
 M app/templates/admin/orders.html
 M app/templates/admin/products.html
 M app/templates/layouts/base_store.html
 M app/templates/store/cart.html
 M app/templates/store/checkout.html
 M app/templates/store/order_tracking.html
 M app/templates/store/product_list.html
 M ml_training/dataset/shoe_orders_training.csv
 M ml_training/evaluation_report.json
 M ml_training/train_priority_model.py
 M requirements.txt
 M tests/test_integration.py
 M tests/test_ml_classifier.py
?? app/routers/api/
?? app/routers/web/
?? app/templates/error.html
?? database/
?? docs/
?? tests/test_unit_core.py
```

---

## 4. Xác nhận 4 tiêu chí kiểm tra B1

### 4.1. Có file nào ngoài phạm vi B1 bị thay đổi không?
- **KHÔNG.**
- **Bằng chứng hệ thống tệp (`LastWriteTime > 2026-12-09 13:00:00` trên `app/`, `api/`, `ml_training/`, `tests/`, `database/`):**
  ```text
  FullName                                                         LastWriteTime
  --------                                                         -------------
  E:\CNTT\SHOEX\app\routers\api\orders.py                          12/9/2026 1:04:01 PM
  E:\CNTT\SHOEX\app\routers\api\__pycache__\orders.cpython-314.pyc 12/9/2026 1:06:02 PM
  E:\CNTT\SHOEX\app\routers\web\store.py                           12/9/2026 1:04:01 PM
  E:\CNTT\SHOEX\app\routers\web\__pycache__\store.cpython-314.pyc  12/9/2026 1:06:02 PM
  ```
- Ngoài 2 file source trong phạm vi B1 (và 2 file bytecode `.pyc` phát sinh khi chạy `python -m compileall`), chỉ có file báo cáo trong `docs/defense/` được tạo theo yêu cầu. Các file còn lại xuất hiện trong `git status --short` đều là thay đổi đã có từ các giai đoạn trước B1 (trước `13:00:00`, ví dụ `app/services/order_service.py` ở mốc `12:52:36 PM` của Nhóm A).

### 4.2. Có API endpoint nào bị đổi URL hoặc response không?
- **KHÔNG.**
- Kiểm tra toàn bộ 8 endpoint trong `app/routers/api/orders.py` (prefix `/api/v1`):
  - `POST /api/v1/ai/predict-priority` → `PredictPriorityResponse` (không đổi)
  - `GET /api/v1/orders` → `list[OrderResponse]` (không đổi)
  - `GET /api/v1/orders/{order_id}` → `OrderResponse` (không đổi)
  - `POST /api/v1/orders` → `OrderResponse`, `status_code=201` (không đổi)
  - `PUT /api/v1/orders/{order_id}` → `OrderResponse`, `status_code=200` (không đổi)
  - `DELETE /api/v1/orders/{order_id}` → `{"success": True, "message": f"Đã xóa đơn hàng #{order_id}."}`, `status_code=200` (không đổi)
  - `GET /api/v1/order-logs` → `list[OrderLogResponse]` (không đổi)
  - `POST /api/v1/order-logs/{log_id}/retry` → `OrderLogResponse`, `status_code=200` (không đổi)
- Toàn bộ route trong `app/routers/web/store.py` (bao gồm `POST /checkout` trả `303 See Other` về `/my-orders/{order_id}` khi thành công và `/checkout` khi lỗi) giữ nguyên URL, HTTP method, tham số form và response.

### 4.3. Có thay đổi cấu trúc database không?
- **KHÔNG.**
- **Bằng chứng:** Toàn bộ thư mục `app/models/` (`order.py`: `11/26/2026 12:25:42 PM`, `order_log.py`: `11/26/2026 12:25:44 PM`) và `database/` hoàn toàn không bị chỉnh sửa trong B1. Không có thay đổi bảng, cột, khóa chính, khóa ngoại, index hay constraint nào.

### 4.4. Có thay đổi logic nghiệp vụ checkout không?
- **KHÔNG.**
- **Bằng chứng:**
  - Hàm nghiệp vụ `order_service.checkout_cart_to_order` trong `app/services/order_service.py` không bị chạm tới trong B1 (`LastWriteTime`: `12/9/2026 12:52:36 PM`).
  - Trong `checkout_submit` tại [store.py:L253-L296](file:///E:/CNTT/SHOEX/app/routers/web/store.py#L253-L296), toàn bộ luồng gọi `order_service.checkout_cart_to_order(...)`, thông báo flash thành công và redirect `303` tới `/my-orders/{order.order_id}` giữ nguyên từng ký tự; B1 chỉ bổ sung `db.rollback()` trong `except ValueError` và thêm khối `except SQLAlchemyError` để rollback an toàn, ghi `logger.exception`, giữ nguyên giỏ hàng và hiển thị flash message thân thiện khi phát sinh lỗi DB.
