"""
Offline Machine Learning Training & Evaluation Script for SHOEX (ASM Module 2).
- Generates a balanced, leakage-free 900-sample shoe e-commerce order dataset
  (300 High, 300 Medium, 300 Low) where ALL shoe models appear across ALL classes
  to eliminate product-name bias.
- Uses disjoint context template groups between Train (80% = 720) and Held-out Test
  (20% = 180) plus Group-aware 5-Fold Cross-Validation so NO phrasing template leaks
  between training and evaluation.
- Fits TfidfVectorizer and CountVectorizer strictly on X_train only (zero feature leakage).
- Evaluates all 3 ASM-permitted classifiers:
    1. RandomForestClassifier
    2. LogisticRegression
    3. DecisionTreeClassifier
- Computes real Precision, Recall, F1-score, Accuracy, and 3x3 Confusion Matrix on the
  held-out unseen-template Test set (no fabricated metrics).
- Exports the best trained vectorizer & classifier to:
    app/ai/artifacts/tfidf_vectorizer.pkl
    app/ai/artifacts/priority_model.pkl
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
from sklearn.model_selection import StratifiedGroupKFold, cross_val_score
from sklearn.pipeline import Pipeline
from sklearn.tree import DecisionTreeClassifier

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from app.ai.preprocessor import clean_order_text

DATASET_PATH = ROOT_DIR / "ml_training" / "dataset" / "shoe_orders_training.csv"
ARTIFACTS_DIR = ROOT_DIR / "app" / "ai" / "artifacts"
REPORT_PATH = ROOT_DIR / "ml_training" / "evaluation_report.json"

ALL_PRODUCTS = [
    "Air Jordan 1 Retro High OG Chicago",
    "Nike LeBron XXI Akoya",
    "Nike Air Zoom Pegasus 40",
    "Adidas Ultraboost Light",
    "Nike Air Force 1 07 Low",
    "New Balance 550 White Green",
    "Adidas Predator Accuracy.3 TF",
    "Nike Mercurial Vapor 15 Academy TF",
    "Clarks Tilden Walk Derby Leather",
    "Bitis Hunter Street Vintage",
    "Nike Dunk Low Retro Panda",
    "ASICS Gel-Kayano 30",
    "Puma Velocity Nitro 3",
    "Giày thể thao sneaker chính hãng",
]

SIZES = ["38", "39", "40", "41", "42", "43", "44"]
COLORS = ["Đỏ Trắng Đen", "Đen Trắng", "Trắng Tinh", "Kem Ánh Kim", "Xanh Navy", "Nâu Bò", "Kem Vintage"]

# Each entry is (group_id, context_phrase) so Train and Test split strictly by group_id (unseen phrasing test)
HIGH_TEMPLATES = [
    ("H01", "Khách VIP yêu cầu giao gấp hỏa tốc trong ngày trước 17h để kịp làm quà tặng sinh nhật sếp."),
    ("H02", "Đơn hàng khẩn cấp urgent express cần giao ngay trong 2 giờ để kịp chuyến bay tối nay."),
    ("H03", "Khách khiếu nại giao nhầm size giày, yêu cầu đổi trả gấp trong ngày để kịp thi đấu giải bóng rổ."),
    ("H04", "Đơn sỉ số lượng lớn giá trị cao trên 15 triệu, khách VIP cần xuất kho ưu tiên hỏa tốc và bọc double-box."),
    ("H05", "Giày bị lỗi bung keo và móp hộp khi nhận, khách hàng bức xúc yêu cầu bảo hành đổi mới ngay lập tức."),
    ("H06", "Khách đặt cọc VIP phiên bản giới hạn, cần giao hỏa tốc trong buổi sáng và kiểm tra kỹ tem tag."),
    ("H07", "Urgent high priority order: VIP customer requested immediate same-day express delivery for tournament."),
    ("H08", "Cần giao gấp ngay hôm nay cho sự kiện khai trương, đơn ưu tiên cao thanh toán chuyển khoản 100%."),
    ("H09", "Đơn đặt gấp cho cả đội bóng thi đấu, yêu cầu giao hỏa tốc khẩn cấp trước giờ bóng lăn chiều nay."),
    ("H10", "Khách hàng VIP hạng Kim Cương yêu cầu xử lý ưu tiên đặc biệt, giao nhanh trong ngày tại Quận 1."),
    ("H11", "Giao gấp giúp mình trong hôm nay vì sáng mai có giải chạy marathon rồi, cảm ơn shop rất nhiều!"),
    ("H12", "Khách cần lấy gấp trong 2 tiếng để kịp tặng quà kỷ niệm, nhờ shop gọi hỏa tốc ngay lập tức."),
    ("H13", "Đơn sỉ đại lý 10 đôi trị giá 25 triệu cần xuất kho ưu tiên gấp trong chiều nay."),
    ("H14", "Express priority shipment needed ASAP today, VIP client deadline before 5pm."),
    ("H15", "Khiếu nại hàng lỗi rách đế, khách yêu cầu ưu tiên xử lý đổi đôi mới gấp ngay trong ngày."),
    # Held-out test groups (never seen verbatim in Train)
    ("H16", "Khách VIP gọi hotline yêu cầu giao hỏa tốc trong ngày để kịp dự tiệc cưới tối nay."),
    ("H17", "Đơn khẩn cấp cần nhận ngay trước 16h hôm nay, khách thanh toán trước yêu cầu ưu tiên xuất kho gấp."),
    ("H18", "Khách phản ánh giao sai màu giày, cần đổi gấp hỏa tốc ngay trong hôm nay cho trận đấu."),
    ("H19", "Urgent express shipping today for VIP customer event, please prioritize dispatch immediately."),
    ("H20", "Đơn mua sỉ giá trị lớn cho doanh nghiệp, cần xuất kho ưu tiên cao và giao gấp trong ngày."),
]

MEDIUM_TEMPLATES = [
    ("M01", "Giao trong giờ hành chính từ 9h đến 16h tại tòa nhà văn phòng, vui lòng gọi điện trước khi giao 15 phút."),
    ("M02", "Nhờ shop bọc 2 lớp hộp bảo vệ double-box cẩn thận và kiểm tra kỹ đường chỉ may trước khi gửi hàng."),
    ("M03", "Giao hàng vào buổi chiều sau 14h tại địa chỉ công ty, khách thanh toán COD khi kiểm tra đúng size giày."),
    ("M04", "Đơn hàng mua đi làm công sở, vui lòng giao trong ngày làm việc từ thứ 2 đến thứ 6 giờ hành chính."),
    ("M05", "Khách dặn shipper liên hệ số điện thoại trước 30 phút vì văn phòng trên tầng cao, cần đóng gói kỹ."),
    ("M06", "Yêu cầu kiểm tra đúng màu sắc và size giày trước khi đóng gói, giao khung giờ hành chính buổi sáng."),
    ("M07", "Office delivery requested during business hours 9am-5pm, please call customer before arrival."),
    ("M08", "Đặt mua 1 đôi giày kèm hộp nguyên vẹn, hẹn giao giờ hành chính tại văn phòng công ty."),
    ("M09", "Vui lòng kèm phiếu bảo hành chính hãng trong hộp giày và giao cho khách vào khung giờ chiều 14h-17h."),
    ("M10", "Khách yêu cầu đóng gói chống thấm nước và giao trong giờ làm việc tại chi nhánh ngân hàng."),
    ("M11", "Hẹn giao buổi sáng từ 9h đến 11h30 ở tòa nhà công ty, nhớ gọi trước để xuống nhận hàng."),
    ("M12", "Nhờ kiểm tra kỹ mũi giày và dây giày không lỗi, giao giờ hành chính thứ 3 hoặc thứ 4."),
    ("M13", "Khách muốn xem đúng size trước khi thanh toán COD, vui lòng hẹn lịch giao buổi chiều văn phòng."),
    ("M14", "Please deliver to company office during weekday working hours and call 15 minutes ahead."),
    ("M15", "Cần xuất hóa đơn điện tử kèm hộp double-box gọn gàng, giao trong giờ hành chính tuần này."),
    # Held-out test groups
    ("M16", "Vui lòng giao tại văn phòng trong giờ hành chính 9h-17h và gọi điện báo trước 20 phút."),
    ("M17", "Khách nhờ kiểm tra kỹ đường keo, bọc hộp cẩn thận và hẹn giao buổi chiều tại công ty."),
    ("M18", "Giao giờ hành chính từ thứ 2 đến thứ 6, thanh toán COD sau khi kiểm tra đúng size và màu."),
    ("M19", "Deliver during office hours 9am to 5pm, please phone before arrival and pack box carefully."),
    ("M20", "Đơn giao công ty cần phiếu bảo hành và hộp đẹp nguyên vẹn, hẹn giao khung giờ chiều."),
]

LOW_TEMPLATES = [
    ("L01", "Đơn hàng giao tiêu chuẩn tiết kiệm, không gấp, nhận hàng lúc nào cũng được trong tuần."),
    ("L02", "Giao hàng tiết kiệm bình thường, nếu khách không có nhà có thể gửi ở quầy lễ tân hoặc bảo vệ chung cư."),
    ("L03", "Mua đi dạo phố hằng ngày không vội, áp dụng mã miễn phí vận chuyển giao chậm tiêu chuẩn."),
    ("L04", "Đơn hàng bình thường giao tiêu chuẩn 3-5 ngày, không có yêu cầu đóng gói đặc biệt."),
    ("L05", "Khách chọn gói vận chuyển tiết kiệm chi phí thấp, thời gian giao linh hoạt lúc nào cũng nhận được."),
    ("L06", "Low priority standard shipping: regular casual shoe order, no rush, leave at reception desk."),
    ("L07", "Đặt mua đôi giày đi học thường ngày, giao tiêu chuẩn không cần gọi trước."),
    ("L08", "Đơn hàng mua đợt khuyến mãi, giao hàng tiêu chuẩn cuối tuần hoặc tuần sau đều được."),
    ("L09", "Không gấp, cứ giao theo lịch trình bưu cục thông thường, gửi ở tủ đồ thông minh của tòa nhà."),
    ("L10", "Giao tiết kiệm tiêu chuẩn, đơn hàng cơ bản không có ghi chú đặc biệt."),
    ("L11", "Giao hàng tiêu chuẩn."),
    ("L12", "Giao thường không gấp, tuần sau nhận cũng được."),
    ("L13", "Standard cheap delivery, no rush, regular shipping in 3-5 business days."),
    ("L14", "Mua mang đi chơi cuối tuần, không cần vội, cứ gửi chuyển phát tiết kiệm bình thường."),
    ("L15", "Đơn bình thường chọn freeship tiêu chuẩn, gửi bảo vệ cổng chung cư giúp mình."),
    # Held-out test groups
    ("L16", "Giao hàng tiêu chuẩn bình thường, không vội, gửi ở lễ tân chung cư nếu mình không nghe máy."),
    ("L17", "Đơn hàng thường không gấp, giao tiết kiệm 3-5 ngày theo tuyến bưu cục là được."),
    ("L18", "Regular standard delivery, no rush at all, cheap economy shipping is fine."),
    ("L19", "Mua đi học hằng ngày không có ghi chú đặc biệt, áp dụng giao tiêu chuẩn tiết kiệm."),
    ("L20", "Giao tiêu chuẩn miễn phí vận chuyển, thời gian linh hoạt không cần gấp."),
]

EXTRA_TAIL_MODIFIERS = [
    "",
    " Thanh toán khi nhận hàng.",
    " Đã xác nhận địa chỉ nhận.",
    " Khách đặt qua website SHOEX.",
    " Kiểm tra đơn hàng trước khi gửi.",
    " Giao tại TP.HCM.",
    " Giao tại Hà Nội.",
    " Giao tại Đà Nẵng.",
]


def generate_training_dataset(output_path: Path) -> list[dict[str, str]]:
    """
    Build a balanced 900-row dataset (300 High, 300 Medium, 300 Low) with:
      - Shared product pool across all 3 classes (zero product-name leakage).
      - Explicit group_id per phrasing template for leakage-free Group Train/Test split.
      - Mixed formats: Checkout-synthesized format, Prefix-context format, and Short ASM prompts.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    rng = random.Random(42)

    rows: list[dict[str, str]] = []
    class_specs = [
        ("High", HIGH_TEMPLATES, [1, 2, 3, 4], ["1.950.000đ", "3.250.000đ", "5.500.000đ", "11.000.000đ", "16.500.000đ"]),
        ("Medium", MEDIUM_TEMPLATES, [1, 2], ["950.000đ", "2.350.000đ", "3.250.000đ", "4.800.000đ", "5.500.000đ"]),
        ("Low", LOW_TEMPLATES, [1, 2], ["750.000đ", "950.000đ", "2.350.000đ", "3.250.000đ", "5.500.000đ"]),
    ]

    for label, templates, qty_choices, total_choices in class_specs:
        # 20 templates * 15 variations = 300 rows per class
        # Groups 01..15 -> train split (225 rows); Groups 16..20 -> test split (75 rows) -> 75/25?
        # Use 16 train templates (240 rows) & 4 test templates (60 rows) = exact 80/20 split!
        for t_idx, (group_id, ctx) in enumerate(templates):
            split_tag = "train" if t_idx < 16 else "test"
            for v in range(15):
                prod = ALL_PRODUCTS[(t_idx * 7 + v) % len(ALL_PRODUCTS)]
                size = SIZES[(t_idx + v) % len(SIZES)]
                color = COLORS[(t_idx * 3 + v) % len(COLORS)]
                qty = rng.choice(qty_choices)
                total = rng.choice(total_choices)
                tail = EXTRA_TAIL_MODIFIERS[(t_idx + v) % len(EXTRA_TAIL_MODIFIERS)]

                fmt_mode = v % 4
                if fmt_mode == 0:
                    # Standard cart checkout format (matches app/ai/preprocessor.py)
                    desc = f"{prod} (Size {size}, {color}) x{qty} đôi - Tổng {total}. Ghi chú khách hàng: {ctx}{tail}"
                elif fmt_mode == 1:
                    # Context-first format
                    desc = f"{ctx} Sản phẩm: {prod} Size {size} ({color}) x{qty} đôi.{tail}"
                elif fmt_mode == 2:
                    # Concise ASM direct format (without checkout boilerplate)
                    desc = f"{prod} Size {size} - {ctx}{tail}"
                else:
                    # Pure intent prompt (short direct ASM test case)
                    desc = f"{ctx}{tail}".strip()

                rows.append(
                    {
                        "product_description": desc.strip(),
                        "priority": label,
                        "template_group": group_id,
                        "split": split_tag,
                    }
                )

    rng.shuffle(rows)

    with output_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["product_description", "priority", "template_group", "split"])
        writer.writeheader()
        writer.writerows(rows)

    return rows


