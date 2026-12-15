"""
Template rendering helper for SHOEX Server-Side Rendered pages.
Injects current user, flash messages, cart badge count, and CSRF token into Jinja2 context.
Never exposes APP_API_KEY or OPENAI_API_KEY to templates.
"""
from __future__ import annotations

from typing import Any

from fastapi import Request
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.core.config import APP_DIR
from app.core.security import get_csrf_token, get_current_session_user
from app.services.cart_service import get_or_create_user_cart

TEMPLATES_DIR = APP_DIR / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


def format_vnd(value: Any) -> str:
    try:
        amount = int(round(float(value or 0)))
        return f"{amount:,}₫".replace(",", ".")
    except (ValueError, TypeError):
        return "0₫"


templates.env.filters["vnd"] = format_vnd


STATIC_DIR = APP_DIR / "static"


def static_url(path: str) -> str:
    """'/static/<path>?v=<mtime>' so browsers fetch CSS/JS again whenever the file changes."""
    try:
        version = int((STATIC_DIR / path).stat().st_mtime)
    except OSError:
        return f"/static/{path}"
    return f"/static/{path}?v={version}"


templates.env.globals["static_url"] = static_url

from app.core import permissions as _permissions  # noqa: E402

templates.env.globals["can_access"] = _permissions.can_access
templates.env.globals["is_staff"] = _permissions.is_staff
templates.env.globals["role_labels"] = _permissions.ROLE_LABELS

from app.core.config import settings as _settings  # noqa: E402

templates.env.globals["api_docs_enabled"] = _settings.api_docs_enabled


def add_flash(request: Request, message: str, category: str = "success") -> None:
    flashes = list(request.session.get("_flashes", []))
    flashes.append({"message": message, "category": category})
    request.session["_flashes"] = flashes


def pop_flashes(request: Request) -> list[dict[str, str]]:
    flashes = list(request.session.pop("_flashes", []))
    return flashes


def render_page(
    request: Request,
    template_name: str,
    context: dict[str, Any] | None = None,
    db: Session | None = None,
    status_code: int = 200,
):
    user = get_current_session_user(request)
    cart_count = 0
    if user and db is not None:
        from app.models.user import User
        db_user = db.get(User, user["user_id"])
        if db_user:
            user["full_name"] = db_user.full_name
            request.session["full_name"] = db_user.full_name
        if user.get("role") == "customer":
            try:
                cart = get_or_create_user_cart(db, user["user_id"])
                cart_count = sum(item.quantity for item in cart.items)
            except Exception:
                cart_count = 0

    base_ctx: dict[str, Any] = {
        "request": request,
        "current_user": user,
        "csrf_token": get_csrf_token(request),
        "flashes": pop_flashes(request),
        "cart_count": cart_count,
    }
    if context:
        base_ctx.update(context)
    return templates.TemplateResponse(request, template_name, base_ctx, status_code=status_code)
