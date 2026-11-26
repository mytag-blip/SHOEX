"""
Web SSR Admin Portal Router for SHOEX:
- Dashboard statistics, CRUD Products (with Supabase Storage upload), CRUD Variants (Size/Color/Stock),
  CRUD Categories, Customer Management, Order Management + ASM Quick AI Order Creator,
  and OrderLogs viewer with Retry button.
- Protected strictly by Admin Session Cookie + CSRF Token (Zero APP_API_KEY in client HTML/JS).
"""
from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Query, Request, UploadFile, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_admin_session, verify_csrf_token
from app.routers.web_helpers import add_flash, render_page
from app.services import auth_service, dashboard_service, order_service, product_service, storage_service

router = APIRouter(prefix="/admin", tags=["Web Admin Portal"])

EVAL_REPORT_PATH = Path(__file__).resolve().parent.parent.parent / "ml_training" / "evaluation_report.json"


@router.get("")
def admin_dashboard(
    request: Request,
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    metrics = dashboard_service.get_dashboard_metrics(db)
    recent_orders = order_service.list_orders(db)[:6]
    recent_logs = order_service.list_order_logs(db)[:5]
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
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    orders = order_service.list_orders(db, priority=priority, status=status_filter)
    return render_page(
        request,
        "admin/orders.html",
        {
            "orders": orders,
            "filter_priority": priority or "",
            "filter_status": status_filter or "",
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
        amount_dec = Decimal(total_amount) if total_amount and total_amount.replace(".", "", 1).isdigit() else Decimal("0.00")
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
    except Exception as exc:
        add_flash(request, f"Lỗi khi tạo đơn hàng: {exc}", "error")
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
    try:
        updated = order_service.update_order(
            db=db,
            order_id=order_id,
            product_description=product_description if product_description.strip() else None,
            status=status_val,
            priority=priority,
            reclassify_priority=(reclassify == "1"),
            background_tasks=background_tasks,
        )
        add_flash(
            request,
            f"Đã cập nhật đơn hàng #{order_id} (Trạng thái: {updated.status}, Priority: {updated.priority}).",
            "success",
        )
    except Exception as exc:
        add_flash(request, f"Lỗi cập nhật đơn hàng: {exc}", "error")
    return RedirectResponse(url="/admin/orders", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/orders/{order_id}/delete", dependencies=[Depends(verify_csrf_token)])
def admin_delete_order(
    request: Request,
    order_id: int,
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    try:
        order_service.delete_order(db, order_id)
        add_flash(request, f"Đã xóa đơn hàng #{order_id}.", "success")
    except Exception as exc:
        add_flash(request, f"Không thể xóa đơn hàng: {exc}", "error")
    return RedirectResponse(url="/admin/orders", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/order-logs")
def admin_order_logs_page(
    request: Request,
    log_status: str | None = Query(default=None),
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    logs = order_service.list_order_logs(db, log_status=log_status)
    return render_page(
        request,
        "admin/order_logs.html",
        {"logs": logs, "filter_status": log_status or ""},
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
    try:
        order_service.retry_order_log(db, log_id=log_id, background_tasks=background_tasks)
        add_flash(request, f"Đã kích hoạt thử lại (Retry) soạn email AI cho OrderLog #{log_id}.", "success")
    except Exception as exc:
        add_flash(request, f"Lỗi khi thử lại OrderLog: {exc}", "error")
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
    except Exception as exc:
        db.rollback()
        add_flash(request, f"Không thể thêm sản phẩm: {exc}", "error")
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
    except Exception as exc:
        db.rollback()
        add_flash(request, f"Lỗi cập nhật biến thể: {exc}", "error")
    return RedirectResponse(url="/admin/products", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/products/{product_id}/delete", dependencies=[Depends(verify_csrf_token)])
def admin_delete_product(
    request: Request,
    product_id: int,
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    try:
        product_service.delete_product(db, product_id)
        add_flash(request, f"Đã xóa sản phẩm #{product_id}.", "success")
    except Exception as exc:
        db.rollback()
        add_flash(request, f"Không thể xóa sản phẩm: {exc}", "error")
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
    except Exception as exc:
        db.rollback()
        add_flash(request, f"Không thể thêm danh mục: {exc}", "error")
    return RedirectResponse(url="/admin/categories", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/categories/{category_id}/delete", dependencies=[Depends(verify_csrf_token)])
def admin_delete_category(
    request: Request,
    category_id: int,
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    try:
        product_service.delete_category(db, category_id)
        add_flash(request, f"Đã xóa danh mục #{category_id}.", "success")
    except Exception as exc:
        db.rollback()
        add_flash(request, str(exc), "error")
    return RedirectResponse(url="/admin/categories", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/customers")
def admin_customers_page(
    request: Request,
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    users = auth_service.list_all_users(db)
    return render_page(request, "admin/customers.html", {"users": users}, db=db)
