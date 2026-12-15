"""
COD order risk scoring ("bom hàng" = cash-on-delivery order refused / cancelled) for SHOEX.

Two layers, both computed only from what was known WHEN the order was placed (no future leakage):

1. Explainable rule score 0-100 from risk factors an operator understands (new customer with a large COD
   order, past cancellations, night-time order, missing phone/address, unusually many pairs...),
   minus a bonus for loyal customers.
2. A LogisticRegression trained on finished COD orders (Completed = delivered, Cancelled = refused),
   evaluated with a time-based split (train on older 80%, test on the newest 20%) using ROC-AUC.
   The ML probability is blended into the score only when its test AUC >= ML_MIN_AUC; otherwise the
   page says so and the rule score is used alone.
"""
from __future__ import annotations

import bisect
import math
import re
import threading
import time
from collections import defaultdict
from datetime import datetime
from typing import Any

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.preprocessing import StandardScaler
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging_config import logger

ML_MIN_AUC = 0.65
CACHE_SECONDS = 600
HIGH, MEDIUM = 50, 30
PAIRS_RE = re.compile(r"x\s*(\d+)\s*đôi", re.IGNORECASE)
FEATURES = ["log_amount", "pairs", "night", "weekend", "new_customer", "prior_orders", "prior_cancels",
            "prior_cancel_rate", "missing_contact", "urgent_note"]
URGENT_WORDS = ("gấp", "hỏa tốc", "ngay trong ngày", "trong ngày")


def _pairs(description: str | None) -> int:
    found = [int(x) for x in PAIRS_RE.findall(description or "")]
    return sum(found) if found else 1


def _identity(o: Any) -> str | None:
    if o.user_id:
        return f"u{o.user_id}"
    if o.customer_phone:
        return f"p{o.customer_phone.strip()}"
    if o.customer_email:
        return f"e{o.customer_email.strip().lower()}"
    return None


def _features(o: Any, history: dict[str, list[str]]) -> dict[str, float]:
    ident = _identity(o)
    past = history.get(ident, []) if ident else []
    finished = [s for s in past if s in ("Completed", "Cancelled")]
    cancels = sum(1 for s in past if s == "Cancelled")
    created = o.created_at
    text = (o.product_description or "").lower()
    return {
        "log_amount": math.log1p(float(o.total_amount or 0)),
        "amount": float(o.total_amount or 0),
        "pairs": float(_pairs(o.product_description)),
        "night": 1.0 if created and (created.hour >= 23 or created.hour < 5) else 0.0,
        "weekend": 1.0 if created and created.weekday() >= 5 else 0.0,
        "new_customer": 1.0 if not past else 0.0,
        "prior_orders": float(len(past)),
        "prior_completed": float(sum(1 for s in past if s == "Completed")),
        "prior_cancels": float(cancels),
        "prior_cancel_rate": cancels / len(finished) if finished else 0.0,
        "missing_contact": 1.0 if not (o.customer_phone and o.shipping_address) else 0.0,
        "urgent_note": 1.0 if any(w in text for w in URGENT_WORDS) else 0.0,
    }


