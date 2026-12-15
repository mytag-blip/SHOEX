"""
Roadmap / development proposals shown on the admin page /admin/roadmap.
Combines live project metrics (database + ML evaluation report) with a curated list of
next features, grouped by theme, to present at the project defence.
"""
from __future__ import annotations

import json
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import BASE_DIR
from app.core.logging_config import logger
from app.models import Order, OrderLog, Product, ProductReview, ProductVariant, User

STATUS_LABELS = {
    "done": "Đã có",
    "branch": "Có ở nhánh khác",
    "proposed": "Đề xuất",
}

EFFORT_LABELS = {"S": "1–2 ngày", "M": "3–5 ngày", "L": "1–2 tuần"}

ROADMAP: list[dict[str, Any]] = [
    {
        "group": "AI & Machine Learning",
        "icon": "🧠",
        "intro": "Điểm nhấn lớn nhất khi bảo vệ: AI không chỉ là 1 tính năng mà chạy xuyên suốt hành trình mua hàng.",
        "items": [
            {
                "title": "Gợi ý sản phẩm “Có thể bạn thích” bằng ML",
                "status": "done", "effort": "M", "link": "/admin/ml#recommender",
                "why": "Giảng viên thấy hệ thống học từ dữ liệu thật chứ không chỉ hiển thị dữ liệu.",
                "how": "Hybrid: TF-IDF + cùng dòng/hãng/tầm giá, ma trận mua cùng từ order_details, độ phổ biến. Trang sản phẩm “Giày tương tự”, trang chủ “Gợi ý từ lịch sử mua hàng”; đo HitRate@5 leave-one-out.",
            },
            {
                "title": "Phân tích cảm xúc đánh giá (Sentiment Analysis)",
                "status": "done", "effort": "M", "link": "/admin/reviews",
                "why": "Admin lọc ngay nhận xét tiêu cực và đánh giá có số sao lệch với lời.",
                "how": "TF-IDF từ + ký tự → Logistic Regression (so sánh 3 thuật toán, chia train/test theo khía cạnh chưa gặp); khớp ~98% với số sao trên đánh giá thật.",
            },
            {
                "title": "Bảng giám sát model (MLOps mini)",
                "status": "done", "effort": "S", "link": "/admin/ml",
                "why": "Cho thấy hiểu vòng đời model: đánh giá, theo dõi, huấn luyện lại — điều ít đồ án sinh viên làm.",
                "how": "Trang Giám sát Model AI: so sánh thuật toán, confusion matrix, F1 từng lớp, đơn theo tuần & mức ưu tiên, ô thử model trực tiếp khi demo.",
            },
            {
                "title": "AI tư vấn size",
                "status": "done", "effort": "S",
                "why": "Giải quyết đúng nỗi đau mua giày online: chọn sai size.",
                "how": "Trang sản phẩm: nhập chiều dài bàn chân + dáng chân; kết hợp bảng quy đổi, độ dư cho giày chạy và form ôm/rộng rút ra từ nhận xét người mua, tự chọn size còn hàng.",
            },
            {
                "title": "Chatbot chăm sóc khách hàng (OpenAI function calling)",
                "status": "done", "effort": "L", "link": "/",
                "why": "Demo trực quan, tương tác ngay trước hội đồng.",
                "how": "Khung “Hỏi SHOEX” trên mọi trang: 5 công cụ chỉ-đọc (tìm giày, còn size/màu, đơn hàng của chính khách, chính sách, tư vấn size). Có API key thì OpenAI tự gọi công cụ; không có thì bộ nhận diện ý định tiếng Việt (có/không dấu) dùng cùng công cụ. CSRF + giới hạn 20 tin/5 phút.",
            },
            {
                "title": "Dự báo nhu cầu & cảnh báo nhập hàng",
                "status": "done", "effort": "M", "link": "/admin/inventory-forecast",
                "why": "Gắn AI với bài toán kinh doanh: biết size/màu nào sắp hết để nhập hàng.",
                "how": "Dự báo theo mẫu giày rồi chia xuống size/màu; tự chọn Holt / trung bình 4 tuần / kết hợp bằng backtest MAE; cắt đơn sỉ đột biến; đề xuất số đôi cần nhập.",
            },
            {
                "title": "Phát hiện đơn COD rủi ro (bom hàng)",
                "status": "done", "effort": "M", "link": "/admin/cod-risk",
                "why": "Bài toán thực tế của shop Việt Nam, dễ thuyết phục hội đồng.",
                "how": "Điểm 0–100 từ yếu tố giải thích được + Logistic Regression kiểm chứng bằng ROC-AUC (chia theo thời gian, không rò rỉ tương lai); chỉ trộn điểm ML khi AUC đủ tốt; nhãn rủi ro trong danh sách đơn.",
            },
            {
                "title": "Đặt hàng nhanh bằng câu nói tự nhiên",
                "status": "done", "effort": "M", "link": "/",
                "why": "Khách gõ “mua 2 đôi Vomero size 42 màu xanh” là giày vào giỏ.",
                "how": "Công cụ add_to_cart của chatbot (OpenAI function calling hoặc luật tiếng Việt): thiếu size/màu thì hỏi lại, kiểm tra tồn kho, tối đa 5 đôi/lần; khách tự xác nhận ở trang thanh toán — trợ lý không tự đặt đơn.",
            },
            {
                "title": "Phân loại ưu tiên đơn bằng ML + email AI",
                "status": "done", "effort": "M",
                "why": "Nền tảng AI hiện có của đồ án.",
                "how": "TF-IDF + Logistic Regression (.pkl) chấm High/Medium/Low khi đặt hàng; đơn High được OpenAI soạn email (có mẫu dự phòng), theo dõi trong OrderLogs.",
            },
        ],
    },
    {
        "group": "Trải nghiệm khách hàng",
        "icon": "🛍️",
        "intro": "Làm cho cửa hàng giống sản phẩm thật mà khách sẵn sàng dùng.",
        "items": [
            {
                "title": "Thanh toán online VNPay (sandbox + cổng mô phỏng)",
                "status": "done", "effort": "M", "link": "/checkout",
                "why": "Hoàn thiện luồng mua hàng đầu–cuối, hội đồng rất hay hỏi về thanh toán.",
                "how": "Chuẩn VNPay 2.1.0: ký HMAC-SHA512, kiểm tra chữ ký & số tiền ở return URL và IPN, chống gửi lại; tự xác nhận đơn khi trả tiền; thanh toán lại khi lỗi. Chưa có mã merchant thì dùng cổng mô phỏng cùng cơ chế ký. MoMo làm tương tự.",
            },
            {
                "title": "Theo dõi đơn hàng thời gian thực + email thật",
                "status": "done", "effort": "M", "link": "/admin/order-logs",
                "why": "Khách thấy trạng thái đổi ngay khi admin cập nhật.",
                "how": "Trang đơn hàng hỏi /my-orders/{id}/status mỗi 10 giây (chạy được trên serverless); email SMTP thật (Gmail App Password): xác nhận đơn, báo đổi trạng thái, email VIP do AI viết; chống chèn header.",
            },
            {
                "title": "Đánh giá kèm ảnh khách chụp",
                "status": "done", "effort": "S", "link": "/admin/reviews",
                "why": "Tăng độ tin cậy, bảng product_reviews đã có sẵn cột ảnh.",
                "how": "Ảnh được giải mã lại bằng Pillow: xóa EXIF/GPS, xoay đúng chiều, thu nhỏ ≤ 1600px, chặn file giả ảnh; lưu Supabase Storage (máy dev lưu tạm static/uploads). Khách thay/xóa ảnh được.",
            },
            {
                "title": "Wishlist, so sánh giày, mã giảm giá & flash sale",
                "status": "done", "effort": "M", "link": "/admin/coupons",
                "why": "Tính năng thương mại điện tử quen thuộc, dễ demo.",
                "how": "Wishlist ♥, so sánh tối đa 3 đôi, mã giảm % hoặc số tiền (đơn tối thiểu, hạn dùng, giới hạn lượt, kiểm tra lại trong giao dịch, trả lượt khi hủy đơn), flash sale đếm ngược trên trang chủ.",
            },
            {
                "title": "Ảnh theo màu + chọn size/màu riêng + đủ size 38–44",
                "status": "done", "effort": "M",
                "why": "Chọn màu nào ảnh đổi theo màu đó, size hết hàng bị gạch.",
                "how": "Ảnh studio 4 góc cho mỗi phối màu, admin tải ảnh thật theo màu, biến thể đủ size cho mọi màu.",
            },
        ],
    },
    {
        "group": "Quản trị & dữ liệu",
        "icon": "📊",
        "intro": "Biến dữ liệu thành quyết định — phần hội đồng đánh giá cao ở đồ án thương mại điện tử.",
        "items": [
            {
                "title": "Dashboard biểu đồ (doanh thu, size/màu bán chạy, tỉ lệ ưu tiên)",
                "status": "done", "effort": "S", "link": "/admin",
                "why": "Hình ảnh trực quan, nhìn là hiểu ngay giá trị của dữ liệu.",
                "how": "Biểu đồ vẽ sẵn phía máy chủ (không cần thư viện, chạy cả khi offline): doanh thu 30 ngày, biến thể bán chạy, đường cong size, đơn theo tuần & mức ưu tiên.",
            },
            {
                "title": "Xuất báo cáo Excel / PDF",
                "status": "done", "effort": "S", "link": "/admin/reports",
                "why": "Đúng nhu cầu nghiệp vụ của quản lý cửa hàng.",
                "how": "Excel (openpyxl) cho đơn hàng, tồn kho, khách hàng, đánh giá — chặn chèn công thức; báo cáo tổng hợp in/lưu PDF từ trình duyệt.",
            },
            {
                "title": "Phân quyền nhân viên (kho, CSKH) + nhật ký thao tác",
                "status": "done", "effort": "M", "link": "/admin/staff",
                "why": "Thể hiện tư duy bảo mật và vận hành nhiều người dùng.",
                "how": "Vai trò nhân viên kho / CSKH kiểm tra ở máy chủ theo đường dẫn, đọc lại từ CSDL mỗi yêu cầu (hạ quyền / khóa có hiệu lực ngay); nhật ký ghi mọi thao tác và lần bị từ chối.",
            },
            {
                "title": "Kiểm duyệt đánh giá sản phẩm",
                "status": "done", "effort": "S",
                "why": "Chỉ khách đã nhận hàng mới đánh giá được; admin ẩn/hiện nhận xét.",
                "how": "Trang Đánh giá Sản phẩm với điểm trung bình và tỉ lệ khách sẽ mua lại.",
            },
        ],
    },
    {
        "group": "Kỹ thuật & triển khai",
        "icon": "⚙️",
        "intro": "Chứng minh dự án được làm theo quy trình phần mềm chuyên nghiệp.",
        "items": [
            {
                "title": "CI/CD với GitHub Actions",
                "status": "done", "effort": "S",
                "why": "Mỗi lần đẩy code tự chạy toàn bộ test — bằng chứng chất lượng rõ ràng.",
                "how": "Mỗi push/PR: ruff bắt lỗi cú pháp & tên chưa định nghĩa, rồi chạy toàn bộ test trên PostgreSQL 16 thật dựng từ chính các file SQL của dự án; badge trạng thái trên README.",
            },
            {
                "title": "Docker Compose (app + database)",
                "status": "done", "effort": "S",
                "why": "Hội đồng chạy được dự án bằng 1 lệnh.",
                "how": "docker compose up --build: PostgreSQL 16 dựng từ chính file SQL của dự án, Redis, ứng dụng chạy bằng user không phải root, có healthcheck.",
            },
            {
                "title": "Alembic migration thay script SQL tay",
                "status": "done", "effort": "M",
                "why": "Quản lý phiên bản CSDL an toàn khi nhiều nhánh cùng sửa bảng.",
                "how": "Revision gốc sinh từ model (16 bảng); test tự động chạy upgrade → alembic check → downgrade, báo lỗi nếu sửa model mà quên tạo migration.",
            },
            {
                "title": "Cache Redis + giới hạn tần suất API",
                "status": "done", "effort": "M", "link": "/admin",
                "why": "Nói được về hiệu năng và chống lạm dụng API.",
                "how": "Cache số liệu dashboard (tự xóa khi đơn hàng đổi), giới hạn 120 yêu cầu/phút cho /api (429 + Retry-After) và cho chatbot; dùng Redis khi có REDIS_URL, không thì bộ nhớ trong.",
            },
        ],
    },
]

