# Hợp đồng tích hợp hành vi

Lịch sử hành vi dùng PostgreSQL revision `e15e20261128` sau `d14e20261126`. Hai bảng `behavior_occurrences` và `behavior_handling_transitions` lưu vòng đời phát hiện và quyết định xử lý. Trường `alert_deliveries.behavior_occurrence_id` liên kết lượt gửi với lượt hành vi. Migration kiểm tra lịch sử hành vi trước khi cho phép hạ phiên bản.

## 1. Bản tin từ worker

Worker gửi JSON trong trường `payload` của Redis stream `<REDIS_EVENT_STREAM>:behavior-transition`. Nhóm tiêu thụ có hậu tố `:behaviors`. [JSON Schema bản tin](behavior-transition-v1.json)

- Mỗi lượt bắt đầu từ `sequence: 1`. Các bản tin cập nhật và kết thúc tăng số thứ tự. Consumer lưu bản tin bắt đầu một lần và bỏ qua cập nhật cũ sau khi lượt kết thúc.
- ID người và xe có dạng `<camera_session_id>:<số nguyên dương>`. `long_presence` dùng ID của một người. `person_near_moto` dùng khóa `<roi_id>:<vehicle_track_id>`. `gathering` dùng UUID nhóm và ít nhất ba ID người.
- Thời gian kèm độ lệch UTC. `observed_duration_ms` là thời lượng quan sát tích lũy. Bản tin kết thúc có `ended_at` và `end_reason`.
- Khi có bằng chứng, đường dẫn là `behaviors/<occurrence_id>/snapshot.jpg` và `behaviors/<occurrence_id>/clip.mp4`. Clip dài tối đa 15 giây ở 4 FPS. Ảnh giữ toàn khung.
- Mỗi kênh được chọn và đang bật nhận tối đa một bản ghi gửi khi lượt bắt đầu. Mức độ tại thời điểm bắt đầu được lưu trong lịch sử. Cấu hình thử mặc định để trống danh sách kênh cho cả ba luật.

## 2. Live frame v2

Khóa Redis `<REDIS_LIVE_FRAME_PREFIX>-v2:<camera_id>` giữ metadata của khung mới nhất trong tối đa 30 giây kể từ lần ghi cuối. Mỗi phần tử `behaviors` có tọa độ theo pixel của ảnh nguồn, ID lượt, loại, ID track, số người và thời lượng. JPEG dùng 64 vị trí xoay vòng cho mỗi camera. API xác minh ID phiên và số khung hình nhúng trong ảnh trước khi trả JPEG. Khi tải lỗi, ảnh cũ giữ lớp phủ của chính khung đó. [JSON Schema Live v2](live-frame-schema-v2.json)

## 3. API dashboard

Các đường dẫn dùng tiền tố `/api/v1`. Người đã đăng nhập xem được lịch sử và Live. Cấu hình hành vi yêu cầu quản trị viên. [OpenAPI](../../backend/docs/openapi-v1.json)

| Phương thức và đường dẫn | Đầu vào và kết quả |
| --- | --- |
| `GET /behavior-occurrences` | Bộ lọc tùy chọn `camera_id`, `kind`, `from_time` (gồm mốc đầu), `to_time` (loại mốc cuối), `cursor` và `limit` (1–100, mặc định 50). Trả `{items, next_cursor}` sắp xếp mới nhất theo thời điểm bắt đầu và UUID. Dùng cursor cùng bộ lọc đã tạo ra nó. |
| `GET /behavior-occurrences/{occurrence_id}` | Trả định danh đầy đủ, tên camera và ROI, thời gian, loại, trạng thái phát hiện và xử lý, mức độ và cờ có bằng chứng. |
| `PATCH /behavior-occurrences/{occurrence_id}/handling` | Gửi `{handling_status, note?}`. Trả bản ghi đã cập nhật. Trả 409 nếu lượt đã được chốt bằng một quyết định khác. |
| `GET /behavior-occurrences/{occurrence_id}/media/{kind}` | `snapshot` trả JPEG, `clip` trả MP4. Trả 206 nếu yêu cầu byte range hợp lệ, 404 nếu chưa có bằng chứng. |
| `GET /cameras/{camera_id}/live-frame-v2` | Trả JSON của khung. Trả 204 khi chưa có metadata, 404 khi camera thiếu, 503 khi Redis lỗi hoặc metadata sai. |
| `GET /cameras/{camera_id}/live-frame-v2/image` | Gửi `camera_session_id` và `frame_sequence` từ JSON. Trả JPEG hoặc 404 nếu thiếu ảnh, ảnh sai hoặc vị trí xoay vòng đã bị ghi đè. |
| `GET /config-revisions/behaviors` | Gửi `scope` là `global`, `camera` hoặc `roi`. Gửi thêm `scope_public_id` cho camera hoặc ROI. Trả `{current_revision, effective_config}`. |
| `POST /config-revisions` | Gửi `config_version: "2.1.0"`, `scope`, `scope_public_id`, `expected_revision` và các trường đã sửa trong `config.behaviors`. Trả 201 và revision đã lưu, 409 nếu revision đã đổi, 422 nếu cấu hình sai. |

## 4. Cấu hình và tương thích

`config/behaviors.yaml` định nghĩa mặc định của bản thử. Phạm vi toàn hệ thống và camera có các thông số nối ID, hiện diện lâu, lảng vảng ROI, tụ tập và thời gian mất quan sát. Luật gần xe yêu cầu bật riêng trên ROI và có ít nhất một khung giờ hợp lệ. Lịch dùng thứ Hai = 1 theo `Asia/Ho_Chi_Minh`. Phạm vi toàn hệ thống quản lý mức độ, kênh gửi và giới hạn bằng chứng.

Đặt `ENABLE_BEHAVIOR_TRACKING=1` và `ENABLE_BEHAVIOR_OUTPUT=1` trên worker thử. Build frontend thử với `VITE_ENABLE_BEHAVIORS=1` để hiện lớp phủ Live, lịch sử và cấu hình. Giá trị mặc định của cả ba cờ là `0`. API sự kiện và Live v1 tiếp tục dùng các bản tin cũ. GET cấu hình 2.0 vẫn trả nhóm trường ban đầu. Lệnh ghi 2.1 lưu từng phần đã chỉnh và lần lưu sau từ form 2.0 vẫn giữ phần hành vi đã lưu.
