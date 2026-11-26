"""
REST API Router for Orders, OrderLogs, and ML Priority Classification (ASM Modules 1, 2, 3 & Y4).
Protected strictly by API Key Authentication (Header: X-API-Key).
"""
from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.ai.ml_classifier import get_priority_classifier
from app.core.database import get_db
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
def api_predict_priority(payload: PredictPriorityRequest):
    clf = get_priority_classifier()
    result = clf.predict(payload.product_description)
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
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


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
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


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
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
