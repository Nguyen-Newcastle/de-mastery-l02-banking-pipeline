# Kết quả kiểm thử L02

Chạy từ thư mục gốc `l02_starter`.

```bash
python -m pytest -q
```

Log thực tế từ lần chạy sau khi bổ sung chú thích cho SQL và bộ test.

```text
............................                                             [100%]
28 passed in 16.84s
```

Bộ test gồm 5 starter tests và 23 ca bổ sung. Oracle kiểm tra cả 14 giao dịch
trong CSV gốc, 10 cột của `transaction_state`, các exceptions và 7 metric của
`quality_summary`. Các fixture bổ sung kiểm tra xung đột event ID xuyên giao dịch,
thiếu transaction ID, giá trị sai kiểu, một delivery có nhiều lỗi và điều kiện
phát hành cho batch sạch hoặc batch rỗng.

Test CLI xác nhận cả ba CSV giống từng byte khi chạy lại vào cùng thư mục đầu
ra và khi xáo thứ tự các dòng đầu vào. Test dùng thư mục tạm cho fixture và
CSV đầu ra.

## Đối chiếu CSV sau khi chạy pipeline

Chạy pipeline với dữ liệu gốc và một thư mục đầu ra tạm, rồi dùng `cmp` để so
từng byte với ba tệp nộp bài đang có trong `outputs/`.

```bash
conda activate de-project
output_check_dir="$(mktemp -d)" &&
python -m src.pipeline --output "$output_check_dir" &&
for name in transaction_state.csv transaction_exceptions.csv quality_summary.csv; do
  cmp "outputs/$name" "$output_check_dir/$name" || exit 1
  printf '%s: identical\n' "$name"
done
```

Log thực tế của phép so sánh.

```text
transaction_state.csv: identical
transaction_exceptions.csv: identical
quality_summary.csv: identical
```

## Git commit

Chưa có commit hash cho bản nộp `l02_starter`.
