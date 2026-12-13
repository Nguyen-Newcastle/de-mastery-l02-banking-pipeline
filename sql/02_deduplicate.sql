-- So payload trên mọi delivery có event_id, kể cả delivery lỗi schema.
CREATE OR REPLACE VIEW conflicting_event_ids AS
SELECT event_id
FROM payment_event_validation
WHERE event_id IS NOT NULL
GROUP BY event_id
-- Giữ giá trị nguồn khi thiếu hoặc ép kiểu thất bại để phân biệt các biến thể lỗi.
-- Bỏ ingestion_time khỏi payload vì mỗi lần retry có thể đến vào thời điểm khác.
HAVING COUNT(DISTINCT ROW(
    txn_id,
    CASE WHEN txn_id IS NULL THEN raw_fields.txn_id END,
    source_seq,
    CASE WHEN source_seq IS NULL THEN raw_fields.source_seq END,
    status,
    amount,
    CASE WHEN amount IS NULL THEN raw_fields.amount END,
    currency,
    event_time,
    CASE WHEN event_time IS NULL THEN raw_fields.event_time END
)) > 1;

-- Chỉ gom các delivery qua schema có event_id không xung đột.
CREATE OR REPLACE VIEW event_delivery_groups AS
SELECT
    e.event_id,
    e.txn_id,
    e.source_seq,
    e.status,
    e.amount,
    e.currency,
    e.event_time,
    -- Lần nhận sớm nhất đại diện cho event. Các lần còn lại là delivery dư.
    MIN(e.ingestion_time) AS ingestion_time,
    COUNT(*) - 1 AS extra_delivery_count
FROM typed_payment_events AS e
ANTI JOIN conflicting_event_ids AS conflict
    ON e.event_id = conflict.event_id
GROUP BY ALL;

CREATE OR REPLACE VIEW logical_payment_events AS
SELECT event_id, txn_id, source_seq, status, amount, currency,
       event_time, ingestion_time
FROM event_delivery_groups;

-- Một thông báo cho mỗi nhóm retry, với số delivery dư trong chi tiết.
CREATE OR REPLACE VIEW deduplication_exceptions AS
SELECT
    txn_id,
    event_id,
    source_seq,
    'DUPLICATE_DELIVERY' AS exception_code,
    'Extra verified deliveries: ' || CAST(extra_delivery_count AS VARCHAR)
        AS exception_detail,
    FALSE AS is_blocking
FROM event_delivery_groups
WHERE extra_delivery_count > 0

UNION ALL

-- Ghi xung đột theo từng giao dịch và sequence có liên quan đến event ID.
SELECT DISTINCT
    e.txn_id,
    e.event_id,
    e.source_seq,
    'EVENT_ID_PAYLOAD_CONFLICT' AS exception_code,
    'Event ID is associated with different business payloads' AS exception_detail,
    TRUE AS is_blocking
FROM payment_event_validation AS e
JOIN conflicting_event_ids AS conflict
    ON e.event_id = conflict.event_id;
