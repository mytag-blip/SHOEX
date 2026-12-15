"""
Staff accounts for the admin portal (admin only).

Guards: nobody changes their own role or locks themselves out, and the last active admin can never be
demoted or locked, so the shop always keeps one account that can manage everyone else.
"""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import permissions, validators
from app.core.security import hash_password, is_public_demo_password
from app.models.user import User


def list_staff(db: Session) -> list[User]:
    return list(db.scalars(
        select(User).where(User.role.in_(permissions.STAFF_ROLES)).order_by(User.role, User.full_name)
    ).all())


def _active_admins(db: Session) -> int:
    return db.scalar(
        select(func.count()).select_from(User).where(User.role == permissions.ADMIN, User.is_active == True)  # noqa: E712
    ) or 0


def create_staff(db: Session, *, full_name: str, email: str, password: str, role: str) -> User:
    if role not in permissions.STAFF_ROLES:
        raise ValueError("Vai trò nhân viên không hợp lệ.")
    full_name = validators.required_text(full_name, "Họ tên", 150)
    email = validators.email(email, required=True)
    validators.password(password)
    if is_public_demo_password(password):
        raise ValueError("Không dùng mật khẩu demo công khai cho tài khoản nhân viên.")
    if db.scalars(select(User).where(User.email == email)).first():
        raise ValueError("Email này đã có tài khoản. Hãy đổi vai trò của tài khoản đó thay vì tạo mới.")
    user = User(full_name=full_name, email=email, password_hash=hash_password(password), role=role, is_active=True)
    db.add(user)
    db.commit()
    return user


def set_role(db: Session, *, actor_id: int, user_id: int, role: str) -> User:
    if role not in permissions.ALL_ROLES:
        raise ValueError("Vai trò không hợp lệ.")
    user = db.get(User, user_id)
    if user is None:
        raise ValueError("Không tìm thấy tài khoản.")
    if user.user_id == actor_id:
        raise ValueError("Không thể tự đổi vai trò của chính mình.")
    if user.role == permissions.ADMIN and role != permissions.ADMIN and user.is_active and _active_admins(db) <= 1:
        raise ValueError("Phải còn ít nhất một quản trị viên đang hoạt động.")
    user.role = role
    db.commit()
    return user


def set_active(db: Session, *, actor_id: int, user_id: int, active: bool) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise ValueError("Không tìm thấy tài khoản.")
    if user.user_id == actor_id and not active:
        raise ValueError("Không thể tự khóa tài khoản của chính mình.")
    if not active and user.role == permissions.ADMIN and user.is_active and _active_admins(db) <= 1:
        raise ValueError("Phải còn ít nhất một quản trị viên đang hoạt động.")
    user.is_active = active
    db.commit()
    return user
