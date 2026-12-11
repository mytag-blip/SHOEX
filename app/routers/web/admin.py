"""
Web SSR Admin Portal Router for SHOEX:
- Dashboard statistics, CRUD Products (with Supabase Storage upload), CRUD Variants (Size/Color/Stock),
  CRUD Categories, Customer Management, Order Management + ASM Quick AI Order Creator,
  and OrderLogs viewer with Retry button.
- Protected strictly by Admin Session Cookie + CSRF Token (Zero APP_API_KEY in client HTML/JS).
"""
from __future__ import annotations

import json
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Query, Request, UploadFile, status
from fastapi.responses import RedirectResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai.ml_classifier import get_priority_classifier
from app.core.config import BASE_DIR
from app.core.database import get_db
from app.core.logging_config import logger
from app.core.security import require_admin_session, verify_csrf_token
from app.routers.web.helpers import add_flash, render_page
from app.schemas.order_schema import MAX_ORDER_AMOUNT
from app.services import auth_service, dashboard_service, order_service, product_service, storage_service

router = APIRouter(prefix="/admin", tags=["Web Admin Portal"])

EVAL_REPORT_PATH = BASE_DIR / "ml_training" / "evaluation_report.json"


def _parse_order_total_amount(raw_value: str) -> Decimal:
    """Strictly parse and validate total_amount for Admin order form (matches NUMERIC(12, 2))."""
    cleaned = (raw_value or "").strip()
    if not cleaned:
        return Decimal("0.00")
    try:
        amount = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError("Tổng tiền không hợp lệ. Vui lòng nhập số hợp lệ (VD: 5500000).") from exc

    if not amount.is_finite():
        raise ValueError("Tổng tiền không hợp lệ.")
    if amount < Decimal("0.00"):
        raise ValueError("Tổng tiền không được là số âm.")
    if amount > MAX_ORDER_AMOUNT:
        raise ValueError("Tổng tiền vượt quá giới hạn cho phép (tối đa 9.999.999.999,99 VNĐ).")
    exponent = amount.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -2:
        raise ValueError("Tổng tiền chỉ hỗ trợ tối đa 2 chữ số thập phân.")
    return amount


