# Hợp đồng events config 2.0.0

Chủ dự án duyệt ngày 25/11/2026. Schema: events-config-schema-v2.json. Mẫu đầy đủ: examples/events-config-v2.json. Giữ JSON-compatible YAML, tên và vị trí file runtime config/events.yaml khi kích hoạt Task 4. Không đổi model mapping, canonical ID, object groups hoặc khóa dedup bốn phần.

## Giá trị đã duyệt

- grouping.window_seconds = 600; nối gap giữa các lần liên tiếp, nhóm có thể dài hơn 10 phút.
- grouping.active_freshness_seconds = 15; active chỉ được coi mới khi last_observed_at không ở tương lai và cách giờ server không quá mốc này.
- timing.cooldown_seconds = 10; cooldown_scope = camera_roi_event_type; tính từ start được nhận. Có thể chặn start của track khác trong cùng vùng; không chặn update/end của event hiện có.
- risk.mode = manual_per_type; levels_by_event_type gồm intrusion/restricted/loitering, mặc định HIGH cho cả ba.
- Admin chọn LOW/Thấp, MEDIUM/Trung bình, HIGH/Cao, CRITICAL/Nghiêm trọng. risk.compatibility_scores lần lượt 20/40/70/90 để giữ dữ liệu score hợp lệ; UI nghiệp vụ dùng tên mức. Không phải confidence hoặc xác suất.
- Chốt mức/checksum lúc start; không tăng theo thời gian hoặc số lần, không sửa mức lịch sử. Giữ khoảng LOW0–24/MEDIUM25–49/HIGH50–74/CRITICAL75–100.
- media.full_snapshot_enabled = true; giữ crop và clip hiện có. Bbox phải đi cùng ảnh đúng lúc chụp.

## Scope và revision

grouping và mức theo loại chỉ override global. Camera/ROI không được ghi đè mức. Khi chuyển cấu hình, giữ revision cũ và dry-run các risk override camera/ROI cần vô hiệu hóa phần risk, bảo toàn các mục khác. Không tự sửa hoặc xóa lịch sử.

Ghi config 2.0.0 theo hợp đồng đã duyệt sẽ có expected_revision; stale trả 409. GET effective trả defaults + active override đúng scope. Hai khả năng này được triển khai cùng bước cấu hình/runtime, chưa kích hoạt ở Task 1B.

## Giai đoạn expand Task 1B

config/events.yaml hiện vẫn 1.0.0; worker vẫn chạy công thức/cooldown cũ cho đến Task 4. Backend nhóm dùng grouping từ mẫu cấu hình 2.0.0 đã khóa và overlay grouping của global active revision nếu có. Đây là nguồn mặc định tạm trong giai đoạn chuyển tiếp, không hard-code ngưỡng trong logic nhóm. Docker backend đã có cơ chế đóng gói docs/contracts.

Không gửi override 2.0.0 cho exporter/worker 1.0.0 đang chạy. Task 4 phải chuyển parser/export/runtime đồng bộ trước khi thay file runtime. Đổi window không âm thầm regroup lịch sử; cần công cụ dry-run và lần áp dụng riêng. Cursor gắn với policy để thay cấu hình không dùng lại cursor cũ.

## Changelog

- 2.0.0: mức cố định theo loại; đổi scope/thời điểm cooldown; thêm grouping/freshness và full snapshot. Tăng major vì thay ý nghĩa so với công thức và cooldown từng track của 1.0.0.

## Kích hoạt source Task 4 — 26/11/2026

config/events.yaml trong source hiện là 2.0.0; parser/exporter/worker/API đã chuyển đồng bộ, vẫn đọc v1 để kiểm tra lịch sử. Ghi chú expand Task 1B phía trên là lịch sử. Worker chốt mức/checksum lúc start, update/end không tăng mức. Cooldown tính từ start được nhận, owner cấp process giữ qua EOF loop/reconnect/config reload; restart process không giữ cache. Nhiều ứng viên ưu tiên first_qualified_at rồi canonical ID. Không đổi dedup/tracking/model.

Backend đọc grouping từ cùng file runtime mặc định và global override; không tự regroup lịch sử. GET effective/POST CAS theo Dashboard API 2.2.0. Risk/grouping chỉ global; ROI chỉ rules/timing/media vì không có detector/tracker riêng. Không đổi schema 2.0.0 đã duyệt.

scripts/convert_config_v2.py mặc định dry-run, không ghi DB. Báo scope/revision, risk bị thay/bỏ, root được giữ, blockers và plan_checksum. Apply bắt buộc actor admin active cùng expected-plan-checksum của dry-run hiện tại. Tạo revision mới, giữ bản cũ; risk global cũ đổi thành HIGH từng loại; bỏ risk camera/ROI, giữ mục khác. Scope chỉ còn risk tạo revision v2 rỗng để kế thừa; API tạo revision thường vẫn cần ít nhất một root. Unknown legacy field (ví dụ video.fps) là blocker, không tự bỏ. Scope mâu thuẫn làm rollback toàn bộ. Chưa chạy chuyển đổi trên DB ứng dụng 18082.

AI Linux đóng gói events-config-schema-v2.json: parser đọc constants kỹ thuật từ schema, không sao chép điểm vào logic nghiệp vụ. Dockerfiles đã đóng gói contracts; image test Task 4 chỉ cập nhật code/config, dependency không đổi. Hướng dẫn: docs/testing/alerts-task-04-policy.md.
