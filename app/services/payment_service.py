"""
VNPay online payment for SHOEX (API version 2.1.0, HMAC-SHA512 signed query strings).

Modes
- "sandbox": VNPAY_TMN_CODE + VNPAY_HASH_SECRET are configured -> customers are redirected to the real
  VNPay sandbox (https://sandbox.vnpayment.vn). Test cards come from VNPay's sandbox documentation.
- "demo": no merchant credentials AND not production -> customers go to SHOEX's own, clearly labelled
  demo gateway (/payment/demo-gateway). It signs and verifies with a local secret using exactly the same
  code path, so the whole flow can be demonstrated. No money moves.
- "disabled": production without merchant credentials -> VNPay is hidden and rejected (otherwise anyone
  could "pay" through the demo gateway for free).

The return URL sent to the gateway is built from PUBLIC_BASE_URL (required in production). Without it,
only local development hosts are accepted, so a forged Host header cannot redirect paying customers.

Security rules applied in both modes
- Every return / IPN request is rejected unless its vnp_SecureHash verifies (constant-time compare).
- The amount coming back must equal the amount stored for that transaction.
- A transaction is settled once (idempotent): replays do not change a PAID transaction.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any
from urllib.parse import quote_plus, urlencode, urlparse

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging_config import logger
from app.models.order import Order
from app.models.payment import PaymentTransaction

VNP_VERSION = "2.1.0"
VN_TZ = timezone(timedelta(hours=7))
DEMO_TMN_CODE = "SHOEXDEMO"
# Local secret for the demo gateway only (never used with the real VNPay); derived from the app secret.
DEMO_HASH_SECRET = hashlib.sha256(f"shoex-demo-gateway::{settings.SECRET_KEY}".encode()).hexdigest()

RESPONSE_MESSAGES = {
    "00": "Giao dịch thành công",
    "07": "Trừ tiền thành công nhưng giao dịch bị nghi ngờ",
    "09": "Thẻ/Tài khoản chưa đăng ký Internet Banking",
    "10": "Xác thực thông tin thẻ/tài khoản không đúng quá 3 lần",
    "11": "Hết hạn chờ thanh toán",
    "12": "Thẻ/Tài khoản bị khóa",
    "13": "Nhập sai mật khẩu xác thực (OTP)",
    "24": "Khách hàng hủy giao dịch",
    "51": "Tài khoản không đủ số dư",
    "65": "Vượt quá hạn mức giao dịch trong ngày",
    "75": "Ngân hàng thanh toán đang bảo trì",
    "79": "Nhập sai mật khẩu thanh toán quá số lần quy định",
    "99": "Lỗi không xác định",
}


LOCAL_HOSTS = {"localhost", "127.0.0.1", "[::1]", "::1", "testserver"}


def mode() -> str:
    if settings.VNPAY_TMN_CODE and settings.VNPAY_HASH_SECRET:
        return "sandbox"
    return "disabled" if settings.is_production else "demo"


def is_available() -> bool:
    if mode() == "disabled":
        return False
    return bool(settings.PUBLIC_BASE_URL) or not settings.is_production


def _credentials() -> tuple[str, str]:
    if mode() == "sandbox":
        return settings.VNPAY_TMN_CODE, settings.VNPAY_HASH_SECRET
    if mode() == "demo":
        return DEMO_TMN_CODE, DEMO_HASH_SECRET
    return "", ""


def _hash_data(params: dict[str, str]) -> str:
    """VNPay 2.1.0: keys sorted ascending, values URL-encoded with '+' for spaces, joined by '&'."""
    return "&".join(f"{k}={quote_plus(str(v))}" for k, v in sorted(params.items()) if v not in (None, ""))


def sign(params: dict[str, str], secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), _hash_data(params).encode("utf-8"), hashlib.sha512).hexdigest()


def verify(params: dict[str, str]) -> bool:
    """True when vnp_SecureHash matches the other vnp_ parameters signed with our secret."""
    received = params.get("vnp_SecureHash", "")
    data = {k: v for k, v in params.items() if k.startswith("vnp_") and k not in ("vnp_SecureHash", "vnp_SecureHashType")}
    _tmn, secret = _credentials()
    if not secret:
        return False
    return bool(received) and hmac.compare_digest(sign(data, secret).lower(), received.lower())


def public_base_url(request_base_url: str) -> str:
    """Trusted origin for links sent to the gateway (never taken from an arbitrary Host header)."""
    if settings.PUBLIC_BASE_URL:
        return settings.PUBLIC_BASE_URL
    parsed = urlparse(request_base_url)
    host = (parsed.hostname or "").lower()
    if not settings.is_production and (host in LOCAL_HOSTS or host.endswith((".localhost", ".test"))):
        return request_base_url.rstrip("/")
    raise ValueError("Thanh toán online chưa được cấu hình địa chỉ website (PUBLIC_BASE_URL).")


_base_url = public_base_url


def create_payment(db: Session, order: Order, client_ip: str, request_base_url: str) -> str:
    """Create a PENDING transaction for the order and return the URL to redirect the customer to."""
    if not is_available():
        raise ValueError("Thanh toán online VNPay hiện chưa khả dụng. Vui lòng chọn COD hoặc chuyển khoản.")
    base = public_base_url(request_base_url)
    if order.payment_method != "VNPAY":
        raise ValueError("Đơn hàng này không chọn thanh toán VNPay.")
    if order.is_paid_online:
        raise ValueError("Đơn hàng đã được thanh toán.")
    if order.status not in ("Pending", "Confirmed"):
        raise ValueError("Đơn hàng không còn ở trạng thái chờ thanh toán.")
    amount = Decimal(order.total_amount).quantize(Decimal("1"))
    if amount <= 0:
        raise ValueError("Số tiền thanh toán không hợp lệ.")

    for old in order.payments:  # a new attempt supersedes unfinished ones
        if old.status == "PENDING":
            old.status = "CANCELLED"
    now = datetime.now(VN_TZ)
    txn_ref = f"{order.order_id}-{now.strftime('%H%M%S')}{secrets.token_hex(2)}"
    txn = PaymentTransaction(order_id=order.order_id, provider="VNPAY", mode=mode(), txn_ref=txn_ref,
                             amount=amount, status="PENDING")
    db.add(txn)
    db.commit()

    tmn_code, secret = _credentials()
    params = {
        "vnp_Version": VNP_VERSION,
        "vnp_Command": "pay",
        "vnp_TmnCode": tmn_code,
        "vnp_Amount": str(int(amount) * 100),
        "vnp_CurrCode": "VND",
        "vnp_TxnRef": txn_ref,
        "vnp_OrderInfo": f"Thanh toan don hang SHOEX #{order.order_id}",
        "vnp_OrderType": "other",
        "vnp_Locale": "vn",
        "vnp_ReturnUrl": f"{base}/payment/vnpay/return",
        "vnp_IpAddr": client_ip or "127.0.0.1",
        "vnp_CreateDate": now.strftime("%Y%m%d%H%M%S"),
        "vnp_ExpireDate": (now + timedelta(minutes=15)).strftime("%Y%m%d%H%M%S"),
    }
    query = urlencode(sorted(params.items())) + "&vnp_SecureHash=" + sign(params, secret)
    gateway = settings.VNPAY_PAYMENT_URL if mode() == "sandbox" else f"{base}/payment/demo-gateway"
    logger.info("Created VNPay %s payment %s for order #%s (%s VND)", mode(), txn_ref, order.order_id, amount)
    return f"{gateway}?{query}"


def expire_unpaid_orders(db: Session) -> int:
    """
    Cancel VNPay orders still unpaid after ONLINE_PAYMENT_TIMEOUT_MINUTES and put their pairs back in stock.
    Uses the database clock (created_at is stored by the database, UTC on SQLite / local on SQL Server).
    """
    from app.services.order_service import release_stock

    db_now = db.scalar(select(func.now()))
    if db_now is None:
        return 0
    if isinstance(db_now, str):
        db_now = datetime.fromisoformat(db_now)
    cutoff = db_now.replace(tzinfo=None) - timedelta(minutes=settings.ONLINE_PAYMENT_TIMEOUT_MINUTES)
    stale = db.scalars(
        select(Order).where(Order.payment_method == "VNPAY", Order.status == "Pending", Order.created_at < cutoff)
    ).all()
    expired = 0
    for order in stale:
        if order.is_paid_online:
            continue
        release_stock(db, order)
        order.status = "Cancelled"
        for p in order.payments:
            if p.status == "PENDING":
                p.status = "CANCELLED"
        expired += 1
    if expired:
        db.commit()
        logger.info("Expired %s unpaid VNPay orders (stock released)", expired)
    return expired


def settle(db: Session, params: dict[str, str]) -> tuple[str, PaymentTransaction | None, str]:
    """
    Apply a gateway response (return URL or IPN). Returns (rsp_code, transaction, message) using VNPay's
    IPN codes: 00 ok, 01 not found, 02 already confirmed, 04 invalid amount, 97 invalid signature.
    """
    if not verify(params):
        logger.warning("VNPay response with invalid signature for txn %s", params.get("vnp_TxnRef"))
        return "97", None, "Chữ ký không hợp lệ"
    txn = db.scalars(select(PaymentTransaction).where(PaymentTransaction.txn_ref == params.get("vnp_TxnRef", ""))).first()
    if not txn:
        return "01", None, "Không tìm thấy giao dịch"
    try:
        paid_amount = Decimal(params.get("vnp_Amount", "0")) / 100
    except Exception:
        paid_amount = Decimal("-1")
    if paid_amount != Decimal(txn.amount):
        return "04", txn, "Số tiền không khớp"
    if txn.status in ("PAID", "FAILED") and txn.response_code:
        return "02", txn, "Giao dịch đã được xác nhận trước đó"

    code = params.get("vnp_ResponseCode", "99")
    success = code == "00" and params.get("vnp_TransactionStatus", "00") == "00"
    txn.response_code = code
    txn.bank_code = params.get("vnp_BankCode") or None
    txn.provider_txn_no = params.get("vnp_TransactionNo") or None
    if success:
        txn.status = "PAID"
        txn.paid_at = datetime.now(VN_TZ).replace(tzinfo=None)
        order = db.get(Order, txn.order_id)
        if order and order.status == "Pending":
            order.status = "Confirmed"  # paid online -> confirmed automatically
        elif order and order.status == "Cancelled":
            logger.warning("Payment %s arrived for cancelled order #%s: refund needed", txn.txn_ref, order.order_id)
    else:
        txn.status = "CANCELLED" if code == "24" else "FAILED"
    db.commit()
    db.refresh(txn)
    logger.info("VNPay txn %s settled: %s (%s)", txn.txn_ref, txn.status, code)
    return "00", txn, RESPONSE_MESSAGES.get(code, "Lỗi không xác định")


def demo_gateway_response(params: dict[str, str], outcome: str, bank_code: str) -> dict[str, str]:
    """What the demo gateway sends back to the return URL (signed like VNPay would)."""
    code = {"success": "00", "cancel": "24", "insufficient": "51"}.get(outcome, "99")
    now = datetime.now(VN_TZ)
    response = {
        "vnp_TmnCode": params.get("vnp_TmnCode", DEMO_TMN_CODE),
        "vnp_Amount": params.get("vnp_Amount", "0"),
        "vnp_BankCode": bank_code if outcome == "success" else "",
        "vnp_BankTranNo": f"DEMO{now.strftime('%H%M%S')}" if outcome == "success" else "",
        "vnp_CardType": "ATM" if outcome == "success" else "",
        "vnp_OrderInfo": params.get("vnp_OrderInfo", ""),
        "vnp_PayDate": now.strftime("%Y%m%d%H%M%S"),
        "vnp_ResponseCode": code,
        "vnp_TransactionNo": f"{secrets.randbelow(90000000) + 10000000}" if outcome == "success" else "0",
        "vnp_TransactionStatus": "00" if outcome == "success" else "02",
        "vnp_TxnRef": params.get("vnp_TxnRef", ""),
    }
    response = {k: v for k, v in response.items() if v != ""}
    response["vnp_SecureHash"] = sign(response, DEMO_HASH_SECRET)
    return response


def describe(params: dict[str, str]) -> dict[str, Any]:
    """Human-readable details of a payment request (for the demo gateway page)."""
    try:
        amount = int(params.get("vnp_Amount", "0")) // 100
    except ValueError:
        amount = 0
    return {"amount": amount, "order_info": params.get("vnp_OrderInfo", ""), "txn_ref": params.get("vnp_TxnRef", ""),
            "expire": params.get("vnp_ExpireDate", "")}
