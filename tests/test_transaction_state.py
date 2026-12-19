import csv
import random
import subprocess
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.pipeline import build


# Các tên cột theo đúng thứ tự khai báo trong contract.
SOURCE = ROOT / "data" / "payment_events.csv"
INPUT_FIELDS = (
    "event_id", "txn_id", "source_seq", "status", "amount", "currency",
    "event_time", "ingestion_time",
)
STATE_FIELDS = (
    "txn_id", "current_status", "last_source_seq", "amount", "currency",
    "first_event_time", "last_event_time", "logical_event_count",
    "is_terminal", "has_out_of_order_arrival",
)
EXCEPTION_FIELDS = (
    "txn_id", "event_id", "source_seq", "exception_code",
    "exception_detail", "is_blocking",
)
SUMMARY_FIELDS = (
    "raw_event_count", "distinct_transaction_count", "duplicate_delivery_count",
    "valid_transaction_count", "quarantined_transaction_count",
    "transaction_coverage_pct", "report_ready",
)


@pytest.fixture
def db():
    # Mỗi test mở kết nối riêng với CSV gốc và đóng kết nối sau khi kiểm tra.
    with build(SOURCE) as connection:
        yield connection


# Giữ các starter tests để kiểm tra những yêu cầu cơ bản của pipeline.
def test_raw_count(db):
    assert db.execute('SELECT COUNT(*) FROM raw_payment_events').fetchone()[0] == 46

def test_normal_settlement(db):
    assert db.execute("SELECT current_status FROM transaction_state WHERE txn_id='T001'").fetchall() == [('SETTLED',)]

def test_unique_state(db):
    assert db.execute('SELECT COUNT(*) = COUNT(DISTINCT txn_id) FROM transaction_state').fetchone()[0]

def test_no_blocking_transaction_in_state(db):
    assert db.execute('SELECT COUNT(*) FROM transaction_state s JOIN transaction_exceptions e USING(txn_id) WHERE e.is_blocking').fetchone()[0] == 0

def test_report_not_ready(db):
    assert db.execute('SELECT report_ready FROM quality_summary').fetchall() == [(False,)]


# Tạo delivery hợp lệ mặc định để mỗi ca chỉ sửa các trường đang kiểm tra.
def payment_event(**overrides):
    row = dict(
        event_id="E1", txn_id="TX1", source_seq="1", status="INITIATED",
        amount="100.00", currency="VND",
        event_time="2026-11-03T02:00:00Z",
        ingestion_time="2026-11-03T02:01:00Z",
    )
    row.update(overrides)
    return row


def write_events(path, rows):
    # Ghi dữ liệu thử vào thư mục tạm theo đúng thứ tự cột của CSV gốc.
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=INPUT_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    return path


def utc_at(hour, minute):
    return datetime(2026, 11, 3, hour, minute, tzinfo=timezone.utc)


def test_fixture_transaction_state(db):
    result = db.execute("SELECT * FROM transaction_state ORDER BY txn_id")
    assert tuple(column[0] for column in result.description) == STATE_FIELDS

    # Kết quả kỳ vọng đọc từ CSV gốc theo thứ tự source_seq. Runner dùng UTC.
    first = utc_at(2, 0)
    assert result.fetchall() == [
        ("T001", "SETTLED", 3, Decimal("100000.00"), "VND", first, utc_at(2, 10), 3, False, False),
        ("T002", "REVERSED", 4, Decimal("200000.00"), "VND", first, utc_at(2, 15), 4, True, False),
        ("T003", "FAILED", 3, Decimal("300000.00"), "VND", first, utc_at(2, 10), 3, True, False),
        ("T004", "SETTLED", 3, Decimal("400000.00"), "VND", first, utc_at(2, 10), 3, False, False),
        ("T005", "SETTLED", 3, Decimal("500000.00"), "VND", first, utc_at(2, 10), 3, False, True),
        ("T006", "SETTLED", 3, Decimal("600000.00"), "VND", first, utc_at(2, 5), 3, False, False),
    ]
    assert db.execute("DESCRIBE transaction_state").fetchall()[3][1] == "DECIMAL(20,2)"


