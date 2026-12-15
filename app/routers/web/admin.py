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
from fastapi.responses import RedirectResponse, Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai import cod_risk, forecast, sentiment
from app.ai.ml_classifier import get_priority_classifier
from app.core import cache, permissions
from app.core.config import BASE_DIR, settings
from app.core.database import get_db
from app.core.logging_config import logger
from app.core.security import require_admin_session, verify_csrf_token
from app.routers.web.helpers import add_flash, render_page
from app.schemas.order_schema import MAX_ORDER_AMOUNT
from app.services import (
    audit_service,
    auth_service,
    dashboard_service,
    email_service,
    export_service,
    ml_monitor_service,
    order_service,
    payment_service,
    product_service,
    promotion_service,
    review_service,
    roadmap_service,
    staff_service,
    storage_service,
)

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
    scope = cache.db_scope(db)
    metrics = cache.cached(f"dash:{scope}:metrics", 60, lambda: dashboard_service.get_dashboard_metrics(db))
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
            "charts": cache.cached(f"dash:{scope}:charts30", 60, lambda: dashboard_service.get_sales_charts(db)),
        },
        db=db,
    )


@router.get("/reports")
def admin_reports(
    request: Request,
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    return render_page(
        request,
        "admin/report.html",
        {
            "report": export_service.summary_report(db),
            "kinds": export_service.EXPORT_KINDS,
            "low_stock_limit": export_service.LOW_STOCK,
        },
        db=db,
    )


@router.get("/export/{kind}")
def admin_export(
    kind: str,
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    if kind not in export_service.EXPORT_KINDS:
        return Response("Loại báo cáo không hợp lệ.", status_code=status.HTTP_404_NOT_FOUND, media_type="text/plain; charset=utf-8")
    data = export_service.build_workbook(db, kind)
    logger.info("Admin export generated: %s (%d bytes)", kind, len(data))
    return Response(
        data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{export_service.export_filename(kind)}"'},
    )


@router.get("/coupons")
def admin_coupons(
    request: Request,
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    return render_page(
        request,
        "admin/coupons.html",
        {"coupons": promotion_service.list_coupons(db), "flash_sale": promotion_service.active_flash_sale(db)},
        db=db,
    )


@router.post("/coupons/create", dependencies=[Depends(verify_csrf_token)])
def admin_coupon_create(
    request: Request,
    code: str = Form(...),
    description: str = Form(default=""),
    discount_type: str = Form(default="percent"),
    discount_value: str = Form(...),
    max_discount: str = Form(default=""),
    min_order_amount: str = Form(default=""),
    starts_at: str = Form(default=""),
    ends_at: str = Form(default=""),
    usage_limit: str = Form(default=""),
    per_user_limit: str = Form(default="1"),
    is_flash_sale: str = Form(default=""),
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    try:
        coupon = promotion_service.create_coupon(
            db, code=code, description=description, discount_type=discount_type, discount_value=discount_value,
            max_discount=max_discount, min_order_amount=min_order_amount, starts_at=starts_at, ends_at=ends_at,
            usage_limit=usage_limit, per_user_limit=per_user_limit, is_flash_sale=is_flash_sale == "1",
        )
        add_flash(request, f"Đã tạo mã {coupon.code} ({coupon.label}).", "success")
    except ValueError as exc:
        db.rollback()
        add_flash(request, str(exc), "error")
    except IntegrityError:
        db.rollback()
        add_flash(request, "Mã giảm giá đã tồn tại hoặc dữ liệu không hợp lệ.", "error")
    return RedirectResponse(url="/admin/coupons", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/coupons/{coupon_id}/active", dependencies=[Depends(verify_csrf_token)])
def admin_coupon_active(
    request: Request,
    coupon_id: int,
    active: str = Form(...),
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    try:
        coupon = promotion_service.set_coupon_active(db, coupon_id, active == "1")
        add_flash(request, f"Mã {coupon.code} đã {'bật' if coupon.is_active else 'tắt'}.", "success")
    except ValueError as exc:
        add_flash(request, str(exc), "error")
    return RedirectResponse(url="/admin/coupons", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/staff")
def admin_staff(
    request: Request,
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    return render_page(
        request,
        "admin/staff.html",
        {
            "staff": staff_service.list_staff(db),
            "roles": permissions.ALL_ROLES,
            "staff_roles": [r for r in permissions.ALL_ROLES if r in permissions.STAFF_ROLES],
            "role_paths": permissions.ROLE_PATHS,
        },
        db=db,
    )


@router.post("/staff/create", dependencies=[Depends(verify_csrf_token)])
def admin_staff_create(
    request: Request,
    full_name: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    role: str = Form(...),
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    try:
        user = staff_service.create_staff(db, full_name=full_name, email=email, password=password, role=role)
        add_flash(request, f"Đã tạo tài khoản {permissions.ROLE_LABELS[user.role]}: {user.email}.", "success")
    except ValueError as exc:
        db.rollback()
        add_flash(request, str(exc), "error")
    except IntegrityError:
        db.rollback()
        add_flash(request, "Email đã tồn tại.", "error")
    return RedirectResponse(url="/admin/staff", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/staff/{user_id}/role", dependencies=[Depends(verify_csrf_token)])
def admin_staff_role(
    request: Request,
    user_id: int,
    role: str = Form(...),
    admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    try:
        user = staff_service.set_role(db, actor_id=admin["user_id"], user_id=user_id, role=role)
        add_flash(request, f"{user.email} giờ là {permissions.ROLE_LABELS[user.role]}.", "success")
    except ValueError as exc:
        db.rollback()
        add_flash(request, str(exc), "error")
    return RedirectResponse(url="/admin/staff", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/staff/{user_id}/active", dependencies=[Depends(verify_csrf_token)])
def admin_staff_active(
    request: Request,
    user_id: int,
    active: str = Form(...),
    admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    try:
        user = staff_service.set_active(db, actor_id=admin["user_id"], user_id=user_id, active=active == "1")
        add_flash(request, f"Tài khoản {user.email} đã {'mở khóa' if user.is_active else 'bị khóa'}.", "success")
    except ValueError as exc:
        db.rollback()
        add_flash(request, str(exc), "error")
    return RedirectResponse(url="/admin/staff", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/audit-log")
def admin_audit_log(
    request: Request,
    outcome: str = Query(default="", max_length=10),
    user: str = Query(default="", max_length=60),
    page: int = Query(default=1, ge=1, le=10000),
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    per_page = 50
    entries, total = audit_service.list_entries(db, outcome=outcome or None, user_query=user or None,
                                                limit=per_page, offset=(page - 1) * per_page)
    return render_page(
        request,
        "admin/audit_log.html",
        {
            "entries": entries, "total": total, "page": page, "pages": max(1, -(-total // per_page)),
            "outcome": outcome, "user_query": user, "counts": audit_service.outcome_counts(db),
        },
        db=db,
    )


@router.post("/email/test", dependencies=[Depends(verify_csrf_token)])
def admin_email_test(
    request: Request,
    admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    from app.models.user import User

    me = db.get(User, admin["user_id"])
    result = email_service.send_email(
        me.email if me else None,
        "SHOEX: thử gửi email",
        "Email thử từ trang quản trị SHOEX. Nếu bạn nhận được thư này, cấu hình SMTP đã hoạt động.",
    )
    if result["sent"]:
        add_flash(request, f"Đã gửi email thử tới {me.email}. Kiểm tra hộp thư (cả mục Spam).", "success")
    elif result["reason"] == "smtp-not-configured":
        add_flash(request, "Chưa cấu hình SMTP (SMTP_HOST, SMTP_USERNAME, SMTP_PASSWORD) nên chưa gửi được email thật.", "error")
    else:
        add_flash(request, f"Gửi email thất bại ({result['reason']}). Kiểm tra lại cấu hình SMTP.", "error")
    return RedirectResponse(url="/admin/order-logs", status_code=status.HTTP_303_SEE_OTHER)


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
    try:
        payment_service.expire_unpaid_orders(db)
    except Exception:
        db.rollback()
        logger.exception("Expiring unpaid VNPay orders failed")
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
    try:
        risk = cod_risk.score_orders(db, [o for o in orders if o.status in ("Pending", "Confirmed")])
    except Exception:  # risk badges are advisory, never block the orders page
        logger.exception("COD risk scoring failed on orders page")
        risk = {}
    return render_page(
        request,
        "admin/orders.html",
        {
            "orders": orders,
            "risk": risk,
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
        before = order_service.get_order_by_id(db, order_id)
        old_status = before.status if before else None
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
        if old_status and updated.status != old_status and updated.customer_email:
            background_tasks.add_task(email_service.send_status_update, email_service.order_snapshot(updated))
        if updated.status == "Cancelled" and updated.is_paid_online:
            add_flash(
                request,
                f"Đơn #{order_id} đã được thanh toán online — nhớ hoàn tiền cho khách qua VNPay.",
                "error",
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
            "smtp_enabled": settings.smtp_enabled,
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
    q: str = Query(default="", max_length=100),
    page: int = Query(default=1, ge=1, le=10000),
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    page_size = 12
    products = product_service.list_products(db, active_only=False)
    needle = q.strip().lower()
    if needle:
        products = [p for p in products if needle in f"{p.name} {p.sku} {p.brand}".lower()]
    total = len(products)
    total_pages = max(1, (total + page_size - 1) // page_size)
    current = min(page, total_pages)
    categories = product_service.list_categories(db, active_only=False)
    return render_page(
        request,
        "admin/products.html",
        {
            "products": products[(current - 1) * page_size: current * page_size],
            "categories": categories,
            "q": q,
            "product_pages": {"page": current, "total_pages": total_pages, "total": total},
        },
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
        if stock < 0:
            raise ValueError("Tồn kho ban đầu không được âm.")
        image_meta = None
        if image_file and image_file.filename:
            image_meta = await storage_service.upload_product_image_to_storage(image_file, sku)

        bp = base_price
        op = original_price if original_price.strip() else None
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
                stock=stock,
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


@router.post("/products/{product_id}/color-images", dependencies=[Depends(verify_csrf_token)])
async def admin_add_color_image(
    request: Request,
    product_id: int,
    color: str = Form(...),
    image_url: str = Form(default=""),
    image_file: UploadFile | None = File(default=None),
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    if product_id <= 0:
        add_flash(request, "Mã sản phẩm không hợp lệ.", "error")
        return RedirectResponse(url="/admin/products", status_code=status.HTTP_303_SEE_OTHER)
    try:
        product = product_service.get_product(db, product_id)
        if not product:
            raise ValueError("Không tìm thấy sản phẩm giày.")
        image_meta = None
        if image_file and image_file.filename:
            image_meta = await storage_service.upload_product_image_to_storage(image_file, product.sku)
        img = product_service.add_color_image(
            db=db,
            product_id=product_id,
            color=color,
            image_url=image_url,
            image_metadata=image_meta,
        )
        add_flash(request, f"Đã thêm ảnh cho phối màu {img.color} của {product.name}.", "success")
    except ValueError as exc:
        db.rollback()
        add_flash(request, f"Không thể thêm ảnh theo màu: {exc}", "error")
    except IntegrityError:
        db.rollback()
        add_flash(request, "Ảnh này đã tồn tại cho sản phẩm.", "error")
    except Exception:
        db.rollback()
        logger.exception("Unexpected error in admin_add_color_image for product #%s", product_id)
        add_flash(request, "Không thể thêm ảnh theo màu do lỗi hệ thống. Vui lòng thử lại.", "error")
    return RedirectResponse(url="/admin/products", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/products/{product_id}/color-images/{image_id}/delete", dependencies=[Depends(verify_csrf_token)])
def admin_delete_color_image(
    request: Request,
    product_id: int,
    image_id: int,
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    if product_id <= 0 or image_id <= 0:
        add_flash(request, "Mã ảnh không hợp lệ.", "error")
        return RedirectResponse(url="/admin/products", status_code=status.HTTP_303_SEE_OTHER)
    try:
        product_service.delete_color_image(db, product_id, image_id)
        add_flash(request, "Đã xóa ảnh theo màu.", "success")
    except ValueError as exc:
        db.rollback()
        add_flash(request, str(exc), "error")
    except Exception:
        db.rollback()
        logger.exception("Unexpected error deleting color image #%s", image_id)
        add_flash(request, "Không thể xóa ảnh do lỗi hệ thống. Vui lòng thử lại.", "error")
    return RedirectResponse(url="/admin/products", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/products/{product_id}/update", dependencies=[Depends(verify_csrf_token)])
def admin_update_product(
    request: Request,
    product_id: int,
    name: str = Form(default=""),
    brand: str = Form(default=""),
    base_price: str = Form(default=""),
    original_price: str = Form(default=""),
    description: str = Form(default=""),
    is_active: str = Form(default="1"),
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    if product_id <= 0:
        add_flash(request, "Mã sản phẩm không hợp lệ.", "error")
        return RedirectResponse(url="/admin/products", status_code=status.HTTP_303_SEE_OTHER)
    try:
        product = product_service.update_product(
            db=db,
            product_id=product_id,
            name=name,
            brand=brand,
            base_price=base_price,
            original_price=original_price if original_price.strip() else None,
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


@router.get("/ml")
def admin_ml_monitoring_page(
    request: Request,
    priority_text: str = Query(default=""),
    review_text: str = Query(default=""),
    product_id: int | None = Query(default=None, ge=1),
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    priority_text, review_text = priority_text[:1000], review_text[:250]  # same limits as real orders / reviews
    data = ml_monitor_service.get_monitoring_data(db, product_id=product_id)
    data.update(
        {
            "priority_text": priority_text,
            "review_text": review_text,
            "priority_result": ml_monitor_service.priority_playground(priority_text),
            "sentiment_result": ml_monitor_service.sentiment_playground(review_text),
        }
    )
    return render_page(request, "admin/ml.html", data, db=db)


@router.get("/inventory-forecast")
def admin_inventory_forecast_page(
    request: Request,
    show: str = Query(default="alerts"),
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    try:
        payment_service.expire_unpaid_orders(db)
    except Exception:
        db.rollback()
        logger.exception("Expiring unpaid VNPay orders failed")
    data = forecast.build_forecast(db)
    rows = data["alerts"] if show == "alerts" else [r for r in data["variants"] if r["level"] == 0] if show == "overstock" else data["variants"]
    return render_page(
        request,
        "admin/inventory_forecast.html",
        {"fc": data, "rows": rows[:150], "show": show},
        db=db,
    )


@router.get("/cod-risk")
def admin_cod_risk_page(
    request: Request,
    level: str = Query(default="flagged"),
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    from sqlalchemy import select as sa_select

    from app.models import Order

    active = db.scalars(
        sa_select(Order).where(Order.status.in_(["Pending", "Confirmed"]), Order.payment_method == "COD")
    ).all()
    scores = cod_risk.score_orders(db, active)
    ranked = sorted(active, key=lambda o: (-scores[o.order_id]["score"], -o.order_id))
    if level == "flagged":
        ranked = [o for o in ranked if scores[o.order_id]["level"] != "low"]
    elif level in {"high", "medium", "low"}:
        ranked = [o for o in ranked if scores[o.order_id]["level"] == level]
    state = cod_risk.get_state(db)
    counts = {lv: sum(1 for s in scores.values() if s["level"] == lv) for lv in ("high", "medium", "low")}
    value_at_risk = sum(o.total_amount for o in active if scores[o.order_id]["level"] != "low")
    return render_page(
        request,
        "admin/cod_risk.html",
        {
            "orders": ranked[:120],
            "scores": scores,
            "state": state,
            "counts": counts,
            "active_total": len(active),
            "value_at_risk": value_at_risk,
            "level": level,
            "thresholds": {"high": cod_risk.HIGH, "medium": cod_risk.MEDIUM, "ml_min_auc": cod_risk.ML_MIN_AUC},
        },
        db=db,
    )


@router.get("/roadmap")
def admin_roadmap_page(
    request: Request,
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    return render_page(
        request,
        "admin/roadmap.html",
        {
            "snapshot": roadmap_service.get_project_snapshot(db),
            "roadmap": roadmap_service.ROADMAP,
            "summary": roadmap_service.roadmap_summary(),
            "status_labels": roadmap_service.STATUS_LABELS,
            "effort_labels": roadmap_service.EFFORT_LABELS,
            "demo_script": roadmap_service.DEMO_SCRIPT,
            "future_ideas": roadmap_service.FUTURE_IDEAS,
        },
        db=db,
    )


@router.get("/reviews")
def admin_reviews_page(
    request: Request,
    visible: str = Query(default=""),
    sentiment_filter: str = Query(default="", alias="sentiment"),
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    visible_filter = {"1": True, "0": False}.get(visible)
    reviews = review_service.list_reviews(db, visible=visible_filter)
    sentiments = sentiment.annotate_reviews(reviews)
    summary = sentiment.summarize(reviews)
    if sentiment_filter in {"positive", "neutral", "negative"}:
        reviews = [r for r in reviews if sentiments.get(r.review_id, {}).get("label") == sentiment_filter]
    elif sentiment_filter == "mismatch":
        reviews = [r for r in reviews if sentiments.get(r.review_id, {}).get("mismatch")]
    return render_page(
        request,
        "admin/reviews.html",
        {
            "reviews": reviews,
            "stats": review_service.review_stats(db),
            "visible": visible,
            "sentiments": sentiments,
            "sentiment_summary": summary,
            "sentiment_filter": sentiment_filter,
        },
        db=db,
    )


@router.post("/reviews/{review_id}/visibility", dependencies=[Depends(verify_csrf_token)])
def admin_toggle_review(
    request: Request,
    review_id: int,
    visible: str = Form(...),
    _admin: dict = Depends(require_admin_session),
    db: Session = Depends(get_db),
):
    try:
        review = review_service.set_review_visibility(db, review_id, visible == "1")
        add_flash(
            request,
            f"Đã {'hiện' if review.is_visible else 'ẩn'} đánh giá #{review.review_id}.",
            "success",
        )
    except ValueError as exc:
        db.rollback()
        add_flash(request, str(exc), "error")
    return RedirectResponse(url="/admin/reviews", status_code=status.HTTP_303_SEE_OTHER)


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
