# Thiết kế pipeline trạng thái giao dịch L02

## Mục tiêu và dữ liệu đầu vào

Pipeline tái dựng trạng thái hiện tại của mỗi giao dịch thanh toán từ lịch sử event do Core Banking gửi. Finance nhận một dòng cho mỗi giao dịch đã qua kiểm tra. Data Operations nhận danh sách exceptions và bản tổng hợp chất lượng của batch.

`src/pipeline.py` nạp `data/payment_events.csv` vào bảng `raw_payment_events` trong DuckDB với cả tám cột là `VARCHAR`, đặt múi giờ UTC và chạy năm file SQL theo thứ tự. CSV nguồn được giữ nguyên. Pipeline xử lý lại toàn bộ batch mỗi lần chạy.

Ba khóa có phạm vi khác nhau:

| Khóa | Ý nghĩa |
|---|---|
| `event_id` | Định danh một logical event trên toàn bộ batch. Một event có thể được nhận qua nhiều delivery. |
| `txn_id` | Định danh giao dịch gồm một hoặc nhiều event. |
| `(txn_id, source_seq)` | Định danh vị trí của event trong lịch sử nghiệp vụ của một giao dịch. |

## Luồng xử lý SQL

### 1. Kiểm tra schema — `01_schema.sql`

`payment_event_validation` giữ một dòng cho mỗi delivery, gồm dữ liệu nguồn, các giá trị đã ép kiểu và danh sách trường lỗi. Cả tám trường đều bắt buộc. Sequence phải là `BIGINT` dương. Amount phải là `DECIMAL(20,2)` dương. Cú pháp số được kiểm tra trước khi ép kiểu để phát hiện sequence lẻ và amount dư chữ số thập phân, tránh làm tròn âm thầm.

Hai timestamp phải có `Z` hoặc offset số hợp lệ. Phần lẻ của giây giới hạn ở sáu chữ số để phù hợp với độ chính xác lưu trữ. Currency phải là `VND` và status phải thuộc tập trạng thái trong contract.

`typed_payment_events` cung cấp các delivery qua kiểm tra schema. `schema_exceptions` ghi một dòng `INVALID_FIELD` blocking cho mỗi trường lỗi. Một delivery có nhiều trường sai sẽ tạo nhiều dòng exception. Dòng thiếu `txn_id` vẫn được ghi nhận.

### 2. Nhận diện retry và xung đột event ID — `02_deduplicate.sql`

Pipeline kiểm tra `event_id` trên toàn batch, kể cả các delivery có lỗi schema. Payload nghiệp vụ gồm mọi trường ngoài `ingestion_time`. Các trường ép kiểu thành công được so theo giá trị đã ép kiểu. Ví dụ, `400000.0` và `400000.00` biểu diễn cùng một amount. Khi trường cần ép kiểu cho ra `NULL`, giá trị nguồn được giữ trong phép so sánh để phân biệt các dữ liệu lỗi.

- **Cùng `event_id`, cùng payload:** Nhóm các delivery qua schema thành một logical event và lấy `ingestion_time` sớm nhất. Một nhóm có `n` delivery đóng góp `n − 1` vào tổng delivery dư và tạo một thông báo `DUPLICATE_DELIVERY` non-blocking.
- **Cùng `event_id`, khác payload:** Ghi `EVENT_ID_PAYLOAD_CONFLICT` blocking cho mọi giao dịch liên quan. Event ID xung đột bị loại khỏi tập logical events dùng để dựng trạng thái.

### 3. Kiểm tra nghiệp vụ và quarantine — `03_validate.sql`

Lịch sử nghiệp vụ được kiểm tra theo `source_seq`, bắt đầu từ 1, liên tục và chỉ có một logical event ở mỗi vị trí. Một sequence đã nhận vẫn được ghi nhận là có mặt dù delivery có lỗi schema. Mỗi khoảng thiếu tạo một `MISSING_SEQUENCE`, kèm vị trí thiếu đầu tiên và khoảng thiếu trong chi tiết. Nhiều `event_id` cùng chiếm một vị trí tạo `SEQUENCE_CONFLICT`.

Trạng thái tại sequence 1 phải là `INITIATED`. Các chuyển trạng thái được phép là:

- `INITIATED → AUTHORIZED`
- `AUTHORIZED → SETTLED`
- `AUTHORIZED → FAILED`
- `SETTLED → REVERSED`

