CREATE OR REPLACE VIEW transaction_state AS
WITH event_history AS (
    SELECT
        e.*,
        -- Dùng thời điểm của sequence đầu để giữ đúng thứ tự nghiệp vụ.
        FIRST_VALUE(e.event_time) OVER business_order AS first_event_time,
        -- So lần nhận đầu tiên của event này với các sequence thấp hơn.
        MAX(e.ingestion_time) OVER (
            business_order ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
        ) AS max_prior_ingestion_time
    FROM logical_payment_events AS e
    JOIN transaction_validation AS v
        ON e.txn_id = v.txn_id
    WHERE NOT v.is_quarantined
    WINDOW business_order AS (
        PARTITION BY e.txn_id ORDER BY e.source_seq
    )
)
SELECT
    txn_id,
    status AS current_status,
    source_seq AS last_source_seq,
    amount,
    currency,
    first_event_time,
    event_time AS last_event_time,
    COUNT(*) OVER transaction_events AS logical_event_count,
    status IN ('FAILED', 'REVERSED') AS is_terminal,
    -- Cờ của cả giao dịch giữ cả trường hợp đến lệch thứ tự ở giữa lịch sử.
    -- Dùng > để hai lần nhận cùng thời điểm không bật cờ.
    COALESCE(
        BOOL_OR(max_prior_ingestion_time > ingestion_time) OVER transaction_events,
        FALSE
    ) AS has_out_of_order_arrival
FROM event_history
WINDOW transaction_events AS (PARTITION BY txn_id)
-- Sau khi tính các chỉ số trên toàn lịch sử, giữ event có sequence cao nhất.
QUALIFY ROW_NUMBER() OVER (PARTITION BY txn_id ORDER BY source_seq DESC) = 1;
