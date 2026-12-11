# Hợp đồng hệ thống

Các hợp đồng trong thư mục này là versioned và được dùng chung giữa AI worker, backend, frontend và công cụ kiểm thử.

## Quy tắc

- Không sửa nếu chưa được chủ dự án duyệt.
- Thay đổi không tương thích phải tạo major version mới.
- Thay đổi tương thích phải tăng version và ghi changelog.
- Event payload và config example phải được kiểm tra bằng JSON Schema.
- Không chứa bí mật hoặc URL có thông tin đăng nhập.

## Version hiện tại

Cập nhật ngày 11/12/2026 (nâng cấp `person_near_moto`: mặc định chờ 5 giây, tùy chỉnh trong cấu hình camera, `always_on` 24/7 và cấu hình khung giờ từng ROI trong popup):
- [Dashboard API 4.4.0](dashboard-api-v4.4.md), kế thừa [Dashboard API 4.3.0](dashboard-api-v4.3.md) và [Dashboard API 4.1.0](dashboard-api-v4.1.md), giữ prefix `/api/v1`, DB migration `g17e20261130`, và nâng `config/behaviors.yaml` lên `schema_version = "1.5.0"`.

Cập nhật ngày 10/12/2026 (tự khớp đường dẫn camera file, chọn video sẵn có trên server & xác thực tệp trước khi lưu):
- [Dashboard API 4.3.0](dashboard-api-v4.3.md), kế thừa [Dashboard API 4.2.0](dashboard-api-v4.2.md), giữ prefix `/api/v1` và DB migration `g17e20261130`: bổ sung `GET /api/v1/cameras/media-sources` (`admin` only) và kiểm tra tồn tại tệp nguồn `file` khi `POST`/`PATCH /api/v1/cameras` (qua `ai-worker` Media RPC khi online hoặc `production`).

Cập nhật ngày 10/12/2026 (xuất video bằng chứng có khung ROI, quản lý kho lưu video & nút `Delete All` cho Admin):
- [Dashboard API 4.2.0](dashboard-api-v4.2.md), kế thừa [Dashboard API 4.1.0](dashboard-api-v4.1.md), giữ prefix `/api/v1` và DB migration `g17e20261130`: mở rộng `?annotated=roi` cho endpoint clip sự kiện/hành vi và bổ sung nhóm API `/storage/*` (thống kê kho, cấu hình On/Off `delete_all_enabled`, xóa thủ công media, dọn dẹp TTL/mồ côi và `delete-all` xác thực mật khẩu Admin).
- [Storage config 1.0.0](storage-config-schema-v1.json) (`config/storage.yaml`).

Cập nhật ngày 30/11/2026 (bổ sung ngưỡng thời gian toàn camera & `reason_code` đa ngôn ngữ):
- [Dashboard API 4.1.0](dashboard-api-v4.1.md), kế thừa [Dashboard API 4.0.0](dashboard-api-v4.md), giữ prefix `/api/v1`: cho phép `PATCH /cameras/{camera_id}/detection-settings` chỉnh `threshold_seconds` của `long_presence` & `gathering` và trả `reason_code` có cấu trúc cho từng luật.

Cập nhật ngày 30/11/2026 (chính sách phát hiện theo camera):
- DB1.7 migration `g17e20261130`, mở rộng `rois.rule_type` (`behavior_only`) và `rois.system_rule` nullable. Xem [schema](db-schema-v1.md).
- [Dashboard API 4.0.0](dashboard-api-v4.md), giữ prefix `/api/v1`, bổ sung `GET/PATCH /cameras/{camera_id}/detection-settings`.
- [Config 3.1.0](config-contract-v3.1.md) và [Detection config 1.0.0](detection-config-schema-v1.json) (`config/detection.yaml`).
- Giữ nguyên [Events config 3.0.0](config-contract-v3.md), Event JSON 1.0.0, behavior transition v1 và Live v2.

IA3 hoàn tất source/test ngày 29/11/2026: runtime config source đã lên 3.0.0, API cấu hình nhận revision 3 và đọc hiệu lực đúng version. Chưa triển khai 60381/18082. [Biên bản IA3](../testing/individual-alerts-ia3-20261129.md). Các ghi chú “đến IA3” ở mốc IA2 dưới đây đã được thực hiện.

Ngày 29/11/2026 chủ dự án duyệt quản lý từng sự kiện. DB1.6/API3/events config3 được khóa trong IA2. Phần API mới triển khai IA4, runtime config mới IA3, UI IA5. Các con số2.x bên dưới mô tả baseline đã chạy, không phải xác nhận các endpoint3 đã triển khai.

- DB1.6 migration `f16e20261129`, giữ e15 và dữ liệu cũ. Xem [schema](db-schema-v1.md).
- [Dashboard API3.0.0](dashboard-api-v3.md), prefix `/api/v1`, nhóm cũ chỉ đọc/replay receipt.
- [Events config3.0.0](config-contract-v3.md) và [schema](events-config-schema-v3.json), runtime source vẫn2.0 đến IA3.
- Event JSON1.0.0, behavior transitionv1 và Livev2 giữ nguyên.

- Database schema contract: `1.3.0`.
- Event schema: `1.0.0`.
- Live Frame schema: `1.0.0`.
- Dashboard API contract: `2.2.0` (`dashboard-api-v2.md`; URL vẫn `/api/v1` theo phương án nâng đồng bộ đã duyệt).
- AI config schema: `1.1.0` (`1.0.0` vẫn được giữ để tham chiếu lịch sử).
- Event config schema: `2.0.0` đã khóa; runtime source đã chuyển `2.0.0` ở Task 4. Xem `config-contract-v2.md`.
- Alert config schema: `1.0.0`.

- Event attributes profile: `1.1.0`, bổ sung metadata tùy chọn và giữ top-level Event `1.0.0`; producer/consumer đã triển khai ở Task 2.
- Task 1B đã có groups/counts/batch và false_alarm; Task 2 đã có media API. Config effective/v2 activation và UI mới còn chờ các task tương ứng.

Task 4 (26/11/2026): source/test đã có effective/CAS config 2.0.0, mức cố định global theo loại mặc định HIGH, cooldown vùng tính từ start giữ qua phiên trong process và form/banner. Những ghi chú chờ Task 4 phía trên là lịch sử. Hướng dẫn: docs/testing/alerts-task-04-policy.md (tính từ reuse_project). Deployment 18082 chưa nâng; không gửi cấu hình mới cho worker cũ chưa nâng đồng bộ.
