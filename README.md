# L02 — Banking Transaction State Engine

Pipeline xử lý payment events từ Core Banking bằng DuckDB. Pipeline kiểm tra schema và business rules, nhận diện duplicate và conflict, sau đó tạo trạng thái giao dịch đáng tin cậy cùng exceptions và quality summary.

## Môi trường

Project đã được kiểm thử với Python 3.11.13, DuckDB 2.0.1 và pytest 9.2.0. Các phiên bản DuckDB và pytest được pin trong `requirements.txt`.

Để tạo môi trường Conda mới:

```bash
conda create -n de-project python=3.11.13
conda activate de-project
python -m pip install -r requirements.txt
```

Nếu đã có môi trường `de-project`, kích hoạt môi trường và kiểm tra phiên bản:

```bash
conda activate de-project
python -c "import sys, duckdb, pytest; print(sys.version); print('duckdb', duckdb.__version__); print('pytest', pytest.__version__)"
python -m pip check
```

### Tạo môi trường bằng `venv`

Có thể dùng `venv` để tạo môi trường Python ngay trong thư mục project.
Project đã được kiểm thử với Python 3.11.13. Hãy kiểm tra phiên bản Python
trước khi tạo môi trường.

Trên macOS hoặc Linux, từ thư mục gốc `l02_starter`:

```bash
python3.11 --version
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
```

Trên Windows, dùng PowerShell từ thư mục gốc `l02_starter`:

```powershell
py -3.11 --version
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip check
```

Sau khi kích hoạt môi trường, kiểm tra các phiên bản đã cài:

```bash
python -c "import sys, duckdb, pytest; print(sys.version); print('duckdb', duckdb.__version__); print('pytest', pytest.__version__)"
```

Chạy pipeline và test trong môi trường đã kích hoạt:

```bash
python -m src.pipeline
python -m pytest -q
```

Thư mục `.venv/` đã được khai báo trong `.gitignore`. Khi làm việc xong, có
thể thoát môi trường bằng lệnh:

```bash
deactivate
```

## Chạy pipeline

Từ thư mục gốc `l02_starter`:

```bash
conda activate de-project
python -m src.pipeline
```

Runner đọc `data/payment_events.csv`, thực thi các file SQL theo thứ tự và ghi ba file:

- `outputs/transaction_state.csv`
- `outputs/transaction_exceptions.csv`
- `outputs/quality_summary.csv`

Để kiểm tra số dòng và schema raw:

```bash
python -m src.pipeline --inspect
```

Runner cũng hỗ trợ đường dẫn đầu vào và đầu ra tùy chọn:

```bash
python -m src.pipeline --input data/payment_events.csv --output outputs
```

## Kiểm thử

```bash
conda activate de-project
python -m pytest -q
```

Bộ test kiểm tra dữ liệu mẫu, schema output, business rules, quarantine, quality gate, rerun và shuffled input. Các regression tests AT01–AT07 kiểm tra out-of-order, tính tương đương của running `MAX` và `LAG`, missing sequence, event ID conflict và nhiều vi phạm cùng lúc.

Thiết kế được mô tả trong `docs/DESIGN.md`. Lệnh chạy và log kiểm thử thực tế được ghi trong `docs/TEST_RESULTS.md`. Business contract nằm trong `docs/CONTRACT.md`.