def test_fixture_transaction_exceptions(db):
    result = db.execute("SELECT * FROM transaction_exceptions ORDER BY ALL")
    assert tuple(column[0] for column in result.description) == EXCEPTION_FIELDS
    rows = result.fetchall()
    # Kiểm tra cả mã lỗi, vị trí và cờ blocking để bắt lỗi thiếu hoặc thừa.
    assert [(txn, event, seq, code, blocking) for txn, event, seq, code, _, blocking in rows] == [
        ("T004", "T004-E3", 3, "DUPLICATE_DELIVERY", False),
        ("T007", None, 3, "MISSING_SEQUENCE", True),
        ("T008", None, 3, "SEQUENCE_CONFLICT", True),
        ("T009", "T009-E3", 3, "EVENT_ID_PAYLOAD_CONFLICT", True),
        ("T010", "T010-E1", 1, "INVALID_INITIAL_STATE", True),
        ("T010", "T010-E2", 2, "INVALID_TRANSITION", True),
        ("T011", "T011-E2", 2, "INVALID_TRANSITION", True),
        ("T011", "T011-E3", 3, "TERMINAL_STATE_VIOLATION", True),
        ("T012", "T012-E3", 3, "AMOUNT_MISMATCH", True),
        ("T013", "T013-E2", 2, "INVALID_FIELD", True),
        ("T014", "T014-E3", 3, "INVALID_FIELD", True),
    ]
    # Mỗi exception phải có mô tả để đối soát được lỗi.
    assert all(detail and detail.strip() for _, _, _, _, detail, _ in rows)

    # Tập valid và tập blocking phải phân loại đủ cả 14 giao dịch của CSV.
    valid = {txn for (txn,) in db.execute("SELECT txn_id FROM transaction_state").fetchall()}
    blocked = {txn for txn, _, _, _, _, blocking in rows if blocking}
    assert valid.isdisjoint(blocked)
    assert valid | blocked == {f"T{number:03d}" for number in range(1, 15)}


def test_fixture_quality_summary(db):
    result = db.execute("SELECT * FROM quality_summary")
    assert tuple(column[0] for column in result.description) == SUMMARY_FIELDS
    # Đối chiếu đủ bảy metric, gồm 6 giao dịch hợp lệ và 8 giao dịch bị chặn.
    assert result.fetchall() == [(46, 14, 1, 6, 8, Decimal("42.86"), False)]


@pytest.mark.parametrize("second_amount", ["100.00", "bad"], ids=["valid-payload", "invalid-amount"])
def test_event_id_conflict_blocks_both_transactions(tmp_path, second_amount):
    path = write_events(tmp_path / "conflict.csv", [
        payment_event(txn_id="TX1"),
        payment_event(txn_id="TX2", amount=second_amount),
    ])

    # Một delivery lỗi schema vẫn có thể dùng chung event_id với giao dịch khác.
    with build(path) as connection:
        assert connection.execute("""
            SELECT txn_id, event_id, is_blocking
            FROM transaction_exceptions
            WHERE exception_code = 'EVENT_ID_PAYLOAD_CONFLICT'
            ORDER BY txn_id
        """).fetchall() == [("TX1", "E1", True), ("TX2", "E1", True)]
        assert connection.execute("SELECT txn_id FROM transaction_state").fetchall() == []
        assert connection.execute("SELECT * FROM quality_summary").fetchall() == [
            (2, 2, 0, 0, 2, Decimal("0.00"), False)
        ]


@pytest.mark.parametrize("missing_txn_id", [None, "  "], ids=["null", "blank"])
def test_missing_txn_id_blocks_report_at_full_coverage(tmp_path, missing_txn_id):
    # Dòng thiếu ID không đổi mẫu số coverage nhưng vẫn chặn phát hành báo cáo.
    path = write_events(tmp_path / "missing_id.csv", [
        payment_event(),
        payment_event(event_id="E2", txn_id=missing_txn_id),
    ])

    with build(path) as connection:
        assert connection.execute("SELECT * FROM transaction_exceptions").fetchall() == [
            (None, "E2", 1, "INVALID_FIELD", "txn_id is missing or invalid", True)
        ]
        assert connection.execute("SELECT * FROM quality_summary").fetchall() == [
            (2, 1, 0, 1, 0, Decimal("100.00"), False)
        ]