def rule_score(f: dict[str, float]) -> tuple[int, list[str]]:
    """Explainable 0-100 score and the reasons that raised or lowered it."""
    score, reasons = 0, []
    if f["new_customer"] and f["amount"] >= 5_000_000:
        score += 20
        reasons.append("Khách mới, đơn COD trên 5 triệu")
    elif f["new_customer"]:
        score += 5
        reasons.append("Khách mua lần đầu")
    if f["prior_cancels"] >= 2:
        score += 35
        reasons.append(f"Đã từng hủy {int(f['prior_cancels'])} đơn")
    elif f["prior_cancels"] == 1:
        score += 15
        reasons.append("Đã từng hủy 1 đơn")
    if f["prior_orders"] >= 3 and f["prior_cancel_rate"] > 0.3:
        score += 15
        reasons.append(f"Tỉ lệ hủy {round(f['prior_cancel_rate'] * 100)}%")
    if f["amount"] >= 8_000_000:
        score += 10
        reasons.append("Giá trị đơn trên 8 triệu")
    if f["pairs"] >= 4:
        score += 10
        reasons.append(f"Đặt {int(f['pairs'])} đôi cùng lúc")
    if f["night"]:
        score += 10
        reasons.append("Đặt lúc nửa đêm")
    if f["missing_contact"]:
        score += 20
        reasons.append("Thiếu số điện thoại/địa chỉ")
    if f["prior_completed"] >= 3 and f["prior_cancels"] == 0:
        score -= 20
        reasons.append(f"Khách quen: {int(f['prior_completed'])} đơn giao thành công")
    return max(0, min(100, score)), reasons


def level_of(score: int) -> tuple[str, str]:
    if score >= HIGH:
        return "high", "Rủi ro cao"
    if score >= MEDIUM:
        return "medium", "Cần gọi xác nhận"
    return "low", "Thấp"


_lock = threading.Lock()
_cache: dict[int, dict[str, Any]] = {}


def _train(db: Session) -> dict[str, Any]:
    from app.models import Order

    orders = db.scalars(select(Order).order_by(Order.created_at, Order.order_id)).all()
    history: dict[str, list[str]] = defaultdict(list)
    X, y, rule_scores, statuses = [], [], [], []
    for o in orders:  # chronological: features only see earlier orders
        f = _features(o, history)
        if o.payment_method == "COD" and o.status in ("Completed", "Cancelled"):
            X.append([f[k] for k in FEATURES])
            y.append(1 if o.status == "Cancelled" else 0)
            rule_scores.append(rule_score(f)[0])
            statuses.append(o.status)
        ident = _identity(o)
        if ident:
            history[ident].append(o.status)

    result: dict[str, Any] = {"samples": len(y), "built_at": time.time(), "model": None,
                              "scaler": None, "auc_ml": None, "auc_rule": None, "use_ml": False,
                              "base_rate": round(sum(y) / len(y), 3) if y else None, "buckets": []}
    if len(y) < 50 or len(set(y)) < 2:
        return result
    X_arr, y_arr, r_arr = np.array(X), np.array(y), np.array(rule_scores)
    split = int(len(y_arr) * 0.8)
    scaler = StandardScaler().fit(X_arr[:split])
    model = LogisticRegression(max_iter=1000, class_weight="balanced").fit(scaler.transform(X_arr[:split]), y_arr[:split])
    y_test = y_arr[split:]
    if len(set(y_test)) == 2:
        result["auc_ml"] = round(float(roc_auc_score(y_test, model.predict_proba(scaler.transform(X_arr[split:]))[:, 1])), 3)
        result["auc_rule"] = round(float(roc_auc_score(y_test, r_arr[split:])), 3)
    # refit on everything for live scoring
    scaler_all = StandardScaler().fit(X_arr)
    result["model"] = LogisticRegression(max_iter=1000, class_weight="balanced").fit(scaler_all.transform(X_arr), y_arr)
    result["scaler"] = scaler_all
    result["use_ml"] = bool(result["auc_ml"] and result["auc_ml"] >= ML_MIN_AUC)
    result["coefficients"] = sorted(
        ({"feature": k, "weight": round(float(w), 3)} for k, w in zip(FEATURES, result["model"].coef_[0])),
        key=lambda x: -abs(x["weight"]),
    )
    for name, lo, hi in (("Thấp", 0, MEDIUM), ("Cần gọi xác nhận", MEDIUM, HIGH), ("Rủi ro cao", HIGH, 101)):
        mask = (r_arr >= lo) & (r_arr < hi)
        n = int(mask.sum())
        result["buckets"].append({"name": name, "orders": n,
                                  "cancel_rate": round(float(y_arr[mask].mean()) * 100, 1) if n else None})
    return result


