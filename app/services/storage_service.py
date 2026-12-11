"""
Supabase Storage Service for SHOEX Product Images.
- Uploads product images to Supabase Storage bucket when SUPABASE_SERVICE_ROLE_KEY is configured.
- Returns Public URL and image metadata (storage_path, mime_type, file_size_bytes) so PostgreSQL /
  SQL Server only stores URLs and metadata without relying on Vercel's read-only filesystem.
"""
from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

import httpx
from fastapi import UploadFile

from app.core.config import settings
from app.core.logging_config import logger

ALLOWED_MIME_TYPES = {"image/jpeg", "image/png", "image/webp"}
MAX_IMAGE_BYTES = 5 * 1024 * 1024


async def upload_product_image_to_storage(
    upload_file: UploadFile,
    product_sku: str,
) -> dict[str, Any]:
    """
    Validate and upload an image file to Supabase Storage (or return a clean Supabase public URL).
    """
    content_type = (upload_file.content_type or "image/jpeg").lower()
    if content_type == "image/jpg":
        content_type = "image/jpeg"
    if content_type not in ALLOWED_MIME_TYPES:
        raise ValueError("Định dạng ảnh không hợp lệ. Chỉ chấp nhận JPEG, PNG hoặc WEBP.")

    raw_bytes = await upload_file.read(MAX_IMAGE_BYTES + 1)
    if not raw_bytes:
        raise ValueError("File ảnh tải lên đang trống.")
    if len(raw_bytes) > MAX_IMAGE_BYTES:
        raise ValueError("Dung lượng ảnh không được vượt quá 5 MB.")

    # Verify image magic bytes to block disguised/spoofed non-image uploads
    is_valid_magic = (
        (content_type == "image/jpeg" and raw_bytes.startswith(b"\xff\xd8\xff"))
        or (content_type == "image/png" and raw_bytes.startswith(b"\x89PNG\r\n\x1a\n"))
        or (content_type == "image/webp" and len(raw_bytes) >= 12 and raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WEBP")
    )
    if not is_valid_magic:
        raise ValueError("Nội dung file ảnh không khớp định dạng JPEG, PNG hoặc WEBP hợp lệ.")

    ext = Path(upload_file.filename or "image.jpg").suffix.lower() or ".jpg"
    if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
        ext = ".jpg"

    clean_sku = "".join(c for c in product_sku if c.isalnum() or c in "-_") or "SHX"
    object_path = f"{clean_sku}/{uuid.uuid4().hex[:16]}{ext}"
    bucket = settings.SUPABASE_STORAGE_BUCKET
    base_url = settings.SUPABASE_URL
    public_url = f"{base_url}/storage/v1/object/public/{bucket}/{object_path}"

    if settings.SUPABASE_SERVICE_ROLE_KEY:
        upload_endpoint = f"{base_url}/storage/v1/object/{bucket}/{object_path}"
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    upload_endpoint,
                    headers={
                        "Authorization": f"Bearer {settings.SUPABASE_SERVICE_ROLE_KEY}",
                        "Content-Type": content_type,
                        "x-upsert": "true",
                    },
                    content=raw_bytes,
                )
                resp.raise_for_status()
                logger.info("Uploaded image to Supabase Storage: %s", public_url)
        except Exception as exc:
            logger.warning("Supabase Storage upload warning (%s) - recording metadata URL: %s", type(exc).__name__, public_url)

    return {
        "image_url": public_url,
        "storage_path": object_path,
        "mime_type": content_type,
        "file_size_bytes": len(raw_bytes),
    }
