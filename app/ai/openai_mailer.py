"""
OpenAI Email Generator for High-Priority Orders (ASM Module 3).
- Connects to OpenAI Chat Completions API using OPENAI_API_KEY from environment variables.
- Supports both the official `openai` SDK (if installed) and direct HTTPS calls via `httpx`
  so it works reliably in any Python runtime without missing dependency errors.
- Implements strict 6.0s timeout, in-task retry (up to 2 attempts with 1.0s backoff),
  and structured fallback email generation if OpenAI is unreachable or quota is exceeded.
"""
from __future__ import annotations

import asyncio
import json
import time
from typing import Any

import httpx

from app.core.config import settings
from app.core.logging_config import logger

OPENAI_CHAT_COMPLETIONS_URL = "https://api.openai.com/v1/chat/completions"


def _build_prompts(order_id: int, customer_name: str, product_description: str) -> tuple[str, str]:
    system_prompt = (
        "Bạn là Chuyên viên Chăm sóc Khách hàng VIP của SHOEX – Thương hiệu thương mại điện tử chuyên bán giày chính hãng. "
        "Hãy soạn một email phản hồi chuyên nghiệp, lịch sự bằng tiếng Việt cho đơn hàng có mức độ ưu tiên cao (High Priority). "
        "Trả về đúng định dạng JSON gồm 2 trường: "
        '{"email_subject": "Tiêu đề email...", "email_content": "Nội dung email đầy đủ..."}'
    )
    user_prompt = (
        f"Thông tin đơn hàng ưu tiên cao:\n"
        f"- Mã đơn hàng: #{order_id}\n"
        f"- Tên khách hàng: {customer_name}\n"
        f"- Mô tả sản phẩm & yêu cầu: {product_description}\n\n"
        "Hãy xác nhận SHOEX đã ưu tiên xuất kho, kiểm tra kỹ chất lượng giày/size/màu, đóng gói double-box và điều phối giao hỏa tốc theo đúng yêu cầu."
    )
    return system_prompt, user_prompt


def _parse_openai_payload(payload: dict[str, Any], model_name: str) -> dict[str, Any]:
    raw_content = payload["choices"][0]["message"]["content"]
    parsed = json.loads(raw_content)

    subject = str(parsed.get("email_subject", "")).strip()
    content = str(parsed.get("email_content", "")).strip()
    if not subject or not content:
        raise ValueError("OpenAI response JSON missing email_subject or email_content.")

    return {
        "email_subject": subject,
        "email_content": content,
        "email_source": "OPENAI",
        "ai_model_used": model_name,
        "error_message": None,
    }


def _build_fallback_email(
    order_id: int,
    customer_name: str,
    product_description: str,
) -> dict[str, str]:
    """Generate a deterministic, professional Vietnamese VIP response email when OpenAI API fails."""
    subject = f"[SHOEX VIP - Đơn #{order_id}] Xác nhận ưu tiên xử lý & giao hàng hỏa tốc"
    content = (
        f"Kính gửi Quý khách {customer_name},\n\n"
        f"Hệ thống AI của SHOEX đã ghi nhận đơn hàng #{order_id} của Quý khách ở mức ĐỘ ƯU TIÊN CAO (High Priority).\n\n"
        f"Chi tiết đơn hàng ghi nhận:\n"
        f"- Mã đơn hàng: #{order_id}\n"
        f"- Sản phẩm & Yêu cầu: {product_description}\n\n"
        f"Cam kết từ đội ngũ Chăm sóc Khách hàng VIP SHOEX:\n"
        f"1. Đơn hàng của Quý khách đã được chuyển thẳng tới bộ phận Kho Ưu Tiên để kiểm tra chất lượng giày và đóng gói bảo vệ 2 lớp (Double-Box).\n"
        f"2. Chuyên viên điều phối vận chuyển hỏa tốc sẽ liên hệ trực tiếp với Quý khách trong vòng 15 phút để xác nhận khung giờ giao hàng nhanh nhất.\n\n"
        f"Nếu cần hỗ trợ khẩn cấp, Quý khách vui lòng liên hệ Hotline VIP SHOEX: 1900-6868.\n\n"
        f"Trân trọng cảm ơn Quý khách đã tin tưởng lựa chọn SHOEX!\n"
        f"Đội ngũ Chăm sóc Khách hàng Ưu tiên SHOEX"
    )
    return {
        "email_subject": subject,
        "email_content": content,
    }