_training: set[int] = set()


def _placeholder() -> dict[str, Any]:
    return {"samples": 0, "built_at": 0.0, "model": None, "scaler": None, "auc_ml": None, "auc_rule": None,
            "use_ml": False, "base_rate": None, "buckets": [], "coefficients": [], "training": True}


def _train_in_background(bind: Any, key: int) -> None:
    from sqlalchemy.orm import sessionmaker

    def run() -> None:
        try:
            with sessionmaker(bind=bind, autoflush=False)() as session:
                started = time.perf_counter()
                state = _train(session)
            with _lock:
                _cache[key] = state
            logger.info("COD risk model trained in background on %s orders in %.0f ms", state["samples"],
                        (time.perf_counter() - started) * 1000)
        except Exception:
            logger.exception("Background COD risk training failed")
        finally:
            with _lock:
                _training.discard(key)

    threading.Thread(target=run, name="cod-risk-training", daemon=True).start()


def get_state(db: Session, force: bool = False, wait: bool = False) -> dict[str, Any]:
    """
    Cached model state. Never blocks a page on training (it took ~5 s on 10k orders): a missing or stale
    model is (re)trained in a background thread while the rule-based score keeps working. SQLite (tests,
    local preview) trains inline because its single shared connection is not thread-safe.
    """
    bind = db.get_bind()
    key = id(bind)
    inline = wait or bind.dialect.name == "sqlite"
    with _lock:
        state = _cache.get(key)
        fresh = state is not None and time.time() - state["built_at"] <= CACHE_SECONDS
        if fresh and not force:
            return state
        if not inline:
            if key not in _training:
                _training.add(key)
                _train_in_background(bind, key)
            return state if state is not None else _placeholder()
    started = time.perf_counter()
    state = _train(db)
    with _lock:
        _cache[key] = state
    logger.info("COD risk model rebuilt on %s orders in %.0f ms", state["samples"], (time.perf_counter() - started) * 1000)
    return state


def clear_cache() -> None:
    with _lock:
        _cache.clear()


def score_orders(db: Session, orders: list[Any]) -> dict[int, dict[str, Any]]:
    """order_id -> {score, level, label, reasons, ml_probability} for COD orders (others are skipped)."""
    from app.models import Order

    state = get_state(db)
    cod_orders = [o for o in orders if o.payment_method == "COD"]
    if not cod_orders:
        return {}
    # one query for every customer's order history, then binary search "orders placed before this one"
    timeline: dict[str, list[tuple[datetime, int, str]]] = defaultdict(list)
    for oid, uid, phone, email, created, status in db.execute(
        select(Order.order_id, Order.user_id, Order.customer_phone, Order.customer_email, Order.created_at, Order.status)
    ).all():
        ident = f"u{uid}" if uid else f"p{phone.strip()}" if phone else f"e{email.strip().lower()}" if email else None
        if ident and created:
            timeline[ident].append((created, oid, status))
    for events in timeline.values():
        events.sort()

    out: dict[int, dict[str, Any]] = {}
    for o in cod_orders:
        ident = _identity(o)
        past: list[str] = []
        if ident and o.created_at:
            events = timeline.get(ident, [])
            cut = bisect.bisect_left(events, (o.created_at, o.order_id, ""))
            past = [status for _c, _id, status in events[:cut]]
        f = _features(o, {ident: past} if ident else {})
        score, reasons = rule_score(f)
        prob = None
        if state["model"] is not None:
            prob = float(state["model"].predict_proba(state["scaler"].transform([[f[k] for k in FEATURES]]))[0, 1])
            if state["use_ml"]:
                score = round(0.5 * score + 0.5 * prob * 100)
        level, label = level_of(score)
        out[o.order_id] = {"score": score, "level": level, "label": label, "reasons": reasons,
                           "ml_probability": round(prob, 3) if prob is not None else None}
    return out
