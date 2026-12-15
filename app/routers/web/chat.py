"""Web endpoint for the storefront chat widget ("Trợ lý SHOEX")."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.ai import chatbot
from app.core import cache
from app.core.database import get_db
from app.core.logging_config import logger
from app.core.security import get_current_session_user, verify_csrf_token

router = APIRouter(tags=["Web Chat"])

RATE_LIMIT = 20  # messages
RATE_WINDOW = 300  # seconds


def _allowed(key: str) -> bool:
    # shared backend: with REDIS_URL the limit holds across workers / serverless instances
    allowed, _remaining, _reset = cache.hit("chat:" + key, RATE_LIMIT, RATE_WINDOW)
    return allowed


def reset_rate_limit() -> None:
    cache.reset()


@router.post("/chat", dependencies=[Depends(verify_csrf_token)])
async def chat(request: Request, db: Session = Depends(get_db)):
    try:
        payload = await request.json()
    except ValueError:
        return JSONResponse({"error": "Dữ liệu không hợp lệ."}, status_code=400)
    if not isinstance(payload, dict):
        return JSONResponse({"error": "Dữ liệu không hợp lệ."}, status_code=400)
    user = get_current_session_user(request)
    key = f"u{user['user_id']}" if user else f"s{request.session.get('csrf_token', '')}|{request.client.host if request.client else ''}"
    if not _allowed(key):
        return JSONResponse({"reply": "Bạn nhắn hơi nhanh 😅 Vui lòng đợi vài phút rồi hỏi tiếp, hoặc gọi hotline 1900 6868.",
                             "products": [], "suggestions": [], "links": []}, status_code=429)
    history = payload.get("history") if isinstance(payload.get("history"), list) else []
    try:
        result = chatbot.answer(db, str(payload.get("message", "")), history, user["user_id"] if user else None)
    except Exception:
        logger.exception("Chatbot failed")
        result = {"reply": "Xin lỗi, trợ lý đang bận. Bạn vui lòng thử lại sau hoặc gọi hotline 1900 6868.",
                  "products": [], "suggestions": [], "links": [], "source": "error"}
    return JSONResponse(result)
