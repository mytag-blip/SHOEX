"""Authentication and User Management Service for SHOEX."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password, verify_password
from app.models.cart import Cart
from app.models.user import User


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
    clean_email = email.strip().lower()
    existing = db.scalars(select(User).where(User.email == clean_email)).first()
    if existing:
        raise ValueError("Email này đã được đăng ký. Vui lòng sử dụng email khác.")

    user = User(
        full_name=full_name.strip(),
        email=clean_email,
        password_hash=hash_password(password),
        phone=phone.strip() if phone else None,
        default_address=default_address.strip() if default_address else None,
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
    cleaned_name = full_name.strip()
    if not cleaned_name:
        raise ValueError("Họ và tên không được để trống.")
    user.full_name = cleaned_name
    user.phone = phone.strip() if phone and phone.strip() else None
    user.default_address = default_address.strip() if default_address and default_address.strip() else None
    db.commit()
    db.refresh(user)
    return user
