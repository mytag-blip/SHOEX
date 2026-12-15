"""
One-off migration for databases created from the OLD sample data: replace the 6 placeholder password
hashes of the seeded demo accounts with real PBKDF2-HMAC-SHA256 hashes (same passwords: admin123 /
customer123). Needed because the hard-coded "demo password" shortcut was removed from verify_password.

Idempotent: rows whose hash already verifies are left untouched. Works on SQL Server (local) or
PostgreSQL/Supabase (set DATABASE_URL first). In production, run scripts/set_password.py afterwards —
the demo passwords are public and are refused there.

    python scripts/upgrade_demo_password_hashes.py           # dry run (shows what would change)
    python scripts/upgrade_demo_password_hashes.py --apply   # write changes
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.security import hash_password, verify_password  # noqa: E402

# email -> (password, salt used in the sample SQL files)
DEMO_ACCOUNTS = {
    "admin@shoex.vn": ("admin123", "shoexadmin"),
    "minh.nguyen@gmail.com": ("customer123", "cust01"),
    "huong.tran@gmail.com": ("customer123", "cust02"),
    "khoa.le@gmail.com": ("customer123", "cust03"),
    "anh.pham@gmail.com": ("customer123", "cust04"),
    "tuan.hoang@gmail.com": ("customer123", "cust05"),
}
# The exact placeholder values shipped in the old sample SQL (anything else is left alone)
PLACEHOLDER_HASHES = {
    "pbkdf2:sha256:260000$shoexadmin$8f9a2b3c4d5e6f7a8b9c0d1e2f3a4b5c",
    "pbkdf2:sha256:260000$cust01$1a2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d",
    "pbkdf2:sha256:260000$cust02$2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e",
    "pbkdf2:sha256:260000$cust03$3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f",
    "pbkdf2:sha256:260000$cust04$4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a",
    "pbkdf2:sha256:260000$cust05$5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0b",
}


def upgrade(db: Session, apply: bool) -> list[str]:
    from app.models.user import User

    changed = []
    for user in db.scalars(select(User).where(User.email.in_(list(DEMO_ACCOUNTS)))).all():
        password, salt = DEMO_ACCOUNTS[user.email]
        if user.password_hash not in PLACEHOLDER_HASHES or verify_password(password, user.password_hash):
            continue  # real hash already (maybe a password the owner changed): never overwrite it
        user.password_hash = hash_password(password, salt=salt)
        changed.append(user.email)
    if apply and changed:
        db.commit()
    else:
        db.rollback()
    return changed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply", action="store_true", help="Persist changes (default is a dry run).")
    args = parser.parse_args()

    from app.core.database import SessionLocal

    with SessionLocal() as db:
        changed = upgrade(db, args.apply)
    for email in changed:
        print(f"UPGRADE  {email}")
    mode = "đã ghi" if args.apply else "chạy thử, chưa ghi gì"
    print(f"{len(changed)} tài khoản cần nâng cấp hash ({mode}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
