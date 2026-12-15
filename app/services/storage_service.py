"""
Image storage for SHOEX (product colourway photos and customer review photos).

Every upload is:
1. checked for size (<= 5 MB) and decoded with Pillow; the real format must be JPEG, PNG or WEBP
   (the browser-declared type and file name are not trusted);
2. re-encoded: EXIF/GPS and other metadata removed, orientation applied, resized to <= MAX_SIDE px,
   decompression bombs rejected;
3. stored in Supabase Storage when SUPABASE_SERVICE_ROLE_KEY is configured (an upload failure is an error,
   not a silently broken URL), otherwise - in development only - under app/static/uploads/ so photos work
   locally. Production without a storage key refuses uploads (Vercel's filesystem is read-only).
"""
from __future__ import annotations

import io
import uuid
from pathlib import Path
from typing import Any

import httpx
from fastapi import UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.config import APP_DIR, settings
from app.core.logging_config import logger

ALLOWED_MIME_TYPES = {"image/jpeg", "image/png", "image/webp"}
MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_SIDE = 1600
MAX_PIXELS = 40_000_000
LOCAL_UPLOAD_DIR = APP_DIR / "static" / "uploads"
FORMATS = {"JPEG": ("image/jpeg", ".jpg"), "PNG": ("image/png", ".png"), "WEBP": ("image/webp", ".webp")}


def sanitize_image(raw_bytes: bytes) -> tuple[bytes, str, str]:
    """Decode, strip metadata and re-encode. Returns (bytes, mime_type, extension)."""
    if not raw_bytes:
        raise ValueError("File ảnh tải lên đang trống.")
    if len(raw_bytes) > MAX_IMAGE_BYTES:
        raise ValueError("Dung lượng ảnh không được vượt quá 5 MB.")
    try:
        with Image.open(io.BytesIO(raw_bytes)) as probe:
            fmt = probe.format
            if fmt not in FORMATS:
                raise ValueError("Định dạng ảnh không hợp lệ. Chỉ chấp nhận JPEG, PNG hoặc WEBP.")
            if probe.width * probe.height > MAX_PIXELS:
                raise ValueError("Ảnh có độ phân giải quá lớn.")
            probe.verify()
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img = ImageOps.exif_transpose(img)
            img.thumbnail((MAX_SIDE, MAX_SIDE))
            out = io.BytesIO()
            if fmt == "JPEG":
                img.convert("RGB").save(out, "JPEG", quality=85, optimize=True)
            elif fmt == "PNG":
                img.save(out, "PNG", optimize=True)
            else:
                img.save(out, "WEBP", quality=85)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ValueError("Nội dung file không phải ảnh JPEG, PNG hoặc WEBP hợp lệ.") from exc
    mime, ext = FORMATS[fmt]
    return out.getvalue(), mime, ext


def _safe_folder(folder: str) -> str:
    parts = ["".join(c for c in part if c.isalnum() or c in "-_") for part in folder.split("/")]
    return "/".join(p for p in parts if p) or "misc"


async def upload_image(upload_file: UploadFile, folder: str) -> dict[str, Any]:
    raw = await upload_file.read(MAX_IMAGE_BYTES + 1)
    data, mime, ext = sanitize_image(raw)
    object_path = f"{_safe_folder(folder)}/{uuid.uuid4().hex[:16]}{ext}"

    if settings.SUPABASE_SERVICE_ROLE_KEY:
        bucket, base_url = settings.SUPABASE_STORAGE_BUCKET, settings.SUPABASE_URL
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    f"{base_url}/storage/v1/object/{bucket}/{object_path}",
                    headers={"Authorization": f"Bearer {settings.SUPABASE_SERVICE_ROLE_KEY}",
                             "Content-Type": mime, "x-upsert": "false"},
                    content=data,
                )
                resp.raise_for_status()
        except Exception as exc:
            logger.warning("Supabase Storage upload failed (%s)", type(exc).__name__)
            raise ValueError("Không tải được ảnh lên kho lưu trữ. Vui lòng thử lại sau.") from exc
        url = f"{base_url}/storage/v1/object/public/{bucket}/{object_path}"
    elif not settings.is_production:
        target = LOCAL_UPLOAD_DIR / object_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        url = f"/static/uploads/{object_path}"
    else:
        raise ValueError("Website chưa cấu hình kho lưu ảnh (SUPABASE_SERVICE_ROLE_KEY), tạm thời chưa nhận ảnh.")

    return {"image_url": url, "storage_path": object_path, "mime_type": mime, "file_size_bytes": len(data)}


def delete_local_upload(url: str | None) -> None:
    """Remove a development upload (no-op for Supabase URLs or anything outside app/static/uploads)."""
    if not url or not url.startswith("/static/uploads/"):
        return
    path = (LOCAL_UPLOAD_DIR / url[len("/static/uploads/"):]).resolve()
    if LOCAL_UPLOAD_DIR.resolve() in path.parents and path.is_file():
        path.unlink()


async def upload_product_image_to_storage(upload_file: UploadFile, product_sku: str) -> dict[str, Any]:
    """Admin product / colourway photo upload."""
    return await upload_image(upload_file, f"products/{product_sku}")
