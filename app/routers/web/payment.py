"""
Web routes for VNPay online payment (and the local demo gateway used when no VNPay credentials exist).
"""
from __future__ import annotations

from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.logging_config import logger
from app.core.security import require_customer_session, verify_csrf_token
from app.models.order import Order
from app.routers.web.helpers import add_flash, render_page
from app.services import payment_service

router = APIRouter(tags=["Web Payment"])

DEMO_BANKS = [("NCB", "Ngân hàng NCB (thẻ test)"), ("VCB", "Vietcombank"), ("TCB", "Techcombank"),
              ("MB", "MB Bank"), ("VNPAYQR", "Quét mã QR")]


def _vnp_params(request: Request) -> dict[str, str]:
    return {k: v for k, v in request.query_params.items() if k.startswith("vnp_")}


@router.post("/my-orders/{order_id}/pay", dependencies=[Depends(verify_csrf_token)])
def start_online_payment(
    request: Request,
    order_id: int,
    session_user: dict = Depends(require_customer_session),
    db: Session = Depends(get_db),
):
    order = db.get(Order, order_id) if order_id > 0 else None
    if not order or order.user_id != session_user["user_id"]:
        add_flash(request, "Không tìm thấy đơn hàng.", "error")
        return RedirectResponse(url="/my-orders", status_code=status.HTTP_303_SEE_OTHER)
    try:
        url = payment_service.create_payment(db, order, request.client.host if request.client else "",
                                             str(request.base_url))
    except ValueError as exc:
        db.rollback()
        add_flash(request, str(exc), "error")
        return RedirectResponse(url=f"/my-orders/{order_id}", status_code=status.HTTP_303_SEE_OTHER)
    return RedirectResponse(url=url, status_code=status.HTTP_303_SEE_OTHER)


@router.get("/payment/vnpay/return")
def vnpay_return(request: Request, db: Session = Depends(get_db)):
    rsp_code, txn, message = payment_service.settle(db, _vnp_params(request))
    if rsp_code == "97" or txn is None:
        add_flash(request, f"Không xác nhận được kết quả thanh toán: {message}.", "error")
        return RedirectResponse(url="/my-orders", status_code=status.HTTP_303_SEE_OTHER)
    order = db.get(Order, txn.order_id)
    if txn.status == "PAID" and order is not None and order.status == "Cancelled":
        add_flash(request, f"Đơn #{txn.order_id} đã hết hạn thanh toán và bị hủy trước khi tiền về. "
                           "SHOEX sẽ hoàn lại tiền cho bạn trong 1–3 ngày làm việc.", "error")
    elif txn.status == "PAID":
        add_flash(request, f"Thanh toán VNPay thành công cho đơn #{txn.order_id}. SHOEX đã xác nhận đơn hàng của bạn!",
                  "success")
    elif rsp_code == "04":
        add_flash(request, "Số tiền thanh toán không khớp với đơn hàng. Vui lòng liên hệ SHOEX.", "error")
    else:
        add_flash(request, f"Thanh toán chưa thành công ({message}). Bạn có thể thanh toán lại bất cứ lúc nào.", "error")
    return RedirectResponse(url=f"/my-orders/{txn.order_id}", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/payment/vnpay/ipn")
def vnpay_ipn(request: Request, db: Session = Depends(get_db)):
    """Server-to-server notification from VNPay (Instant Payment Notification)."""
    try:
        rsp_code, _txn, message = payment_service.settle(db, _vnp_params(request))
    except Exception:
        db.rollback()
        logger.exception("VNPay IPN processing failed")
        return JSONResponse({"RspCode": "99", "Message": "Unknown error"})
    english = {"00": "Confirm Success", "01": "Order not found", "02": "Order already confirmed",
               "04": "Invalid amount", "97": "Invalid signature"}
    return JSONResponse({"RspCode": rsp_code, "Message": english.get(rsp_code, message)})


@router.get("/payment/demo-gateway")
def demo_gateway(request: Request, db: Session = Depends(get_db)):
    if payment_service.mode() != "demo":
        return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
    params = _vnp_params(request)
    valid = payment_service.verify(params)
    return render_page(
        request,
        "store/payment_demo_gateway.html",
        {
            "valid": valid,
            "info": payment_service.describe(params),
            "params": params,
            "banks": DEMO_BANKS,
        },
        db=db,
    )


@router.get("/payment/demo-gateway/complete")
def demo_gateway_complete(
    request: Request,
    outcome: str = Query(default="cancel"),
    bank_code: str = Query(default="NCB"),
):
    if payment_service.mode() != "demo":
        return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
    params = _vnp_params(request)
    if not payment_service.verify(params):
        return RedirectResponse(url="/my-orders", status_code=status.HTTP_303_SEE_OTHER)
    response = payment_service.demo_gateway_response(params, outcome, bank_code)
    # always return to our own return URL (never to a host taken from the request)
    return RedirectResponse(url=f"/payment/vnpay/return?{urlencode(response)}", status_code=status.HTTP_303_SEE_OTHER)
