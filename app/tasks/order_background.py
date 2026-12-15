"""
FastAPI BackgroundTasks implementation for High-Priority Orders (ASM Module 3).
- Uses a strictly independent SQLAlchemy SessionLocal() lifecycle (never reuses request session).
- Supports non-blocking async OpenAI I/O (`process_high_priority_order_task_async`) via
  `anyio.to_thread.run_sync` for DB steps + `httpx.AsyncClient` for OpenAI Chat Completions,
  plus a synchronous wrapper (`process_high_priority_order_task`) for direct callers.
- Manages the 4-state lifecycle in table 'order_logs' (OrderLogs):
    PENDING -> PROCESSING -> COMPLETED | FAILED
"""
from __future__ import annotations

from typing import Any

import anyio
from sqlalchemy import func, select, update

from app.ai.openai_mailer import generate_high_priority_email, generate_high_priority_email_async
from app.core.database import SessionLocal
from app.core.logging_config import logger
from app.models.order import Order
from app.models.order_log import OrderLog


def _claim_log_for_processing(order_id: int, log_id: int | None) -> dict[str, Any] | None:
    """Open an independent SessionLocal, resolve Order + OrderLog, and mark PROCESSING."""
    with SessionLocal() as bg_db:
        order = bg_db.get(Order, order_id)
        if not order:
            logger.error("BackgroundTask aborted: Order #%s not found in database.", order_id)
            return None

        order_log: OrderLog | None = None
        if log_id is not None:
            order_log = bg_db.get(OrderLog, log_id)

        if order_log is None:
            stmt = (
                select(OrderLog)
                .where(OrderLog.order_id == order_id)
                .order_by(OrderLog.log_id.desc())
            )
            order_log = bg_db.scalars(stmt).first()

        if order_log is None:
            order_log = OrderLog(
                order_id=order.order_id,
                priority_level=order.priority,
                log_status="PENDING",
                attempt_count=0,
            )
            bg_db.add(order_log)
            bg_db.commit()
            bg_db.refresh(order_log)

        target_log_id = order_log.log_id

        # Atomic conditional claim: ONLY transition PENDING/FAILED -> PROCESSING.
        # Prevents duplicate concurrent workers from executing OpenAI twice for the same OrderLog
        # across SQL Server, PostgreSQL, and SQLite without schema changes.
        claim_stmt = (
            update(OrderLog)
            .where(
                OrderLog.log_id == target_log_id,
                OrderLog.log_status.in_(("PENDING", "FAILED")),
            )
            .values(
                log_status="PROCESSING",
                attempt_count=func.coalesce(OrderLog.attempt_count, 0) + 1,
                error_message=None,
            )
        )
        claim_res = bg_db.execute(claim_stmt)
        bg_db.commit()
        if claim_res.rowcount != 1:
            logger.info(
                "BackgroundTask skipped duplicate claim for Order #%s (OrderLog #%s already PROCESSING or COMPLETED).",
                order_id,
                target_log_id,
            )
            return None

        return {
            "log_id": target_log_id,
            "order_id": order.order_id,
            "customer_name": order.customer_name,
            "product_description": order.product_description,
            "customer_email": order.customer_email,
        }


def _complete_order_log(resolved_log_id: int, mail_result: dict[str, Any]) -> int:
    """Persist email payload and transition OrderLog PROCESSING -> COMPLETED."""
    with SessionLocal() as bg_db:
        order_log = bg_db.get(OrderLog, resolved_log_id)
        if not order_log:
            raise ValueError(f"OrderLog #{resolved_log_id} disappeared during processing.")
        order_log.email_subject = mail_result["email_subject"]
        order_log.email_content = mail_result["email_content"]
        order_log.email_source = mail_result["email_source"]
        order_log.ai_model_used = mail_result["ai_model_used"]
        order_log.error_message = mail_result["error_message"]
        order_log.log_status = "COMPLETED"
        bg_db.commit()
        return order_log.log_id


def _send_vip_email(claimed: dict[str, Any], mail_result: dict[str, Any]) -> None:
    """Deliver the AI-written e-mail to the customer (no-op when SMTP is not configured)."""
    from app.services import email_service

    email_service.send_email(claimed.get("customer_email"), mail_result.get("email_subject") or "SHOEX",
                             mail_result.get("email_content") or "")


def _mark_order_log_failed(resolved_log_id: int | None, err_text: str) -> None:
    """Transition OrderLog to FAILED with diagnostic error_message."""
    if resolved_log_id is None:
        return
    with SessionLocal() as bg_db:
        try:
            failed_log = bg_db.get(OrderLog, resolved_log_id)
            if failed_log:
                failed_log.log_status = "FAILED"
                failed_log.error_message = err_text
                bg_db.commit()
        except Exception:
            bg_db.rollback()


def process_high_priority_order_task(order_id: int, log_id: int | None = None) -> int | None:
    """Synchronous BackgroundTask worker (used by direct callers outside an async loop)."""
    logger.info("BackgroundTask started for High-priority Order #%s (log_id=%s)", order_id, log_id)
    resolved_log_id: int | None = log_id
    try:
        claimed = _claim_log_for_processing(order_id, log_id)
        if not claimed:
            return None
        resolved_log_id = claimed["log_id"]

        mail_result = generate_high_priority_email(
            order_id=claimed["order_id"],
            customer_name=claimed["customer_name"],
            product_description=claimed["product_description"],
        )

        completed_id = _complete_order_log(resolved_log_id, mail_result)
        _send_vip_email(claimed, mail_result)
        logger.info(
            "BackgroundTask completed for Order #%s -> OrderLog #%s (status=COMPLETED, source=%s)",
            order_id,
            completed_id,
            mail_result["email_source"],
        )
        return completed_id
    except Exception as exc:
        err_text = f"BackgroundTask failure ({type(exc).__name__}): {exc}"
        logger.error("Failed processing Order #%s in BackgroundTask: %s", order_id, err_text)
        _mark_order_log_failed(resolved_log_id, err_text)
        return None


async def process_high_priority_order_task_async(order_id: int, log_id: int | None = None) -> int | None:
    """
    Non-blocking async BackgroundTask worker scheduled by FastAPI BackgroundTasks.
    Offloads sync SQLAlchemy calls to a worker thread and awaits async OpenAI HTTPS calls.
    """
    logger.info("Async BackgroundTask started for High-priority Order #%s (log_id=%s)", order_id, log_id)
    resolved_log_id: int | None = log_id
    try:
        claimed = await anyio.to_thread.run_sync(_claim_log_for_processing, order_id, log_id)
        if not claimed:
            return None
        resolved_log_id = claimed["log_id"]

        mail_result = await generate_high_priority_email_async(
            order_id=claimed["order_id"],
            customer_name=claimed["customer_name"],
            product_description=claimed["product_description"],
        )

        completed_id = await anyio.to_thread.run_sync(_complete_order_log, resolved_log_id, mail_result)
        await anyio.to_thread.run_sync(_send_vip_email, claimed, mail_result)
        logger.info(
            "Async BackgroundTask completed for Order #%s -> OrderLog #%s (status=COMPLETED, source=%s)",
            order_id,
            completed_id,
            mail_result["email_source"],
        )
        return completed_id
    except Exception as exc:
        err_text = f"BackgroundTask failure ({type(exc).__name__}): {exc}"
        logger.error("Failed processing Order #%s in Async BackgroundTask: %s", order_id, err_text)
        await anyio.to_thread.run_sync(_mark_order_log_failed, resolved_log_id, err_text)
        return None
