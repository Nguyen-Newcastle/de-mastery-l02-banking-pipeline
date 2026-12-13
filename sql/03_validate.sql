CREATE OR REPLACE VIEW business_exceptions AS
WITH observed_sequences AS (
    -- Sequence đã nhận vẫn được tính là có mặt dù delivery có lỗi schema.
    SELECT txn_id, source_seq, COUNT(DISTINCT event_id) AS event_id_count
    FROM payment_event_validation
    WHERE txn_id IS NOT NULL AND source_seq > 0
    GROUP BY txn_id, source_seq
),
sequence_history AS (
    -- Chỉ đọc nội dung event khi vị trí có một logical event xác định.
    SELECT
        observed.txn_id,
        observed.source_seq,
        observed.event_id_count,
        e.event_id,
        e.status,
        e.amount,
        LAG(observed.source_seq) OVER history AS previous_seq,
        LAG(e.status) OVER history AS previous_status,
        -- Lấy amount đầu tiên xác định được để so với các event còn lại.
        FIRST_VALUE(e.amount IGNORE NULLS) OVER (
            history ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
        ) AS baseline_amount,
        -- Kiểm tra toàn bộ phần lịch sử trước vị trí hiện tại, kể cả khi có khoảng thiếu.
        MAX(CASE WHEN e.status IN ('FAILED', 'REVERSED')
                 THEN observed.source_seq END) OVER (
            history ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
        ) AS prior_terminal_seq
    FROM observed_sequences AS observed
    LEFT JOIN logical_payment_events AS e
        ON observed.txn_id = e.txn_id
        AND observed.source_seq = e.source_seq
        AND observed.event_id_count = 1
    WINDOW history AS (
        PARTITION BY observed.txn_id ORDER BY observed.source_seq
    )
),
allowed_transitions(from_status, to_status) AS (
    VALUES
        ('INITIATED', 'AUTHORIZED'),
        ('AUTHORIZED', 'SETTLED'),
        ('AUTHORIZED', 'FAILED'),
        ('SETTLED', 'REVERSED')
)
SELECT h.txn_id, rule.event_id, rule.source_seq,
       rule.exception_code, rule.exception_detail, TRUE AS is_blocking
FROM sequence_history AS h
LEFT JOIN allowed_transitions AS allowed
    ON h.previous_status = allowed.from_status AND h.status = allowed.to_status
-- Mỗi quy tắc có điều kiện riêng để ghi được nhiều lỗi tại cùng vị trí.
CROSS JOIN LATERAL (
    VALUES
        (NULL, h.source_seq, 'SEQUENCE_CONFLICT',
         format('{} distinct event IDs share this sequence', h.event_id_count),
         h.event_id_count > 1),
        (h.event_id, h.source_seq, 'INVALID_INITIAL_SEQUENCE',
         format('First observed sequence is {}; expected 1', h.source_seq),
         h.previous_seq IS NULL AND h.source_seq <> 1),
        -- Mỗi khoảng thiếu có một exception, đặt source_seq ở vị trí thiếu đầu tiên.
        (NULL, h.previous_seq + 1, 'MISSING_SEQUENCE',
         format('Missing sequence range {} to {}', h.previous_seq + 1, h.source_seq - 1),
         h.source_seq - h.previous_seq > 1),
        (h.event_id, h.source_seq, 'INVALID_INITIAL_STATE',
         format('Status at sequence 1 is {}; expected INITIATED', h.status),
         h.source_seq = 1 AND h.status <> 'INITIATED'),
        -- Chỉ so cặp liền kề có trạng thái xác định. Terminal state có mã lỗi riêng.
        (h.event_id, h.source_seq, 'INVALID_TRANSITION',
         format('Transition from {} to {} is not allowed', h.previous_status, h.status),
         h.source_seq - h.previous_seq = 1
             AND h.previous_status NOT IN ('FAILED', 'REVERSED')
             AND h.status IS NOT NULL
             AND allowed.from_status IS NULL),
        (h.event_id, h.source_seq, 'TERMINAL_STATE_VIOLATION',
         format('Event follows a terminal state at sequence {}', h.prior_terminal_seq),
         h.prior_terminal_seq IS NOT NULL),
        (h.event_id, h.source_seq, 'AMOUNT_MISMATCH',
         format('Amount {} differs from the first available amount {}',
                h.amount, h.baseline_amount),
         h.amount <> h.baseline_amount)
) AS rule(event_id, source_seq, exception_code, exception_detail, is_violation)
WHERE rule.is_violation

UNION ALL

-- Dùng currency đã nhận để vẫn thấy thay đổi khi một giá trị bị schema chặn.
SELECT
    txn_id,
    NULL AS event_id,
    NULL AS source_seq,
    'CURRENCY_MISMATCH' AS exception_code,
    'Multiple currencies observed: ' ||
        string_agg(DISTINCT currency, ', ' ORDER BY currency) AS exception_detail,
    TRUE AS is_blocking
FROM payment_event_validation
WHERE txn_id IS NOT NULL AND regexp_matches(currency, '[^[:space:]]')
GROUP BY txn_id
HAVING COUNT(DISTINCT currency) > 1;

-- Giữ cả lỗi blocking không có txn_id để quality gate xử lý.
CREATE OR REPLACE VIEW transaction_exceptions AS
SELECT * FROM schema_exceptions
UNION ALL
SELECT * FROM deduplication_exceptions
UNION ALL
SELECT * FROM business_exceptions;

-- Lấy tập giao dịch từ raw để bao phủ cả giao dịch không còn logical event.
CREATE OR REPLACE VIEW transaction_validation AS
WITH observed_transactions AS (
    SELECT DISTINCT txn_id
    FROM payment_event_validation
    WHERE txn_id IS NOT NULL
),
blocked_transactions AS (
    -- Nhiều lỗi blocking trên cùng giao dịch chỉ tạo một quyết định quarantine.
    SELECT DISTINCT txn_id
    FROM transaction_exceptions
    WHERE is_blocking AND txn_id IS NOT NULL
)
SELECT
    observed.txn_id,
    blocked.txn_id IS NOT NULL AS is_quarantined
FROM observed_transactions AS observed
LEFT JOIN blocked_transactions AS blocked
    ON observed.txn_id = blocked.txn_id;
