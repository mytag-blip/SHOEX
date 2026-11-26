"""
REST API Router for Categories, Products, Variants, and System Health.
- Public GET endpoints for product catalog browsing.
- X-API-Key protected write endpoints (POST, PUT, DELETE).
"""
from __future__ import annotations

from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.ai.ml_classifier import get_priority_classifier
from app.core.config import settings
from app.core.database import get_db
from app.core.security import verify_api_key
from app.schemas.product_schema import (
    CategoryCreate,
    CategoryResponse,
    CategoryUpdate,
    ProductCreate,
    ProductResponse,
    ProductUpdate,
    VariantCreate,
    VariantResponse,
)
from app.services import product_service

router = APIRouter(prefix="/api/v1", tags=["SHOEX Catalog & Products API"])


@router.get("/health", summary="Kiểm tra trạng thái kết nối Database và Mô hình ML (.pkl)")
def api_health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        db_status = "connected"
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Không thể kết nối cơ sở dữ liệu: {exc}",
        ) from exc

    clf = get_priority_classifier()
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "database_dialect": "postgresql" if settings.is_postgres else "mssql",
        "database_status": db_status,
        "ml_model": clf.model_name,
        "ml_vectorizer": clf.vectorizer_name,
    }


@router.get("/categories", response_model=list[CategoryResponse], summary="Danh sách danh mục giày")
def api_list_categories(active_only: bool = False, db: Session = Depends(get_db)):
    return product_service.list_categories(db, active_only=active_only)


@router.post(
    "/categories",
    response_model=CategoryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Thêm danh mục giày mới (Yêu cầu X-API-Key)",
    dependencies=[Depends(verify_api_key)],
)
def api_create_category(payload: CategoryCreate, db: Session = Depends(get_db)):
    try:
        return product_service.create_category(
            db,
            name=payload.name,
            slug=payload.slug,
            description=payload.description,
            is_active=payload.is_active,
        )
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.put(
    "/categories/{category_id}",
    response_model=CategoryResponse,
    summary="Cập nhật danh mục giày (Yêu cầu X-API-Key)",
    dependencies=[Depends(verify_api_key)],
)
def api_update_category(category_id: int, payload: CategoryUpdate, db: Session = Depends(get_db)):
    try:
        return product_service.update_category(
            db,
            category_id=category_id,
            name=payload.name,
            slug=payload.slug,
            description=payload.description,
            is_active=payload.is_active,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.delete(
    "/categories/{category_id}",
    summary="Xóa danh mục giày (Yêu cầu X-API-Key)",
    dependencies=[Depends(verify_api_key)],
)
def api_delete_category(category_id: int, db: Session = Depends(get_db)):
    try:
        product_service.delete_category(db, category_id)
        return {"success": True, "message": f"Đã xóa danh mục #{category_id}."}
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/products", response_model=list[ProductResponse], summary="Danh sách & lọc sản phẩm giày")
def api_list_products(
    q: str | None = Query(default=None),
    category_id: int | None = Query(default=None),
    brand: str | None = Query(default=None),
    shoe_size: str | None = Query(default=None),
    min_price: Decimal | None = Query(default=None),
    max_price: Decimal | None = Query(default=None),
    sort: str = Query(default="popular"),
    active_only: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    return product_service.list_products(
        db=db,
        q=q,
        category_id=category_id,
        brand=brand,
        shoe_size=shoe_size,
        min_price=min_price,
        max_price=max_price,
        sort=sort,
        active_only=active_only,
    )


@router.get("/products/{product_id}", response_model=ProductResponse, summary="Chi tiết sản phẩm giày kèm ảnh & biến thể Size/Màu")
def api_get_product(product_id: int, db: Session = Depends(get_db)):
    product = product_service.get_product(db, product_id)
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy sản phẩm giày.")
    return product


@router.post(
    "/products",
    response_model=ProductResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Thêm sản phẩm giày mới (Yêu cầu X-API-Key)",
    dependencies=[Depends(verify_api_key)],
)
def api_create_product(payload: ProductCreate, db: Session = Depends(get_db)):
    try:
        return product_service.create_product(
            db=db,
            category_id=payload.category_id,
            sku=payload.sku,
            name=payload.name,
            brand=payload.brand,
            base_price=payload.base_price,
            original_price=payload.original_price,
            description=payload.description,
            primary_image_url=payload.primary_image_url,
            is_active=payload.is_active,
        )
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.put(
    "/products/{product_id}",
    response_model=ProductResponse,
    summary="Cập nhật sản phẩm giày (Yêu cầu X-API-Key)",
    dependencies=[Depends(verify_api_key)],
)
def api_update_product(product_id: int, payload: ProductUpdate, db: Session = Depends(get_db)):
    try:
        return product_service.update_product(
            db,
            product_id=product_id,
            **payload.model_dump(exclude_unset=True),
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.delete(
    "/products/{product_id}",
    summary="Xóa sản phẩm giày (Yêu cầu X-API-Key)",
    dependencies=[Depends(verify_api_key)],
)
def api_delete_product(product_id: int, db: Session = Depends(get_db)):
    try:
        product_service.delete_product(db, product_id)
        return {"success": True, "message": f"Đã xóa sản phẩm #{product_id}."}
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post(
    "/products/{product_id}/variants",
    response_model=VariantResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Thêm hoặc cập nhật tồn kho biến thể Size & Màu (Yêu cầu X-API-Key)",
    dependencies=[Depends(verify_api_key)],
)
def api_add_or_update_variant(product_id: int, payload: VariantCreate, db: Session = Depends(get_db)):
    try:
        return product_service.add_or_update_variant(
            db=db,
            product_id=product_id,
            shoe_size=payload.shoe_size,
            color=payload.color,
            stock=payload.stock,
            variant_sku=payload.variant_sku,
            price_override=payload.price_override,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
