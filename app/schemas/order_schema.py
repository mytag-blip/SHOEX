"""Pydantic v2 Schemas for Orders, OrderDetails, OrderLogs, and ML Priority Prediction."""
from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

MAX_ORDER_AMOUNT = Decimal("9999999999.99")
EMAIL_REGEX = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$")


def _validate_non_blank_text(value: str | None, field_label: str, min_len: int) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_label} không được để trống hoặc chỉ chứa khoảng trắng.")
    if len(cleaned) < min_len:
        raise ValueError(f"{field_label} phải có ít nhất {min_len} ký tự hợp lệ.")
    return cleaned


def _validate_optional_email(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if len(cleaned) > 150 or ".." in cleaned or not EMAIL_REGEX.match(cleaned):
        raise ValueError("customer_email không đúng định dạng email hợp lệ.")
    return cleaned


class OrderCreateASM(BaseModel):
    """
    ASM Module 1 & 2 Direct Order Schema.
    Supports creating an order with just the core ASM fields (or optional e-commerce fields).
    If priority is not supplied (null), the ML .pkl model classifies it automatically.
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    customer_name: str = Field(..., min_length=1, max_length=150, description="Tên khách hàng đặt đơn")
    product_description: str = Field(
        ...,
        min_length=3,
        description="Mô tả sản phẩm và yêu cầu đơn hàng (được vector hóa để ML dự đoán priority)",
    )
    status: Literal["Pending", "Confirmed", "Shipping", "Completed", "Cancelled"] = Field(
        default="Pending",
        description="Trạng thái đơn hàng",
    )
    priority: Literal["High", "Medium", "Low"] | None = Field(
        default=None,
        description="Nếu bỏ trống (null), mô hình ML (.pkl) sẽ tự động phân loại High/Medium/Low",
    )
    customer_email: str | None = Field(default=None, max_length=150)
    customer_phone: str | None = Field(default=None, max_length=20)
    shipping_address: str | None = Field(default=None, max_length=500)
    payment_method: Literal["COD", "BANK_TRANSFER", "VNPAY"] = Field(default="COD")
    total_amount: Decimal = Field(
        default=Decimal("0.00"),
        ge=Decimal("0.00"),
        le=MAX_ORDER_AMOUNT,
        max_digits=12,
        decimal_places=2,
        description="Tổng tiền đơn hàng (0.00 đến 9999999999.99, khớp NUMERIC(12,2))",
    )

    @field_validator("customer_name", mode="before")
    @classmethod
    def check_customer_name(cls, v: object) -> object:
        if isinstance(v, str):
            return _validate_non_blank_text(v, "customer_name", 1)
        return v

    @field_validator("product_description", mode="before")
    @classmethod
    def check_product_description(cls, v: object) -> object:
        if isinstance(v, str):
            return _validate_non_blank_text(v, "product_description", 3)
        return v

    @field_validator("customer_email", mode="before")
    @classmethod
    def check_customer_email(cls, v: object) -> object:
        if isinstance(v, str):
            return _validate_optional_email(v)
        return v


class OrderUpdateASM(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    customer_name: str | None = Field(default=None, min_length=1, max_length=150)
    product_description: str | None = Field(default=None, min_length=3)
    status: Literal["Pending", "Confirmed", "Shipping", "Completed", "Cancelled"] | None = None
    priority: Literal["High", "Medium", "Low"] | None = None
    reclassify_priority: bool = Field(
        default=False,
        description="Nếu True, chạy lại mô hình ML .pkl trên product_description (mới hoặc hiện tại trong DB)",
    )

    @field_validator("customer_name", mode="before")
    @classmethod
    def check_customer_name(cls, v: object) -> object:
        if isinstance(v, str):
            return _validate_non_blank_text(v, "customer_name", 1)
        return v

    @field_validator("product_description", mode="before")
    @classmethod
    def check_product_description(cls, v: object) -> object:
        if isinstance(v, str):
            return _validate_non_blank_text(v, "product_description", 3)
        return v


class OrderDetailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    order_detail_id: int
    order_id: int
    variant_id: int | None
    product_name_snapshot: str
    shoe_size_snapshot: str
    color_snapshot: str
    unit_price: Decimal
    quantity: int
    line_total: Decimal


class OrderLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    log_id: int
    order_id: int
    priority_level: str
    log_status: str
    attempt_count: int
    email_source: str | None
    ai_model_used: str | None
    email_subject: str | None
    email_content: str | None
    error_message: str | None
    created_at: datetime
    updated_at: datetime


class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    # 5 Mandatory ASM Fields
    order_id: int
    customer_name: str
    product_description: str
    priority: str
    status: str

    # Extended E-Commerce Fields
    user_id: int | None = None
    customer_email: str | None = None
    customer_phone: str | None = None
    shipping_address: str | None = None
    payment_method: str = "COD"
    total_amount: Decimal = Decimal("0.00")
    created_at: datetime
    updated_at: datetime
    details: list[OrderDetailResponse] = []
    logs: list[OrderLogResponse] = []


class PredictPriorityRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    product_description: str = Field(..., min_length=2, description="Chuỗi mô tả đơn hàng cần phân loại")

    @field_validator("product_description", mode="before")
    @classmethod
    def check_product_description(cls, v: object) -> object:
        if isinstance(v, str):
            return _validate_non_blank_text(v, "product_description", 2)
        return v


class PredictPriorityResponse(BaseModel):
    product_description: str
    priority: str
    confidence: float
    probabilities: dict[str, float]
    model_name: str
    vectorizer_name: str
