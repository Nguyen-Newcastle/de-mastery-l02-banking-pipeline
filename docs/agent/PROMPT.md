# Tổng hợp yêu cầu giao cho agent

Tài liệu này được tổng hợp lại từ các yêu cầu đã trao đổi, sau khi CR-01 và CR-02 đã được thực hiện. Đây là bản diễn giải để người giao việc review, không phải bản sao nguyên văn một prompt duy nhất.

## Context

Repository L02 chứa pipeline DuckDB đọc payment events, áp dụng contract trong `docs/CONTRACT.md` và xuất ba CSV. Baseline đã review là commit `d8d5a97b15f5fd40acdc92b3a7d0545f2064416e`. Môi trường làm việc là Conda `de-project`.

## Objective và phạm vi

- CR-01 thay running MAX bằng LAG trong `sql/04_transaction_state.sql`, giữ semantics ở cấp transaction.
- CR-02 bổ sung regression tests AT01–AT07 trong `tests/test_transaction_state.py`.
- CR-03 cải thiện dependency reproducibility, README, tài liệu thiết kế và kết quả kiểm thử.
- Backfill bằng chứng trong `docs/agent/`. CR-04 nằm ngoài phạm vi.

## Constraints và acceptance

Giữ business contract, validation rules, schema và kết quả ba CSV trên dataset gốc. Giữ existing tests và không sửa test để che giấu lỗi. Out-of-order dựa trên lần nhận đầu tiên, so sánh nghiêm ngặt, và vẫn phát hiện được đảo thứ tự ở giữa lịch sử. Test oracle phải được người giao việc review.

## Verification và deliverables

Chạy baseline từ commit đã chỉ định, ghi rõ thời điểm backfill. Chạy toàn bộ test sau thay đổi, so sánh ba CSV với baseline, kiểm tra diff và ghi log thực tế. Cung cấp code, tài liệu, thông tin môi trường và bằng chứng để review.

## Ranh giới phê duyệt

Đề xuất kế hoạch và bản nháp trước khi patch từng phần. Người giao việc duyệt CR-01, CR-02 và CR-03. Tạo branch và push được để tới bước sau theo hướng dẫn của người giao việc.
