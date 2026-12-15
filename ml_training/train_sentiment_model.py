"""
Offline training & evaluation of the SHOEX review Sentiment model (Tích cực / Trung tính / Tiêu cực).

Dataset
- No labelled Vietnamese shoe reviews exist in the project, so a balanced corpus is generated from
  phrase banks: aspect phrases (comfort, size, delivery, packaging, colour, material, price, service),
  negations ("không êm lắm"), mixed opinions ("đẹp nhưng hơi chật") and no-diacritics / teencode
  variants written by real shoppers.
- 60% compositional sentences "<aspect> <degree> <opinion word>" (incl. negation and mixed opinions),
  GROUP = the aspect; 40% hand-written phrases cut into 5 fixed buckets, GROUP = the bucket.
  Train/test are split by group (StratifiedGroupKFold): the test set holds out whole aspects and phrase
  buckets the model never saw, so the score measures generalisation, not memorised templates.

Models compared (TF-IDF word 1-2 grams + char 2-4 grams fitted on the training split only):
    LogisticRegression, MultinomialNB, RandomForestClassifier
The best by 5-fold group CV macro-F1 is retrained on all data and exported as one sklearn Pipeline:
    app/ai/artifacts/sentiment_model.pkl
Report: ml_training/sentiment_evaluation_report.json, dataset: ml_training/dataset/shoe_reviews_sentiment.csv

Usage:  python ml_training/train_sentiment_model.py
"""
from __future__ import annotations

import csv
import json
import random
import sys
import unicodedata
from pathlib import Path

import joblib
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.model_selection import StratifiedGroupKFold, cross_val_score
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import FeatureUnion, Pipeline

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.ai.preprocessor import clean_order_text  # noqa: E402

DATASET_PATH = ROOT / "ml_training" / "dataset" / "shoe_reviews_sentiment.csv"
REPORT_PATH = ROOT / "ml_training" / "sentiment_evaluation_report.json"
MODEL_PATH = ROOT / "app" / "ai" / "artifacts" / "sentiment_model.pkl"
LABELS = ["positive", "neutral", "negative"]
SAMPLES_PER_CLASS = 700
SEED = 42

POSITIVE = [
    "mang rất êm chân", "đúng size luôn", "giao hàng siêu nhanh", "đóng gói rất cẩn thận", "màu đẹp y như hình",
    "chất liệu xịn xò", "đế bám đường tốt", "quá đáng tiền", "shop tư vấn nhiệt tình", "chạy 10km không mỏi chân",
    "hàng chính hãng có tem đầy đủ", "form giày chuẩn đẹp", "nhẹ như không mang gì", "phối đồ cực dễ",
    "đường may chắc chắn", "đi cả ngày vẫn thoải mái", "êm hơn mong đợi", "thiết kế quá đẹp", "giá tốt hơn ngoài tiệm",
    "đổi size nhanh gọn", "da mềm không bị cấn", "lên chân rất sang", "bạn bè ai cũng khen", "thoáng khí không bí chân",
    "chơi bóng bám sân cực tốt", "nảy và êm khi chạy", "hộp giày còn nguyên seal", "hài lòng tuyệt đối",
]
NEGATIVE = [
    "mang bị đau chân", "sai size so với bảng", "giao hàng quá chậm", "hộp bị móp méo", "màu khác hẳn trên hình",
    "keo bị hở ở mũi giày", "đế trơn trượt khi trời mưa", "không đáng tiền chút nào", "shop trả lời rất chậm",
    "giày bị lỗi đường chỉ", "bị bong tróc sau một tuần", "mùi keo nồng khó chịu", "quá thất vọng",
    "hàng không giống mô tả", "chật cứng cấn ngón chân", "mang một lúc là phồng chân", "đế mòn rất nhanh",
    "nhận hàng bị thiếu dây giày", "nghi ngờ hàng không chính hãng", "giao sai màu", "da bị nhăn và nứt",
    "đi kêu cót két rất khó chịu", "đổi trả rất phiền", "không bao giờ mua lại", "bí chân ra nhiều mồ hôi",
    "đinh giày bị gãy sau vài trận", "tiền nào của nấy thôi", "rất tệ",
]
NEUTRAL = [
    "giày tạm ổn", "bình thường không có gì đặc biệt", "cũng được trong tầm giá", "chưa mang nhiều nên chưa đánh giá được",
    "giao hàng đúng hẹn", "giống mô tả", "chất lượng tương đối", "màu hơi khác một chút nhưng chấp nhận được",
    "size vừa nhưng hơi ôm", "mang lâu mới biết bền không", "hộp hơi cũ nhưng giày không sao", "đế hơi cứng lúc đầu",
    "giá hơi cao so với chất lượng", "đi làm thì ổn", "không quá êm cũng không quá cứng", "tạm chấp nhận",
    "để thời gian xem sao", "cũng giống các mẫu khác", "giao hàng chậm một ngày nhưng ổn", "tạm được",
    "giày đẹp nhưng hơi chật", "êm nhưng giao hơi lâu", "màu đẹp nhưng đường may chưa kỹ", "giá ổn nhưng hộp bị móp",
]
NEGATED_POSITIVE = [  # "không" + positive phrase -> negative
    "không êm như quảng cáo", "không đúng size", "không giống hình", "không bền chút nào", "chẳng thoải mái gì",
    "không đáng giá tiền", "không được như mong đợi", "không hài lòng",
]
OPENERS = ["", "", "Giày ", "Đôi này ", "Mình thấy ", "Nhận hàng rồi, ", "Mua cho người yêu, ", "Lần đầu mua ở shop, "]
CLOSERS = ["", "", ".", "!", " nha shop.", " mọi người ạ.", " 😊", " 😡", " 5 sao cho shop", " 1 sao"]
POS_CLOSERS = ["", ".", "!", " sẽ ủng hộ tiếp.", " recommend nha.", " 10 điểm.", " ❤️"]
NEG_CLOSERS = ["", ".", "!", " không recommend.", " rất buồn.", " mong shop xem lại.", " 👎"]
NEU_CLOSERS = ["", ".", " ...", " ok.", " vậy thôi.", " chấm 3 sao."]


