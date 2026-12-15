"""
Security layer for SHOEX:
1. Strict separation between Programmatic REST API Key authentication (X-API-Key)
   and Web SSR Session authentication (Admin & Customer sessions).
2. CSRF token generation and verification for all state-changing Web SSR requests.
3. Password hashing and verification using PBKDF2-HMAC-SHA256.
4. Zero exposure of APP_API_KEY or OPENAI_API_KEY to client-side HTML/JS.
"""
from __future__ import annotations

import hashlib
import secrets
from typing import Any

from fastapi import Depends, HTTPException, Request, Security, status
from fastapi.security import APIKeyHeader

from sqlalchemy.orm import Session

from app.core import permissions
from app.core.config import settings
from app.core.database import get_db

api_key_header = APIKeyHeader(
    name="X-API-Key",
    auto_error=False,
    description="API Key bảo mật cho các REST API quản lý và chấm bài ASM (Header: X-API-Key)",
)


def hash_password(plain_password: str, salt: str | None = None, iterations: int = 260000) -> str:
    """Hash a password using PBKDF2-HMAC-SHA256 (compatible with seeded format)."""
    if not salt:
        salt = secrets.token_hex(8)
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        plain_password.encode("utf-8"),
        salt.encode("utf-8"),
        iterations,
    )
    return f"pbkdf2:sha256:{iterations}${salt}${dk.hex()}"


# Passwords published in this repository's README / sample data. They work in development, but a
# production login with one of them is refused (see auth router) until scripts/set_password.py is run.
PUBLIC_DEMO_PASSWORDS = frozenset({"admin123", "customer123"})


def is_public_demo_password(plain_password: str) -> bool:
    return any(secrets.compare_digest(plain_password or "", pw) for pw in PUBLIC_DEMO_PASSWORDS)


def verify_password(plain_password: str, stored_hash: str) -> bool:
    """Verify a plain password against a stored PBKDF2-HMAC-SHA256 hash (constant-time compare)."""
    if not plain_password or not stored_hash:
        return False

    parts = stored_hash.split("$")
    if len(parts) == 3 and parts[0].startswith("pbkdf2:sha256:"):
        try:
            iterations = int(parts[0].split(":")[-1])
        except ValueError:
            iterations = 260000
        salt = parts[1]
        recomputed = hash_password(plain_password, salt=salt, iterations=iterations)
        return secrets.compare_digest(recomputed, stored_hash)

    return False


def sanitize_redirect_url(target: str | None, fallback: str = "/") -> str:
    """Allow only safe relative internal paths (blocks open redirects like //evil.com or http://...)."""
    if not target:
        return fallback
    cleaned = target.strip()
    if cleaned.startswith("/") and not cleaned.startswith("//") and not cleaned.startswith("/\\"):
        return cleaned
    return fallback


def verify_api_key(api_key: str | None = Security(api_key_header)) -> str:
    """
    Strictly verify X-API-Key header for programmatic REST API endpoints (/api/v1/...).
    Never uses or accepts browser session cookies here.
    """
    if not api_key or not secrets.compare_digest(api_key.strip(), settings.APP_API_KEY):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Xác thực thất bại: Thiếu hoặc sai khóa X-API-Key trong HTTP Header.",
        )
    return api_key


def get_csrf_token(request: Request) -> str:
    """Return or generate a per-session CSRF token for HTML forms."""
    token = request.session.get("csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        request.session["csrf_token"] = token
    return token


async def verify_csrf_token(request: Request) -> None:
    """Verify CSRF token on state-changing Web SSR requests (POST/PUT/DELETE)."""
    if request.method in ("POST", "PUT", "DELETE", "PATCH"):
        expected = request.session.get("csrf_token")
        supplied = request.headers.get("X-CSRF-Token")
        if not supplied:
            form_data = await request.form()
            supplied = str(form_data.get("csrf_token", ""))
        if not expected or not supplied or not secrets.compare_digest(str(supplied), str(expected)):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Phiên biểu mẫu không hợp lệ hoặc thiếu CSRF Token. Vui lòng tải lại trang.",
            )


def get_current_session_user(request: Request) -> dict[str, Any] | None:
    """Retrieve currently logged-in user summary from signed session cookie."""
    user_id = request.session.get("user_id")
    if not user_id:
        return None
    return {
        "user_id": int(user_id),
        "full_name": request.session.get("full_name", ""),
        "email": request.session.get("email", ""),
        "role": request.session.get("role", "customer"),
    }


def require_customer_session(request: Request) -> dict[str, Any]:
    """Require an authenticated customer (or admin) session for Web SSR routes."""
    user = get_current_session_user(request)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_303_SEE_OTHER,
            headers={"Location": "/login?next=" + str(request.url.path)},
            detail="Vui lòng đăng nhập để tiếp tục.",
        )
    return user


def require_admin_session(request: Request, db: Session = Depends(get_db)) -> dict[str, Any]:
    """
    Require a staff session for Web SSR /admin/* routes and check the role may open this path.
    Role and active flag are read from the database on every request, so a demoted or locked
    account loses access immediately instead of at its next login.
    """
    from app.models.user import User

    user = get_current_session_user(request)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_303_SEE_OTHER,
            headers={"Location": "/login?next=" + str(request.url.path)},
            detail="Vui lòng đăng nhập tài khoản Quản trị viên.",
        )
    db_user = db.get(User, user["user_id"])
    if db_user is None or not db_user.is_active:
        request.session.clear()
        raise HTTPException(
            status_code=status.HTTP_303_SEE_OTHER,
            headers={"Location": "/login"},
            detail="Tài khoản đã bị khóa hoặc không còn tồn tại.",
        )
    if db_user.role != user.get("role"):
        request.session["role"] = db_user.role
        user["role"] = db_user.role
    if not permissions.can_access(db_user.role, request.url.path):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Truy cập bị từ chối: tài khoản "
                f"{permissions.ROLE_LABELS.get(db_user.role, db_user.role)} không có quyền mở mục này."
            ),
        )
    return user