DEMO_SCRIPT: list[dict[str, str]] = [
    {"time": "0:00", "title": "Mở cửa hàng", "detail": "Trang chủ → chọn 1 mẫu giày, đổi màu để ảnh đổi theo, size hết hàng bị gạch; hỏi “Hỏi SHOEX”: “giày chạy bộ dưới 4 triệu”, “chân 26 cm chân bè mua Vomero size nào”."},
    {"time": "1:00", "title": "Đặt đơn gấp & trả tiền online", "detail": "Ghi chú “cần gấp trong ngày”, chọn VNPay → cổng thanh toán (kiểm tra chữ ký HMAC) → đơn tự chuyển Đã xác nhận; model ML chấm High ngay khi đặt."},
    {"time": "2:00", "title": "AI làm việc phía sau", "detail": "Admin → OrderLogs: email VIP do AI soạn tự động trong BackgroundTask (có cơ chế dự phòng & retry)."},
    {"time": "3:00", "title": "Hoàn tất & đánh giá", "detail": "Admin chuyển đơn Hoàn thành → khách đánh giá 5 sao → điểm trung bình trên trang sản phẩm cập nhật."},
    {"time": "3:30", "title": "Cảm xúc & gợi ý", "detail": "Admin → Đánh giá: lọc nhận xét tiêu cực do AI phát hiện; trang sản phẩm hiển thị “Giày tương tự” từ hệ gợi ý."},
    {"time": "3:50", "title": "Vận hành bằng dữ liệu", "detail": "Admin → Dự báo & Nhập hàng (size/màu cần nhập, phương pháp tự chọn bằng backtest) và Rủi ro đơn COD (điểm + lý do, AUC trung thực)."},
    {"time": "4:15", "title": "Giám sát model", "detail": "Admin → Giám sát Model AI: gõ thử 1 câu cho hội đồng xem model dự đoán trực tiếp, confusion matrix, so sánh thuật toán."},
]


