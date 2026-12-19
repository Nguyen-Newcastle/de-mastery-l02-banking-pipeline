# Kết quả kiểm thử L02

## Môi trường

Các lệnh được chạy từ thư mục gốc `l02_starter` trong Conda `de-project`, với Python 3.11.13, DuckDB 2.0.1 và pytest 9.2.0.

## Kiểm thử sau CR-02 và cập nhật tài liệu CR-03

```bash
conda activate de-project
python -B -m pytest -v -p no:cacheprovider
```

Kết quả thực tế:

```text
41 passed in 23.60s
```

Log đầy đủ và thời điểm chạy được lưu trong `docs/agent/final_tests.txt`. Bộ test gồm 28 ca hiện có và 13 ca mới sau khi pytest mở rộng AT01–AT07. AT03 so sánh running MAX và LAG với oracle kiểm tra mọi cặp sequence.

## Baseline và so sánh output

Commit baseline là `d8d5a97b15f5fd40acdc92b3a7d0545f2064416e`. Baseline được chạy lại sau khi CR-01 và CR-02 đã bắt đầu, từ bản sao của commit trong thư mục tạm. Kết quả thực tế là `28 passed in 17.73s`. Log và thời điểm chạy nằm trong `docs/agent/baseline_tests.txt`.

Chạy pipeline hiện tại với CSV gốc vào thư mục tạm và so từng byte với các file từ commit baseline:

```text
transaction_state.csv identical
transaction_exceptions.csv identical
quality_summary.csv identical
```

Phương pháp và SHA-256 được ghi trong `docs/agent/OUTPUT_COMPARISON.md`. Test CLI trong suite cũng kiểm tra rerun và shuffled input.

## Kiểm tra dependency

Trong `de-project`, `python -m pip check` trả về:

```text
No broken requirements found.
```

`python -m pip install --dry-run -r requirements.txt` xác nhận hai phiên bản đã pin được cài trong môi trường hiện tại. Chưa chạy tạo và cài đặt trong môi trường mới. Danh sách `pip freeze` và thời điểm thu thập nằm trong `docs/agent/environment.txt`.