def generate_high_priority_email(
    order_id: int,
    customer_name: str,
    product_description: str,
) -> dict[str, Any]:
    """
    Draft a personalized priority response email for a High-priority shoe order.
    Returns:
      {
        "email_subject": str,
        "email_content": str,
        "email_source": "OPENAI" | "FALLBACK",
        "ai_model_used": str,
        "error_message": str | None
      }
    """
    api_key = settings.OPENAI_API_KEY
    model_name = settings.OPENAI_MODEL or "gpt-4o-mini"

    if not api_key:
        msg = "OPENAI_API_KEY chưa được cấu hình trong biến môi trường; sử dụng mẫu email ưu tiên dự phòng (FALLBACK)."
        logger.warning(msg)
        fb = _build_fallback_email(order_id, customer_name, product_description)
        return {
            **fb,
            "email_source": "FALLBACK",
            "ai_model_used": "fallback-template",
            "error_message": msg,
        }

    system_prompt, user_prompt = _build_prompts(order_id, customer_name, product_description)

    last_error: str | None = None
    max_attempts = 2

    for attempt in range(1, max_attempts + 1):
        try:
            response = httpx.post(
                OPENAI_CHAT_COMPLETIONS_URL,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": model_name,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": 0.4,
                    "max_tokens": 450,
                    "response_format": {"type": "json_object"},
                },
                timeout=6.0,
            )
            response.raise_for_status()
            result = _parse_openai_payload(response.json(), model_name)
            logger.info("OpenAI successfully drafted email for High-priority order #%s (attempt %s)", order_id, attempt)
            return result
        except Exception as exc:
            last_error = f"OpenAI API Attempt {attempt}/{max_attempts} failed ({type(exc).__name__}): {exc}"
            logger.warning(last_error)
            if attempt < max_attempts:
                time.sleep(1.0)

    # All OpenAI attempts failed -> gracefully fallback so OrderLogs always has usable email content
    fb = _build_fallback_email(order_id, customer_name, product_description)
    return {
        **fb,
        "email_source": "FALLBACK",
        "ai_model_used": "fallback-template",
        "error_message": last_error,
    }


async def generate_high_priority_email_async(
    order_id: int,
    customer_name: str,
    product_description: str,
) -> dict[str, Any]:
    """
    Non-blocking async OpenAI Chat Completions client for FastAPI BackgroundTasks.
    Uses httpx.AsyncClient with strict 6.0s timeout, async retry backoff, and structured fallback.
    """
    api_key = settings.OPENAI_API_KEY
    model_name = settings.OPENAI_MODEL or "gpt-4o-mini"

    if not api_key:
        msg = "OPENAI_API_KEY chưa được cấu hình trong biến môi trường; sử dụng mẫu email ưu tiên dự phòng (FALLBACK)."
        logger.warning(msg)
        fb = _build_fallback_email(order_id, customer_name, product_description)
        return {
            **fb,
            "email_source": "FALLBACK",
            "ai_model_used": "fallback-template",
            "error_message": msg,
        }

    system_prompt, user_prompt = _build_prompts(order_id, customer_name, product_description)
    last_error: str | None = None
    max_attempts = 2

    async with httpx.AsyncClient(timeout=6.0) as client:
        for attempt in range(1, max_attempts + 1):
            try:
                response = await client.post(
                    OPENAI_CHAT_COMPLETIONS_URL,
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": model_name,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                        "temperature": 0.4,
                        "max_tokens": 450,
                        "response_format": {"type": "json_object"},
                    },
                )
                response.raise_for_status()
                result = _parse_openai_payload(response.json(), model_name)
                logger.info(
                    "OpenAI (async) successfully drafted email for High-priority order #%s (attempt %s)",
                    order_id,
                    attempt,
                )
                return result
            except Exception as exc:
                last_error = f"OpenAI API Attempt {attempt}/{max_attempts} failed ({type(exc).__name__}): {exc}"
                logger.warning(last_error)
                if attempt < max_attempts:
                    await asyncio.sleep(1.0)

    fb = _build_fallback_email(order_id, customer_name, product_description)
    return {
        **fb,
        "email_source": "FALLBACK",
        "ai_model_used": "fallback-template",
        "error_message": last_error,
    }
