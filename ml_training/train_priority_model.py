"""
Offline Machine Learning Training & Evaluation Script for SHOEX (ASM Module 2).
- Generates a structured 540-sample shoe e-commerce order dataset with clear
  ground-truth labeling rules for High, Medium, and Low priority orders.
- Performs an 80/20 Stratified Train/Test Split (random_state=42) and 5-Fold CV.
- Evaluates TfidfVectorizer & CountVectorizer across the 3 ASM-allowed models:
    1. RandomForestClassifier
    2. LogisticRegression
    3. DecisionTreeClassifier
- Computes real Precision, Recall, F1-score, Accuracy, and 3x3 Confusion Matrix
  on the held-out Test set (no fabricated metrics).
- Exports the trained vectorizer and model to .pkl files in app/ai/artifacts/
  and writes ml_training/evaluation_report.json.
"""
from __future__ import annotations

import csv
import json
import random
import sys
from pathlib import Path

import joblib
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import CountVectorizer, TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.tree import DecisionTreeClassifier

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from app.ai.preprocessor import clean_order_text

DATASET_PATH = ROOT_DIR / "ml_training" / "dataset" / "shoe_orders_training.csv"
ARTIFACTS_DIR = ROOT_DIR / "app" / "ai" / "artifacts"
REPORT_PATH = ROOT_DIR / "ml_training" / "evaluation_report.json"


