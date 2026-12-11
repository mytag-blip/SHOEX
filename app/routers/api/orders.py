"""
REST API Router for Orders, OrderLogs, and ML Priority Classification (ASM Modules 1, 2, 3 & Y4).
Protected strictly by API Key Authentication (Header: X-API-Key).
"""
from __future__ import annotations

import anyio
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Path, Query, Response, status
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
    summary="Danh sách đơn hàng (Hỗ trợ lọc theo priority, status và phân trang limit/offset)",
    dependencies=[Depends(verify_api_key)],
)
def api_list_orders(
    response: Response,
    priority: str | None = Query(default=None, description="High | Medium | Low"),
    status_filter: str | None = Query(default=None, alias="status", description="Pending | Confirmed | Shipping | Completed | Cancelled"),
    limit: int = Query(default=50, ge=1, le=200, description="Số bản ghi tối đa mỗi trang (1 - 200)"),
    offset: int = Query(default=0, ge=0, description="Vị trí bắt đầu phân trang (>= 0)"),
    db: Session = Depends(get_db),
):
    try:
        total_count = order_service.count_orders(db, priority=priority, status=status_filter)
        response.headers["X-Total-Count"] = str(total_count)
        return order_service.list_orders(
            db,
            priority=priority,
            status=status_filter,
            limit=limit,
            offset=offset,
        )
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database error in api_list_orders")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Hệ thống cơ sở dữ liệu đang gặp sự cố tạm thời. Vui lòng thử lại sau.",
        ) from exc


@router.get(
    "/orders/{order_id}",
    response_model=OrderResponse,
    summary="Xem chi tiết đơn hàng kèm OrderDetails và OrderLogs",
    dependencies=[Depends(verify_api_key)],
)
def api_get_order(
    order_id: int = Path(..., gt=0, description="Mã đơn hàng (số nguyên dương)"),
    db: Session = Depends(get_db),
):
    try:
        order = order_service.get_order_by_id(db, order_id)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database error in api_get_order for order #%s", order_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Hệ thống cơ sở dữ liệu đang gặp sự cố tạm thời. Vui lòng thử lại sau.",
        ) from exc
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
    payload: OrderUpdateASM,
    background_tasks: BackgroundTasks,
    order_id: int = Path(..., gt=0, description="Mã đơn hàng (số nguyên dương)"),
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
def api_delete_order(
    order_id: int = Path(..., gt=0, description="Mã đơn hàng (số nguyên dương)"),
    db: Session = Depends(get_db),
):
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
    try:
        return order_service.list_order_logs(db, log_status=log_status)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database error in api_list_order_logs")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Hệ thống cơ sở dữ liệu đang gặp sự cố tạm thời. Vui lòng thử lại sau.",
        ) from exc


@router.post(
    "/order-logs/{log_id}/retry",
    response_model=OrderLogResponse,
    summary="Thử lại (Retry) tác vụ BackgroundTasks soạn email OpenAI cho bản ghi OrderLog PENDING/FAILED",
    dependencies=[Depends(verify_api_key)],
)
def api_retry_order_log(
    background_tasks: BackgroundTasks,
    log_id: int = Path(..., gt=0, description="Mã bản ghi OrderLog (số nguyên dương)"),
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
