"""
Web SSR Authentication Router for SHOEX (Login, Register, Logout).
Protected by CSRF token verification on POST forms.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core import login_guard
from app.core.database import get_db
from app.core.logging_config import logger
from app.core import permissions
from app.core.config import settings
from app.core.security import (
    get_current_session_user,
    is_public_demo_password,
    sanitize_redirect_url,
    verify_csrf_token,
)
from app.routers.web.helpers import add_flash, render_page
from app.services import auth_service

router = APIRouter(tags=["Web Authentication"])


def _already_logged_in(request: Request) -> RedirectResponse | None:
    user = get_current_session_user(request)
    if not user:
        return None
    return RedirectResponse(url="/admin" if user.get("role") == "admin" else "/my-orders",
                            status_code=status.HTTP_303_SEE_OTHER)


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.get("/login")
def login_page(request: Request, next: str = "/", db: Session = Depends(get_db)):
    redirect = _already_logged_in(request)
    if redirect:
        return redirect
    return render_page(request, "auth/login.html", {"next_url": next}, db=db)


@router.post("/login", dependencies=[Depends(verify_csrf_token)])
def login_submit(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    next_url: str = Form(default="/"),
    db: Session = Depends(get_db),
):
    ip = _client_ip(request)
    wait = login_guard.seconds_locked(ip, email)
    if wait:
        add_flash(request, f"Bạn đã nhập sai quá nhiều lần. Vui lòng thử lại sau {max(1, wait // 60)} phút.", "error")
        return render_page(
            request,
            "auth/login.html",
            {"next_url": next_url, "email": email},
            db=db,
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )
    user = auth_service.authenticate_user(db, email=email, password=password)
    if not user:
        login_guard.record_failure(ip, email)
        add_flash(request, "Email hoặc mật khẩu không chính xác.", "error")
        return render_page(
            request,
            "auth/login.html",
            {"next_url": next_url, "email": email},
            db=db,
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if settings.is_production and is_public_demo_password(password):
        # The demo passwords are public (README / sample SQL): never let them open a production account.
        logger.warning("Blocked production login with a public demo password for user #%s", user.user_id)
        add_flash(
            request,
            "Tài khoản này đang dùng mật khẩu mặc định công khai nên đã bị khóa đăng nhập. "
            "Quản trị viên cần đặt mật khẩu mới bằng scripts/set_password.py.",
            "error",
        )
        return render_page(
            request,
            "auth/login.html",
            {"next_url": next_url, "email": email},
            db=db,
            status_code=status.HTTP_403_FORBIDDEN,
        )
    login_guard.record_success(ip, email)
    csrf_token = request.session.get("csrf_token")
    request.session.clear()  # drop anything left from a previous user; keep the CSRF token of open forms
    if csrf_token:
        request.session["csrf_token"] = csrf_token
    request.session["user_id"] = user.user_id
    request.session["full_name"] = user.full_name
    request.session["email"] = user.email
    request.session["role"] = user.role

    add_flash(request, f"Xin chào {user.full_name}! Đăng nhập thành công.", "success")
    safe_next = sanitize_redirect_url(next_url, fallback="/")
    target = "/admin" if permissions.is_staff(user.role) and safe_next == "/" else safe_next
    return RedirectResponse(url=target, status_code=status.HTTP_303_SEE_OTHER)


@router.get("/register")
def register_page(request: Request, db: Session = Depends(get_db)):
    redirect = _already_logged_in(request)
    if redirect:
        return redirect
    return render_page(request, "auth/register.html", {}, db=db)


@router.post("/register", dependencies=[Depends(verify_csrf_token)])
def register_submit(
    request: Request,
    full_name: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    phone: str = Form(default=""),
    default_address: str = Form(default=""),
    db: Session = Depends(get_db),
):
    try:
        user = auth_service.register_customer(
            db=db,
            full_name=full_name,
            email=email,
            password=password,
            phone=phone,
            default_address=default_address,
        )
        request.session["user_id"] = user.user_id
        request.session["full_name"] = user.full_name
        request.session["email"] = user.email
        request.session["role"] = user.role
        add_flash(request, "Đăng ký tài khoản SHOEX thành công!", "success")
        return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
    except ValueError as exc:
        db.rollback()
        add_flash(request, str(exc), "error")
        return render_page(
            request,
            "auth/register.html",
            {"full_name": full_name, "email": email, "phone": phone, "default_address": default_address},
            db=db,
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    except IntegrityError:
        db.rollback()
        add_flash(request, "Email này đã được đăng ký. Vui lòng sử dụng email khác hoặc đăng nhập.", "error")
        return render_page(
            request,
            "auth/register.html",
            {"full_name": full_name, "email": email, "phone": phone, "default_address": default_address},
            db=db,
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    except SQLAlchemyError:
        db.rollback()
        logger.exception("Database error in register_submit")
        add_flash(request, "Hệ thống đang gặp sự cố khi tạo tài khoản. Vui lòng thử lại sau.", "error")
        return render_page(
            request,
            "auth/register.html",
            {"full_name": full_name, "email": email, "phone": phone, "default_address": default_address},
            db=db,
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )


@router.post("/logout", dependencies=[Depends(verify_csrf_token)])
def logout_submit(request: Request):
    request.session.clear()
    return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
