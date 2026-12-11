# Hợp đồng Dashboard API 4.4.0 — Tùy chỉnh `person_near_moto` (cấu hình giờ, bật suốt 24/7, thời gian tiếp cận & sửa khung giờ theo ROI)

Ngày khóa: 11/12/2026 (được chủ dự án duyệt qua bộ câu hỏi triển khai). Kế thừa và tương thích ngược với [dashboard-api-v4.3.md](dashboard-api-v4.3.md) và [dashboard-api-v4.1.md](dashboard-api-v4.1.md), giữ nguyên prefix `/api/v1` và DB migration `g17e20261130`.

## Thay đổi so với 4.3.0 / 4.1.0

1. **`config/behaviors.yaml` lên `schema_version = "1.5.0"`:**
   - Mặc định `near_moto.confirm_seconds` nâng từ `2` lên `5` giây (countdown chờ lặng trước khi phát sinh sự kiện/hành vi `person_near_moto`, cho phép admin tùy chỉnh `(0, 86400]`).
   - Bổ sung `near_moto.always_on: boolean` (mặc định `false`). Khi `always_on = true`, luật bỏ qua kiểm tra danh sách `schedules` (hoạt động liên tục 24/7 không có khoảng hở qua ngày) nhưng vẫn giữ nguyên danh sách `schedules` đã lưu để có thể tắt `always_on` và khôi phục khung giờ cũ.
   - Đảm bảo tương thích ngược với bản config `1.0.0`–`1.4.0` chưa có trường `always_on` (hiểu mặc định là `false`).
2. **Mở rộng `GET` & `PATCH /api/v1/cameras/{camera_id}/detection-settings`:**
   - Trường `near_moto` trong `full_frame_parameters` và từng phần tử `available_rois[].near_moto` trả thêm `always_on: boolean` và `confirm_seconds: number`.
   - `NearMotoFullFrameInput` (tái sử dụng cho cả `full_frame_parameters.near_moto` và từng giá trị trong `roi_near_moto_overrides`) cho phép truyền `always_on: boolean | null`.
   - Bổ sung trường tùy chọn `roi_near_moto_overrides: Record<uuid, NearMotoRuleInput> | null` trên `rules.person_near_moto` khi `PATCH`, cho phép lưu đồng thời cấu hình (`enabled`, `always_on`, `confirm_seconds`, `schedules`) cho từng ROI người dùng trong một transaction duy nhất cùng cấu hình phạm vi `selected_rois`. Chỉ hợp lệ đối với luật `person_near_moto` và với các ROI thuộc đúng camera hiện tại (trả `422` nếu dùng cho luật khác hoặc ROI không hợp lệ).
   - Khi `always_on = true`, kiểm tra hợp lệ của camera/ROI không bắt buộc `schedules` phải có phần tử; trạng thái hiệu lực resolve là `"active"` (thay vì `"unconfigured"` hoặc `"outside_schedule"`).
3. **Đồng bộ Policy Checksum giữa Backend & AI Worker:**
   - `canonical_policy.behaviors.near_moto[]` bổ sung `"always_on": boolean` theo đúng thứ tự chuẩn hóa SHA-256 trên cả Backend (`detection_settings.py`) và AI Worker (`policy_runtime.py`).

