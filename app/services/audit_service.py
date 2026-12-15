"""
Admin audit trail.

AuditMiddleware records, after the response is built:
- every POST under /admin (create / update / delete / toggle ...) with its outcome, taken from the flash
  message the handler left ("success" or "error") or the HTTP status (403 = refused, CSRF or role)
- every GET under /admin refused with 403 (a staff account trying a page outside its role)
It never stores form bodies (passwords, personal data); the flash message is the human summary.
Writing the log can never break the admin request: failures are only logged.
"""
from __future__ import annotations

import re
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from app.core.database import get_db
from app.core.logging_config import logger
from app.models.audit import AdminAuditLog

_PATH_RE = re.compile(r"^/admin/([a-z-]+)(?:/(\d+))?(?:/([a-z-]+))?")
OUTCOMES = ("success", "error", "denied")


def describe(path: str) -> tuple[str | None, str | None, str | None]:
    m = _PATH_RE.match(path)
    if not m:
        return None, None, None
    return m.group(1), m.group(2), m.group(3)


def record(db: Session, *, user: dict[str, Any] | None, method: str, path: str, status_code: int,
           outcome: str, detail: str | None, ip: str | None) -> AdminAuditLog:
    entity, entity_id, action = describe(path)
    entry = AdminAuditLog(
        user_id=(user or {}).get("user_id"),
        user_email=((user or {}).get("email") or "")[:150],
        role=((user or {}).get("role") or "")[:20],
        method=method[:10],
        path=path[:300],
        entity=entity,
        entity_id=entity_id,
        action=action,
        outcome=outcome,
        status_code=status_code,
        detail=(detail or "")[:500] or None,
        ip_address=(ip or "")[:45] or None,
    )
    db.add(entry)
    db.commit()
    return entry


def list_entries(db: Session, *, outcome: str | None = None, user_query: str | None = None,
                 limit: int = 50, offset: int = 0) -> tuple[list[AdminAuditLog], int]:
    stmt = select(AdminAuditLog)
    count = select(func.count()).select_from(AdminAuditLog)
    if outcome in OUTCOMES:
        stmt = stmt.where(AdminAuditLog.outcome == outcome)
        count = count.where(AdminAuditLog.outcome == outcome)
    if user_query:
        like = f"%{user_query.strip()[:60]}%"
        stmt = stmt.where(AdminAuditLog.user_email.like(like))
        count = count.where(AdminAuditLog.user_email.like(like))
    rows = db.scalars(stmt.order_by(AdminAuditLog.audit_id.desc()).offset(offset).limit(limit)).all()
    return list(rows), db.scalar(count) or 0


def outcome_counts(db: Session) -> dict[str, int]:
    return {o: n for o, n in db.execute(
        select(AdminAuditLog.outcome, func.count()).group_by(AdminAuditLog.outcome)).all()}


class AuditMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        # flashes left from earlier requests (not shown yet) must not decide this request's outcome
        flashes_before = len((request.scope.get("session") or {}).get("_flashes") or [])
        response = await call_next(request)
        path = request.url.path
        if not path.startswith("/admin"):
            return response
        method = request.method.upper()
        if method != "POST" and response.status_code != 403:
            return response
        try:
            session = request.scope.get("session") or {}
            user = None
            if session.get("user_id"):
                user = {"user_id": int(session["user_id"]), "email": session.get("email", ""),
                        "role": session.get("role", "")}
            flashes = (session.get("_flashes") or [])[flashes_before:]
            ok = next((f for f in flashes if f.get("category") == "success"), None)
            err = next((f for f in flashes if f.get("category") == "error"), None)
            if response.status_code == 403:
                outcome, detail = "denied", "Bị từ chối (sai quyền hoặc thiếu CSRF token)"
            elif response.status_code >= 400:
                outcome, detail = "error", f"HTTP {response.status_code}"
            elif ok is not None:  # a success message wins over a follow-up reminder
                outcome, detail = "success", ok.get("message")
            elif err is not None:
                outcome, detail = "error", err.get("message")
            else:
                outcome, detail = "success", None
            if user is None and outcome != "denied":
                return response  # anonymous POSTs are redirected to /login and change nothing
            ip = request.client.host if request.client else None
            await run_in_threadpool(self._write, request, user, method, path, response.status_code, outcome, detail, ip)
        except Exception:  # the audit trail must never break the admin page
            logger.exception("Audit log failed for %s %s", method, path)
        return response

    @staticmethod
    def _write(request: Request, user, method, path, status_code, outcome, detail, ip) -> None:
        provider = request.app.dependency_overrides.get(get_db, get_db)  # honours the test database
        gen = provider()
        db = next(gen)
        try:
            record(db, user=user, method=method, path=path, status_code=status_code,
                   outcome=outcome, detail=detail, ip=ip)
        finally:
            gen.close()
