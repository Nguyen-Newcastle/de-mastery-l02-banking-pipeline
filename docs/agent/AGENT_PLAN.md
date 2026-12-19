# Kế hoạch và tiến trình agent — L02 AI Agent Challenge

Tài liệu này tổng hợp lại kế hoạch và quá trình thực hiện từ cuộc trao đổi giữa người giao việc và agent. Nội dung được ghi bổ sung sau khi CR-01 và CR-02 đã thực hiện.

Baseline được xác định là commit:

```text
d8d5a97b15f5fd40acdc92b3a7d0545f2064416e
```

## 1. Mục tiêu và phạm vi

Phase 4 gồm ba change requests bắt buộc:

- **CR-01:** Refactor phát hiện out-of-order từ running `MAX` sang `LAG`.
- **CR-02:** Bổ sung regression tests và edge cases AT01–AT07.
- **CR-03:** Cải thiện khả năng tái lập dependency và cập nhật tài liệu.

Business contract trong `docs/CONTRACT.md` là cơ sở để xác định kết quả đúng. Các thay đổi phải giữ validation rules, schema output và kết quả của ba CSV trên dataset gốc. CR-04 về physical record traceability nằm ngoài phạm vi được giao.

## 2. Xác lập baseline

Agent kiểm tra repository, contract, năm bước SQL, runner, bộ test hiện có và môi trường `de-project`. Trước Phase 4, pipeline có 28 test đã được ghi nhận là pass. Commit baseline chứa source code, test, tài liệu và ba CSV output.

Kế hoạch kiểm chứng baseline gồm:

1. Lấy đúng nội dung của commit baseline vào thư mục tạm.
2. Chạy toàn bộ test trên bản sao đó bằng môi trường `de-project`.
3. Ghi log, mã thoát, commit và thời điểm chạy vào `baseline_tests.txt`.
4. Dùng ba CSV trong commit làm mốc so sánh với kết quả sau thay đổi.

Baseline được chạy lại lúc **15:11 ngày 19/12/2026, múi giờ `+07:00`**, sau khi CR-01 và CR-02 đã bắt đầu. Kết quả là **28 passed**. Log thực tế nằm trong `baseline_tests.txt`.

## 3. CR-01 — Refactor out-of-order detection

### Kế hoạch

Trong `sql/04_transaction_state.sql`, thay running maximum của `ingestion_time` bằng `LAG()` theo thứ tự `source_seq` trong từng transaction.

Giữ `BOOL_OR()` trên toàn bộ transaction để phát hiện cả trường hợp đảo thứ tự xuất hiện trước cặp event cuối. Phép so sánh tiếp tục dùng `>` để hai lần nhận cùng thời điểm không bật cờ. `COALESCE(..., FALSE)` xử lý trường hợp transaction chỉ có một logical event.

### Kiểm chứng dự kiến

- `transaction_state` giữ nguyên 10 cột và một dòng trên mỗi transaction hợp lệ.
- Các validation rules và quarantine tiếp tục hoạt động.
- Ba CSV xuất từ dataset gốc khớp với baseline.
- Các test tiếp theo bao phủ trường hợp out-of-order ở giữa lịch sử và timestamp bằng nhau.

### Thực hiện và review

Agent trình bày bản nháp SQL và giải thích cách hoạt động của `LAG()` cùng `BOOL_OR()`. Người giao việc duyệt bản nháp trước khi patch. Sau CR-01, bộ test hiện có cho kết quả **28 passed** và ba CSV khớp từng byte với baseline.

## 4. CR-02 — Regression và edge-case tests

### Kế hoạch

Giữ các test hiện có trong `tests/test_transaction_state.py`. Bổ sung fixture bằng CSV tạm và gọi `build()` để kiểm tra pipeline qua entry point hiện tại.

Expected output được xác định từ business contract và đưa cho người giao việc review trước khi patch.

