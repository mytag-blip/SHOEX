"""
Runtime review Sentiment Analysis for SHOEX.
Loads the sklearn Pipeline trained by ml_training/train_sentiment_model.py (TF-IDF word + char n-grams ->
LogisticRegression) once, and labels review comments as positive / neutral / negative with a confidence.
If the artifact is missing the feature degrades gracefully (returns None) instead of breaking pages.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import joblib

from app.core.logging_config import logger

MODEL_PATH = Path(__file__).resolve().parent / "artifacts" / "sentiment_model.pkl"

LABEL_VI = {"positive": "Tích cực", "neutral": "Trung tính", "negative": "Tiêu cực"}


@lru_cache(maxsize=1)
def _load_pipeline() -> Any | None:
    if not MODEL_PATH.is_file():
        logger.warning("Sentiment model not found at %s (run ml_training/train_sentiment_model.py)", MODEL_PATH)
        return None
    pipeline = joblib.load(MODEL_PATH)
    logger.info("Loaded review sentiment model (%s)", type(pipeline.named_steps["clf"]).__name__)
    return pipeline


def is_available() -> bool:
    return _load_pipeline() is not None


def analyze(texts: list[str]) -> list[dict[str, Any] | None]:
    """[{'label': 'negative', 'label_vi': 'Tiêu cực', 'confidence': 0.91, 'probabilities': {...}}, ...]"""
    pipeline = _load_pipeline()
    if pipeline is None or not texts:
        return [None] * len(texts)
    probas = pipeline.predict_proba(texts)
    classes = [str(c) for c in pipeline.classes_]
    results = []
    for row in probas:
        best = int(row.argmax())
        label = classes[best]
        results.append(
            {
                "label": label,
                "label_vi": LABEL_VI.get(label, label),
                "confidence": round(float(row[best]), 3),
                "probabilities": {c: round(float(p), 3) for c, p in zip(classes, row)},
            }
        )
    return results


def analyze_one(text: str) -> dict[str, Any] | None:
    return analyze([text])[0]


def rating_to_label(rating: int) -> str:
    return "positive" if rating >= 4 else "neutral" if rating == 3 else "negative"


def annotate_reviews(reviews: list[Any]) -> dict[int, dict[str, Any]]:
    """review_id -> sentiment + 'mismatch' (stars say one thing, the words say the opposite)."""
    results = analyze([r.comment for r in reviews])
    out: dict[int, dict[str, Any]] = {}
    for review, res in zip(reviews, results):
        if res is None:
            continue
        stars = rating_to_label(review.rating)
        res = dict(res)
        res["mismatch"] = {stars, res["label"]} == {"positive", "negative"}
        out[review.review_id] = res
    return out


def summarize(reviews: list[Any]) -> dict[str, Any] | None:
    """Share of positive / neutral / negative comments + agreement with the star ratings."""
    annotated = annotate_reviews(reviews)
    if not annotated:
        return None
    total = len(annotated)
    counts = {k: sum(1 for a in annotated.values() if a["label"] == k) for k in LABEL_VI}
    agree = sum(
        1 for r in reviews if r.review_id in annotated and annotated[r.review_id]["label"] == rating_to_label(r.rating)
    )
    return {
        "total": total,
        "counts": counts,
        "percent": {k: round(v * 100 / total) for k, v in counts.items()},
        "agreement_with_stars": round(agree / total, 3),
        "mismatches": sum(1 for a in annotated.values() if a["mismatch"]),
    }
