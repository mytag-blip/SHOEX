"""
Runtime Machine Learning Classifier for SHOEX (ASM Module 2).
Loads pre-trained TfidfVectorizer and Classifier from .pkl files in app/ai/artifacts/
using a thread-safe Singleton pattern.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import joblib

from app.ai.preprocessor import clean_order_text
from app.core.logging_config import logger

ARTIFACTS_DIR = Path(__file__).resolve().parent / "artifacts"
VECTORIZER_PKL = ARTIFACTS_DIR / "tfidf_vectorizer.pkl"
MODEL_PKL = ARTIFACTS_DIR / "priority_model.pkl"

VALID_PRIORITIES = {"High", "Medium", "Low"}


class OrderPriorityClassifier:
    """Singleton wrapper around the trained scikit-learn .pkl artifacts."""

    def __init__(self) -> None:
        if not VECTORIZER_PKL.is_file() or not MODEL_PKL.is_file():
            raise FileNotFoundError(
                f"Missing ML artifacts (.pkl) in {ARTIFACTS_DIR}. "
                "Run `python ml_training/train_priority_model.py` first."
            )
        self.vectorizer = joblib.load(VECTORIZER_PKL)
        self.model = joblib.load(MODEL_PKL)
        self.model_name = type(self.model).__name__
        self.vectorizer_name = type(self.vectorizer).__name__
        logger.info(
            "Loaded ML Priority Classifier from .pkl (%s + %s)",
            self.vectorizer_name,
            self.model_name,
        )

    def predict(self, product_description: str) -> dict[str, Any]:
        """
        Vectorize product_description and predict order priority ('High' | 'Medium' | 'Low').
        Returns priority label, confidence score, class probabilities, and model metadata.
        """
        cleaned = clean_order_text(product_description)
        if not cleaned:
            return {
                "priority": "Low",
                "confidence": 1.0,
                "probabilities": {"High": 0.0, "Medium": 0.0, "Low": 1.0},
                "model_name": self.model_name,
                "vectorizer_name": self.vectorizer_name,
            }

        features = self.vectorizer.transform([cleaned])
        predicted_label = str(self.model.predict(features)[0])
        if predicted_label not in VALID_PRIORITIES:
            predicted_label = "Low"

        probabilities: dict[str, float] = {}
        confidence = 1.0
        if hasattr(self.model, "predict_proba"):
            proba_row = self.model.predict_proba(features)[0]
            classes = list(self.model.classes_)
            for cls_name, prob in zip(classes, proba_row):
                probabilities[str(cls_name)] = round(float(prob), 4)
            confidence = probabilities.get(predicted_label, 1.0)

        return {
            "priority": predicted_label,
            "confidence": confidence,
            "probabilities": probabilities,
            "model_name": self.model_name,
            "vectorizer_name": self.vectorizer_name,
        }


@lru_cache(maxsize=1)
def get_priority_classifier() -> OrderPriorityClassifier:
    return OrderPriorityClassifier()


def predict_order_priority(product_description: str) -> str:
    """Convenience function returning 'High', 'Medium', or 'Low'."""
    result = get_priority_classifier().predict(product_description)
    return str(result["priority"])