| Test | Tình huống | Kết quả kỳ vọng |
|---|---|---|
| AT01 | Out-of-order ở giữa lịch sử | Transaction hợp lệ, cờ out-of-order là `TRUE`. |
| AT02 | Mọi ingestion timestamp bằng nhau | Cờ out-of-order là `FALSE`. |
| AT03 | Nhiều chuỗi timestamp | Running `MAX`, `LAG` và oracle kiểm tra mọi cặp sequence cho cùng cờ cấp transaction. |
| AT04 | Sequence đầu lớn hơn 1 | Có `INVALID_INITIAL_SEQUENCE` blocking và transaction bị quarantine. |
| AT05 | Nhiều khoảng missing sequence | Mỗi khoảng thiếu được ghi nhận và transaction bị quarantine. |
| AT06 | Cùng event ID và transaction, một amount hợp lệ và một amount lỗi | Có `EVENT_ID_PAYLOAD_CONFLICT` và `INVALID_FIELD` blocking, không đếm là retry. |
| AT07 | Nhiều business violations đồng thời | Ghi nhận từng vi phạm độc lập và quarantine transaction. |

### Thực hiện và review

Người giao việc review expected output và duyệt bản nháp test trước khi patch. AT03 dùng oracle riêng kiểm tra mọi cặp sequence theo định nghĩa trong contract. Sau khi pytest mở rộng test tham số hóa, AT01–AT07 bổ sung 13 ca.

Bộ test sau thay đổi có **41 ca pass**. Log đầy đủ nằm trong `final_tests.txt`.

## 5. CR-03 — Dependency reproducibility và tài liệu

### Kế hoạch

Kiểm tra các phiên bản thực tế trong `de-project`, cập nhật dependency trực tiếp để khớp môi trường đã sử dụng và ghi hướng dẫn chạy có thể tái lập.

Các file thuộc phạm vi:

- `requirements.txt` để pin DuckDB và pytest.
- `README.md` để hướng dẫn thiết lập môi trường, chạy pipeline và test.
- `docs/DESIGN.md` để phản ánh việc dùng `LAG()`.
- `docs/TEST_RESULTS.md` để ghi lệnh và kết quả thực tế.

### Thực hiện và review

Môi trường `de-project` sử dụng Python `3.11.13`, DuckDB `2.0.1` và pytest `9.2.0`. `requirements.txt` pin DuckDB và pytest theo đúng hai phiên bản đó. `pip check` trong môi trường hiện tại không báo dependency lỗi.

README được cập nhật để mô tả pipeline đã hoàn thành, gồm hướng dẫn Conda và hướng dẫn `venv` đã được người giao việc duyệt. Một `venv` mới đã được kiểm tra trên macOS với Python `3.11.13`. Pipeline chạy thành công, ba CSV khớp output hiện có và **41 test pass**.

## 6. Kiểm chứng output và hồ sơ bằng chứng

Agent chạy pipeline hiện tại với CSV gốc vào thư mục tạm. Sau đó, từng CSV được so sánh từng byte với file tương ứng trong commit baseline.

| Output | Kết quả |
|---|---|
| `transaction_state.csv` | Khớp từng byte |
| `transaction_exceptions.csv` | Khớp từng byte |
| `quality_summary.csv` | Khớp từng byte |

`OUTPUT_COMPARISON.md` ghi phương pháp so sánh và SHA-256 của các file baseline. Test CLI cũng kiểm tra rerun và shuffled input.

Hồ sơ bằng chứng trong `docs/agent/` gồm:

- `PROMPT.md` — bản tổng hợp lại yêu cầu đã trao đổi.
- `AGENT_PLAN.md` — kế hoạch và tiến trình thực hiện.
- `baseline_tests.txt` — log chạy lại test từ commit baseline.
- `final_tests.txt` — log test trên working tree sau thay đổi.
- `environment.txt` — Python và kết quả `pip freeze` trong `de-project`.
- `OUTPUT_COMPARISON.md` — kết quả so ba CSV với baseline.
- `HUMAN_REVIEW.md` — nội dung review, rủi ro còn lại và quyết định của người giao việc.

## 7. Phê duyệt và giới hạn

Agent trình bày kế hoạch và bản nháp trước khi patch từng change request. Người giao việc duyệt CR-01, expected output và code nháp CR-02, bản nháp CR-03, kế hoạch backfill và nội dung human review.

Baseline test trong hồ sơ là lần chạy lại từ commit sau khi công việc đã bắt đầu. `PROMPT.md` được tổng hợp từ các yêu cầu trong cuộc trao đổi. Branch challenge được tạo sau giai đoạn backfill.

Dependency trực tiếp được pin. Dependency gián tiếp chưa có lock file đầy đủ. Hướng dẫn tạo môi trường Conda mới chưa được kiểm tra bằng lần tạo môi trường mới. Kiểm tra `venv` đã được thực hiện trên macOS.