def strip_accents(text: str) -> str:
    text = text.replace("đ", "d").replace("Đ", "D")
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")


N_BUCKETS = 5

# Compositional reviews: <aspect> <degree> <opinion word>. Aspects are the GROUPS, so the test split holds
# out whole aspects (e.g. never saw "đường may ..." in training) while opinion words carry the sentiment.
ASPECTS = [
    "đế giày", "form giày", "màu sắc", "chất liệu", "đường may", "giao hàng", "đóng gói", "size",
    "giá tiền", "shop", "dây giày", "lót giày", "phần mũi giày", "phần gót", "độ bám", "trọng lượng",
    "hộp giày", "nhân viên tư vấn", "da giày", "đệm giày",
]
POS_WORDS = ["êm", "đẹp", "chắc chắn", "nhanh", "chuẩn", "xịn", "tốt", "tuyệt vời", "ưng ý", "ổn áp",
             "chất lượng", "thoải mái", "nhẹ", "bền", "hợp lý", "chu đáo", "nhiệt tình", "sang"]
NEG_WORDS = ["cứng", "xấu", "lỗi", "chậm", "lệch", "kém", "tệ", "dở", "bị bong", "móp", "nặng", "đắt",
             "cẩu thả", "thô", "chật", "rộng thùng thình", "phai màu", "hôi"]
NEU_WORDS = ["tạm được", "bình thường", "tạm ổn", "cũng được", "chấp nhận được", "trung bình", "vừa phải"]
DEGREES = ["", "rất ", "khá ", "hơi ", "cực kỳ ", "quá ", "siêu "]


def _same_bucket(phrase_list: list[str], bucket: int) -> list[str]:
    return [p for i, p in enumerate(phrase_list) if i % N_BUCKETS == bucket]


def _compositional(rng: random.Random, label: str) -> tuple[str, str]:
    aspect = rng.choice(ASPECTS)
    if label == "positive":
        clause = f"{aspect} {rng.choice(DEGREES)}{rng.choice(POS_WORDS)}"
        closer = rng.choice(POS_CLOSERS)
    elif label == "negative":
        if rng.random() < 0.35:  # negation of a positive word
            clause = f"{aspect} {rng.choice(['không', 'chẳng', 'chưa'])} {rng.choice(POS_WORDS)} {rng.choice(['', 'lắm', 'chút nào'])}"
        else:
            clause = f"{aspect} {rng.choice(DEGREES)}{rng.choice(NEG_WORDS)}"
        closer = rng.choice(NEG_CLOSERS)
    else:
        if rng.random() < 0.5:  # mixed opinion -> neutral overall
            other = rng.choice([a for a in ASPECTS if a != aspect])
            clause = f"{aspect} {rng.choice(POS_WORDS)} nhưng {other} {rng.choice(['hơi ', 'khá ', ''])}{rng.choice(NEG_WORDS)}"
        else:
            clause = f"{aspect} {rng.choice(NEU_WORDS)}"
        closer = rng.choice(NEU_CLOSERS)
    return f"{rng.choice(OPENERS)}{clause.strip()}{closer}", f"aspect::{aspect}"


def _curated(rng: random.Random, label: str) -> tuple[str, str]:
    """Whole hand-written phrases; main + extra phrase from the same bucket, group = bucket."""
    pool = {"positive": POSITIVE, "negative": NEGATIVE + NEGATED_POSITIVE, "neutral": NEUTRAL}[label]
    closers = {"positive": POS_CLOSERS, "negative": NEG_CLOSERS, "neutral": NEU_CLOSERS}[label]
    bucket = rng.randrange(N_BUCKETS)
    main = rng.choice(_same_bucket(pool, bucket))
    extra = rng.choice(_same_bucket(pool, bucket) + [""]) if label != "neutral" else ""
    text = f"{rng.choice(OPENERS)}{main}" + (f", {extra}" if extra and extra != main else "") + rng.choice(closers)
    return text, f"phrase::{bucket}"