# Mỗi biến thể đưa một giá trị sai vào CSV để kiểm tra lỗi qua runner.
@pytest.mark.parametrize(("field", "value"), [
    ("event_id", "  "),
    ("source_seq", "1.5"),
    ("source_seq", "9223372036854775808"),
    ("source_seq", "0"),
    ("status", "UNKNOWN"),
    ("amount", "100.001"),
    ("amount", "1000000000000000000.00"),
    ("amount", "-1.00"),
    ("currency", "USD"),
    ("event_time", "2026-11-03T02:00:00"),
    ("event_time", "2026-02-30T02:00:00Z"),
    ("ingestion_time", "2026-11-03T02:01:00+07:99"),
])
def test_invalid_field_blocks_transaction(tmp_path, field, value):
    path = write_events(tmp_path / "invalid_field.csv", [payment_event(**{field: value})])

    with build(path) as connection:
        assert connection.execute("""
            SELECT txn_id, exception_code, exception_detail, is_blocking
            FROM transaction_exceptions
        """).fetchall() == [
            ("TX1", "INVALID_FIELD", f"{field} is missing or invalid", True)
        ]
        assert connection.execute("SELECT txn_id FROM transaction_state").fetchall() == []


def test_multiple_invalid_fields_on_one_delivery(tmp_path):
    # Một delivery có ba trường sai phải tạo ba chi tiết lỗi riêng.
    path = write_events(tmp_path / "multiple_fields.csv", [
        payment_event(source_seq="1.5", amount="100.001", currency="USD"),
    ])

    with build(path) as connection:
        assert connection.execute("""
            SELECT event_id, exception_code, exception_detail, is_blocking
            FROM transaction_exceptions
            ORDER BY exception_detail
        """).fetchall() == [
            ("E1", "INVALID_FIELD", f"{field} is missing or invalid", True)
            for field in ("amount", "currency", "source_seq")
        ]


def test_retry_and_equal_first_arrival_keep_report_ready(tmp_path):
    first = payment_event(event_time="2026-11-03T02:10:00Z")
    second = payment_event(event_id="E2", source_seq="2", status="AUTHORIZED")
    retry1 = dict(first, ingestion_time="2026-11-03T02:20:00Z")
    retry2 = dict(first, ingestion_time="2026-11-03T02:30:00Z")
    path = write_events(tmp_path / "clean.csv", [retry2, second, first, retry1])

    # Cố ý đặt event_time của seq 1 sau seq 2 để kiểm tra mốc đầu và cuối theo sequence.
    # Seq 1 và 2 được nhận lần đầu cùng lúc. Hai retry đến sau không làm bật cờ.
    with build(path) as connection:
        assert connection.execute("""
            SELECT current_status, first_event_time, last_event_time,
                   logical_event_count, has_out_of_order_arrival
            FROM transaction_state
        """).fetchall() == [("AUTHORIZED", utc_at(2, 10), utc_at(2, 0), 2, False)]
        assert connection.execute("SELECT * FROM quality_summary").fetchall() == [
            (4, 1, 2, 1, 0, Decimal("100.00"), True)
        ]


def test_empty_batch_is_not_ready(tmp_path):
    # CSV chỉ có header vẫn phải xuất một dòng tổng hợp.
    path = write_events(tmp_path / "empty.csv", [])

    with build(path) as connection:
        assert connection.execute("SELECT * FROM quality_summary").fetchall() == [
            (0, 0, 0, 0, 0, Decimal("0.00"), False)
        ]


