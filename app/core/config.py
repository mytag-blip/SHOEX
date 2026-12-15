"""Environment-driven application configuration for SHOEX."""
from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import quote_plus
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent
APP_DIR = BASE_DIR / "app"
load_dotenv(BASE_DIR / ".env")


DEFAULT_INSECURE_API_KEY = "shoex-asm-secret-api-key-2026"
DEFAULT_INSECURE_SECRET_KEY = "shoex-super-secret-session-csrf-key-2026-ita203"


class Settings:
    APP_NAME: str = "SHOEX – AI E-Commerce Shoe Store"
    APP_VERSION: str = "1.0.0"
    APP_ENV: str = os.getenv("APP_ENV", "production" if os.getenv("VERCEL") else "development").strip().lower()

    # Database settings (Supports both Supabase PostgreSQL Port 6543 and Local SQL Server SHOEX_DB)
    RAW_DATABASE_URL: str = os.getenv("DATABASE_URL", "").strip()
    SQL_SERVER_HOST: str = os.getenv("SQL_SERVER_HOST", "KHOAMA").strip()
    SQL_SERVER_DB: str = os.getenv("SQL_SERVER_DB", "SHOEX_DB").strip()
    SQL_SERVER_DRIVER: str = os.getenv("SQL_SERVER_DRIVER", "ODBC Driver 18 for SQL Server").strip()

    # OpenAI API Settings (ASM Module 3)
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "").strip()
    OPENAI_MODEL: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()

    # Outgoing e-mail (SMTP). Empty SMTP_HOST = e-mails are composed and logged but not sent.
    # Gmail: SMTP_HOST=smtp.gmail.com, SMTP_PORT=587, SMTP_USERNAME=<gmail>, SMTP_PASSWORD=<App Password>.
    SMTP_HOST: str = os.getenv("SMTP_HOST", "").strip()
    SMTP_PORT: int = int(os.getenv("SMTP_PORT", "587") or 587)
    SMTP_USERNAME: str = os.getenv("SMTP_USERNAME", "").strip()
    SMTP_PASSWORD: str = os.getenv("SMTP_PASSWORD", "").strip()
    SMTP_FROM: str = os.getenv("SMTP_FROM", "").strip()
    SMTP_USE_SSL: bool = os.getenv("SMTP_USE_SSL", "0").strip().lower() in ("1", "true", "yes")

    # Cache / rate limits. REDIS_URL (e.g. redis://localhost:6379/0) shares them across workers; empty = memory.
    REDIS_URL: str = os.getenv("REDIS_URL", "").strip()
    API_RATE_LIMIT_PER_MINUTE: int = int(os.getenv("API_RATE_LIMIT_PER_MINUTE", "120") or 120)

    # Security Settings (ASM Criterion Y4)
    APP_API_KEY: str = os.getenv("APP_API_KEY", "shoex-asm-secret-api-key-2026").strip()
    SECRET_KEY: str = os.getenv("SECRET_KEY", "shoex-super-secret-session-csrf-key-2026-ita203").strip()

    # VNPay payment gateway (https://sandbox.vnpayment.vn). Without a TMN code + hash secret the app runs
    # its own clearly-labelled demo gateway that signs/verifies exactly like VNPay but moves no money.
    VNPAY_TMN_CODE: str = os.getenv("VNPAY_TMN_CODE", "").strip()
    VNPAY_HASH_SECRET: str = os.getenv("VNPAY_HASH_SECRET", "").strip()
    VNPAY_PAYMENT_URL: str = os.getenv(
        "VNPAY_PAYMENT_URL", "https://sandbox.vnpayment.vn/paymentv2/vpcpay.html"
    ).strip()
    PUBLIC_BASE_URL: str = os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")
    # Swagger /docs is public in development; in production only when ENABLE_API_DOCS=1
    ENABLE_API_DOCS: bool = os.getenv("ENABLE_API_DOCS", "").strip().lower() in {"1", "true", "yes"}
    # Login brute-force protection
    LOGIN_MAX_FAILURES: int = int(os.getenv("LOGIN_MAX_FAILURES", "5"))
    LOGIN_LOCK_MINUTES: int = int(os.getenv("LOGIN_LOCK_MINUTES", "15"))
    # Unpaid online-payment orders are cancelled (stock released) after this many minutes
    ONLINE_PAYMENT_TIMEOUT_MINUTES: int = int(os.getenv("ONLINE_PAYMENT_TIMEOUT_MINUTES", "30"))

    # Supabase Storage Settings
    SUPABASE_URL: str = os.getenv("SUPABASE_URL", "https://shoex.supabase.co").strip().rstrip("/")
    SUPABASE_SERVICE_ROLE_KEY: str = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    SUPABASE_STORAGE_BUCKET: str = os.getenv("SUPABASE_STORAGE_BUCKET", "shoex-product-images").strip()

    @property
    def sqlalchemy_database_url(self) -> str:
        """
        Resolve SQLAlchemy 2.0 connection URL:
        1. If DATABASE_URL is configured (e.g. Supabase PostgreSQL on Vercel port 6543),
           normalize postgres:// or postgresql:// to postgresql+psycopg2://.
        2. Otherwise, connect to local Microsoft SQL Server SHOEX_DB via pyodbc.
        """
        if self.RAW_DATABASE_URL:
            url = self.RAW_DATABASE_URL
            if url.startswith("postgres://"):
                url = "postgresql+psycopg2://" + url[len("postgres://") :]
            elif url.startswith("postgresql://"):
                url = "postgresql+psycopg2://" + url[len("postgresql://") :]
            return url

        odbc_conn = (
            f"DRIVER={{{self.SQL_SERVER_DRIVER}}};"
            f"SERVER={self.SQL_SERVER_HOST};"
            f"DATABASE={self.SQL_SERVER_DB};"
            "Trusted_Connection=yes;"
            "Encrypt=yes;"
            "TrustServerCertificate=yes;"
        )
        return f"mssql+pyodbc:///?odbc_connect={quote_plus(odbc_conn)}"

    @property
    def is_postgres(self) -> bool:
        return self.sqlalchemy_database_url.startswith("postgresql")

    @property
    def is_production(self) -> bool:
        return self.APP_ENV == "production" or bool(os.getenv("VERCEL"))

    @property
    def api_docs_enabled(self) -> bool:
        return not self.is_production or self.ENABLE_API_DOCS

    @property
    def has_openai_key(self) -> bool:
        return bool(self.OPENAI_API_KEY)

    @property
    def smtp_enabled(self) -> bool:
        return bool(self.SMTP_HOST and (self.SMTP_FROM or self.SMTP_USERNAME))

    @property
    def insecure_default_secrets(self) -> list[str]:
        weak: list[str] = []
        if self.SECRET_KEY == DEFAULT_INSECURE_SECRET_KEY or len(self.SECRET_KEY) < 24:
            weak.append("SECRET_KEY")
        if self.APP_API_KEY == DEFAULT_INSECURE_API_KEY or len(self.APP_API_KEY) < 16:
            weak.append("APP_API_KEY")
        return weak


settings = Settings()
