# Human review — L02 AI Agent Challenge

## Agent proposal

Agent đề xuất thực hiện ba change requests trên baseline
`d8d5a97b15f5fd40acdc92b3a7d0545f2064416e`:

- **CR-01:** Thay running `MAX(ingestion_time)` bằng `LAG()` trong
  `sql/04_transaction_state.sql`. Giữ `BOOL_OR()` trên toàn bộ transaction
  và phép so sánh nghiêm ngặt `>`.
- **CR-02:** Giữ các test hiện có và bổ sung AT01–AT07. AT03 so sánh cả
  running `MAX` và `LAG` với oracle kiểm tra mọi cặp sequence.
- **CR-03:** Pin DuckDB và pytest theo môi trường đã sử dụng, cập nhật README,
  tài liệu thiết kế và kết quả kiểm thử.
- **Backfill bằng chứng:** Chạy lại baseline từ commit, chạy test hiện tại,
  so sánh ba CSV và ghi lại kết quả trong `docs/agent/`.

## Human verification

Người giao việc đã xem và duyệt bản nháp CR-01 trước khi agent patch SQL.
Trong phần Code Defense, người giao việc đã xem phân tích tính tương đương
giữa running `MAX` và `LAG` đối với cờ out-of-order ở cấp transaction.

Người giao việc đã xem expected output cho AT01–AT07 và duyệt bản nháp
CR-02 trước khi bổ sung test. Người giao việc cũng đã duyệt bản nháp CR-03
và kế hoạch backfill bằng chứng.

Các kiểm tra kỹ thuật do agent thực hiện có log để đối chiếu:

| Kiểm tra | Kết quả | Bằng chứng |
|---|---|---|
| Chạy lại test từ commit baseline | 28 passed | `baseline_tests.txt` |
| Chạy test trên working tree sau thay đổi | 41 passed | `final_tests.txt` |
| So sánh ba CSV với commit baseline | Khớp từng byte | `OUTPUT_COMPARISON.md` |
| Thu thập Python và dependency thực tế | Python 3.11.13, DuckDB 2.0.1, pytest 9.2.0 | `environment.txt` |
| Kiểm tra dependency trong `de-project` | `pip check` không báo dependency lỗi | `../TEST_RESULTS.md` |

Lần chạy baseline được thực hiện lúc 15:11 ngày 19/12/2026 theo múi giờ
`+07:00`, từ bản sao của đúng commit baseline. Lần chạy này diễn ra sau khi
CR-01 và CR-02 đã bắt đầu.

## Accepted changes

**CR-01 được chấp nhận** vì `LAG()` cùng `BOOL_OR()` giữ cờ ở cấp transaction.
Kết quả trên dataset gốc được đối chiếu với ba CSV của commit baseline.

**CR-02 được chấp nhận** vì bổ sung các tình huống AT01–AT07 theo expected
output đã review, đồng thời giữ các test hiện có. Suite sau thay đổi có
41 ca pass.

**CR-03 được chấp nhận** vì `requirements.txt` ghi đúng hai dependency trực
tiếp đang sử dụng và tài liệu mô tả cách chạy pipeline, test và đọc kết quả.

**Backfill được chấp nhận** với thời điểm thu thập baseline được ghi rõ.
`PROMPT.md` là bản tổng hợp lại từ cuộc trao đổi. Branch challenge chưa được
tạo trước khi các thay đổi bắt đầu.

## Remaining risks

- Dependency trực tiếp được pin. Dependency gián tiếp chưa được khóa đầy đủ
  bằng lock file, nên các bản cài đặt mới có thể giải quyết chúng khác nhau.
- Hướng dẫn tạo môi trường Conda mới chưa được xác nhận bằng một lần tạo và
  cài đặt trong môi trường mới. Kiểm tra dependency đã thực hiện trên
  `de-project` hiện có.
- `git diff --check` báo một dòng trắng thừa ở cuối
  `tests/test_transaction_state.py`. Đây là vấn đề định dạng được ghi nhận
  sau CR-02.
- Log baseline là bằng chứng chạy lại từ commit baseline, được thu thập sau
  khi CR-01 và CR-02 đã bắt đầu.

## Final decision

**Approve.** Người giao việc đã xác nhận chấp nhận bộ thay đổi và bằng chứng
Phase 4, với các giới hạn được ghi trong mục Remaining risks.