def test_exports_are_identical_after_rerun_and_shuffle(tmp_path):
    with SOURCE.open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    # Seed cố định giúp tái lập thứ tự dòng khi cần điều tra lỗi.
    random.Random(42).shuffle(rows)
    shuffled = write_events(tmp_path / "shuffled.csv", rows)

    output = tmp_path / "exports"
    filenames = {"transaction_state.csv", "transaction_exceptions.csv", "quality_summary.csv"}

    def run_pipeline(source):
        # Gọi CLI thật và đọc byte để kiểm tra cả thứ tự dòng lẫn định dạng CSV.
        subprocess.run(
            [sys.executable, "-m", "src.pipeline", "--input", str(source),
             "--output", str(output)],
            cwd=ROOT,
            check=True,
        )
        assert {file.name for file in output.glob("*.csv")} == filenames
        return {name: (output / name).read_bytes() for name in filenames}

    # Chạy lại vào cùng thư mục để kiểm tra ghi đè và so nội dung cả ba CSV.
    baseline = run_pipeline(SOURCE)
    assert run_pipeline(SOURCE) == baseline
    assert run_pipeline(shuffled) == baseline

# AT01 — Đảo thứ tự ở giữa lịch sử vẫn phải bật cờ của cả giao dịch.
def test_at01_out_of_order_before_last_pair(tmp_path):
    rows = [
        payment_event(event_id="E1", source_seq="1", status="INITIATED", ingestion_time="2026-11-03T09:01:00Z"),
        payment_event(event_id="E2", source_seq="2", status="AUTHORIZED", ingestion_time="2026-11-03T09:30:00Z"),
        payment_event(event_id="E3", source_seq="3", status="SETTLED", ingestion_time="2026-11-03T09:10:00Z"),
        payment_event(event_id="E4", source_seq="4", status="REVERSED", ingestion_time="2026-11-03T09:20:00Z"),
    ]
    path = write_events(tmp_path / "at01.csv", rows)
    with build(path) as connection:
        assert connection.execute("""
            SELECT txn_id, current_status, logical_event_count, has_out_of_order_arrival
            FROM transaction_state
        """).fetchall() == [("TX1", "REVERSED", 4, True)]
        assert connection.execute("SELECT * FROM transaction_exceptions").fetchall() == []


# AT02 — Các lần nhận đầu tiên bằng nhau không chứng minh có đảo thứ tự.
def test_at02_all_ingestion_times_equal(tmp_path):
    rows = [
        payment_event(event_id="E1", source_seq="1", status="INITIATED"),
        payment_event(event_id="E2", source_seq="2", status="AUTHORIZED"),
        payment_event(event_id="E3", source_seq="3", status="SETTLED"),
    ]
    path = write_events(tmp_path / "at02.csv", rows)
    with build(path) as connection:
        assert connection.execute("""
            SELECT txn_id, current_status, has_out_of_order_arrival
            FROM transaction_state
        """).fetchall() == [("TX1", "SETTLED", False)]
        assert connection.execute("SELECT * FROM transaction_exceptions").fetchall() == []


# AT03 — So sánh hai window function với oracle kiểm tra mọi cặp sequence.
@pytest.mark.parametrize("minutes", [
    (10,),
    (10, 20, 30, 40),
    (40, 30, 20, 10),
    (10, 10, 10, 10),
    (10, 30, 10, 20),
    (20, 10, 30, 40),
    (10, 10, 20, 10),
])
def test_at03_running_max_and_lag_match_pairwise_oracle(tmp_path, minutes):
    statuses = ("INITIATED", "AUTHORIZED", "SETTLED", "REVERSED")
    rows = [
        payment_event(
            event_id=f"E{index}",
            source_seq=str(index),
            status=status,
            ingestion_time=f"2026-11-03T09:{minute:02d}:00Z",
        )
        for index, (status, minute) in enumerate(zip(statuses, minutes), start=1)
    ]
    path = write_events(tmp_path / "at03.csv", rows)

    # Contract định nghĩa out-of-order bằng bất kỳ cặp seq thấp hơn đến muộn hơn.
    expected = any(
        minutes[lower] > minutes[higher]
        for lower in range(len(minutes))
        for higher in range(lower + 1, len(minutes))
    )
    with build(path) as connection:
        running_max, lag = connection.execute("""
            WITH comparisons AS (
                SELECT
                    ingestion_time,
                    MAX(ingestion_time) OVER (
                        ORDER BY source_seq
                        ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
                    ) AS max_prior,
                    LAG(ingestion_time) OVER (ORDER BY source_seq) AS previous
                FROM logical_payment_events
                WHERE txn_id = 'TX1'
            )
            SELECT
                COALESCE(BOOL_OR(max_prior > ingestion_time), FALSE),
                COALESCE(BOOL_OR(previous > ingestion_time), FALSE)
            FROM comparisons
        """).fetchone()
        assert running_max == expected
        assert lag == expected
        assert connection.execute("""
            SELECT has_out_of_order_arrival FROM transaction_state WHERE txn_id = 'TX1'
        """).fetchall() == [(expected,)]


