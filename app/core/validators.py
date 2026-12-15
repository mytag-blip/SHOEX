"""Shared input validation for web forms (register, profile, checkout, admin product forms)."""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
# Vietnamese mobile/landline: 0xxxxxxxxx (10 digits) or +84xxxxxxxxx, spaces/dots/dashes allowed while typing
PHONE_RE = re.compile(r"^(?:0|\+84)\d{9,10}$")


def required_text(value: str | None, field: str, max_len: int, min_len: int = 1) -> str:
    text = " ".join((value or "").split())
    if len(text) < min_len:
        raise ValueError(f"{field} không được để trống." if min_len <= 1 else f"{field} phải có ít nhất {min_len} ký tự.")
    if len(text) > max_len:
        raise ValueError(f"{field} tối đa {max_len} ký tự.")
    return text


def optional_text(value: str | None, field: str, max_len: int) -> str | None:
    text = (value or "").strip()
    if len(text) > max_len:
        raise ValueError(f"{field} tối đa {max_len} ký tự.")
    return text or None


def email(value: str | None, required: bool = True) -> str | None:
    text = (value or "").strip().lower()
    if not text:
        if required:
            raise ValueError("Vui lòng nhập email.")
        return None
    if len(text) > 150 or not EMAIL_RE.match(text):
        raise ValueError("Email không hợp lệ (ví dụ đúng: ten@gmail.com).")
    return text


def phone(value: str | None, required: bool = True) -> str | None:
    text = re.sub(r"[\s.\-()]", "", value or "")
    if not text:
        if required:
            raise ValueError("Vui lòng nhập số điện thoại.")
        return None
    if not PHONE_RE.match(text):
        raise ValueError("Số điện thoại không hợp lệ (10 số, bắt đầu bằng 0, ví dụ 0912345678).")
    return text


COMMON_PASSWORDS = frozenset({
    "admin123", "customer123", "password1", "password123", "12345678a", "123456789a", "abc12345", "qwerty123",
    "matkhau123", "shoex123", "iloveyou1", "admin1234", "a12345678",
})


def password(value: str | None) -> str:
    text = value or ""
    if text.lower() in COMMON_PASSWORDS:
        raise ValueError("Mật khẩu này quá phổ biến, dễ bị đoán. Vui lòng chọn mật khẩu khác.")
    if len(text) < 8:
        raise ValueError("Mật khẩu phải có ít nhất 8 ký tự.")
    if len(text) > 128:
        raise ValueError("Mật khẩu tối đa 128 ký tự.")
    if not re.search(r"[A-Za-z]", text) or not re.search(r"\d", text):
        raise ValueError("Mật khẩu phải có cả chữ và số.")
    return text


def money(value: str | int | Decimal | None, field: str, allow_empty: bool = False) -> Decimal | None:
    text = str(value if value is not None else "").strip().replace(",", "").replace("₫", "")
    if not text:
        if allow_empty:
            return None
        raise ValueError(f"Vui lòng nhập {field}.")
    try:
        amount = Decimal(text)
    except InvalidOperation:
        raise ValueError(f"{field.capitalize()} phải là số (ví dụ 2500000).") from None
    if not amount.is_finite() or amount <= 0:
        raise ValueError(f"{field.capitalize()} phải lớn hơn 0.")
    if amount > Decimal("999999999"):
        raise ValueError(f"{field.capitalize()} quá lớn.")
    return amount.quantize(Decimal("0.01"))


def image_url(value: str | None) -> str | None:
    text = (value or "").strip()
    if not text:
        return None
    if not (text.startswith("https://") or text.startswith("http://") or text.startswith("/static/")):
        raise ValueError("URL ảnh phải bắt đầu bằng https://, http:// hoặc /static/.")
    if len(text) > 500:
        raise ValueError("URL ảnh tối đa 500 ký tự.")
    return text
