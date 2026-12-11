"""
Unit & Generalization Tests for SHOEX ML Priority Classifier (.pkl) (ASM Module 2).
"""
from __future__ import annotations

import json
import unittest
from pathlib import Path

from app.ai.ml_classifier import MODEL_PKL, VECTORIZER_PKL, get_priority_classifier

ROOT_DIR = Path(__file__).resolve().parent.parent


class TestMLPriorityClassifier(unittest.TestCase):
    def test_pkl_artifacts_exist_and_load(self) -> None:
        self.assertTrue(VECTORIZER_PKL.is_file(), f"Missing {VECTORIZER_PKL}")
        self.assertTrue(MODEL_PKL.is_file(), f"Missing {MODEL_PKL}")
        clf = get_priority_classifier()
        self.assertIn(clf.model_name, {"RandomForestClassifier", "LogisticRegression", "DecisionTreeClassifier"})
        self.assertIn(clf.vectorizer_name, {"TfidfVectorizer", "CountVectorizer"})

    def test_evaluation_report_has_valid_metrics(self) -> None:
        report_path = ROOT_DIR / "ml_training" / "evaluation_report.json"
        self.assertTrue(report_path.is_file())
        data = json.loads(report_path.read_text(encoding="utf-8"))
        self.assertEqual(data["total_samples"], 900)
        self.assertEqual(data["train_samples"], 720)
        self.assertEqual(data["test_samples"], 180)
        self.assertIn("count_vectorizer_comparison", data)
        for model_name in ("RandomForestClassifier", "LogisticRegression", "DecisionTreeClassifier"):
            self.assertIn(model_name, data["models_evaluation"])
            m = data["models_evaluation"][model_name]
            self.assertGreaterEqual(m["test_macro_f1"], 0.85)
            self.assertEqual(len(m["confusion_matrix"]), 3)
            for cls_lbl in ("High", "Medium", "Low"):
                self.assertIn("precision", m["per_class_metrics"][cls_lbl])
                self.assertIn("recall", m["per_class_metrics"][cls_lbl])
                self.assertIn("f1_score", m["per_class_metrics"][cls_lbl])

    def test_predict_high_medium_low_priorities(self) -> None:
        clf = get_priority_classifier()

        high_res = clf.predict(
            "Air Jordan 1 Retro High OG Chicago (Size 42) x3 đôi. Khách VIP yêu cầu giao gấp hỏa tốc trong ngày trước 17h để làm quà tặng sự kiện!"
        )
        self.assertEqual(high_res["priority"], "High")

        med_res = clf.predict(
            "Nike Air Zoom Pegasus 40 (Size 41, Đen Trắng) x1 đôi. Giao trong giờ hành chính từ 9h đến 16h tại văn phòng, vui lòng gọi trước 15 phút."
        )
        self.assertEqual(med_res["priority"], "Medium")

        low_res = clf.predict(
            "Bitis Hunter Street Vintage (Size 38, Kem Vintage) x1 đôi. Đơn hàng giao tiêu chuẩn tiết kiệm, không gấp, gửi ở quầy lễ tân chung cư."
        )
        self.assertEqual(low_res["priority"], "Low")

    def test_product_agnostic_and_bilingual_generalization(self) -> None:
        """Verify no product-name leakage and proper generalization on unseen Vietnamese & English inputs."""
        clf = get_priority_classifier()

        # Luxury shoe with standard shipping should be Low, NOT High
        self.assertEqual(
            clf.predict("Air Jordan 1 Retro High OG Chicago (Size 42, Đỏ Trắng Đen) x1 đôi - Tổng 5.500.000đ. Giao hàng tiêu chuẩn.")["priority"],
            "Low",
        )
        # Budget shoe with VIP urgent note should be High, NOT Low
        self.assertEqual(
            clf.predict("Bitis Hunter Street Vintage (Size 39, Kem Vintage) x1 đôi. Ghi chú khách hàng: Khách VIP cần giao gấp hỏa tốc ngay trong hôm nay!")["priority"],
            "High",
        )
        # English unseen prompts
        self.assertEqual(clf.predict("Urgent express shipping today VIP customer")["priority"], "High")
        self.assertEqual(clf.predict("Deliver during office hours 9am-5pm please call before arrival")["priority"], "Medium")
        self.assertEqual(clf.predict("Standard cheap delivery no rush")["priority"], "Low")
        # Empty text fallback
        self.assertEqual(clf.predict("")["priority"], "Low")


if __name__ == "__main__":
    unittest.main()
