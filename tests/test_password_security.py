"""
Demo-password hardening (Isolated In-Memory SQLite ONLY).

The old verify_password() accepted admin123 / customer123 for six hard-coded placeholder hashes, so any
database loaded from the public sample SQL had a known admin login. These tests pin the fix.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core import login_guard, validators
from app.core.config import settings
from app.core.database import Base, get_db
from app.core.security import hash_password, is_public_demo_password, verify_password
from app.main import app
from app.models import User
from scripts.set_password import generate_password, set_password
from scripts.upgrade_demo_password_hashes import PLACEHOLDER_HASHES, upgrade

ROOT = Path(__file__).resolve().parent.parent
OLD_ADMIN_PLACEHOLDER = "pbkdf2:sha256:260000$shoexadmin$8f9a2b3c4d5e6f7a8b9c0d1e2f3a4b5c"


class TestPasswordSecurity(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(cls.engine)
        cls.S = sessionmaker(bind=cls.engine, autoflush=False, expire_on_commit=False)

        def override():
            db = cls.S()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override

    @classmethod
    def tearDownClass(cls) -> None:
        app.dependency_overrides.pop(get_db, None)
        cls.engine.dispose()

    def setUp(self) -> None:
        login_guard.reset()
        with self.S() as db:
            db.query(User).delete()
            db.add_all([
                User(full_name="Admin", email="admin@shoex.vn", password_hash=hash_password("admin123", salt="shoexadmin"),
                     role="Admin", is_active=True),
                User(full_name="Minh", email="minh.nguyen@gmail.com", password_hash=OLD_ADMIN_PLACEHOLDER.replace(
                    "shoexadmin$8f9a2b3c4d5e6f7a8b9c0d1e2f3a4b5c", "cust01$1a2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d"),
                     role="customer", is_active=True),
            ])
            db.commit()

    def login(self, email: str, password: str, c: TestClient | None = None):
        c = c or TestClient(app)
        token = re.search(r'name="csrf_token"\s+value="([^"]+)"', c.get("/login").text).group(1)
        return c.post("/login", data={"csrf_token": token, "email": email, "password": password}, follow_redirects=False)

    def test_01_placeholder_hashes_no_longer_open_accounts(self) -> None:
        self.assertFalse(verify_password("admin123", OLD_ADMIN_PLACEHOLDER))
        for h in PLACEHOLDER_HASHES:
            for pw in ("admin123", "customer123"):
                self.assertFalse(verify_password(pw, h))
        self.assertEqual(self.login("minh.nguyen@gmail.com", "customer123").status_code, 401)  # placeholder: refused

    def test_02_sample_sql_ships_real_hashes_only(self) -> None:
        for rel in ("database/sqlserver/SHOEX_SAMPLE_DATA_SQLSERVER.sql", "database/postgres/SHOEX_SAMPLE_DATA_POSTGRES.sql"):
            sql = (ROOT / rel).read_text(encoding="utf-8")
            for h in PLACEHOLDER_HASHES:
                self.assertNotIn(h, sql, rel)
            hashes = re.findall(r"pbkdf2:sha256:\d+\$[^$']+\$[0-9a-f]+", sql)
            self.assertGreaterEqual(len(hashes), 6, rel)
            self.assertTrue(any(verify_password("admin123", h) for h in hashes), rel)

    def test_03_demo_password_works_in_development(self) -> None:
        r = self.login("admin@shoex.vn", "admin123")
        self.assertEqual(r.status_code, 303)

    def test_04_demo_password_refused_in_production(self) -> None:
        c = TestClient(app)
        with patch.object(settings, "APP_ENV", "production"):
            r = self.login("admin@shoex.vn", "admin123", c)
        self.assertEqual(r.status_code, 403)
        self.assertIn("mật khẩu mặc định", r.text)
        admin = c.get("/admin", follow_redirects=False)  # the refused login must not have opened a session
        self.assertIn(admin.status_code, (302, 303, 401, 403))

    def test_05_set_password_then_production_login_works(self) -> None:
        with self.S() as db:
            for bad in ("admin123", "customer123", "short1", "password123"):
                with self.assertRaises(ValueError):
                    set_password(db, "admin@shoex.vn", bad)
            with self.assertRaises(ValueError):
                set_password(db, "nobody@shoex.vn", "Giay2026Moi")
            new_pw = generate_password()
            self.assertGreaterEqual(len(new_pw), 16)
            set_password(db, "ADMIN@shoex.vn ", new_pw)
        with patch.object(settings, "APP_ENV", "production"):
            self.assertEqual(self.login("admin@shoex.vn", new_pw).status_code, 303)
            self.assertNotEqual(self.login("admin@shoex.vn", "admin123").status_code, 303)

    def test_06_upgrade_script_fixes_placeholders_and_never_touches_real_hashes(self) -> None:
        with self.S() as db:
            admin_before = db.scalars(select(User).where(User.email == "admin@shoex.vn")).one().password_hash
            self.assertEqual(upgrade(db, apply=False), ["minh.nguyen@gmail.com"])  # dry run writes nothing
        with self.S() as db:
            minh = db.scalars(select(User).where(User.email == "minh.nguyen@gmail.com")).one()
            self.assertIn(minh.password_hash, PLACEHOLDER_HASHES)
            self.assertEqual(upgrade(db, apply=True), ["minh.nguyen@gmail.com"])
        with self.S() as db:
            minh = db.scalars(select(User).where(User.email == "minh.nguyen@gmail.com")).one()
            admin = db.scalars(select(User).where(User.email == "admin@shoex.vn")).one()
            self.assertTrue(verify_password("customer123", minh.password_hash))
            self.assertEqual(admin.password_hash, admin_before)
            self.assertEqual(upgrade(db, apply=True), [])  # idempotent

    def test_07_registration_rejects_common_passwords(self) -> None:
        self.assertTrue(is_public_demo_password("admin123"))
        self.assertFalse(is_public_demo_password("Giay2026Moi"))
        for pw in ("admin123", "Customer123", "Password123", "matkhau123"):
            with self.assertRaises(ValueError):
                validators.password(pw)
        self.assertEqual(validators.password("Giay2026Moi"), "Giay2026Moi")


if __name__ == "__main__":
    unittest.main()
