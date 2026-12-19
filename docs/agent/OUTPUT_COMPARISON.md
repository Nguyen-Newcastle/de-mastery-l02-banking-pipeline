# So sánh output với baseline

Baseline là commit `d8d5a97b15f5fd40acdc92b3a7d0545f2064416e`. Chạy `python -m src.pipeline --output <thư mục tạm>` với CSV gốc trong môi trường `de-project`, sau đó đọc từng file từ commit bằng `git show <commit>:outputs/<tên file>` và so sánh từng byte.

| File | Kết quả | SHA-256 baseline |
|---|---|---|
| transaction_state.csv | Khớp từng byte | `c6070873429c59f95c0154d4ca8ad103d8b279f0e663f36a6d2ee4ec3e211212` |
| transaction_exceptions.csv | Khớp từng byte | `1df2d1afe7fab3b1f85f468a225db5849e2f86630850b23b0b2ff5da86407b3c` |
| quality_summary.csv | Khớp từng byte | `8e770fadd643bdff5e16b8595eab84776494dec8cf5064b2e87033780a3e4d1a` |