@router.get("")
def admin_dashboard(
    request: Request,
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    metrics = dashboard_service.get_dashboard_metrics(db)
    recent_orders = order_service.list_orders(db, limit=6)
    recent_logs = order_service.list_order_logs(db, limit=5)
    ml_report = {}
    if EVAL_REPORT_PATH.is_file():
        try:
            ml_report = json.loads(EVAL_REPORT_PATH.read_text(encoding="utf-8"))
        except Exception:
            ml_report = {}

    return render_page(
        request,
        "admin/dashboard.html",
        {
            "metrics": metrics,
            "recent_orders": recent_orders,
            "recent_logs": recent_logs,
            "ml_report": ml_report,
        },
        db=db,
    )


@router.get("/orders")
def admin_orders_page(
    request: Request,
    priority: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=10, le=200),
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    total_orders = order_service.count_orders(db, priority=priority, status=status_filter)
    total_pages = max(1, (total_orders + page_size - 1) // page_size)
    current_page = min(page, total_pages)
    offset = (current_page - 1) * page_size
    orders = order_service.list_orders(
        db,
        priority=priority,
        status=status_filter,
        limit=page_size,
        offset=offset,
    )
    clf = get_priority_classifier()
    return render_page(
        request,
        "admin/orders.html",
        {
            "orders": orders,
            "total_orders": total_orders,
            "pagination": {
                "page": current_page,
                "page_size": page_size,
                "total_pages": total_pages,
                "has_prev": current_page > 1,
                "has_next": current_page < total_pages,
            },
            "filter_priority": priority or "",
            "filter_status": status_filter or "",
            "ml_model_label": f"{clf.vectorizer_name} + {clf.model_name} (.pkl)",
        },
        db=db,
    )


@router.post("/orders/create", dependencies=[Depends(verify_csrf_token)])
def admin_create_asm_order(
    request: Request,
    background_tasks: BackgroundTasks,
    customer_name: str = Form(...),
    product_description: str = Form(...),
    status_val: str = Form(default="Pending", alias="status"),
    customer_email: str = Form(default=""),
    total_amount: str = Form(default="0"),
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    try:
        amount_dec = _parse_order_total_amount(total_amount)
        order = order_service.create_asm_order(
            db=db,
            customer_name=customer_name,
            product_description=product_description,
            background_tasks=background_tasks,
            status=status_val,
            customer_email=customer_email,
            total_amount=amount_dec,
        )
        msg = f"Đã tạo đơn hàng #{order.order_id} | AI phân loại Priority: {order.priority}"
        if order.priority == "High":
            msg += " (Đã kích hoạt BackgroundTasks gọi OpenAI soạn email vào OrderLogs)."
        add_flash(request, msg, "success")
    except ValueError as exc:
        db.rollback()
        add_flash(request, f"Dữ liệu đơn hàng không hợp lệ: {exc}", "error")
    except Exception:
        db.rollback()
        logger.exception("Unexpected error in admin_create_asm_order")
        add_flash(request, "Không thể tạo đơn hàng do lỗi hệ thống. Vui lòng kiểm tra lại dữ liệu và thử lại.", "error")
    return RedirectResponse(url="/admin/orders", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/orders/{order_id}/update", dependencies=[Depends(verify_csrf_token)])
def admin_update_order(
    request: Request,
    order_id: int,
    background_tasks: BackgroundTasks,
    status_val: str = Form(..., alias="status"),
    priority: str = Form(...),
    product_description: str = Form(default=""),
    reclassify: str = Form(default="0"),
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    if order_id <= 0:
        add_flash(request, "Mã đơn hàng không hợp lệ.", "error")
        return RedirectResponse(url="/admin/orders", status_code=status.HTTP_303_SEE_OTHER)
    try:
        is_reclassify = reclassify == "1"
        updated = order_service.update_order(
            db=db,
            order_id=order_id,
            product_description=product_description if product_description.strip() else None,
            status=status_val,
            priority=priority,
            reclassify_priority=is_reclassify,
            background_tasks=background_tasks,
        )
        if is_reclassify:
            add_flash(
                request,
                f"Đã phân loại lại bằng AI cho đơn hàng #{order_id} → Priority: {updated.priority} (Trạng thái: {updated.status}).",
                "success",
            )
        else:
            add_flash(
                request,
                f"Đã cập nhật đơn hàng #{order_id} (Trạng thái: {updated.status}, Priority: {updated.priority}).",
                "success",
            )
    except ValueError as exc:
        db.rollback()
        add_flash(request, f"Không thể cập nhật đơn hàng #{order_id}: {exc}", "error")
    except Exception:
        db.rollback()
        logger.exception("Unexpected error in admin_update_order for order #%s", order_id)
        add_flash(request, f"Không thể cập nhật đơn hàng #{order_id} do lỗi hệ thống. Vui lòng thử lại.", "error")
    return RedirectResponse(url="/admin/orders", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/orders/{order_id}/delete", dependencies=[Depends(verify_csrf_token)])
def admin_delete_order(
    request: Request,
    order_id: int,
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    if order_id <= 0:
        add_flash(request, "Mã đơn hàng không hợp lệ.", "error")
        return RedirectResponse(url="/admin/orders", status_code=status.HTTP_303_SEE_OTHER)
    try:
        order_service.delete_order(db, order_id)
        add_flash(request, f"Đã xóa đơn hàng #{order_id}.", "success")
    except ValueError as exc:
        db.rollback()
        add_flash(request, str(exc), "error")
    except Exception:
        db.rollback()
        logger.exception("Unexpected error in admin_delete_order for order #%s", order_id)
        add_flash(request, f"Không thể xóa đơn hàng #{order_id} do lỗi hệ thống.", "error")
    return RedirectResponse(url="/admin/orders", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/order-logs")
def admin_order_logs_page(
    request: Request,
    log_status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=10, le=100),
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    total_logs = order_service.count_order_logs(db, log_status=log_status)
    total_pages = max(1, (total_logs + page_size - 1) // page_size)
    current_page = min(page, total_pages)
    offset = (current_page - 1) * page_size
    logs = order_service.list_order_logs(
        db,
        log_status=log_status,
        limit=page_size,
        offset=offset,
    )
    return render_page(
        request,
        "admin/order_logs.html",
        {
            "logs": logs,
            "total_logs": total_logs,
            "pagination": {
                "page": current_page,
                "page_size": page_size,
                "total_pages": total_pages,
                "has_prev": current_page > 1,
                "has_next": current_page < total_pages,
            },
            "filter_status": log_status or "",
        },
        db=db,
    )


@router.post("/order-logs/{log_id}/retry", dependencies=[Depends(verify_csrf_token)])
def admin_retry_order_log(
    request: Request,
    log_id: int,
    background_tasks: BackgroundTasks,
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    if log_id <= 0:
        add_flash(request, "Mã bản ghi OrderLog không hợp lệ.", "error")
        return RedirectResponse(url="/admin/order-logs", status_code=status.HTTP_303_SEE_OTHER)
    try:
        order_service.retry_order_log(db, log_id=log_id, background_tasks=background_tasks)
        add_flash(request, f"Đã kích hoạt thử lại (Retry) soạn email AI cho OrderLog #{log_id}.", "success")
    except ValueError as exc:
        db.rollback()
        add_flash(request, f"Không thể thử lại OrderLog #{log_id}: {exc}", "error")
    except Exception:
        db.rollback()
        logger.exception("Unexpected error in admin_retry_order_log for log #%s", log_id)
        add_flash(request, f"Không thể thử lại OrderLog #{log_id} do lỗi hệ thống. Vui lòng thử lại sau.", "error")
    return RedirectResponse(url="/admin/order-logs", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/products")
def admin_products_page(
    request: Request,
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    products = product_service.list_products(db, active_only=False)
    categories = product_service.list_categories(db, active_only=False)
    return render_page(
        request,
        "admin/products.html",
        {"products": products, "categories": categories},
        db=db,
    )


@router.post("/products/create", dependencies=[Depends(verify_csrf_token)])
async def admin_create_product(
    request: Request,
    category_id: int = Form(...),
    sku: str = Form(...),
    name: str = Form(...),
    brand: str = Form(...),
    base_price: str = Form(...),
    original_price: str = Form(default=""),
    description: str = Form(...),
    primary_image_url: str = Form(default=""),
    image_file: UploadFile | None = File(default=None),
    shoe_size: str = Form(default="41"),
    color: str = Form(default="Đen Trắng"),
    stock: int = Form(default=15),
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    try:
        image_meta = None
        if image_file and image_file.filename:
            image_meta = await storage_service.upload_product_image_to_storage(image_file, sku)

        bp = Decimal(base_price)
        op = Decimal(original_price) if original_price.strip() else None
        product = product_service.create_product(
            db=db,
            category_id=category_id,
            sku=sku,
            name=name,
            brand=brand,
            base_price=bp,
            original_price=op,
            description=description,
            primary_image_url=primary_image_url,
            image_metadata=image_meta,
        )
        if shoe_size.strip() and color.strip():
            product_service.add_or_update_variant(
                db=db,
                product_id=product.product_id,
                shoe_size=shoe_size,
                color=color,
                stock=max(0, stock),
                variant_sku=f"{product.sku}-{shoe_size.strip()}",
            )
        add_flash(request, f"Đã thêm sản phẩm giày {product.name} ({product.sku}).", "success")
    except (ValueError, InvalidOperation) as exc:
        db.rollback()
        add_flash(request, f"Dữ liệu sản phẩm không hợp lệ: {exc}", "error")
    except IntegrityError:
        db.rollback()
        add_flash(request, "Không thể thêm sản phẩm: Mã SKU hoặc tên sản phẩm đã tồn tại hoặc danh mục không hợp lệ.", "error")
    except Exception:
        db.rollback()
        logger.exception("Unexpected error in admin_create_product")
        add_flash(request, "Không thể thêm sản phẩm do lỗi hệ thống. Vui lòng thử lại.", "error")
    return RedirectResponse(url="/admin/products", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/products/{product_id}/variants", dependencies=[Depends(verify_csrf_token)])
def admin_add_variant(
    request: Request,
    product_id: int,
    shoe_size: str = Form(...),
    color: str = Form(...),
    stock: int = Form(...),
    variant_sku: str = Form(default=""),
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    if product_id <= 0:
        add_flash(request, "Mã sản phẩm không hợp lệ.", "error")
        return RedirectResponse(url="/admin/products", status_code=status.HTTP_303_SEE_OTHER)
    try:
        v = product_service.add_or_update_variant(
            db=db,
            product_id=product_id,
            shoe_size=shoe_size,
            color=color,
            stock=stock,
            variant_sku=variant_sku or None,
        )
        add_flash(request, f"Đã cập nhật biến thể Size {v.shoe_size} - {v.color} (Tồn kho: {v.stock}).", "success")
    except ValueError as exc:
        db.rollback()
        add_flash(request, f"Dữ liệu biến thể không hợp lệ: {exc}", "error")
    except IntegrityError:
        db.rollback()
        add_flash(request, "Không thể cập nhật biến thể: Mã variant_sku hoặc phân loại bị trùng lặp.", "error")
    except Exception:
        db.rollback()
        logger.exception("Unexpected error in admin_add_variant for product #%s", product_id)
        add_flash(request, "Không thể cập nhật biến thể do lỗi hệ thống. Vui lòng thử lại.", "error")
    return RedirectResponse(url="/admin/products", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/products/{product_id}/update", dependencies=[Depends(verify_csrf_token)])
def admin_update_product(
    request: Request,
    product_id: int,
    name: str = Form(...),
    brand: str = Form(...),
    base_price: str = Form(...),
    original_price: str = Form(default=""),
    description: str = Form(...),
    is_active: str = Form(default="1"),
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    if product_id <= 0:
        add_flash(request, "Mã sản phẩm không hợp lệ.", "error")
        return RedirectResponse(url="/admin/products", status_code=status.HTTP_303_SEE_OTHER)
    try:
        bp = Decimal(base_price)
        op = Decimal(original_price) if original_price.strip() else None
        product = product_service.update_product(
            db=db,
            product_id=product_id,
            name=name,
            brand=brand,
            base_price=bp,
            original_price=op,
            description=description,
            is_active=(is_active == "1"),
        )
        add_flash(request, f"Đã cập nhật sản phẩm {product.name} ({product.sku}).", "success")
    except (ValueError, InvalidOperation) as exc:
        db.rollback()
        add_flash(request, f"Dữ liệu cập nhật sản phẩm không hợp lệ: {exc}", "error")
    except IntegrityError:
        db.rollback()
        add_flash(request, "Không thể cập nhật sản phẩm do trùng lặp dữ liệu hoặc ràng buộc danh mục.", "error")
    except Exception:
        db.rollback()
        logger.exception("Unexpected error in admin_update_product for product #%s", product_id)
        add_flash(request, "Không thể cập nhật sản phẩm do lỗi hệ thống. Vui lòng thử lại.", "error")
    return RedirectResponse(url="/admin/products", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/products/{product_id}/delete", dependencies=[Depends(verify_csrf_token)])
def admin_delete_product(
    request: Request,
    product_id: int,
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    if product_id <= 0:
        add_flash(request, "Mã sản phẩm không hợp lệ.", "error")
        return RedirectResponse(url="/admin/products", status_code=status.HTTP_303_SEE_OTHER)
    try:
        product_service.delete_product(db, product_id)
        add_flash(request, f"Đã xóa sản phẩm #{product_id}.", "success")
    except ValueError as exc:
        db.rollback()
        add_flash(request, str(exc), "error")
    except IntegrityError:
        db.rollback()
        add_flash(request, "Không thể xóa sản phẩm vì đang có dữ liệu đơn hàng hoặc giỏ hàng liên kết.", "error")
    except Exception:
        db.rollback()
        logger.exception("Unexpected error in admin_delete_product for product #%s", product_id)
        add_flash(request, "Không thể xóa sản phẩm do lỗi hệ thống.", "error")
    return RedirectResponse(url="/admin/products", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/categories")
def admin_categories_page(
    request: Request,
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    categories = product_service.list_categories(db, active_only=False)
    return render_page(request, "admin/categories.html", {"categories": categories}, db=db)


@router.post("/categories/create", dependencies=[Depends(verify_csrf_token)])
def admin_create_category(
    request: Request,
    name: str = Form(...),
    slug: str = Form(...),
    description: str = Form(default=""),
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    try:
        cat = product_service.create_category(db, name=name, slug=slug, description=description)
        add_flash(request, f"Đã thêm danh mục {cat.name}.", "success")
    except ValueError as exc:
        db.rollback()
        add_flash(request, f"Dữ liệu danh mục không hợp lệ: {exc}", "error")
    except IntegrityError:
        db.rollback()
        add_flash(request, "Không thể thêm danh mục: Tên danh mục hoặc slug đã tồn tại.", "error")
    except Exception:
        db.rollback()
        logger.exception("Unexpected error in admin_create_category")
        add_flash(request, "Không thể thêm danh mục do lỗi hệ thống.", "error")
    return RedirectResponse(url="/admin/categories", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/categories/{category_id}/delete", dependencies=[Depends(verify_csrf_token)])
def admin_delete_category(
    request: Request,
    category_id: int,
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    if category_id <= 0:
        add_flash(request, "Mã danh mục không hợp lệ.", "error")
        return RedirectResponse(url="/admin/categories", status_code=status.HTTP_303_SEE_OTHER)
    try:
        product_service.delete_category(db, category_id)
        add_flash(request, f"Đã xóa danh mục #{category_id}.", "success")
    except ValueError as exc:
        db.rollback()
        add_flash(request, str(exc), "error")
    except IntegrityError:
        db.rollback()
        add_flash(request, "Không thể xóa danh mục vì vẫn còn sản phẩm liên kết.", "error")
    except Exception:
        db.rollback()
        logger.exception("Unexpected error in admin_delete_category for category #%s", category_id)
        add_flash(request, "Không thể xóa danh mục do lỗi hệ thống.", "error")
    return RedirectResponse(url="/admin/categories", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/customers")
def admin_customers_page(
    request: Request,
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    users = auth_service.list_all_users(db)
    return render_page(request, "admin/customers.html", {"users": users}, db=db)
