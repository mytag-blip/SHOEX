"""
Outgoing e-mail over SMTP (STARTTLS on 587, or SSL on 465), plus the customer notifications.

- Not configured (no SMTP_HOST): messages are composed and logged, nothing is sent, nothing fails.
- Header values are stripped of CR/LF so a customer name or subject can never inject extra headers.
- send_email() never raises: order placement and status changes must not fail because of e-mail.
Notifications are built from plain values in the request thread and sent from BackgroundTasks.
"""
from __future__ import annotations

import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from typing import Any

from app.core.config import settings
from app.core.logging_config import logger

STATUS_VI = {
    "Pending": "Chờ xác nhận",
    "Confirmed": "Đã xác nhận",
    "Shipping": "Đang giao",
    "Completed": "Hoàn thành",
    "Cancelled": "Đã hủy",
}


def _clean_header(value: str, limit: int = 200) -> str:
    return " ".join((value or "").replace("\r", " ").replace("\n", " ").split())[:limit]


def _vnd(value: Any) -> str:
    try:
        return f"{int(round(float(value or 0))):,}₫".replace(",", ".")
    except (TypeError, ValueError):
        return "0₫"


def send_email(to: str | None, subject: str, text: str) -> dict[str, Any]:
    to = _clean_header(to or "", 150)
    if not to or "@" not in to:
        return {"sent": False, "reason": "no-recipient"}
    sender = settings.SMTP_FROM or settings.SMTP_USERNAME
    if not settings.smtp_enabled:
        logger.info("E-mail not sent (SMTP not configured): to=%s subject=%s", to, _clean_header(subject))
        return {"sent": False, "reason": "smtp-not-configured"}
    msg = EmailMessage()
    msg["Subject"] = _clean_header(subject)
    msg["From"] = formataddr(("SHOEX", _clean_header(sender, 150)))
    msg["To"] = to
    msg["Message-ID"] = make_msgid(domain="shoex.vn")
    msg.set_content(text or "", charset="utf-8")
    try:
        context = ssl.create_default_context()
        if settings.SMTP_USE_SSL:
            server = smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10, context=context)
        else:
            server = smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10)
        with server:
            if not settings.SMTP_USE_SSL:
                server.starttls(context=context)
            if settings.SMTP_USERNAME:
                server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
            server.send_message(msg)
        logger.info("E-mail sent to %s: %s", to, msg["Subject"])
        return {"sent": True, "reason": "sent"}
    except Exception as exc:  # network, auth, TLS... never break the caller
        logger.error("E-mail to %s failed (%s): %s", to, type(exc).__name__, exc)
        return {"sent": False, "reason": f"error: {type(exc).__name__}"}


def order_snapshot(order) -> dict[str, Any]:
    """Plain values of an order, safe to hand to a background task after the DB session closes."""
    return {
        "order_id": order.order_id,
        "email": order.customer_email,
        "name": order.customer_name,
        "status": order.status,
        "total": order.total_amount,
        "discount": getattr(order, "discount_amount", 0) or 0,
        "coupon": getattr(order, "coupon_code", None),
        "payment": order.payment_method,
        "address": order.shipping_address or "",
        "items": [
            f"- {d.product_name_snapshot} · size {d.shoe_size_snapshot} · {d.color_snapshot} x{d.quantity}: {_vnd(d.line_total or d.unit_price * d.quantity)}"
            for d in order.details
        ],
    }


def _link(order_id: int) -> str:
    base = settings.PUBLIC_BASE_URL or "http://127.0.0.1:8000"
    return f"{base}/my-orders/{order_id}"


def send_order_confirmation(snap: dict[str, Any]) -> dict[str, Any]:
    lines = [
        f"Chào {snap['name']},",
        "",
        f"SHOEX đã nhận đơn hàng #{snap['order_id']} của bạn:",
        *snap["items"],
    ]
    if snap.get("coupon"):
        lines.append(f"Mã giảm giá {snap['coupon']}: -{_vnd(snap['discount'])}")
    lines += [
        f"Tổng thanh toán: {_vnd(snap['total'])} ({snap['payment']})",
        f"Giao đến: {snap['address']}",
        "",
        f"Theo dõi đơn hàng: {_link(snap['order_id'])}",
        "",
        "Cảm ơn bạn đã mua sắm tại SHOEX!",
    ]
    return send_email(snap["email"], f"SHOEX xác nhận đơn hàng #{snap['order_id']}", "\n".join(lines))


def send_status_update(snap: dict[str, Any]) -> dict[str, Any]:
    label = STATUS_VI.get(snap["status"], snap["status"])
    text = "\n".join([
        f"Chào {snap['name']},",
        "",
        f"Đơn hàng #{snap['order_id']} của bạn vừa chuyển sang: {label}.",
        f"Tổng đơn: {_vnd(snap['total'])}",
        "",
        f"Xem chi tiết: {_link(snap['order_id'])}",
        "",
        "SHOEX",
    ])
    return send_email(snap["email"], f"Đơn hàng #{snap['order_id']}: {label}", text)
