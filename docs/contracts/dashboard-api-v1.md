# Hợp đồng Dashboard API 1.2.0

## Phạm vi

Các interface bổ sung cho React dashboard dùng chung prefix `/api/v1`, Bearer JWT và quy tắc lỗi hiện tại của backend.

## Xử lý sự kiện

### `PATCH /api/v1/events/{event_id}/handling`

Cả `admin` và `user` đã xác thực được cập nhật trạng thái xử lý. Lifecycle AI tại `events.status` không bị thay đổi.

Request:

```json
{
  "handling_status": "acknowledged",
  "note": "Bảo vệ đã kiểm tra camera."
}
```

- `handling_status`: `acknowledged`, `resolved` hoặc `dismissed`.
- `note`: tùy chọn, tối đa 2000 ký tự, không chứa secret.
- Chuyển trạng thái hợp lệ: `new -> acknowledged|resolved|dismissed` và `acknowledged -> resolved|dismissed`.
- `resolved` và `dismissed` là trạng thái cuối.
- Gửi lại đúng trạng thái hiện tại là idempotent: trả `200`, không tạo transition mới.
- Chuyển trạng thái không hợp lệ trả `409`.
- Response là EventResponse có thêm `handling_status`, `handled_by_user_public_id`, `handled_at`, `handling_note`.

### `GET /api/v1/events/{event_id}/handling-transitions`

Trả lịch sử xử lý append-only theo `occurred_at`, gồm trạng thái trước/sau, người xử lý, ghi chú và timestamp.

### `GET /api/v1/events/{event_id}/snapshot`

- `admin` và `user` truy cập bằng Bearer JWT. Máy chủ tra đường dẫn JPEG từ sự kiện và kiểm tra file nằm dưới `MEDIA_ROOT`.
- Trả `200 image/jpeg` với `Cache-Control: private, no-store`. Trả `401` khi thiếu hoặc sai thông tin xác thực.
- Trả `404` khi sự kiện hoặc ảnh không khả dụng, kể cả đường dẫn lưu trữ không hợp lệ. Thông báo lỗi không tiết lộ đường dẫn.

## Event realtime

### `GET /api/v1/events/stream`

- Content type: `text/event-stream`.
- Xác thực bằng Bearer token qua `fetch`; không đưa token vào query string.
- Event name: `security-event`.
- `id` là cursor opaque tăng đơn điệu để client gửi lại bằng `Last-Event-ID` khi reconnect.
- `data` là EventResponse JSON hiện tại.
- Client phải refetch `GET /api/v1/events` sau reconnect để bù mọi khoảng trống.

## Live frame

### `GET /api/v1/cameras/{camera_id}/live-frame`

Trả metadata latest-frame theo `live-frame-schema-v1.json`. `404` khi camera không tồn tại; `204` khi camera tồn tại nhưng chưa có frame.

### `GET /api/v1/cameras/{camera_id}/live-frame/image?frame_sequence={sequence}`

Trả `image/jpeg` cho đúng camera và sequence. Backend tự ánh xạ relative path đã kiểm tra; client không được truyền filesystem path.

## Phân quyền

- `admin`: xem live/event và quản lý user, camera, ROI, config revision, alert channel.
- `user`: xem live/event và cập nhật trạng thái xử lý event.
- Backend vẫn thực thi RBAC; ẩn navigation ở frontend chỉ là UX.

## Quản trị cảnh báo

- `GET /api/v1/alert-channels`, `POST /api/v1/alert-channels` và `PATCH /api/v1/alert-channels/{public_id}` chỉ dành cho admin. Loại kênh được đặt khi tạo. Tên và trạng thái bật/tắt có thể sửa. Nếu gửi `secret_ref`, giá trị phải là tên biến môi trường đã định cho loại kênh hoặc `null`.
- `POST /api/v1/alert-channels/{public_id}/test-send` không cần body. Trả `202` với một delivery `pending`, `event_id: null`. Mỗi request hợp lệ tạo một delivery riêng. Worker sử dụng nội dung và ảnh mẫu với người nhận cấu hình ở môi trường chạy. Kênh đã tắt trả `409`.
- `GET /api/v1/alert-channels/{public_id}/deliveries` trả `{items, next_cursor}` theo thứ tự bản ghi mới nhất. Dùng `limit` từ 1–100 (mặc định 25). Truyền lại `next_cursor` qua tham số `before` để xem bản ghi cũ hơn. `next_cursor: null` là hết lịch sử.
- Các response delivery gồm `delivery_ref` (UUID), `event_id` công khai hoặc `null`, `status`, `attempt_count`, `created_at`, `next_attempt_at`, `sent_at` và `last_error_code`. API trả mã kết quả chuẩn hóa thay cho lỗi gốc từ nhà cung cấp.
- Cả hai endpoint mới trả `403` cho tài khoản bảo vệ và `404` nếu kênh không tồn tại.

## Changelog

- `1.2.0`: thêm gửi thử và lịch sử delivery có phân trang, kiểm tra tham chiếu bí mật theo loại kênh.
- `1.1.0`: bổ sung endpoint ảnh bằng chứng theo mã sự kiện.
- `1.0.0`: event handling, SSE event stream và latest live frame.
