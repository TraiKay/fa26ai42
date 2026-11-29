# Hợp đồng events config 3.0.0

Trạng thái mới nhất 29/11/2026: IA3 đã triển khai parser/runtime loader, defaults source và backend CAS/effective. Source `config/events.yaml` là 3.0.0. [Kiểm thử IA3](../testing/individual-alerts-ia3-20261129.md). Chưa triển khai dịch vụ thật. Ghi chú IA2 ở đoạn tiếp theo mô tả thời điểm khóa hợp đồng trước đó.

Chủ dự án duyệt ngày 29/11/2026. [JSON Schema](events-config-schema-v3.json), [mẫu đầy đủ](examples/events-config-v3.json). IA2 khóa hợp đồng, IA3 mới chuyển runtime/parser/exporter. `config/events.yaml` còn 2.0.0 cho đến IA3, không gửi config3 cho worker cũ.

## Giá trị và phạm vi

- Giữ cấu trúc/mapping/rules/risk/media của 2.0, đổi schema_version thành 3.0.0.
- timing.cooldown_scope bắt buộc `camera_session_roi_event_type_track`.
- Khóa runtime gồm camera_id, camera_session_id, roi_id, event_type và toàn bộ canonical_track_id. Session có sẵn trong canonical security ID. Giữ Event JSON1 và dedup_key bốn phần, không viết lại ID lịch sử.
- Cooldown mặc định 10 giây, vẫn tính từ start được chấp nhận như2.0. Chỉ khóa đúng track, không chặn track khác. Cùng track active chỉ update cùng event. Debounce mặc định1, endgrace2, update5 giữ nguyên và vẫn tôn trọng override camera/ROI hiện có.
- Phiên mới có khóa mới. Cache hết hạn được dọn. Không tuyên bố cache bền qua process restart.
- grouping.window_seconds giữ đọc lịch sử, không điều khiển event mới và không có form gom cảnh báo mới. active_freshness_seconds tiếp tục dùng đúng giá trị đã lưu.
- Mức LOW/MEDIUM/HIGH/CRITICAL do admin chọn theo từng loại, mặc địnhHIGH và snapshot lúc start. Không đổi mức lịch sử.

## Revision và tương thích

- Có dry-run chuyển override cũ. Không sửa revision đã lưu hoặc copy toàn bộ defaults vào override.
- API ghi config_version3.0 dùng CAS expected_revision và giữ các mục ngoài phần form đang sửa, đặc biệt giữ behaviors khi lưu an ninh và ngược lại.
- Scope đã lên3.0 từ chối request ghi2.0/2.1 bằng409. GET effective báo đúng version. API đọc hành vi vẫn giữ hình dạng hiện có. Client mới dùng3.0 cho cả hai form.
- Không hạ version im lặng hoặc bỏ override behaviors để qua validation.
- Schema v1/v2, ví dụ và parser cũ giữ cho đọc/chuyển đổi lịch sử. Runtime3 cần nâng đồng bộ backend export/API/worker/frontend.
- Không đổi behaviors.yaml schema trong IA2. Ngưỡng5giây và công tắc thử của từng camera tiếp tục giữ khi chuyển đổi.

## Môi trường và gửi kênh

Thêm `DASHBOARD_PUBLIC_BASE_URL` trong Settings/.env ở IA4 để tạo liên kết đúng UUID. Đây là public origin, không chứa secret, không thay `.env` thật trong IA2. Chính sách uncertain không cần đổi các ngưỡng alerts.yaml1.0 đã lưu. Chưa cài thư viện/runtime mới.

## Changelog

3.0.0, 29/11/2026: cooldown theo track/session tính từ start, ngừng dùng grouping cho event mới, CAS3 giữ hành vi và từ chối downgrade scope. Các phần khác của wire event và detector/tracker giữ nguyên.
