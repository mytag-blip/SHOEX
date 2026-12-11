"""
Main FastAPI Application Entrypoint for SHOEX – AI E-Commerce Shoe Store.
Serves both RESTful APIs (/api/v1/...) with Swagger UI (/docs) and
Server-Side Rendered Web UI (Storefront & Admin Portal).
"""
from __future__ import annotations

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app.core.config import APP_DIR, settings
from app.core.logging_config import logger
from app.routers.api import orders as api_orders, products as api_products
from app.routers.web import admin as web_admin, auth as web_auth, store as web_store

STATIC_DIR = APP_DIR / "static"
if not STATIC_DIR.exists():
    try:
        STATIC_DIR.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "Hệ thống Thương mại điện tử chuyên bán giày tích hợp AI phân loại độ ưu tiên đơn hàng "
        "(Scikit-learn .pkl) và tự động soạn thảo email phản hồi ưu tiên (OpenAI API + BackgroundTasks -> OrderLogs)."
    ),
    docs_url="/docs",
    redoc_url="/redoc",
)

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
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return response

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# Register REST API Routers (/api/v1/...)
app.include_router(api_orders.router)
app.include_router(api_products.router)

# Register Web SSR Routers
app.include_router(web_auth.router)
app.include_router(web_store.router)
app.include_router(web_admin.router)


@app.exception_handler(HTTPException)
async def custom_http_exception_handler(request: Request, exc: HTTPException):
    if exc.status_code == 303 and exc.headers and "Location" in exc.headers:
        return RedirectResponse(url=exc.headers["Location"], status_code=303)
    if request.url.path.startswith("/api/"):
        return JSONResponse(
            status_code=exc.status_code,
            content={"success": False, "detail": exc.detail},
        )
    from app.routers.web.helpers import render_page

    return render_page(
        request,
        "error.html",
        {"status_code": exc.status_code, "detail": exc.detail},
        status_code=exc.status_code,
    )


if settings.is_production and settings.insecure_default_secrets:
    logger.warning(
        "SECURITY WARNING: Production environment is using default/weak secrets (%s). "
        "Please configure strong values in Vercel Environment Variables.",
        ", ".join(settings.insecure_default_secrets),
    )

logger.info("Initialized FastAPI Application: %s v%s", settings.APP_NAME, settings.APP_VERSION)
