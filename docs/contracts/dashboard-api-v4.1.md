# Hợp đồng Dashboard API 4.1.0 — Cấu hình phát hiện theo camera

Ngày khóa: 30/11/2026. Kế thừa và tương thích ngược với [dashboard-api-v4.md](dashboard-api-v4.md), giữ prefix `/api/v1`.

## Thay đổi so với 4.0.0

1. Cho phép `PATCH /api/v1/cameras/{camera_id}/detection-settings` cập nhật `threshold_seconds` cho 2 luật toàn camera (`long_presence` và `gathering`).
2. Bổ sung trường `reason_code` (`string | null`) trong từng mục của `rules` (cả `GET` và `PATCH`) bên cạnh `reason` để hỗ trợ đa ngôn ngữ `VI/EN` ổn định.

## 1. Endpoint cấu hình phát hiện theo camera

### `GET /api/v1/cameras/{camera_id}/detection-settings`

- **Phân quyền:** `admin` và `user` đã đăng nhập đều đọc được dữ liệu whitelist của camera. Tuyệt đối không trả `source_uri`, `secret_ref`, đường dẫn model hoặc bí mật.
- **Tác dụng phụ:** Chỉ đọc; không tạo `system_rule` ROI hoặc ghi `ConfigRevision`.
- **Response 200:**
  - `camera_id`, `camera_name`, `current_revision`, `config_version` (`"3.0.0"` hoặc `"3.1.0"`), `context_checksum`.
  - `rules`: trạng thái giải phân giải của 6 luật (`intrusion`, `restricted`, `loitering`, `long_presence`, `person_near_moto`, `gathering`), gồm:
    - `enabled`, `ready` (`boolean`), `status` (`"active" | "disabled" | "unconfigured" | "outside_schedule"`).
    - `reason`: `string | null` (thông điệp mô tả mặc định tiếng Việt để giữ tương thích ngược).
    - `reason_code`: `string | null` (mã chuẩn hóa phục vụ đa ngôn ngữ):
      - `null`: khi `status` là `"active"` hoặc `"disabled"`.
      - `"roi_none_selected"`: luật `selected_rois` chưa chọn ROI đang bật.
      - `"roi_missing_or_disabled"`: ROI đã chọn không còn tồn tại hoặc đang tắt.
      - `"restricted_roi_missing_groups"`: ROI vùng cấm đã chọn chưa có nhóm đối tượng bị cấm.
      - `"near_moto_roi_unconfigured"`: ROI gần xe đã chọn chưa bật `near_moto` hoặc thiếu khung giờ hoạt động.
      - `"restricted_full_frame_missing_groups"`: vùng cấm toàn khung chưa chọn nhóm đối tượng bị cấm.
      - `"near_moto_full_frame_unconfigured"`: gần xe toàn khung chưa bật hoặc thiếu khung giờ hoạt động.
      - `"outside_schedule"`: đang ngoài khung giờ hoạt động của lịch đã cấu hình.
    - Với 4 luật cần ROI (`intrusion`, `restricted`, `loitering`, `person_near_moto`): giữ nguyên `mode`, `selected_roi_ids`, `full_frame_roi_id`, `available_rois`, `full_frame_parameters`.
    - Với 2 luật toàn camera (`long_presence`, `gathering`): `threshold_seconds` (`number > 0, <= 86400`).
  - `worker_status`: giữ nguyên hợp đồng 4.0.0 (`status`, `applied_policy_checksum`, `desired_policy_checksum`, `camera_session_id`, `frame_sequence`, `reported_at`, `error_code`); `desired_policy_checksum` phản ánh cả thay đổi `behaviors.presence.threshold_seconds` và `behaviors.gathering.threshold_seconds`.

### `PATCH /api/v1/cameras/{camera_id}/detection-settings`

- **Phân quyền:** Chỉ `admin` (`user` trả `403`).
- **Precondition bắt buộc:** `expected_revision` (integer `>= 0`) và `expected_context_checksum` (64-char hex SHA-256).
- **Body (`extra = "forbid"` ở mọi cấp):**
  - `rules` (sparse theo các luật chỉnh sửa: `intrusion`, `restricted`, `loitering`, `long_presence`, `person_near_moto`, `gathering`).
  - Với 4 luật cần ROI: giữ nguyên hợp đồng 4.0.0.
  - Với 2 luật toàn camera (`long_presence`, `gathering` — schema `CameraRulePatchInput`):
    - `enabled?: boolean | null` — tùy chọn; nếu không truyền hoặc `null`, giữ nguyên giá trị hiệu lực hiện tại.
    - `threshold_seconds?: number | null` — tùy chọn; số thực hữu hạn thỏa `> 0` và `<= 86400` (từ chối boolean, `NaN`, `Infinity`, `<= 0` hoặc `> 86400` bằng HTTP `422`); giữ tương thích ngược với caller cũ chỉ gửi `{ "enabled": boolean }`.
- **Lưu nguyên tử & tương thích `ConfigRevision`:**
  - Nếu cập nhật `long_presence`, ghi đè trường tương ứng vào `behaviors.presence` (`enabled` và/hoặc `threshold_seconds`, không ghi `classes` ở scope `camera`).
  - Nếu cập nhật `gathering`, ghi đè trường tương ứng vào `behaviors.gathering` (`enabled` và/hoặc `threshold_seconds`).
  - Bảo toàn mọi tham số khác của `camera` revision hiện hành và kiểm tra qua `validate_scope`, `validate_behavior_targets`, `validate_active_scopes` trong cùng transaction trước khi tạo `ConfigRevision` `config_version = "3.1.0"`.
- **Response 200 & mã lỗi:** Trả về đầy đủ schema `GET` mới nhất (`401`, `403`, `404`, `409`, `422` giữ nguyên theo 4.0.0).

## 2. Bảo vệ ROI hệ thống và tùy chọn hiển thị cục bộ

Giữ nguyên toàn bộ mục 2 và mục 3 của [dashboard-api-v4.md](dashboard-api-v4.md).

