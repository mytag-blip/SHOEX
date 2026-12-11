# SHOEX — AI & MACHINE LEARNING DOCUMENTATION

## 1. Luồng Xử lý AI End-to-End

```mermaid
flowchart LR
    A["Input Order<br/>(Checkout hoặc ASM API/Form)"] --> B["Text Preprocessing<br/>clean_order_text() (NFC, lowercase, giữ tiếng Việt)"]
    B --> C["Vectorization (.pkl)<br/>TfidfVectorizer(ngram 1-2, sublinear_tf)"]
    C --> D["ML Prediction (.pkl)<br/>LogisticRegression (Singleton)"]
    D --> E{"priority == 'High'?"}
    E -- "Medium / Low" --> F["Lưu bảng orders<br/>Trả HTTP Response ngay"]
    E -- "High" --> G["Lưu orders + OrderLog(PENDING)<br/>Đăng ký Async BackgroundTasks"]
    G --> H["Trả HTTP Response ngay<br/>(Không chờ OpenAI)"]
    G --> I["Background Worker<br/>SessionLocal() độc lập -> PROCESSING"]
    I --> J["OpenAI Chat Completions API<br/>(httpx.AsyncClient, JSON mode, timeout 6s, 2 attempts)"]
    J -- "Thành công" --> K["Lưu OrderLogs<br/>status=COMPLETED, source=OPENAI"]
    J -- "Thiếu Key / Lỗi mạng / Quota" --> L["Structured Fallback Email<br/>status=COMPLETED, source=FALLBACK + error_message"]
    I -- "Lỗi hệ thống đột xuất" --> M["Lưu OrderLogs<br/>status=FAILED + error_message (Hỗ trợ Retry)"]
```

---

## 2. Quá trình Kiểm toán & Nâng cấp Mô hình ML (Chống Data Leakage)

### 2.1. Vấn đề phát hiện ở Phiên bản Trước Kiểm toán
Khi kiểm toán `ml_training/train_priority_model.py` bản cũ (`540` mẫu):
- Dữ liệu cũ lặp lại chỉ 10 mẫu câu ngữ cảnh mỗi lớp và gán cứng tên giày theo lớp (`Air Jordan 1` chỉ có ở `High`, `Pegasus 40` chỉ ở `Medium`, `Bitis Hunter` chỉ ở `Low`).
- Hệ quả: Khi chia `train_test_split` ngẫu nhiên 80/20, các câu gần trùng nhau rò rỉ giữa Train và Test (tạo ra điểm 100% giả tạo cho cả 3 thuật toán), trong khi gặp câu mới thực tế như `"Standard cheap delivery no rush"` lại dự đoán sai thành **`High`** (confidence `0.375`).

### 2.2. Cải tiến đã Thực hiện (`ml_training/train_priority_model.py`)
1. **Loại bỏ hoàn toàn Product-Name Bias**: Sử dụng **1 pool chung 14 mẫu giày** xuất hiện đồng đều trên cả 3 lớp (`High`, `Medium`, `Low`). Mô hình bắt buộc phải học từ **ý định, độ khẩn cấp, VIP/sự kiện/khiếu nại/đơn sỉ vs giờ hành chính vs giao thường không gấp**.
2. **Loại bỏ hoàn toàn Template Leakage**:
   - Tập dữ liệu gồm **900 mẫu cân bằng** (`300 High`, `300 Medium`, `300 Low`) đa dạng định dạng (Checkout tổng hợp, câu ngắn ASM trực tiếp, song ngữ Việt–Anh).
   - Chia **Stratified Group Split 80/20** (`720 Train` từ 16 nhóm mẫu câu / `180 Held-out Test` từ 4 nhóm mẫu câu **hoàn toàn chưa từng xuất hiện trong Train**).
   - Đánh giá Cross-Validation bằng **`5-Fold StratifiedGroupKFold` kết hợp `sklearn.pipeline.Pipeline`** — đảm bảo `TfidfVectorizer` được `fit` lại hoàn toàn bên trong từng fold (0% rò rỉ dữ liệu).
3. **Vectorization**:
   - Chính thức: `TfidfVectorizer(ngram_range=(1, 2), max_features=4000, sublinear_tf=True, min_df=2)` → lưu tại `app/ai/artifacts/tfidf_vectorizer.pkl` (**58,007 bytes**).
   - Đối chứng: `CountVectorizer(ngram_range=(1, 2), max_features=4000, min_df=2)` trên cả 3 thuật toán.

---

## 3. Kết quả Đánh giá Thực nghiệm Chính thức (`ml_training/evaluation_report.json`)

> Toàn bộ số liệu dưới đây được sinh trực tiếp từ lệnh `python ml_training/train_priority_model.py` ngày `07/12/2026`, không chỉnh sửa hay tạo giả.

### 3.1. Bảng So sánh 3 Thuật toán ASM (Với `TfidfVectorizer`)

| Thuật toán (ASM Module 2) | Held-out Unseen Test Acc | Held-out Test Macro F1 | 5-Fold Group CV Macro F1 (Mean ± Std) | Precision / Recall / F1 (High · Med · Low trên Test) | Lựa chọn |
|---|:---:|:---:|:---:|:---:|:---:|
| **`LogisticRegression`** (`C=2.0`, `balanced`) | **1.0000** | **1.0000** | **0.9581 ± 0.0340** | `1.00 / 1.00 / 1.00` (support 60/lớp) | **SELECTED (`.pkl`)** |
| **`RandomForestClassifier`** (`n=250`, `max_depth=24`) | 1.0000 | 1.0000 | 0.8908 ± 0.0798 | `1.00 / 1.00 / 1.00` (support 60/lớp) | So sánh |
| **`DecisionTreeClassifier`** (`max_depth=16`) | 1.0000 | 1.0000 | 0.6644 ± 0.2420 | `1.00 / 1.00 / 1.00` (support 60/lớp) | So sánh |

