# Hợp đồng Dashboard API 4.0.0 — Cấu hình phát hiện theo camera

Ngày khóa: 30/11/2026. Kế thừa [dashboard-api-v3.md](dashboard-api-v3.md), giữ prefix `/api/v1`.

## 1. Endpoint mới theo camera

### `GET /api/v1/cameras/{camera_id}/detection-settings`

- **Phân quyền:** `admin` và `user` đã đăng nhập đều đọc được dữ liệu whitelist của camera. Tuyệt đối không trả `source_uri`, `secret_ref`, đường dẫn model hoặc bí mật.
- **Tác dụng phụ:** Chỉ đọc; không tạo `system_rule` ROI hoặc ghi `ConfigRevision`.
- **Response 200:**
  - `camera_id`: UUID public của camera.
  - `camera_name`: tên camera.
  - `current_revision`: số nguyên revision camera hiện hành (`0` nếu chưa có).
  - `config_version`: phiên bản config hiệu lực (`"3.0.0"` hoặc `"3.1.0"`).
  - `context_checksum`: SHA-256 của cấu hình cha (`global` + `camera`), danh sách ROI hợp lệ và revision liên quan (dùng phát hiện thay đổi ngoài panel).
  - `rules`: trạng thái giải phân giải của 6 luật (`intrusion`, `restricted`, `loitering`, `long_presence`, `person_near_moto`, `gathering`), gồm:
    - `enabled`, `ready` (`boolean`), `status` (`"active" | "disabled" | "unconfigured" | "outside_schedule"`), `reason` (`string | null`)
    - Với 4 luật cần ROI: `mode` (`"full_frame" | "selected_rois"`), `selected_roi_ids`, `full_frame_roi_id` (nullable), `available_rois` (danh sách ROI không phải `system_rule`, kèm `enabled`, trạng thái cấu hình và thông số tóm tắt), `full_frame_parameters` (thông số thực tế hoặc mặc định hiển thị cho toàn khung).
    - Với 2 luật toàn camera (`long_presence`, `gathering`): `threshold_seconds`.
  - `worker_status`: trạng thái áp dụng từ Redis key `camera-rule-status-v1:<camera_id>`:
    - `status`: `"applied" | "pending" | "stale" | "failed" | "unknown"`
    - `applied_policy_checksum`, `desired_policy_checksum`, `camera_session_id`, `frame_sequence`, `reported_at`, `error_code`
    - `applied` chỉ khi `applied_policy_checksum == desired_policy_checksum` và bản ghi chưa quá `detection.status.ttl_seconds`.

### `PATCH /api/v1/cameras/{camera_id}/detection-settings`

- **Phân quyền:** Chỉ `admin` (`user` trả `403`).
- **Precondition bắt buộc:** `expected_revision` (integer >= 0) và `expected_context_checksum` (64-char hex SHA-256).
- **Body:** `rules` (sparse theo các luật chỉnh sửa: `intrusion`, `restricted`, `loitering`, `long_presence`, `person_near_moto`, `gathering`), kèm `full_frame_parameters` khi luật bật ở chế độ `full_frame`.
  - Allowlist `full_frame_parameters`:
    - `intrusion`: `groups_watched`
    - `restricted`: `groups_forbidden`
    - `loitering`: `groups_watched`, `dwell_seconds`
    - `person_near_moto`: `near_moto.{enabled, schedules, distance_ratio, confirm_seconds, parked_seconds, max_motion_ratio}`
- **Transaction & khóa:** Dùng advisory lock cùng thứ tự khóa với `config-revisions` và CRUD ROI; kiểm tra lại `expected_revision` và `expected_context_checksum` dưới khóa trước khi ghi. Tạo/tái sử dụng `system_rule` ROI (tọa độ chuẩn hóa `[[0,0],[1,0],[1,1],[0,1]]`), cập nhật revision ROI (nếu cần) và tạo revision `3.1.0` camera trong cùng transaction.
- **Validation nghiệp vụ:**
  - Từ chối bật `restricted` ở `full_frame` nếu `groups_forbidden` rỗng (`422`).
  - Từ chối bật `person_near_moto` ở `full_frame` nếu thiếu `near_moto.enabled = true` hoặc `near_moto.schedules` rỗng (`422`). Không tự bật lịch cả ngày.
  - Từ chối bật luật ở `selected_rois` nếu không có ROI đang bật nào được chọn (hoặc ROI `person_near_moto` chưa bật/thiếu lịch).
  - Cho phép lưu luật đang tắt (`enabled: false`) với `mode: "full_frame"` mà không tạo ROI hệ thống sai constraint.
- **Response 200:** Trả cùng schema `GET` với trạng thái đã lưu (`current_revision` mới) và `worker_status` mới nhất tại thời điểm trả về; HTTP `200` không đồng nhất với `worker_status.status == "applied"`.
- **Lỗi:** `401`, `403`, `404` (camera không tồn tại), `409` (xung đột `expected_revision` hoặc `expected_context_checksum`), `422` (dữ liệu/ràng buộc không hợp lệ).

## 2. Bảo vệ ROI hệ thống trên endpoint ROI thông thường

- `GET /api/v1/cameras/{camera_public_id}/rois` chỉ trả ROI người dùng (`system_rule IS NULL`).
- `PATCH /api/v1/rois/{public_id}` và `DELETE /api/v1/rois/{public_id}` từ chối tác động vào ROI có `system_rule IS NOT NULL` bằng `409`.
- `POST /api/v1/cameras/{camera_public_id}/rois` giữ chỉ nhận `intrusion | restricted | loitering`; tạo ROI mới dưới advisory lock để đồng bộ `context_checksum`.

## 3. Tùy chọn hiển thị cục bộ

Lưu theo user + camera trên `localStorage` trình duyệt (không gửi sang backend cấu hình AI):
- Key: `fa26ai42:live-overlay:v1:<user_public_id>:<camera_id>`
- Payload: `{ "version": 1, "show_track_label": true, "show_bounding_boxes": true, "font_size_css_px": null | integer(10..24) }`

