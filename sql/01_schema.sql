-- Giữ một dòng trên mỗi delivery và gom các trường lỗi để đối soát.
CREATE OR REPLACE VIEW payment_event_validation AS
WITH timestamp_format(pattern) AS (
    -- Yêu cầu ký hiệu Z hoặc offset hợp lệ, với tối đa 6 chữ số lẻ của giây.
    VALUES ('[T ]([01][0-9]|2[0-3]):[0-5][0-9](:[0-5][0-9]([.][0-9]{1,6})?)?(Z|[+-]([01][0-9]|2[0-3])(:?[0-5][0-9])?)$')
),
parsed AS (
    SELECT
        r AS raw_fields,
        -- Giữ nguyên ID có nội dung để tránh gộp các ID khác nhau.
        CASE WHEN regexp_matches(r.event_id, '[^[:space:]]')
             THEN r.event_id END AS event_id,
        CASE WHEN regexp_matches(r.txn_id, '[^[:space:]]')
             THEN r.txn_id END AS txn_id,
        -- Kiểm tra cú pháp số trước khi ép kiểu để tránh làm tròn.
        CASE WHEN regexp_full_match(trim(r.source_seq), '[+-]?[0-9]+')
             THEN TRY_CAST(trim(r.source_seq) AS BIGINT) END AS source_seq,
        r.status,
        CASE WHEN regexp_full_match(trim(r.amount), '[+-]?([0-9]+([.][0-9]{0,2})?|[.][0-9]{1,2})')
             THEN TRY_CAST(trim(r.amount) AS DECIMAL(20,2)) END AS amount,
        r.currency,
        -- Regex kiểm tra giờ và offset. TRY_CAST kiểm tra thêm ngày tháng thực tế.
        CASE WHEN regexp_matches(trim(r.event_time), (SELECT pattern FROM timestamp_format))
             THEN TRY_CAST(trim(r.event_time) AS TIMESTAMPTZ) END AS event_time,
        CASE WHEN regexp_matches(trim(r.ingestion_time), (SELECT pattern FROM timestamp_format))
             THEN TRY_CAST(trim(r.ingestion_time) AS TIMESTAMPTZ) END AS ingestion_time
    FROM raw_payment_events AS r
)
SELECT
    *,
    -- Mỗi CASE kiểm tra một trường độc lập. Bỏ NULL để chỉ giữ tên các trường lỗi.
    list_filter([
        CASE WHEN event_id IS NULL THEN 'event_id' END,
        CASE WHEN txn_id IS NULL THEN 'txn_id' END,
        CASE WHEN source_seq IS NULL OR source_seq <= 0 THEN 'source_seq' END,
        CASE WHEN status IS NULL OR status NOT IN
            ('INITIATED', 'AUTHORIZED', 'SETTLED', 'FAILED', 'REVERSED')
            THEN 'status' END,
        CASE WHEN amount IS NULL OR amount <= 0 THEN 'amount' END,
        CASE WHEN currency IS DISTINCT FROM 'VND' THEN 'currency' END,
        CASE WHEN event_time IS NULL THEN 'event_time' END,
        CASE WHEN ingestion_time IS NULL THEN 'ingestion_time' END
    ], lambda field_name: field_name IS NOT NULL) AS invalid_fields
FROM parsed;

-- Lớp xử lý tiếp theo chỉ nhận các delivery có danh sách lỗi rỗng.
CREATE OR REPLACE VIEW typed_payment_events AS
SELECT event_id, txn_id, source_seq, status, amount, currency,
       event_time, ingestion_time
FROM payment_event_validation
WHERE len(invalid_fields) = 0;

-- Ghi một blocking exception cho mỗi trường lỗi, kể cả khi thiếu txn_id.
CREATE OR REPLACE VIEW schema_exceptions AS
SELECT
    validation.txn_id,
    validation.event_id,
    validation.source_seq,
    'INVALID_FIELD' AS exception_code,
    -- UNNEST tạo một dòng exception cho từng tên trường trong danh sách lỗi.
    UNNEST(validation.invalid_fields) || ' is missing or invalid' AS exception_detail,
    TRUE AS is_blocking
FROM payment_event_validation AS validation;
