"""
Main FastAPI Application Entrypoint for SHOEX – AI E-Commerce Shoe Store.
Serves both RESTful APIs (/api/v1/...) with Swagger UI (/docs) and
Server-Side Rendered Web UI (Storefront & Admin Portal).
"""
from __future__ import annotations

from urllib.parse import urlparse

from fastapi import FastAPI, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.sessions import SessionMiddleware

from app.core.config import APP_DIR, settings
from app.core.logging_config import logger
from app.routers.api import orders as api_orders, products as api_products
from app.routers.web import admin as web_admin, auth as web_auth, chat as web_chat, payment as web_payment, store as web_store

STATIC_DIR = APP_DIR / "static"
if not STATIC_DIR.exists():
    try:
        STATIC_DIR.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass

if settings.is_production and settings.insecure_default_secrets:
    # The defaults are published in this repository: running with them would let anyone forge an admin
    # session cookie or call the admin API. Refuse to start instead of only logging a warning.
    raise RuntimeError(
        "Refusing to start in production with default/weak secrets: "
        + ", ".join(settings.insecure_default_secrets)
        + ". Set strong SECRET_KEY (>= 24 chars) and APP_API_KEY (>= 16 chars) environment variables."
    )

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "Hệ thống Thương mại điện tử chuyên bán giày tích hợp AI phân loại độ ưu tiên đơn hàng "
        "(Scikit-learn .pkl) và tự động soạn thảo email phản hồi ưu tiên (OpenAI API + BackgroundTasks -> OrderLogs)."
    ),
    docs_url="/docs" if settings.api_docs_enabled else None,
    redoc_url="/redoc" if settings.api_docs_enabled else None,
    openapi_url="/openapi.json" if settings.api_docs_enabled else None,
)

_vnpay_origin = "{0.scheme}://{0.netloc}".format(urlparse(settings.VNPAY_PAYMENT_URL)) if settings.VNPAY_PAYMENT_URL else ""
CONTENT_SECURITY_POLICY = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self' 'unsafe-inline'",
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
        "font-src 'self' https://fonts.gstatic.com data:",
        "img-src 'self' data: blob: https:",
        "connect-src 'self'",
        f"form-action 'self' {_vnpay_origin}".strip(),
        "frame-ancestors 'none'",
        "base-uri 'self'",
        "object-src 'none'",
    ]
)

# Admin audit trail: added before SessionMiddleware so it runs inside it and can read the session
from app.services.audit_service import AuditMiddleware  # noqa: E402

app.add_middleware(AuditMiddleware)

# Signed HttpOnly Session Cookie middleware for Web SSR authentication & CSRF
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.SECRET_KEY,
    session_cookie="shoex_session",
    max_age=86400 * 7,
    same_site="lax",
    https_only=settings.is_production,
)


@app.middleware("http")
async def api_rate_limit_middleware(request: Request, call_next):
    """Fixed-window limit per API key + client IP on /api/* (shared through Redis when REDIS_URL is set)."""
    if not request.url.path.startswith("/api/"):
        return await call_next(request)
    import hashlib

    from fastapi.responses import JSONResponse

    from app.core import cache

    raw_key = request.headers.get("x-api-key", "")
    ident = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()[:16] if raw_key else "anon"
    ip = request.client.host if request.client else "unknown"
    limit = max(1, settings.API_RATE_LIMIT_PER_MINUTE)
    allowed, remaining, reset = cache.hit(f"api:{ident}:{ip}", limit, 60)
    headers = {"X-RateLimit-Limit": str(limit), "X-RateLimit-Remaining": str(remaining), "X-RateLimit-Reset": str(reset)}
    if not allowed:
        headers["Retry-After"] = str(reset)
        return JSONResponse({"detail": f"Quá {limit} yêu cầu/phút. Vui lòng thử lại sau {reset} giây."},
                            status_code=429, headers=headers)
    response = await call_next(request)
    response.headers.update(headers)
    return response


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if not request.url.path.startswith(("/docs", "/redoc")):  # Swagger UI loads its assets from a CDN
        response.headers.setdefault("Content-Security-Policy", CONTENT_SECURITY_POLICY)
    if settings.is_production:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# Register REST API Routers (/api/v1/...)
app.include_router(api_orders.router)
app.include_router(api_products.router)

# Register Web SSR Routers
app.include_router(web_auth.router)
app.include_router(web_store.router)
app.include_router(web_payment.router)
app.include_router(web_chat.router)
app.include_router(web_admin.router)


@app.exception_handler(StarletteHTTPException)
async def custom_http_exception_handler(request: Request, exc: StarletteHTTPException):
    if exc.status_code == 303 and exc.headers and "Location" in exc.headers:
        return RedirectResponse(url=exc.headers["Location"], status_code=303)
    if request.url.path.startswith("/api/"):
        return JSONResponse(
            status_code=exc.status_code,
            content={"success": False, "detail": exc.detail},
        )
    from app.routers.web.helpers import render_page

    detail = exc.detail
    if exc.status_code == 404:
        detail = "Trang bạn tìm không tồn tại hoặc đã được chuyển đi."
    return render_page(
        request,
        "error.html",
        {"status_code": exc.status_code, "detail": detail},
        status_code=exc.status_code,
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """API keeps FastAPI's 422 JSON; web pages get a friendly page instead of raw JSON."""
    if request.url.path.startswith("/api/"):
        return await request_validation_exception_handler(request, exc)  # FastAPI's own JSON-safe 422
    from app.routers.web.helpers import render_page

    is_get = request.method == "GET"
    return render_page(
        request,
        "error.html",
        {
            "status_code": 404 if is_get else 400,
            "detail": "Đường dẫn không hợp lệ." if is_get else "Dữ liệu gửi lên không hợp lệ. Vui lòng kiểm tra và thử lại.",
        },
        status_code=404 if is_get else 400,
    )

logger.info("Initialized FastAPI Application: %s v%s", settings.APP_NAME, settings.APP_VERSION)
