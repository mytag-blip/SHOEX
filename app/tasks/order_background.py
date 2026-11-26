"""
FastAPI BackgroundTasks implementation for High-Priority Orders (ASM Module 3).
- Uses a strictly independent SQLAlchemy SessionLocal() lifecycle (never reuses request session).
- Manages the 4-state lifecycle in table 'order_logs' (OrderLogs):
    PENDING -> PROCESSING -> COMPLETED | FAILED
- Supports manual and automatic retry for PENDING or FAILED log records.
"""
from __future__ import annotations

from sqlalchemy import select

from app.ai.openai_mailer import generate_high_priority_email
from app.core.database import SessionLocal
from app.core.logging_config import logger
from app.models.order import Order
from app.models.order_log import OrderLog


def process_high_priority_order_task(order_id: int, log_id: int | None = None) -> int | None:
    """
    BackgroundTask worker executed asynchronously after a High-priority order is created
    or when a retry is triggered.
    Opens its own database session, updates state to PROCESSING, calls OpenAI (with retry/fallback),
    and updates the OrderLog record to COMPLETED (or FAILED on unexpected DB/system error).
    """
    logger.info("BackgroundTask started for High-priority Order #%s (log_id=%s)", order_id, log_id)

    with SessionLocal() as bg_db:
        try:
            order = bg_db.get(Order, order_id)
            if not order:
                logger.error("BackgroundTask aborted: Order #%s not found in database.", order_id)
                return None

            order_log: OrderLog | None = None
            if log_id is not None:
                order_log = bg_db.get(OrderLog, log_id)

            if order_log is None:
                # Find existing PENDING/FAILED log or create a new one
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

            # Transition 1: PENDING/FAILED -> PROCESSING
            order_log.log_status = "PROCESSING"
            order_log.attempt_count = (order_log.attempt_count or 0) + 1
            bg_db.commit()

            # Step 2: Generate email via OpenAI API (with timeout, retry, and fallback)
            mail_result = generate_high_priority_email(
                order_id=order.order_id,
                customer_name=order.customer_name,
                product_description=order.product_description,
            )

            # Transition 2: PROCESSING -> COMPLETED
            order_log.email_subject = mail_result["email_subject"]
            order_log.email_content = mail_result["email_content"]
            order_log.email_source = mail_result["email_source"]
            order_log.ai_model_used = mail_result["ai_model_used"]
            order_log.error_message = mail_result["error_message"]
            order_log.log_status = "COMPLETED"
            bg_db.commit()

            logger.info(
                "BackgroundTask completed for Order #%s -> OrderLog #%s (status=%s, source=%s)",
                order_id,
                order_log.log_id,
                order_log.log_status,
                order_log.email_source,
            )
            return order_log.log_id

        except Exception as exc:
            bg_db.rollback()
            err_text = f"BackgroundTask failure ({type(exc).__name__}): {exc}"
            logger.error("Failed processing Order #%s in BackgroundTask: %s", order_id, err_text)
            try:
                if log_id is not None:
                    failed_log = bg_db.get(OrderLog, log_id)
                    if failed_log:
                        failed_log.log_status = "FAILED"
                        failed_log.error_message = err_text
                        bg_db.commit()
            except Exception:
                bg_db.rollback()
            return None