FUTURE_IDEAS = [
    {"title": "Ứng dụng di động (PWA)", "how": "Cài SHOEX lên màn hình điện thoại, thông báo đẩy khi đơn đổi trạng thái."},
    {"title": "Thanh toán production VNPay / MoMo", "how": "Đăng ký merchant thật, đối soát giao dịch hằng ngày, hoàn tiền tự động khi hủy đơn."},
    {"title": "A/B test thuật toán gợi ý", "how": "Chia khách thành 2 nhóm, đo tỉ lệ bấm và mua để chọn mô hình gợi ý tốt hơn trên dữ liệu thật."},
]


def _ml_report() -> dict[str, Any]:
    path = BASE_DIR / "ml_training" / "evaluation_report.json"
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        logger.warning("Không đọc được %s", path)
        return {}
    best = report.get("selected_best_model", "")
    best_eval = report.get("models_evaluation", {}).get(best, {})
    return {
        "model": best,
        "vectorizer": report.get("selected_vectorizer", ""),
        "samples": report.get("total_samples"),
        "cv_f1": best_eval.get("cv_5fold_macro_f1_mean"),
        "compared": len(report.get("models_evaluation", {})),
    }


def get_project_snapshot(db: Session) -> dict[str, Any]:
    count = lambda stmt: int(db.scalar(stmt) or 0)  # noqa: E731
    avg_rating = db.scalar(select(func.avg(ProductReview.rating)).where(ProductReview.is_visible == True))  # noqa: E712
    return {
        "products": count(select(func.count(Product.product_id))),
        "variants": count(select(func.count(ProductVariant.variant_id))),
        "customers": count(select(func.count(User.user_id)).where(User.role == "customer")),
        "orders": count(select(func.count(Order.order_id))),
        "high_orders": count(select(func.count(Order.order_id)).where(Order.priority == "High")),
        "reviews": count(select(func.count(ProductReview.review_id))),
        "avg_rating": round(float(avg_rating or 0), 1),
        "ai_emails": count(select(func.count(OrderLog.log_id)).where(OrderLog.log_status == "COMPLETED")),
        "openai_emails": count(
            select(func.count(OrderLog.log_id)).where(OrderLog.log_status == "COMPLETED", OrderLog.email_source == "OPENAI")
        ),
        "ml": _ml_report(),
    }


def roadmap_summary() -> dict[str, int]:
    items = [item for group in ROADMAP for item in group["items"]]
    return {key: sum(1 for i in items if i["status"] == key) for key in STATUS_LABELS}
