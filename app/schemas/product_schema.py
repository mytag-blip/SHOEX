"""Pydantic v2 Schemas for Categories, Products, ProductImages, and ProductVariants."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class CategoryCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    slug: str = Field(..., min_length=1, max_length=120)
    description: str | None = None
    is_active: bool = True


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    slug: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = None
    is_active: bool | None = None


class CategoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    category_id: int
    name: str
    slug: str
    description: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class VariantCreate(BaseModel):
    variant_sku: str | None = Field(default=None, max_length=60)
    shoe_size: str = Field(..., min_length=1, max_length=20)
    color: str = Field(..., min_length=1, max_length=50)
    stock: int = Field(default=0, ge=0)
    price_override: Decimal | None = Field(default=None, gt=0)
    is_active: bool = True


class VariantResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    variant_id: int
    product_id: int
    variant_sku: str | None
    shoe_size: str
    color: str
    stock: int
    price_override: Decimal | None
    is_active: bool


class ProductImageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    image_id: int
    product_id: int
    image_url: str
    storage_path: str | None
    mime_type: str | None
    file_size_bytes: int | None
    is_primary: bool
    sort_order: int
    color: str | None = None


class ProductCreate(BaseModel):
    category_id: int
    sku: str = Field(..., min_length=1, max_length=50)
    name: str = Field(..., min_length=1, max_length=200)
    brand: str = Field(..., min_length=1, max_length=100)
    base_price: Decimal = Field(..., gt=0)
    original_price: Decimal | None = Field(default=None, gt=0)
    description: str = Field(..., min_length=3)
    primary_image_url: str | None = None
    is_active: bool = True


class ProductUpdate(BaseModel):
    category_id: int | None = None
    sku: str | None = Field(default=None, min_length=1, max_length=50)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    brand: str | None = Field(default=None, min_length=1, max_length=100)
    base_price: Decimal | None = Field(default=None, gt=0)
    original_price: Decimal | None = Field(default=None, gt=0)
    description: str | None = Field(default=None, min_length=3)
    is_active: bool | None = None


class ProductResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    product_id: int
    category_id: int
    sku: str
    name: str
    brand: str
    base_price: Decimal
    original_price: Decimal | None
    sold_count: int
    description: str
    is_active: bool
    created_at: datetime
    updated_at: datetime
    images: list[ProductImageResponse] = []
    variants: list[VariantResponse] = []
