"""
Set a new password for an account (admin or customer).

Required in production: logins with the public demo passwords (admin123 / customer123) are refused
there, so run this once for every account you want to use online.

    python scripts/set_password.py admin@shoex.vn              # asks for the new password (hidden input)
    python scripts/set_password.py admin@shoex.vn --generate   # creates a strong random password and prints it once

Works on the configured database: local SQL Server, or Supabase/PostgreSQL when DATABASE_URL is set
(e.g. `$env:DATABASE_URL="postgresql://..."; python scripts/set_password.py admin@shoex.vn`).
The password is never taken from the command line, so it does not end up in shell history.
"""
from __future__ import annotations

import argparse
import getpass
import secrets
import string
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core import validators  # noqa: E402
from app.core.security import hash_password, is_public_demo_password  # noqa: E402


def generate_password(length: int = 16) -> str:
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*-_"
    while True:
        pw = "".join(secrets.choice(alphabet) for _ in range(length))
        if any(c.isalpha() for c in pw) and any(c.isdigit() for c in pw):
            return pw


def set_password(db: Session, email: str, new_password: str) -> None:
    from app.models.user import User

    validators.password(new_password)
    if is_public_demo_password(new_password):
        raise ValueError("Không được dùng lại mật khẩu demo công khai.")
    user = db.scalars(select(User).where(User.email == email.strip().lower())).first()
    if user is None:
        raise ValueError(f"Không tìm thấy tài khoản {email}.")
    user.password_hash = hash_password(new_password)
    db.commit()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("email")
    parser.add_argument("--generate", action="store_true", help="Generate a strong random password and print it once.")
    args = parser.parse_args()

    if args.generate:
        new_password = generate_password()
    else:
        new_password = getpass.getpass("Mật khẩu mới (≥ 8 ký tự, có chữ và số): ")
        if new_password != getpass.getpass("Nhập lại mật khẩu mới: "):
            print("Hai lần nhập không khớp.", file=sys.stderr)
            return 1

    from app.core.database import SessionLocal

    try:
        with SessionLocal() as db:
            set_password(db, args.email, new_password)
    except ValueError as exc:
        print(f"Lỗi: {exc}", file=sys.stderr)
        return 1
    print(f"Đã đặt mật khẩu mới cho {args.email}.")
    if args.generate:
        print(f"Mật khẩu (chỉ hiện một lần, hãy lưu vào trình quản lý mật khẩu): {new_password}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
