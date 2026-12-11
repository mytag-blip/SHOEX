"""SQLAlchemy 2.0 Database Engine and Session management for SHOEX."""
from __future__ import annotations

from collections.abc import Generator
from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.core.logging_config import logger


class Base(DeclarativeBase):
    """SQLAlchemy 2.0 Declarative Base for all 10 SHOEX models."""


def _build_engine():
    db_url = settings.sqlalchemy_database_url
    if settings.is_postgres:
        # Supabase Supavisor Transaction Pooler (Port 6543) on Vercel Serverless
        logger.info("Initializing PostgreSQL SQLAlchemy Engine (NullPool for Serverless/Supavisor 6543)")
        return create_engine(
            db_url,
            poolclass=NullPool,
            pool_pre_ping=True,
            connect_args={"connect_timeout": 10},
            future=True,
        )

    # Local Microsoft SQL Server (SHOEX_DB)
    logger.info("Initializing SQL Server SQLAlchemy Engine (%s / %s)", settings.SQL_SERVER_HOST, settings.SQL_SERVER_DB)
    eng = create_engine(
        db_url,
        pool_pre_ping=True,
        use_setinputsizes=False,
        future=True,
    )

    @event.listens_for(eng, "connect")
    def _set_sqlserver_session_options(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute(
            "SET ANSI_NULLS ON; "
            "SET QUOTED_IDENTIFIER ON; "
            "SET ANSI_PADDING ON; "
            "SET ANSI_WARNINGS ON; "
            "SET ARITHABORT ON; "
            "SET CONCAT_NULL_YIELDS_NULL ON; "
            "SET NUMERIC_ROUNDABORT OFF;"
        )
        cursor.close()

    return eng


engine = _build_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False, class_=Session)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a request-scoped SQLAlchemy session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