Transition được kiểm tra trên các cặp sequence liền kề có trạng thái xác định. `FAILED` và `REVERSED` là terminal states. Khi đã xác định terminal state, bất kỳ vị trí nào xuất hiện sau đó đều vi phạm, kể cả khi có khoảng thiếu ở giữa. Amount được so với giá trị đầu tiên xác định được theo sequence. Currency được kiểm tra tính nhất quán từ các giá trị đã nhận.

`transaction_exceptions` hợp nhất lỗi schema, lỗi nhận diện event và lỗi nghiệp vụ. Chỉ cần một blocking exception là toàn bộ `txn_id` bị quarantine. `transaction_validation` lấy tập giao dịch từ raw, nên vẫn phân loại được giao dịch có toàn bộ event sai schema. Exception thiếu `txn_id` được giữ lại để chặn phát hành ở cấp batch.

### 4. Dựng trạng thái hiện tại — `04_transaction_state.sql`

`transaction_state` có 10 cột và một dòng cho mỗi giao dịch qua validation. Window functions lấy `first_event_time` từ sequence đầu, lấy `current_status` và `last_event_time` từ sequence cuối, đồng thời đếm logical events. `is_terminal` nhận `TRUE` khi trạng thái hiện tại là `FAILED` hoặc `REVERSED`. Amount trong kết quả là giá trị giao dịch.

Cờ `has_out_of_order_arrival` nhận `TRUE` nếu một sequence thấp hơn có lần nhận đầu tiên muộn hơn một sequence cao hơn. `LAG()` lấy lần nhận đầu tiên của event có sequence liền trước. `BOOL_OR()` tổng hợp phép so sánh trên toàn bộ giao dịch, nên vẫn phát hiện trường hợp đảo thứ tự ở giữa lịch sử. So sánh dùng `>` nên hai lần nhận cùng thời điểm không bật cờ. Retry đến muộn không thay đổi lần nhận đầu tiên đã chọn. Giao dịch đến sai thứ tự vẫn có thể qua validation nếu lịch sử nghiệp vụ đầy đủ và hợp lệ.

### 5. Tổng hợp chất lượng và kiểm tra điều kiện phát hành — `05_quality_summary.sql`

`quality_summary` trả đúng một dòng với bảy metric gồm số dòng raw, số giao dịch có ID phân biệt, số delivery dư đã xác minh, số giao dịch hợp lệ, số giao dịch bị quarantine, coverage và `report_ready`. Coverage bằng số giao dịch hợp lệ chia số giao dịch có ID phân biệt, nhân 100 và làm tròn đến hai chữ số thập phân. Nếu không có giao dịch có ID, coverage là `0,00%`.

`report_ready` chỉ nhận `TRUE` khi thỏa cả bốn điều kiện:

1. Batch có ít nhất một dòng raw.
2. Không có blocking exception, kể cả lỗi thiếu `txn_id`.
3. Số giao dịch hợp lệ cộng số giao dịch bị quarantine bằng số `txn_id` phân biệt trong raw.
4. Tổng số logical events của các giao dịch hợp lệ cộng số delivery dư đã xác minh bằng số dòng raw.

Batch chỉ có header có coverage `0,00%` và `report_ready = FALSE`. Batch có coverage `100%` vẫn bị chặn nếu có delivery lỗi thiếu `txn_id`.

## Kết quả và phạm vi vận hành

| Tệp đầu ra | Kết quả trên dữ liệu mẫu |
|---|---|
| `outputs/transaction_state.csv` | 6 giao dịch hợp lệ, từ `T001` đến `T006`. Chỉ `T005` có cờ out-of-order. |
| `outputs/transaction_exceptions.csv` | 11 exceptions, gồm 10 blocking và 1 thông báo retry non-blocking. |
| `outputs/quality_summary.csv` | 46 dòng raw, 14 giao dịch, 1 delivery dư, 6 hợp lệ, 8 bị quarantine, coverage `42,86%`, `report_ready = FALSE`. |

Runner sắp xếp kết quả trước khi ghi CSV để đầu ra ổn định khi chạy lại hoặc đổi thứ tự dòng đầu vào. Ba CSV phục vụ đối soát và nộp bài. CLI vẫn xuất đủ ba tệp khi `report_ready = FALSE` để Data Operations có dữ liệu kiểm tra nguyên nhân. Lệnh và log kiểm thử thực tế được ghi trong `docs/TEST_RESULTS.md`.
