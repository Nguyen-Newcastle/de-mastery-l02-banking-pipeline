CREATE OR REPLACE VIEW quality_summary AS
WITH raw_counts AS (
    -- txn_id trong lớp validation đã chuyển ID rỗng hoặc chỉ có khoảng trắng thành NULL.
    SELECT
        COUNT(*) AS raw_event_count,
        COUNT(DISTINCT txn_id) AS distinct_transaction_count
    FROM payment_event_validation
),
retry_counts AS (
    -- Cộng số delivery dư đã xác minh, mỗi nhóm có thể có nhiều delivery dư.
    SELECT COALESCE(SUM(extra_delivery_count), 0)::BIGINT AS duplicate_delivery_count
    FROM event_delivery_groups
),
state_counts AS (
    -- Tổng logical event của giao dịch hợp lệ dùng để đối soát số delivery raw.
    SELECT
        COUNT(*) AS valid_transaction_count,
        COALESCE(SUM(logical_event_count), 0) AS valid_logical_event_count
    FROM transaction_state
),
blocking_counts AS (
    -- COUNT(*) giữ cả lỗi thiếu txn_id; COUNT(DISTINCT txn_id) chỉ đếm ID có mặt.
    SELECT
        COUNT(DISTINCT txn_id) AS quarantined_transaction_count,
        COUNT(*) AS blocking_exception_count
    FROM transaction_exceptions
    WHERE is_blocking
)
SELECT
    raw_event_count,
    distinct_transaction_count,
    duplicate_delivery_count,
    valid_transaction_count,
    quarantined_transaction_count,
    -- Batch không có txn_id có coverage 0,00%.
    COALESCE(
        ROUND(100.0 * valid_transaction_count / NULLIF(distinct_transaction_count, 0), 2),
        0
    )::DECIMAL(5,2) AS transaction_coverage_pct,
    -- Batch đủ điều kiện khi có dữ liệu, không có lỗi blocking và cả hai phép đối soát đều khớp.
    (
        raw_event_count > 0
        AND blocking_exception_count = 0
        AND valid_transaction_count + quarantined_transaction_count = distinct_transaction_count
        AND valid_logical_event_count + duplicate_delivery_count = raw_event_count
    ) AS report_ready
-- Mỗi khối tổng hợp trả một dòng, kể cả batch rỗng, nên kết quả vẫn có một dòng.
FROM raw_counts
CROSS JOIN retry_counts
CROSS JOIN state_counts
CROSS JOIN blocking_counts;
