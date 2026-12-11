"""
Offline Unit Tests for SHOEX Core Security, Config, Preprocessor, OpenAI Mailer
(mocked success & failure fallback), and Vercel/Supabase deployment configuration.
Runs without requiring any external DB or network access.
"""
from __future__ import annotations

import asyncio
import json
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import httpx

from app.ai.openai_mailer import generate_high_priority_email, generate_high_priority_email_async
from app.ai.preprocessor import build_product_description_from_items, clean_order_text
from app.core.config import Settings
from app.core.security import hash_password, sanitize_redirect_url, verify_password

ROOT_DIR = Path(__file__).resolve().parent.parent


class TestShoexCoreUnits(unittest.TestCase):
    def test_password_hashing_and_iteration_verification(self) -> None:
        h = hash_password("MyStrongPass!2026", iterations=100000)
        self.assertTrue(h.startswith("pbkdf2:sha256:100000$"))
        self.assertTrue(verify_password("MyStrongPass!2026", h))
        self.assertFalse(verify_password("WrongPass", h))
        self.assertFalse(verify_password("", h))

    def test_sanitize_redirect_url_blocks_open_redirects(self) -> None:
        self.assertEqual(sanitize_redirect_url("/admin/orders"), "/admin/orders")
        self.assertEqual(sanitize_redirect_url("/products?q=Nike"), "/products?q=Nike")
        self.assertEqual(sanitize_redirect_url("//evil.com/phish"), "/")
        self.assertEqual(sanitize_redirect_url("https://evil.com"), "/")
        self.assertEqual(sanitize_redirect_url("/\\evil.com"), "/")
        self.assertEqual(sanitize_redirect_url(""), "/")

    def test_text_preprocessor_and_description_builder(self) -> None:
        cleaned = clean_order_text("  Air Jordan 1!!! (Size 42) — Giao GẤP!! ")
        self.assertEqual(cleaned, "air jordan 1 size 42 giao gấp")

        desc_with_note = build_product_description_from_items(
            [{"product_name": "Nike Pegasus 40", "shoe_size": "41", "color": "Đen", "quantity": 2}],
            total_amount=5800000,
            customer_note="Giao gấp hôm nay",
        )
        self.assertIn("Nike Pegasus 40 (Size 41, Đen) x2 đôi", desc_with_note)
        self.assertIn("5.800.000đ", desc_with_note)
        self.assertIn("Giao gấp hôm nay", desc_with_note)

        desc_no_note = build_product_description_from_items(
            [{"product_name": "Bitis Hunter", "shoe_size": "39", "color": "Kem", "quantity": 1}],
            total_amount=950000,
        )
        self.assertIn("Giao hàng tiêu chuẩn.", desc_no_note)

    def test_database_url_normalization_for_supabase_supavisor(self) -> None:
        s = Settings()
        s.RAW_DATABASE_URL = "postgres://postgres.proj:secret@aws-0-ap-southeast-1.pooler.supabase.com:6543/postgres?sslmode=require"
        self.assertTrue(s.sqlalchemy_database_url.startswith("postgresql+psycopg2://"))
        self.assertIn(":6543/", s.sqlalchemy_database_url)
        self.assertTrue(s.is_postgres)

        s2 = Settings()
        s2.RAW_DATABASE_URL = "postgresql://postgres.proj:secret@aws-0-ap-southeast-1.pooler.supabase.com:6543/postgres"
        self.assertTrue(s2.sqlalchemy_database_url.startswith("postgresql+psycopg2://"))
        self.assertTrue(s2.is_postgres)

    def test_openai_mailer_missing_key_returns_fallback(self) -> None:
        with patch("app.ai.openai_mailer.settings.OPENAI_API_KEY", ""):
            res = generate_high_priority_email(99, "Nguyễn Văn VIP", "Air Jordan 1 giao gấp")
            self.assertEqual(res["email_source"], "FALLBACK")
            self.assertEqual(res["ai_model_used"], "fallback-template")
            self.assertIn("#99", res["email_subject"])
            self.assertIn("Nguyễn Văn VIP", res["email_content"])
            self.assertIsNotNone(res["error_message"])

    def test_openai_mailer_async_mocked_success(self) -> None:
        mock_response = MagicMock()
        mock_response.raise_for_status.return_value = None
        mock_response.json.return_value = {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "email_subject": "[SHOEX VIP] Xác nhận hỏa tốc #101",
                                "email_content": "Kính gửi Quý khách VIP, đơn #101 đang được xuất kho hỏa tốc.",
                            },
                            ensure_ascii=False,
                        )
                    }
                }
            ]
        }
        mock_client = AsyncMock()
        mock_client.__aenter__.return_value.post.return_value = mock_response

        with patch("app.ai.openai_mailer.settings.OPENAI_API_KEY", "sk-test-mock"), \
             patch("app.ai.openai_mailer.httpx.AsyncClient", return_value=mock_client):
            res = asyncio.run(generate_high_priority_email_async(101, "Khách VIP", "Giao gấp hôm nay"))
            self.assertEqual(res["email_source"], "OPENAI")
            self.assertEqual(res["email_subject"], "[SHOEX VIP] Xác nhận hỏa tốc #101")
            self.assertIsNone(res["error_message"])

    def test_openai_mailer_async_timeout_triggers_retry_and_fallback(self) -> None:
        mock_client = AsyncMock()
        mock_client.__aenter__.return_value.post.side_effect = httpx.TimeoutException("Request timed out")

        with patch("app.ai.openai_mailer.settings.OPENAI_API_KEY", "sk-test-mock"), \
             patch("app.ai.openai_mailer.httpx.AsyncClient", return_value=mock_client), \
             patch("app.ai.openai_mailer.asyncio.sleep", new=AsyncMock()):
            res = asyncio.run(generate_high_priority_email_async(102, "Khách VIP", "Giao gấp"))
            self.assertEqual(res["email_source"], "FALLBACK")
            self.assertIn("TimeoutException", res["error_message"])
            self.assertEqual(mock_client.__aenter__.return_value.post.call_count, 2)

    def test_vercel_deployment_configuration(self) -> None:
        vercel_json = ROOT_DIR / "vercel.json"
        self.assertTrue(vercel_json.is_file())
        cfg = json.loads(vercel_json.read_text(encoding="utf-8"))
        self.assertEqual(cfg["version"], 2)
        self.assertEqual(cfg["builds"][0]["src"], "api/index.py")
        self.assertEqual(cfg["builds"][0]["use"], "@vercel/python")
        self.assertEqual(cfg["routes"][0]["dest"], "api/index.py")

        # Verify api/index.py exports FastAPI app cleanly
        from api.index import app as vercel_app
        self.assertIsNotNone(vercel_app)

        # Verify pyodbc is platform-guarded in requirements.txt for Linux serverless compatibility
        req_text = (ROOT_DIR / "requirements.txt").read_text(encoding="utf-8")
        self.assertIn('pyodbc>=5.1.0; sys_platform == "win32"', req_text)
        self.assertIn("psycopg2-binary", req_text)


if __name__ == "__main__":
    unittest.main()
