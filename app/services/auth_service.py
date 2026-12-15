"""Authentication and User Management Service for SHOEX."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password, verify_password
from app.models.cart import Cart
from app.models.user import User
from app.core import validators


def authenticate_user(db: Session, email: str, password: str) -> User | None:
    stmt = select(User).where(User.email == email.strip().lower(), User.is_active == True)
    user = db.scalars(stmt).first()
    if not user:
        return None
    if not verify_password(password, user.password_hash):
        return None
    return user


def register_customer(
    db: Session,
    full_name: str,
    email: str,
    password: str,
    phone: str | None = None,
    default_address: str | None = None,
) -> User:
    clean_name = validators.required_text(full_name, "Họ và tên", 150)
    clean_email = validators.email(email)
    validators.password(password)
    clean_phone = validators.phone(phone, required=False)
    clean_address = validators.optional_text(default_address, "Địa chỉ", 500)
    existing = db.scalars(select(User).where(User.email == clean_email)).first()
    if existing:
        raise ValueError("Email này đã được đăng ký. Vui lòng sử dụng email khác.")

    user = User(
        full_name=clean_name,
        email=clean_email,
        password_hash=hash_password(password),
        phone=clean_phone,
        default_address=clean_address,
        role="customer",
        is_active=True,
    )
    db.add(user)
    db.flush()

    # Automatically create 1-1 Cart for the new customer
    cart = Cart(user_id=user.user_id)
    db.add(cart)
    db.commit()
    db.refresh(user)
    return user


def list_all_users(db: Session) -> list[User]:
    stmt = select(User).order_by(User.role.asc(), User.user_id.asc())
    return list(db.scalars(stmt).all())


def update_user_profile(
    db: Session,
    user_id: int,
    full_name: str,
    phone: str | None = None,
    default_address: str | None = None,
) -> User:
    user = db.get(User, user_id)
    if not user:
        raise ValueError("Không tìm thấy tài khoản người dùng.")
    user.full_name = validators.required_text(full_name, "Họ và tên", 150)
    user.phone = validators.phone(phone, required=False)
    user.default_address = validators.optional_text(default_address, "Địa chỉ", 500)
    db.commit()
    db.refresh(user)
    return user