# AT04 — Sequence đầu tiên phải bằng 1.
def test_at04_initial_sequence_greater_than_one(tmp_path):
    path = write_events(tmp_path / "at04.csv", [
        payment_event(event_id="E2", source_seq="2", status="AUTHORIZED"),
    ])
    with build(path) as connection:
        assert connection.execute("""
            SELECT txn_id, event_id, source_seq, exception_code, is_blocking
            FROM transaction_exceptions
        """).fetchall() == [("TX1", "E2", 2, "INVALID_INITIAL_SEQUENCE", True)]
        assert connection.execute("SELECT * FROM transaction_state").fetchall() == []
        assert connection.execute("SELECT report_ready FROM quality_summary").fetchone() == (False,)


# AT05 — Mỗi khoảng thiếu được ghi riêng và chặn toàn bộ giao dịch.
def test_at05_multiple_missing_sequence_ranges(tmp_path):
    path = write_events(tmp_path / "at05.csv", [
        payment_event(event_id="E1", source_seq="1", status="INITIATED"),
        payment_event(event_id="E3", source_seq="3", status="AUTHORIZED"),
        payment_event(event_id="E5", source_seq="5", status="SETTLED"),
    ])
    with build(path) as connection:
        assert connection.execute("""
            SELECT txn_id, event_id, source_seq, exception_code, is_blocking
            FROM transaction_exceptions ORDER BY source_seq
        """).fetchall() == [
            ("TX1", None, 2, "MISSING_SEQUENCE", True),
            ("TX1", None, 4, "MISSING_SEQUENCE", True),
        ]
        assert connection.execute("SELECT * FROM transaction_state").fetchall() == []


# AT06 — Payload lỗi vẫn được xét khi phát hiện xung đột event ID.
def test_at06_event_id_conflict_with_invalid_payload_same_transaction(tmp_path):
    path = write_events(tmp_path / "at06.csv", [
        payment_event(),
        payment_event(amount="abc"),
    ])
    with build(path) as connection:
        assert connection.execute("""
            SELECT txn_id, event_id, source_seq, exception_code, is_blocking
            FROM transaction_exceptions ORDER BY exception_code
        """).fetchall() == [
            ("TX1", "E1", 1, "EVENT_ID_PAYLOAD_CONFLICT", True),
            ("TX1", "E1", 1, "INVALID_FIELD", True),
        ]
        assert connection.execute("""
            SELECT exception_detail FROM transaction_exceptions
            WHERE exception_code = 'INVALID_FIELD'
        """).fetchall() == [("amount is missing or invalid",)]
        assert connection.execute("SELECT * FROM transaction_state").fetchall() == []
        assert connection.execute("SELECT duplicate_delivery_count FROM quality_summary").fetchone() == (0,)


# AT07 — Nhiều vi phạm nghiệp vụ độc lập đều được ghi nhận.
def test_at07_multiple_business_violations(tmp_path):
    path = write_events(tmp_path / "at07.csv", [
        payment_event(event_id="E1", source_seq="1", status="AUTHORIZED"),
        payment_event(event_id="E2", source_seq="2", status="AUTHORIZED", amount="200.00"),
    ])
    with build(path) as connection:
        assert connection.execute("""
            SELECT txn_id, event_id, source_seq, exception_code, is_blocking
            FROM transaction_exceptions ORDER BY exception_code
        """).fetchall() == [
            ("TX1", "E2", 2, "AMOUNT_MISMATCH", True),
            ("TX1", "E1", 1, "INVALID_INITIAL_STATE", True),
            ("TX1", "E2", 2, "INVALID_TRANSITION", True),
        ]
        assert connection.execute("SELECT * FROM transaction_state").fetchall() == []
        assert connection.execute("SELECT report_ready FROM quality_summary").fetchone() == (False,)

