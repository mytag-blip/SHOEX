"""
Data for the admin "Giám sát Model AI" page (/admin/ml): offline evaluation reports of the two text
classifiers, live prediction statistics from the database, the recommender's leave-one-out evaluation and
"try it" playgrounds for live demos.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import BASE_DIR
from app.core.logging_config import logger

PRIORITY_REPORT = BASE_DIR / "ml_training" / "evaluation_report.json"
SENTIMENT_REPORT = BASE_DIR / "ml_training" / "sentiment_evaluation_report.json"
PRIORITY_LABELS = ["High", "Medium", "Low"]


def _read_report(path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        logger.warning("Không đọc được báo cáo model %s", path)
        return {}


def _model_cards(report: dict[str, Any]) -> dict[str, Any]:
    """Normalise one evaluation report for the template."""
    if not report:
        return {}
    best = report.get("selected_best_model", "")
    models = report.get("models_evaluation", {})
    best_eval = models.get(best, {})
    matrix = best_eval.get("confusion_matrix") or []
    labels = best_eval.get("confusion_matrix_labels") or []
    row_max = max((max(r) for r in matrix if r), default=1) or 1
    return {
        "best": best,
        "total_samples": report.get("total_samples"),
        "train_samples": report.get("train_samples"),
        "test_samples": report.get("test_samples"),
        "split": report.get("split_strategy", ""),
        "features": report.get("features") or best_eval.get("vectorizer", ""),
        "test_accuracy": best_eval.get("test_accuracy"),
        "test_macro_f1": best_eval.get("test_macro_f1"),
        "cv_mean": best_eval.get("cv_5fold_macro_f1_mean"),
        "cv_std": best_eval.get("cv_5fold_macro_f1_std"),
        "per_class": best_eval.get("per_class_metrics", {}),
        "matrix": matrix,
        "matrix_labels": labels,
        "matrix_max": row_max,
        "comparison": sorted(
            (
                {"name": name, "cv": m.get("cv_5fold_macro_f1_mean") or 0, "std": m.get("cv_5fold_macro_f1_std") or 0,
                 "test": m.get("test_macro_f1") or 0}
                for name, m in models.items()
            ),
            key=lambda x: x["cv"],
            reverse=True,
        ),
    }


def weekly_priority_distribution(db: Session, weeks: int = 12) -> list[dict[str, Any]]:
    """Orders per ISO week and predicted priority for the last `weeks` weeks (oldest first)."""
    from app.models import Order

    since = datetime.now() - timedelta(weeks=weeks)
    rows = db.execute(select(Order.created_at, Order.priority).where(Order.created_at >= since)).all()
    buckets: dict[str, Counter] = defaultdict(Counter)
    for created, priority in rows:
        if created is None:
            continue
        monday = (created - timedelta(days=created.weekday())).date()
        buckets[monday.isoformat()][priority] += 1
    out = []
    for week in sorted(buckets):
        c = buckets[week]
        out.append({"week": week, "label": datetime.fromisoformat(week).strftime("%d/%m"), "total": sum(c.values()),
                    **{p: c.get(p, 0) for p in PRIORITY_LABELS}})
    peak = max((w["total"] for w in out), default=1) or 1
    for w in out:
        w["height"] = round(w["total"] * 100 / peak, 1)
    return out


def priority_playground(text: str) -> dict[str, Any] | None:
    from app.ai.ml_classifier import get_priority_classifier

    if not text.strip():
        return None
    result = get_priority_classifier().predict(text)
    probs = result.get("probabilities") or {}
    return {
        "label": result["priority"],
        "confidence": round(float(result.get("confidence", 0)), 3),
        "bars": [{"label": p, "value": round(float(probs.get(p, 0)) * 100, 1)} for p in PRIORITY_LABELS],
    }


def sentiment_playground(text: str) -> dict[str, Any] | None:
    from app.ai import sentiment

    if not text.strip():
        return None
    res = sentiment.analyze_one(text)
    if not res:
        return None
    return {
        "label": res["label"],
        "label_vi": res["label_vi"],
        "confidence": res["confidence"],
        "bars": [
            {"label": sentiment.LABEL_VI[k], "key": k, "value": round(res["probabilities"].get(k, 0) * 100, 1)}
            for k in ("positive", "neutral", "negative")
        ],
    }


def get_monitoring_data(db: Session, product_id: int | None = None) -> dict[str, Any]:
    from app.ai import recommender, sentiment
    from app.models import Product, ProductReview

    reviews = db.scalars(select(ProductReview)).unique().all()
    try:
        rec_eval = recommender.evaluate(db)
        model = recommender.get_model(db)
        products = db.scalars(select(Product).where(Product.is_active == True).order_by(Product.name)).all()  # noqa: E712
        chosen = product_id or (products[0].product_id if products else None)
        idx = model.index(chosen) if chosen else None
        neighbours = []
        if idx is not None:
            for pid, score in model.recommend([chosen], k=5, weights=recommender.SIMILAR_WEIGHTS):
                j = model.index(pid)
                neighbours.append({
                    "product": next((p for p in products if p.product_id == pid), None),
                    "score": round(score, 3),
                    "content": round(float(model.content_sim[idx, j]), 3),
                    "copurchase": round(float(model.copurchase[idx, j]), 3),
                    "popularity": round(float(model.popularity[j]), 3),
                })
    except Exception:
        logger.exception("Recommender evaluation failed")
        rec_eval, products, chosen, neighbours = None, [], None, []

    return {
        "priority": _model_cards(_read_report(PRIORITY_REPORT)),
        "sentiment": _model_cards(_read_report(SENTIMENT_REPORT)),
        "sentiment_live": sentiment.summarize(reviews) if reviews else None,
        "weekly": weekly_priority_distribution(db),
        "recommender": rec_eval,
        "rec_products": products,
        "rec_chosen": chosen,
        "rec_neighbours": neighbours,
    }