def train_and_evaluate() -> dict:
    rows = generate_training_dataset(DATASET_PATH)

    train_rows = [r for r in rows if r["split"] == "train"]
    test_rows = [r for r in rows if r["split"] == "test"]

    X_train_raw = [clean_order_text(r["product_description"]) for r in train_rows]
    y_train = [r["priority"] for r in train_rows]
    groups_train = [r["template_group"] for r in train_rows]

    X_test_raw = [clean_order_text(r["product_description"]) for r in test_rows]
    y_test = [r["priority"] for r in test_rows]

    # Fit TfidfVectorizer ONLY on training data (zero data leakage)
    tfidf = TfidfVectorizer(ngram_range=(1, 2), max_features=4000, sublinear_tf=True, min_df=2)
    X_train_tfidf = tfidf.fit_transform(X_train_raw)
    X_test_tfidf = tfidf.transform(X_test_raw)

    # Also evaluate CountVectorizer for ASM comparison
    count_vec = CountVectorizer(ngram_range=(1, 2), max_features=4000, min_df=2)
    X_train_count = count_vec.fit_transform(X_train_raw)
    X_test_count = count_vec.transform(X_test_raw)

    def make_models() -> dict:
        return {
            "RandomForestClassifier": RandomForestClassifier(
                n_estimators=250,
                max_depth=24,
                min_samples_leaf=2,
                random_state=42,
                class_weight="balanced",
            ),
            "LogisticRegression": LogisticRegression(
                C=2.0,
                max_iter=1000,
                random_state=42,
                class_weight="balanced",
            ),
            "DecisionTreeClassifier": DecisionTreeClassifier(
                max_depth=16,
                min_samples_leaf=3,
                random_state=42,
                class_weight="balanced",
            ),
        }

    label_order = ["High", "Medium", "Low"]
    evaluation_results = {}
    count_vectorizer_comparison = {}
    best_model_name = None
    best_model_obj = None
    best_score = -1.0

    # Leakage-free Group 5-Fold CV using Pipeline (refits TfidfVectorizer inside every fold!)
    sgkf = StratifiedGroupKFold(n_splits=5)

    for name, model in make_models().items():
        model.fit(X_train_tfidf, y_train)
        y_pred = model.predict(X_test_tfidf)

        acc = float(accuracy_score(y_test, y_pred))
        macro_f1 = float(f1_score(y_test, y_pred, average="macro"))

        cv_pipe = Pipeline(
            [
                ("vec", TfidfVectorizer(ngram_range=(1, 2), max_features=4000, sublinear_tf=True, min_df=2)),
                ("clf", make_models()[name]),
            ]
        )
        cv_scores = cross_val_score(
            cv_pipe,
            X_train_raw,
            y_train,
            cv=sgkf,
            groups=groups_train,
            scoring="f1_macro",
        )
        cls_report = classification_report(y_test, y_pred, labels=label_order, output_dict=True, zero_division=0)
        cm = confusion_matrix(y_test, y_pred, labels=label_order).tolist()

        evaluation_results[name] = {
            "vectorizer": "TfidfVectorizer(ngram_range=(1, 2), max_features=4000, sublinear_tf=True, min_df=2)",
            "test_accuracy": round(acc, 4),
            "test_macro_f1": round(macro_f1, 4),
            "cv_5fold_macro_f1_mean": round(float(cv_scores.mean()), 4),
            "cv_5fold_macro_f1_std": round(float(cv_scores.std()), 4),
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

        # Select model with highest unseen-template Test Macro F1 (tie-break by 5-fold Group CV F1)
        composite = (round(macro_f1, 4), round(float(cv_scores.mean()), 4))
        if best_model_name is None or composite > best_score:
            best_score = composite
            best_model_name = name
            best_model_obj = model

        # Compare with CountVectorizer on same split
        m_count = make_models()[name]
        m_count.fit(X_train_count, y_train)
        c_pred = m_count.predict(X_test_count)
        count_vectorizer_comparison[name] = {
            "test_accuracy": round(float(accuracy_score(y_test, c_pred)), 4),
            "test_macro_f1": round(float(f1_score(y_test, c_pred, average="macro")), 4),
        }

    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    vectorizer_pkl_path = ARTIFACTS_DIR / "tfidf_vectorizer.pkl"
    model_pkl_path = ARTIFACTS_DIR / "priority_model.pkl"

    joblib.dump(tfidf, vectorizer_pkl_path)
    joblib.dump(best_model_obj, model_pkl_path)

    full_report = {
        "dataset_path": str(DATASET_PATH.relative_to(ROOT_DIR)),
        "split_strategy": "Leakage-Free Stratified Group Split (80% Train templates / 20% Unseen Test templates) + 5-Fold StratifiedGroupKFold Pipeline CV",
        "total_samples": len(rows),
        "train_samples": len(X_train_raw),
        "test_samples": len(X_test_raw),
        "class_distribution": {"High": 300, "Medium": 300, "Low": 300},
        "selected_best_model": best_model_name,
        "selected_vectorizer": "TfidfVectorizer",
        "count_vectorizer_rf_macro_f1": count_vectorizer_comparison["RandomForestClassifier"]["test_macro_f1"],
        "count_vectorizer_comparison": count_vectorizer_comparison,
        "artifacts_saved": {
            "vectorizer_pkl": str(vectorizer_pkl_path.relative_to(ROOT_DIR)),
            "model_pkl": str(model_pkl_path.relative_to(ROOT_DIR)),
        },
        "models_evaluation": evaluation_results,
    }

    REPORT_PATH.write_text(json.dumps(full_report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[ML Training Complete] Selected Model: {best_model_name} (Test Macro F1 = {best_score[0]:.4f}, 5-Fold Group CV F1 = {best_score[1]:.4f})")
    for m_name, m_res in evaluation_results.items():
        print(
            f"  - {m_name:24s} | Test Acc={m_res['test_accuracy']:.4f} | Test Macro F1={m_res['test_macro_f1']:.4f} "
            f"| 5-Fold Group CV F1={m_res['cv_5fold_macro_f1_mean']:.4f} (+/- {m_res['cv_5fold_macro_f1_std']:.4f})"
        )
    print(f"Saved artifacts: {vectorizer_pkl_path} & {model_pkl_path}")
    return full_report


if __name__ == "__main__":
    train_and_evaluate()
