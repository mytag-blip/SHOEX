"""
Smoke test cho bản deploy SHOEX (Vercel + Supabase) — bằng chứng cho tiêu chí Y3 của ASM ITA203.

Chạy sau khi deploy để kiểm tra nhanh toàn bộ luồng chính trên URL thật:
  1. Health check: kết nối DB (phải là postgresql khi chạy trên Vercel) + nạp model .pkl
  2. Trang web SSR (storefront, login, /docs) trả về HTTP 200
  3. API public: danh mục & sản phẩm đọc được từ Supabase
  4. Bảo mật: gọi API không có / sai X-API-Key bị chặn 401
  5. ML: /ai/predict-priority trả về High/Medium/Low
  6. Luồng ASM đầy đủ: tạo đơn High -> BackgroundTasks -> OrderLogs COMPLETED
  7. Dọn dẹp: xóa đơn test (trừ khi dùng --keep-order)

Cách dùng (PowerShell):
  python scripts/smoke_test_deploy.py --base-url https://<ten-app>.vercel.app --api-key <APP_API_KEY>
  # hoặc đặt biến môi trường SHOEX_BASE_URL và APP_API_KEY rồi chạy không tham số.

Script trả exit code 0 nếu mọi bước PASS, 1 nếu có bước FAIL; kết quả có thể ghi ra
file JSON bằng --report để đính kèm vào bài nộp.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone

import httpx

HIGH_PRIORITY_DESCRIPTION = (
    "Air Jordan 1 Retro High OG Chicago (Size 42, Đỏ Trắng Đen) x2 đôi - Tổng 11.000.000đ. "
    "Khách VIP yêu cầu giao gấp hỏa tốc trong ngày trước 17h, đóng gói double-box."
)


@dataclass
class StepResult:
    name: str
    passed: bool
    detail: str
    elapsed_ms: float


@dataclass
class SmokeReport:
    base_url: str
    started_at: str
    steps: list[StepResult] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return all(step.passed for step in self.steps)


class SmokeTester:
    def __init__(self, base_url: str, api_key: str, timeout: float, log_wait: float, keep_order: bool):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.log_wait = log_wait
        self.keep_order = keep_order
        self.client = httpx.Client(base_url=self.base_url, timeout=timeout, follow_redirects=False)
        self.report = SmokeReport(base_url=self.base_url, started_at=datetime.now(timezone.utc).isoformat())
        self.created_order_id: int | None = None

    # ------------------------------------------------------------------ helpers
    def _auth(self) -> dict[str, str]:
        return {"X-API-Key": self.api_key}

    def _run(self, name: str, func) -> bool:
        start = time.perf_counter()
        try:
            detail = func()
            passed = True
        except AssertionError as exc:
            detail, passed = str(exc), False
        except httpx.HTTPError as exc:
            detail, passed = f"{type(exc).__name__}: {exc}", False
        elapsed = (time.perf_counter() - start) * 1000
        self.report.steps.append(StepResult(name, passed, str(detail), round(elapsed, 1)))
        mark = "PASS" if passed else "FAIL"
        print(f"[{mark}] {name} ({elapsed:.0f} ms) - {detail}")
        return passed

    @staticmethod
    def _expect_status(resp: httpx.Response, *expected: int) -> None:
        assert resp.status_code in expected, (
            f"{resp.request.method} {resp.request.url.path} -> HTTP {resp.status_code} "
            f"(mong đợi {expected}): {resp.text[:200]}"
        )

    # -------------------------------------------------------------------- steps
    def step_health(self) -> str:
        resp = self.client.get("/api/v1/health")
        self._expect_status(resp, 200)
        data = resp.json()
        assert data.get("database_status") == "connected", f"DB chưa kết nối: {data}"
        dialect = data.get("database_dialect")
        is_local = "127.0.0.1" in self.base_url or "localhost" in self.base_url
        if not is_local:
            assert dialect == "postgresql", (
                f"Bản deploy đang dùng dialect '{dialect}', cần 'postgresql' (Supabase). "
                "Kiểm tra lại DATABASE_URL trên Vercel."
            )
        return f"dialect={dialect}, model={data.get('ml_model')} + {data.get('ml_vectorizer')}"

    def step_web_pages(self) -> str:
        checked = []
        for path in ("/", "/products", "/login", "/docs"):
            resp = self.client.get(path)
            self._expect_status(resp, 200)
            checked.append(path)
        return "HTTP 200: " + ", ".join(checked)

    def step_public_catalog(self) -> str:
        cats = self.client.get("/api/v1/categories")
        self._expect_status(cats, 200)
        prods = self.client.get("/api/v1/products")
        self._expect_status(prods, 200)
        n_cats, n_prods = len(cats.json()), len(prods.json())
        assert n_cats > 0 and n_prods > 0, (
            f"categories={n_cats}, products={n_prods}: chưa có dữ liệu. "
            "Hãy chạy database/postgres/SHOEX_SAMPLE_DATA_POSTGRES.sql trên Supabase."
        )
        return f"{n_cats} danh mục, {n_prods} sản phẩm"

    def step_api_key_enforced(self) -> str:
        missing = self.client.get("/api/v1/orders")
        self._expect_status(missing, 401)
        wrong = self.client.get("/api/v1/orders", headers={"X-API-Key": "wrong-key-for-smoke-test"})
        self._expect_status(wrong, 401)
        ok = self.client.get("/api/v1/orders", params={"limit": 1}, headers=self._auth())
        self._expect_status(ok, 200)
        return "thiếu key -> 401, sai key -> 401, đúng key -> 200"

    def step_predict_priority(self) -> str:
        resp = self.client.post(
            "/api/v1/ai/predict-priority",
            json={"product_description": HIGH_PRIORITY_DESCRIPTION},
            headers=self._auth(),
        )
        self._expect_status(resp, 200)
        data = resp.json()
        assert data.get("priority") in {"High", "Medium", "Low"}, f"priority không hợp lệ: {data}"
        return f"priority={data['priority']}, confidence={data.get('confidence')}"

    def step_high_order_background_task(self) -> str:
        resp = self.client.post(
            "/api/v1/orders",
            json={
                "customer_name": "Smoke Test SHOEX",
                "product_description": HIGH_PRIORITY_DESCRIPTION,
                "priority": "High",
                "total_amount": "11000000.00",
            },
            headers=self._auth(),
        )
        self._expect_status(resp, 201)
        order = resp.json()
        self.created_order_id = order["order_id"]
        assert order["priority"] == "High", f"Đơn tạo ra không phải High: {order['priority']}"

        # BackgroundTasks chạy sau khi response trả về -> chờ OrderLog chuyển sang trạng thái cuối.
        deadline = time.monotonic() + self.log_wait
        last_status = None
        while time.monotonic() < deadline:
            detail = self.client.get(f"/api/v1/orders/{self.created_order_id}", headers=self._auth())
            self._expect_status(detail, 200)
            logs = detail.json().get("logs", [])
            if logs:
                last_status = logs[0]["log_status"]
                if last_status in {"COMPLETED", "FAILED"}:
                    break
            time.sleep(1.0)

        assert last_status == "COMPLETED", (
            f"OrderLog của đơn #{self.created_order_id} dừng ở trạng thái {last_status!r} sau {self.log_wait:.0f}s. "
            "Nếu là PENDING/PROCESSING, BackgroundTask có thể đã bị Vercel cắt; thử nút Retry ở /admin/order-logs."
        )
        source = logs[0].get("email_source")
        return f"order #{self.created_order_id}: OrderLog COMPLETED, email_source={source}"

    def cleanup(self) -> None:
        if self.created_order_id is None or self.keep_order:
            return

        def _delete() -> str:
            resp = self.client.delete(f"/api/v1/orders/{self.created_order_id}", headers=self._auth())
            self._expect_status(resp, 200, 204)
            return f"đã xóa đơn test #{self.created_order_id}"

        self._run("Dọn dẹp đơn test", _delete)

    # ---------------------------------------------------------------------- run
    def run(self) -> SmokeReport:
        print(f"SHOEX smoke test -> {self.base_url}\n")
        if not self._run("Health check (DB + model .pkl)", self.step_health):
            print("\nDừng lại: health check thất bại nên các bước sau sẽ không có ý nghĩa.")
            return self.report
        self._run("Trang web SSR", self.step_web_pages)
        self._run("API catalog công khai", self.step_public_catalog)
        self._run("Bảo mật X-API-Key", self.step_api_key_enforced)
        self._run("ML dự đoán priority", self.step_predict_priority)
        try:
            self._run("Đơn High -> BackgroundTasks -> OrderLogs", self.step_high_order_background_task)
        finally:
            self.cleanup()
        return self.report


def main() -> int:
    # Console Windows mặc định cp1252 không in được tiếng Việt.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="Smoke test bản deploy SHOEX (Vercel + Supabase).")
    parser.add_argument("--base-url", default=os.getenv("SHOEX_BASE_URL"), help="VD: https://shoex.vercel.app")
    parser.add_argument("--api-key", default=os.getenv("APP_API_KEY"), help="Giá trị APP_API_KEY đã đặt trên Vercel")
    parser.add_argument("--timeout", type=float, default=30.0, help="Timeout mỗi request (giây), mặc định 30")
    parser.add_argument("--log-wait", type=float, default=30.0, help="Thời gian chờ OrderLog COMPLETED (giây)")
    parser.add_argument("--keep-order", action="store_true", help="Giữ lại đơn test để xem trên trang Admin")
    parser.add_argument("--report", help="Ghi kết quả ra file JSON (VD: docs/final_delivery/smoke_test_result.json)")
    args = parser.parse_args()

    if not args.base_url or not args.api_key:
        parser.error("Cần --base-url và --api-key (hoặc biến môi trường SHOEX_BASE_URL, APP_API_KEY).")

    tester = SmokeTester(args.base_url, args.api_key, args.timeout, args.log_wait, args.keep_order)
    report = tester.run()

    total = len(report.steps)
    passed = sum(step.passed for step in report.steps)
    print(f"\nKết quả: {passed}/{total} bước PASS")

    if args.report:
        with open(args.report, "w", encoding="utf-8") as fh:
            json.dump(
                {**asdict(report), "passed": report.passed, "summary": f"{passed}/{total} PASS"},
                fh,
                ensure_ascii=False,
                indent=2,
            )
        print(f"Đã ghi báo cáo: {args.report}")

    return 0 if report.passed else 1


if __name__ == "__main__":
    sys.exit(main())
