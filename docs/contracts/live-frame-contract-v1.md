# Hợp đồng live frame version 1

## Mục đích

Live Frame là ảnh camera mới nhất cùng metadata overlay để dashboard hiển thị gần thời gian thực. Đây không phải Security Event và không tham gia lifecycle `start/update/end`.

## Quy tắc

- `schema_version` là `1.0.0`.
- Mỗi frame thuộc đúng một `camera_id` và `camera_session_id`.
- `frame_sequence` tăng đơn điệu trong một camera session; có thể bắt đầu lại khi session thay đổi.
- `captured_at` là source timestamp UTC của frame.
- `source.width` và `source.height` là coordinate space của bbox, foot point và ROI overlay.
- `image_path` là đường dẫn media tương đối an toàn; Redis chỉ truyền JSON metadata, không truyền binary hoặc base64.
- `objects` chứa đúng năm class model đã khóa. `person_moto` chỉ xuất hiện ở `semantic_class`, không trở thành class thứ sáu.
- AI worker ghi đè ảnh latest-frame theo camera; backend chỉ phục vụ file nằm trong media root đã cấu hình.
- Frontend không được nhận `source_uri`, camera credential hoặc đường dẫn filesystem tuyệt đối.

## File liên quan

- JSON Schema: `live-frame-schema-v1.json`.
- Example: `examples/live-frame-v1.json`.

## Changelog

- `1.0.0`: định nghĩa metadata latest-frame, bbox/track overlay và relative image path.

## Hiển thị hành vi với Live v2

Bản thử dùng các endpoint metadata v2 và JPEG theo đúng phiên, số khung hình. [Hợp đồng tích hợp hành vi](behavior-integration-v1.md)