**Phân tích khoa học (tại sao chọn `LogisticRegression`)**:
- Trên không gian đặc trưng văn bản TF-IDF có số chiều cao và thưa (sparse high-dimensional features), mô hình tuyến tính chính quy hóa L2 (`LogisticRegression`) đạt **5-Fold Group CV Macro F1 cao nhất (`0.9581`)** và độ lệch chuẩn thấp nhất (`± 0.0340`), trong khi cây đơn lẻ (`DecisionTreeClassifier`) bị phương sai lớn (`0.6644 ± 0.2420`) khi gặp nhóm câu diễn đạt hoàn toàn mới.
- **Lợi thế triển khai Serverless (Vercel)**: File `priority_model.pkl` của `LogisticRegression` chỉ nặng **36 KB** (nhỏ hơn **95%** so với 703 KB của Random Forest), tốc độ dự đoán < 2 ms và tiết kiệm RAM đáng kể.

### 3.2. Ma trận Nhầm lẫn (Confusion Matrix — Held-out Test 180 mẫu)
Nhãn theo thứ tự `["High", "Medium", "Low"]`:
```text
             Pred High  Pred Medium  Pred Low
Actual High        60            0         0
Actual Medium       0           60         0
Actual Low          0            0        60
```

### 3.3. Kiểm thử Tổng quát hóa trên 13 Kịch bản Chưa Từng Thấy (`probe_ml.py`)

| Kịch bản Kiểm thử (Unseen Input) | Nhãn Kỳ vọng | Kết quả Dự đoán | Độ tin cậy | Đánh giá |
|---|:---:|:---:|:---:|:---:|
| `Air Jordan 1 ... Giao hàng tiêu chuẩn.` (Checkout không ghi chú) | Low | **Low** | 0.8352 | PASS |
| `Bitis Hunter ... Khách VIP cần giao gấp hỏa tốc hôm nay trước 17h!` | High | **High** | 0.8780 | PASS |
| `Nike Air Zoom Pegasus 40 ... Giao hàng tiêu chuẩn.` | Low | **Low** | 0.8579 | PASS |
| `Nike Air Zoom Pegasus 40 ... Cần giao gấp kịp giải chạy sáng mai!` | High | **High** | 0.8414 | PASS |
| `Bitis Hunter ... Giao giờ hành chính 9h-16h tại văn phòng` | Medium | **Medium** | 0.8992 | PASS |
| `Giao gấp trong 2 giờ cho khách VIP` (Câu ngắn VN) | High | **High** | 0.8054 | PASS |
| `Giao giờ hành chính tại văn phòng, gọi trước 15 phút` | Medium | **Medium** | 0.9624 | PASS |
| `Giao thường không gấp` | Low | **Low** | 0.8981 | PASS |
| `Giày lỗi bung keo cần đổi gấp ngay hôm nay` (Khiếu nại) | High | **High** | 0.9223 | PASS |
| `Đơn sỉ 10 đôi giá trị 20 triệu cần xuất kho gấp` | High | **High** | 0.8567 | PASS |
| `Urgent express shipping today VIP customer` (EN) | High | **High** | 0.8382 | PASS |
| `Deliver during office hours 9am-5pm please call before arrival` (EN) | Medium | **Medium** | 0.9135 | PASS |
| `Standard cheap delivery no rush` (EN — từng FAIL trước audit) | Low | **Low** | 0.8670 | PASS |

---

## 4. Tích hợp OpenAI API, Async `BackgroundTasks` & `OrderLogs`

- **Kích hoạt**: Khi `order.priority == "High"`, tầng `order_service` chèn sẵn 1 bản ghi `OrderLog(log_status="PENDING")` trong cùng transaction tạo đơn hàng, sau đó đăng ký `background_tasks.add_task(process_high_priority_order_task_async, order.order_id, pending_log_id)`.
- **Cô lập Session DB**: Worker nền tuyệt đối không dùng lại `db` session của HTTP request (sẽ bị đóng ngay sau khi trả response) mà mở `SessionLocal()` riêng qua `anyio.to_thread.run_sync`.
- **Gọi OpenAI API (`app/ai/openai_mailer.py`)**:
  - Endpoint: `POST https://api.openai.com/v1/chat/completions` (`model=settings.OPENAI_MODEL`, mặc định `gpt-4o-mini`, `response_format={"type": "json_object"}`, `temperature=0.4`, `max_tokens=450`, `timeout=6.0s`).
  - Xử lý lỗi & Retry: Thử lại tối đa 2 lần với non-blocking `await asyncio.sleep(1.0)`.
  - Graceful Degradation (Fallback): Nếu `OPENAI_API_KEY` chưa cấu hình hoặc OpenAI quá tải/mất kết nối, hệ thống sinh **Structured VIP Fallback Email** đầy đủ mã đơn, tên khách, chi tiết đơn hàng, ghi nhận `email_source="FALLBACK"` và lưu chi tiết lỗi vào `order_logs.error_message` để quản trị viên giám sát và bấm nút **↻ Chạy / Thử lại AI Email (Retry)** sau khi khắc phục.
