# Hợp đồng event version 1

## Mục đích

Event JSON là interface giữa AI worker và backend qua Redis. Backend lưu event state hiện tại và append mỗi transition vào lịch sử.

## Quy tắc

- `schema_version` luôn là `1.0.0` cho hợp đồng này.
- `event_id` không đổi trong toàn bộ vòng đời `start`, `update`, `end`.
- `canonical_track_id` chỉ cần ổn định trong camera session.
- `dedup_key` được tạo từ `camera_id`, `roi_id`, `event_type`, `canonical_track_id`.
- `start` và `update` bắt buộc có `ended_at: null`.
- `end` bắt buộc có `ended_at` dạng UTC date-time.
- Redis chỉ truyền JSON UTF-8. Không nhúng base64, ảnh hoặc video nhị phân.
- Media dùng đường dẫn tương đối hoặc object key; backend không tin đường dẫn tuyệt đối từ message.
- Consumer phải từ chối major version không hỗ trợ và không được âm thầm bỏ qua field bắt buộc.
- Backend xử lý message theo `event_id + lifecycle + occurred time` một cách idempotent.

## Lifecycle

```text
candidate condition
  -> debounce satisfied
  -> start
  -> zero or more update
  -> condition absent for grace period
  -> end
  -> cooldown
```

## Risk consistency

- `score` nằm trong 0-100.
- `LOW`: 0-24.
- `MEDIUM`: 25-49.
- `HIGH`: 50-74.
- `CRITICAL`: 75-100.
- Backend phải kiểm tra `level` khớp với `score` trước khi lưu.

## File liên quan

- JSON Schema: `event-schema-v1.json`.
- Start example: `examples/event-start-v1.json`.
- End example: `examples/event-end-v1.json`.

## Changelog

- `1.0.0`: định nghĩa ban đầu cho intrusion, restricted và loitering.