def generate_training_dataset(output_path: Path) -> list[dict[str, str]]:
    """
    Build a balanced 540-row dataset (180 High, 180 Medium, 180 Low) representing
    realistic SHOEX shoe e-commerce orders and ASM direct test prompts.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    rng = random.Random(42)

    high_products = [
        "Air Jordan 1 Retro High OG Chicago",
        "Nike LeBron XXI Akoya Limited Edition",
        "Adidas Ultraboost Light Pro Marathon",
        "Nike Air Zoom Alphafly Next% 3",
        "New Balance 550 Collab Limited",
        "Nike Mercurial Vapor 15 Pro TF",
        "Giày bóng rổ Jordan Tatum 2 VIP",
        "Đơn sỉ đại lý Nike Air Force 1 07 Low",
    ]
    medium_products = [
        "Nike Air Zoom Pegasus 40",
        "Adidas Ultraboost Light",
        "Nike Air Force 1 07 Low",
        "New Balance 550 White Green",
        "Adidas Predator Accuracy.3 TF",
        "Nike Mercurial Vapor 15 Academy TF",
        "Clarks Tilden Walk Derby Leather",
    ]
    low_products = [
        "Bitis Hunter Street Vintage",
        "Giày Sneaker Canvas Basic",
        "Dép Sandal Thể Thao Đi Mưa",
        "Giày lười vải slip-on thường ngày",
        "Bitis Hunter Core Classic",
        "Phụ kiện dây giày và lót giày thể thao",
        "Giày chạy bộ cơ bản luyện tập nhẹ",
    ]

    sizes = ["38", "39", "40", "41", "42", "43", "44"]
    colors = ["Đỏ Trắng Đen", "Đen Trắng", "Trắng Tinh", "Kem Ánh Kim", "Xanh Navy", "Nâu Bò", "Kem Vintage"]

    high_contexts = [
        "Khách VIP yêu cầu giao gấp hỏa tốc trong ngày trước 17h để kịp làm quà tặng sinh nhật sếp.",
        "Đơn hàng khẩn cấp urgent express cần giao ngay trong 2 giờ để kịp chuyến bay tối nay.",
        "Khách khiếu nại giao nhầm size giày, yêu cầu đổi trả gấp trong ngày để kịp thi đấu giải bóng rổ.",
        "Đơn sỉ số lượng lớn giá trị cao trên 10 triệu, khách VIP cần xuất kho ưu tiên hỏa tốc và bọc double-box.",
        "Giày bị lỗi bung keo và móp hộp khi nhận, khách hàng bức xúc yêu cầu bảo hành đổi mới ngay lập tức.",
        "Phiên bản giới hạn Limited Edition khách đặt cọc VIP, cần giao hỏa tốc trong buổi sáng và kiểm tra kỹ tem tag.",
        "Urgent high priority order: VIP customer requested immediate same-day express delivery for tournament event.",
        "Cần giao gấp ngay hôm nay cho sự kiện khai trương, đơn hàng ưu tiên cao thanh toán chuyển khoản 100%.",
        "Đơn hàng mua 4 đôi tổng 18.500.000đ cho đội bóng, yêu cầu giao hỏa tốc khẩn cấp trước giờ bóng lăn.",
        "Khách hàng VIP hạng Kim Cương yêu cầu xử lý ưu tiên đặc biệt, giao nhanh trong ngày tại Quận 1.",
    ]

    medium_contexts = [
        "Giao trong giờ hành chính từ 9h đến 16h tại tòa nhà văn phòng, vui lòng gọi điện trước khi giao 15 phút.",
        "Nhờ shop bọc 2 lớp hộp bảo vệ double-box cẩn thận và kiểm tra kỹ đường chỉ may trước khi gửi hàng.",
        "Giao hàng vào buổi chiều sau 14h tại địa chỉ công ty, khách thanh toán COD khi kiểm tra đúng size giày.",
        "Đơn hàng mua đi làm công sở, vui lòng giao trong ngày làm việc từ thứ 2 đến thứ 6 giờ hành chính.",
        "Khách dặn shipper liên hệ số điện thoại trước 30 phút vì văn phòng trên tầng cao, cần đóng gói kỹ.",
        "Yêu cầu kiểm tra đúng màu sắc và size giày trước khi đóng gói, giao khung giờ hành chính buổi sáng.",
        "Standard office delivery requested during business hours 9am-5pm, please call customer before arrival.",
        "Đặt 1 đôi giày chạy bộ kèm hộp nguyên vẹn, hẹn giao giờ hành chính tại Quận Cầu Giấy.",
        "Vui lòng kèm phiếu bảo hành chính hãng trong hộp giày và giao cho khách vào khung giờ chiều.",
        "Khách yêu cầu đóng gói chống thấm nước và giao trong giờ làm việc tại ngân hàng.",
    ]

    low_contexts = [
        "Đơn hàng giao tiêu chuẩn tiết kiệm, không gấp, nhận hàng lúc nào cũng được trong tuần.",
        "Giao hàng tiết kiệm bình thường, nếu khách không có nhà có thể gửi ở quầy lễ tân hoặc bảo vệ chung cư.",
        "Mua đi dạo phố hằng ngày không vội, áp dụng mã miễn phí vận chuyển giao chậm tiêu chuẩn.",
        "Đơn hàng bình thường giao tiêu chuẩn 3-5 ngày, không có yêu cầu đóng gói đặc biệt.",
        "Khách chọn gói vận chuyển tiết kiệm chi phí thấp, thời gian giao linh hoạt lúc nào cũng nhận được.",
        "Low priority standard shipping: regular casual shoe order, no rush, leave at reception desk.",
        "Đặt mua đôi giày vải đi học thường ngày, giao tiêu chuẩn không cần gọi trước.",
        "Đơn hàng giá rẻ mua đợt khuyến mãi, giao hàng tiêu chuẩn cuối tuần hoặc tuần sau đều được.",
        "Không gấp, cứ giao theo lịch trình bưu cục thông thường, gửi ở tủ đồ thông minh của tòa nhà.",
        "Giao tiết kiệm tiêu chuẩn, đơn hàng cơ bản 1 đôi không có ghi chú đặc biệt.",
    ]

    rows: list[dict[str, str]] = []

    # 180 High samples
    for i in range(180):
        prod = high_products[i % len(high_products)]
        size = sizes[i % len(sizes)]
        color = colors[i % len(colors)]
        qty = rng.choice([1, 2, 3, 4, 5])
        total = rng.choice(["4.800.000đ", "5.500.000đ", "11.000.000đ", "14.500.000đ", "22.000.000đ"])
        ctx = high_contexts[i % len(high_contexts)]
        if i % 5 == 0:
            desc = f"{ctx} Sản phẩm: {prod} Size {size} ({color}) x{qty} đôi."
        else:
            desc = f"{prod} (Size {size}, {color}) x{qty} đôi - Tổng {total}. {ctx}"
        rows.append({"product_description": desc, "priority": "High"})

    # 180 Medium samples
    for i in range(180):
        prod = medium_products[i % len(medium_products)]
        size = sizes[(i + 2) % len(sizes)]
        color = colors[(i + 1) % len(colors)]
        qty = rng.choice([1, 2])
        total = rng.choice(["2.350.000đ", "2.900.000đ", "3.250.000đ", "4.200.000đ"])
        ctx = medium_contexts[i % len(medium_contexts)]
        if i % 5 == 0:
            desc = f"{ctx} Đặt mua {prod} Size {size} màu {color} x{qty} đôi."
        else:
            desc = f"{prod} (Size {size}, {color}) x{qty} đôi - Tổng {total}. {ctx}"
        rows.append({"product_description": desc, "priority": "Medium"})

    # 180 Low samples
    for i in range(180):
        prod = low_products[i % len(low_products)]
        size = sizes[(i + 4) % len(sizes)]
        color = colors[(i + 3) % len(colors)]
        qty = 1
        total = rng.choice(["450.000đ", "750.000đ", "950.000đ", "1.150.000đ"])
        ctx = low_contexts[i % len(low_contexts)]
        if i % 5 == 0:
            desc = f"{ctx} Sản phẩm: {prod} Size {size} ({color})."
        else:
            desc = f"{prod} (Size {size}, {color}) x{qty} đôi - Tổng {total}. {ctx}"
        rows.append({"product_description": desc, "priority": "Low"})

    rng.shuffle(rows)

    with output_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["product_description", "priority"])
        writer.writeheader()
        writer.writerows(rows)

    return rows


def train_and_evaluate() -> dict:
    rows = generate_training_dataset(DATASET_PATH)
    texts = [clean_order_text(r["product_description"]) for r in rows]
    labels = [r["priority"] for r in rows]

    X_train_raw, X_test_raw, y_train, y_test = train_test_split(
        texts,
        labels,
        test_size=0.20,
        stratify=labels,
        random_state=42,
    )

    # Fit TfidfVectorizer ONLY on training data (prevent data leakage)
    tfidf = TfidfVectorizer(ngram_range=(1, 2), max_features=3000, sublinear_tf=True)
    X_train_tfidf = tfidf.fit_transform(X_train_raw)
    X_test_tfidf = tfidf.transform(X_test_raw)

    # Also test CountVectorizer for comparison
    count_vec = CountVectorizer(ngram_range=(1, 2), max_features=3000)
    X_train_count = count_vec.fit_transform(X_train_raw)
    X_test_count = count_vec.transform(X_test_raw)

    candidate_models = {
        "RandomForestClassifier": RandomForestClassifier(
            n_estimators=200,
            max_depth=25,
            random_state=42,
            class_weight="balanced",
        ),
        "LogisticRegression": LogisticRegression(
            max_iter=1000,
            random_state=42,
            class_weight="balanced",
        ),
        "DecisionTreeClassifier": DecisionTreeClassifier(
            max_depth=18,
            random_state=42,
            class_weight="balanced",
        ),
    }

    label_order = ["High", "Medium", "Low"]
    evaluation_results = {}
    best_model_name = None
    best_model_obj = None
    best_f1 = -1.0

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)

    for name, model in candidate_models.items():
        model.fit(X_train_tfidf, y_train)
        y_pred = model.predict(X_test_tfidf)

        acc = float(accuracy_score(y_test, y_pred))
        macro_f1 = float(f1_score(y_test, y_pred, average="macro"))
        cv_scores = cross_val_score(model, X_train_tfidf, y_train, cv=cv, scoring="f1_macro")
        cls_report = classification_report(y_test, y_pred, labels=label_order, output_dict=True, zero_division=0)
        cm = confusion_matrix(y_test, y_pred, labels=label_order).tolist()

        evaluation_results[name] = {
            "vectorizer": "TfidfVectorizer(ngram_range=(1, 2), max_features=3000)",
            "test_accuracy": round(acc, 4),
            "test_macro_f1": round(macro_f1, 4),
            "cv_5fold_macro_f1_mean": round(float(cv_scores.mean()), 4),
            "per_class_metrics": {
                lbl: {
                    "precision": round(float(cls_report[lbl]["precision"]), 4),
                    "recall": round(float(cls_report[lbl]["recall"]), 4),
                    "f1_score": round(float(cls_report[lbl]["f1-score"]), 4),
                    "support": int(cls_report[lbl]["support"]),
                }
                for lbl in label_order
            },
            "confusion_matrix_labels": label_order,
            "confusion_matrix": cm,
        }

        # Prioritize RandomForestClassifier on tie as default ASM flagship model
        if macro_f1 > best_f1 or (macro_f1 == best_f1 and name == "RandomForestClassifier"):
            best_f1 = macro_f1
            best_model_name = name
            best_model_obj = model

    # Quick comparison with CountVectorizer + RandomForest
    rf_count = RandomForestClassifier(n_estimators=200, max_depth=25, random_state=42)
    rf_count.fit(X_train_count, y_train)
    count_pred = rf_count.predict(X_test_count)
    count_f1 = round(float(f1_score(y_test, count_pred, average="macro")), 4)

    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    vectorizer_pkl_path = ARTIFACTS_DIR / "tfidf_vectorizer.pkl"
    model_pkl_path = ARTIFACTS_DIR / "priority_model.pkl"

    joblib.dump(tfidf, vectorizer_pkl_path)
    joblib.dump(best_model_obj, model_pkl_path)

    full_report = {
        "dataset_path": str(DATASET_PATH.relative_to(ROOT_DIR)),
        "total_samples": len(rows),
        "train_samples": len(X_train_raw),
        "test_samples": len(X_test_raw),
        "class_distribution": {"High": 180, "Medium": 180, "Low": 180},
        "selected_best_model": best_model_name,
        "selected_vectorizer": "TfidfVectorizer",
        "count_vectorizer_rf_macro_f1": count_f1,
        "artifacts_saved": {
            "vectorizer_pkl": str(vectorizer_pkl_path.relative_to(ROOT_DIR)),
            "model_pkl": str(model_pkl_path.relative_to(ROOT_DIR)),
        },
        "models_evaluation": evaluation_results,
    }

    REPORT_PATH.write_text(json.dumps(full_report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[ML Training Complete] Selected Model: {best_model_name} (Macro F1 = {best_f1:.4f})")
    print(f"Saved artifacts: {vectorizer_pkl_path} & {model_pkl_path}")
    return full_report


if __name__ == "__main__":
    train_and_evaluate()
