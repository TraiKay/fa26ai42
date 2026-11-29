# Profile metadata Event v1 — 1.1.0

Chủ dự án duyệt ngày 25/11/2026. Giữ Event JSON top-level schema_version=1.0.0 và schema đã phát hành. Chỉ thêm attributes.evidence và attributes.risk_policy tùy chọn; attributes cũ tiếp tục hợp lệ. Schema riêng: event-attributes-schema-v1.1.json; ví dụ: examples/event-attributes-v1.1.json.

evidence gồm version=1.0.0, full_snapshot_path tương đối, bbox_at_capture {x1,y1,x2,y2} theo pixel ảnh gốc, source_width/source_height dương và captured_at ISO có timezone. Phải lấy tất cả từ cùng frame start; x1<x2<=width, y1<y2<=height và tọa độ không âm. Không dùng bbox mới nhất của event trên ảnh crop hoặc ảnh cũ. Descriptor bất biến; thiếu descriptor ở update/end không xóa bản đã lưu.

risk_policy gồm version=1.0.0, mode=manual_per_type, event_type, level, configuration_checksum SHA-256 hex của cấu hình hiệu lực lúc start. risk.score giữ số kỹ thuật theo config 2.0.0; risk.factors vẫn chỉ chứa số (base và duration_bonus=0). Không nhét chuỗi policy vào factors.

Producer ghi file an toàn trước khi phát descriptor; lỗi ghi ảnh không được làm mất event. Consumer kiểm tra profile và upsert event_evidence trong transaction ingest; metadata trong REST được đọc tại metadata.attributes.evidence/risk_policy. API media phải kiểm tra đường dẫn thực bên trong MEDIA_ROOT.

Task 1B khóa schema/profile và tạo bảng nhận dữ liệu. Task 2 đã triển khai lưu ảnh, validate/upsert trong consumer và API media; policy cố định trong worker vẫn thuộc Task 4. Producer xuất captured_at cùng độ chính xác mili giây của timestamps.started_at. Update/end thiếu descriptor hoặc policy không xóa dữ liệu đã lưu; metadata khác với descriptor đã chốt bị từ chối cả khi replay transition. Legacy event không có profile vẫn hợp lệ.

Đã kiểm chứng bằng producer thật trên dữ liệu tổng hợp Windows/Linux và ingest/API/browser test. Chưa nâng runtime ứng dụng preview nên không khẳng định event thật trên preview đã có ảnh toàn khung.