def _sentence(rng: random.Random, label: str) -> tuple[str, str]:
    text, group = _compositional(rng, label) if rng.random() < 0.6 else _curated(rng, label)
    if rng.random() < 0.18:  # shoppers often type without diacritics
        text = strip_accents(text)
    return " ".join(text.split()), group


def build_dataset(rng: random.Random) -> list[dict[str, str]]:
    rows = []
    for label in LABELS:
        seen = set()
        while sum(1 for r in rows if r["label"] == label) < SAMPLES_PER_CLASS:
            text, group = _sentence(rng, label)
            if text in seen:
                continue
            seen.add(text)
            rows.append({"text": text, "label": label, "group": group})
    rng.shuffle(rows)
    return rows


def make_pipeline(clf) -> Pipeline:
    features = FeatureUnion(
        [
            ("word", TfidfVectorizer(preprocessor=clean_order_text, ngram_range=(1, 2), sublinear_tf=True, min_df=1)),
            ("char", TfidfVectorizer(preprocessor=clean_order_text, analyzer="char_wb", ngram_range=(2, 4),
                                     sublinear_tf=True, min_df=2)),
        ]
    )
    return Pipeline([("features", features), ("clf", clf)])


def main() -> None:
    rng = random.Random(SEED)
    rows = build_dataset(rng)
    DATASET_PATH.parent.mkdir(parents=True, exist_ok=True)
    with DATASET_PATH.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["text", "label", "group"])
        writer.writeheader()
        writer.writerows(rows)

    texts = [r["text"] for r in rows]
    labels = [r["label"] for r in rows]
    groups = [r["group"] for r in rows]

    # held-out test split by phrase group (~20%)
    sgkf = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=SEED)
    train_idx, test_idx = next(sgkf.split(texts, labels, groups))
    x_train = [texts[i] for i in train_idx]
    y_train = [labels[i] for i in train_idx]
    g_train = [groups[i] for i in train_idx]
    x_test = [texts[i] for i in test_idx]
    y_test = [labels[i] for i in test_idx]
    assert not set(g_train) & {groups[i] for i in test_idx}, "phrase groups leaked between train and test"

    candidates = {
        "LogisticRegression": LogisticRegression(max_iter=2000, C=4.0, class_weight="balanced"),
        "MultinomialNB": MultinomialNB(alpha=0.3),
        "RandomForestClassifier": RandomForestClassifier(n_estimators=300, random_state=SEED, n_jobs=-1),
    }
    cv = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=SEED)
    evaluation = {}
    for name, clf in candidates.items():
        pipe = make_pipeline(clf)
        cv_scores = cross_val_score(pipe, x_train, y_train, groups=g_train, cv=cv, scoring="f1_macro")
        pipe.fit(x_train, y_train)
        pred = pipe.predict(x_test)
        report = classification_report(y_test, pred, labels=LABELS, output_dict=True, zero_division=0)
        evaluation[name] = {
            "test_accuracy": round(accuracy_score(y_test, pred), 4),
            "test_macro_f1": round(f1_score(y_test, pred, average="macro"), 4),
            "cv_5fold_macro_f1_mean": round(float(cv_scores.mean()), 4),
            "cv_5fold_macro_f1_std": round(float(cv_scores.std()), 4),
            "per_class_metrics": {
                lab: {k: round(report[lab][k], 4) for k in ("precision", "recall", "f1-score")} | {"support": report[lab]["support"]}
                for lab in LABELS
            },
            "confusion_matrix_labels": LABELS,
            "confusion_matrix": confusion_matrix(y_test, pred, labels=LABELS).tolist(),
        }
        print(f"{name:24s} CV macro-F1 {cv_scores.mean():.4f} ± {cv_scores.std():.4f} | test macro-F1 {evaluation[name]['test_macro_f1']:.4f}")

    best = max(evaluation, key=lambda n: (evaluation[n]["cv_5fold_macro_f1_mean"], evaluation[n]["test_macro_f1"]))
    final = make_pipeline(candidates[best]).fit(texts, labels)
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(final, MODEL_PATH)

    full_report = {
        "task": "Review sentiment (positive / neutral / negative)",
        "dataset_path": str(DATASET_PATH.relative_to(ROOT)),
        "split_strategy": "Phrase-group split (StratifiedGroupKFold): test sentences use phrases never seen in training; 5-fold group CV on train",
        "total_samples": len(rows),
        "train_samples": len(x_train),
        "test_samples": len(x_test),
        "class_distribution": {lab: labels.count(lab) for lab in LABELS},
        "features": "TF-IDF word 1-2 grams + char_wb 2-4 grams (FeatureUnion), fitted inside the pipeline",
        "selected_best_model": best,
        "models_evaluation": evaluation,
        "artifact": str(MODEL_PATH.relative_to(ROOT)),
    }
    REPORT_PATH.write_text(json.dumps(full_report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Best: {best} -> {MODEL_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
