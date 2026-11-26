"""
Web SSR Authentication Router for SHOEX (Login, Register, Logout).
Protected by CSRF token verification on POST forms.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import verify_csrf_token
from app.routers.web_helpers import add_flash, render_page
from app.services import auth_service

router = APIRouter(tags=["Web Authentication"])


@router.get("/login")
def login_page(request: Request, next: str = "/", db: Session = Depends(get_db)):
    return render_page(request, "auth/login.html", {"next_url": next}, db=db)


@router.post("/login", dependencies=[Depends(verify_csrf_token)])
def login_submit(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    next_url: str = Form(default="/"),
    db: Session = Depends(get_db),
):
    user = auth_service.authenticate_user(db, email=email, password=password)
    if not user:
        add_flash(request, "Email hoặc mật khẩu không chính xác.", "error")
        return render_page(
            request,
            "auth/login.html",
            {"next_url": next_url, "email": email},
            db=db,
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    request.session["user_id"] = user.user_id
    request.session["full_name"] = user.full_name
    request.session["email"] = user.email
    request.session["role"] = user.role

    add_flash(request, f"Xin chào {user.full_name}! Đăng nhập thành công.", "success")
    target = "/admin" if user.role == "admin" and next_url == "/" else (next_url or "/")
    if not target.startswith("/"):
        target = "/"
    return RedirectResponse(url=target, status_code=status.HTTP_303_SEE_OTHER)


@router.get("/register")
def register_page(request: Request, db: Session = Depends(get_db)):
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
        add_flash(request, str(exc), "error")
        return render_page(
            request,
            "auth/register.html",
            {"full_name": full_name, "email": email, "phone": phone, "default_address": default_address},
            db=db,
            status_code=status.HTTP_400_BAD_REQUEST,
        )


@router.post("/logout", dependencies=[Depends(verify_csrf_token)])
def logout_submit(request: Request):
    request.session.clear()
    return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
