# Hợp đồng Dashboard API 4.2.0 — Video bằng chứng ROI, Kho lưu video & `Delete All`

Ngày khóa: 10/12/2026 (được chủ dự án duyệt triển khai). Kế thừa và tương thích ngược với [dashboard-api-v4.1.md](dashboard-api-v4.1.md), giữ nguyên prefix `/api/v1` và database migration `g17e20261130`.

## Thay đổi so với 4.1.0

1. Mở rộng `GET /api/v1/events/{event_id}/clip` và `GET /api/v1/behavior-occurrences/{occurrence_id}/media/clip` thêm tham số query tùy chọn `annotated` (`"none" | "roi"`, mặc định `"none"`).
2. Bổ sung nhóm API quản lý kho lưu video, xóa thủ công bằng chứng, cấu hình On/Off nút `Delete All` và xác thực mật khẩu Admin khi xóa toàn bộ dữ liệu test:
   - `GET /api/v1/storage/ui-flags` (người dùng đăng nhập đọc được cờ `delete_all_enabled` để ẩn/hiện UI; Backend vẫn thực thi RBAC `admin` trên mọi API ghi/xóa).
   - `GET /api/v1/storage/stats` (`admin` only).
   - `PATCH /api/v1/storage/settings` (`admin` only).
   - `POST /api/v1/storage/cleanup` (`admin` only, hỗ trợ `dry_run` + các chế độ `orphans`, `retention`, `wipe_videos`, `wipe_videos_and_snapshots`).
   - `DELETE /api/v1/storage/media/{subject_type}/{subject_id}` (`admin` only, xóa thủ công clip/ảnh của một cảnh báo cụ thể).
   - `POST /api/v1/storage/delete-all` (`admin` only, yêu cầu `delete_all_enabled == true` và xác thực lại mật khẩu tài khoản Admin hiện tại).

---

## 1. Xuất video bằng chứng có khung ROI

### `GET /api/v1/events/{event_id}/clip?annotated=none|roi`
### `GET /api/v1/behavior-occurrences/{occurrence_id}/media/clip?annotated=none|roi`

- **Phân quyền:** `admin` và `user` đã đăng nhập (`CurrentUser`).
- **Hành vi khi `annotated=none` (mặc định):** Giữ nguyên hoàn toàn hành vi cũ, trả về tệp `clip.mp4` gốc sạch (`video/mp4`).
- **Hành vi khi `annotated=roi`:**
  - Backend lấy danh sách ROI đang bật thuộc camera của sự kiện/hành vi (với sự kiện hoặc hành vi có `roi_id`, ưu tiên đánh dấu ROI kích hoạt; nếu toàn camera hoặc không gắn `roi_id`, vẽ tất cả ROI đang bật của camera).
  - Yêu cầu `ai-worker` (qua Redis RPC nội bộ, tận dụng `OpenCV` + `FFmpeg` `+faststart`) xuất tệp MP4 H.264 đã vẽ đa giác ROI & nhãn vào cache tạm `_roi_clips_cache/` có TTL cấu hình trong [config/storage.yaml](../../config/storage.yaml).
  - Không thay đổi tệp `clip.mp4` gốc. Trả về `404` nếu `clip.mp4` gốc chưa sẵn sàng/không tồn tại; `503` nếu dịch vụ render media chưa khả dụng.

---

## 2. Quản lý kho lưu video, Xóa thủ công & `Delete All`

### `GET /api/v1/storage/ui-flags`
- **Phân quyền:** `CurrentUser`. Trả về `{ "delete_all_enabled": boolean }` (nếu `role != "admin"`, Backend vẫn trả `false` hoặc frontend ẩn theo role; không lộ đường dẫn nội bộ hoặc cấu hình dung lượng).

### `GET /api/v1/storage/stats`
- **Phân quyền:** Chỉ `admin` (`user` trả `403`).
- **Response 200:**
  - `media_root`: string (đường dẫn kho lưu trên môi trường chạy, ví dụ `/workspace/media`).
  - `protected_directories`: string[] (các thư mục hệ thống được khóa bảo vệ: `["bussiness-test", "samples", "demo", "config-snapshots", "live", "live-v2"]`).
  - `storage`: thống kê bytes và số tệp cho `events`, `behaviors`, `roi_cache`, `total_evidence_bytes`, `orphan_directories_count`, `orphan_bytes`, `total_clip_files`, `total_snapshot_files`.
  - `database`: đếm số dòng hiện tại (`events`, `events_hidden`, `behavior_occurrences`, `event_evidence`, `deliveries`).
  - `policy`: cấu hình hiệu lực (`delete_all_enabled`, `auto_cleanup_enabled`, `cleanup_interval_minutes`, `clip_retention_days`, `snapshot_retention_days`, `media_max_gb`, `history_retention_days`, `preserve_unhandled`).
  - `recent_items`: tối đa 50 mục media gần nhất (gồm `subject_type`, `subject_id`, `kind`, `camera_name`, `started_at`, `has_clip`, `has_snapshot`, `size_bytes`) phục vụ chọn xóa thủ công trên UI.

### `PATCH /api/v1/storage/settings`
- **Phân quyền:** Chỉ `admin` (`user` trả `403`).
- **Body (`extra = "forbid"`):** tùy chọn cập nhật `delete_all_enabled`, `auto_cleanup_enabled`, `cleanup_interval_minutes`, `clip_retention_days`, `snapshot_retention_days`, `media_max_gb`, `history_retention_days`, `preserve_unhandled`.
- Lưu nguyên tử tại `MEDIA_ROOT/config-snapshots/storage-policy.json` (và đồng bộ Redis) mà không làm đổi DB migration. Trả về `policy` mới nhất.

### `DELETE /api/v1/storage/media/{subject_type}/{subject_id}`
- **Phân quyền:** Chỉ `admin` (`user` trả `403`). `subject_type` ∈ `{"security_event", "behavior_occurrence"}`.
- Xóa thủ công tệp video/ảnh vật lý (`clip.mp4`, tùy query `include_snapshots=true` xóa thêm ảnh + `full.jpg`) của một cảnh báo cụ thể trên kho media, xóa cache ROI liên quan và cập nhật `clip_path = NULL` (hoặc `snapshot_path = NULL`) trên DB. Giữ nguyên bản ghi sự kiện để truy vết audit.

### `POST /api/v1/storage/cleanup`
- **Phân quyền:** Chỉ `admin` (`user` trả `403`).
- **Body (`extra = "forbid"`):**
  - `mode`: `"orphans" | "retention" | "wipe_videos" | "wipe_videos_and_snapshots"`
  - `dry_run`: `boolean` (mặc định `true`)
  - `password`: `string | null` — bắt buộc nhập đúng mật khẩu Admin hiện tại khi `dry_run == false` với các chế độ `wipe_videos` / `wipe_videos_and_snapshots`.
- **Ràng buộc an toàn:** Chỉ tác động trong `events/`, `behaviors/`, `_roi_clips_cache/`; bỏ qua các lượt `status = "active"` và thư mục trong `active_grace_seconds`; cấm tuyệt đối xóa trong `protected_directories`.
- **Response 200:** `{ "dry_run": boolean, "mode": string, "deleted_files": number, "deleted_directories": number, "freed_bytes": number, "cleared_db_media_refs": number, "deleted_db_events": number, "deleted_db_behaviors": number }`.

### `POST /api/v1/storage/delete-all`
- **Phân quyền & Precondition:**
  - Chỉ `admin` (`user` trả `403`).
  - Công tắc `delete_all_enabled` phải đang bật `true` (nếu đang tắt trả `409 Conflict` để ngăn xóa nhầm ngay cả khi gọi API trực tiếp).
  - Bắt buộc `body.password` (`extra = "forbid"`) khớp mật khẩu hiện tại của tài khoản Admin đang đăng nhập (`verify_password`); sai mật khẩu trả `401 Unauthorized` (tuyệt đối không lưu/log mật khẩu).
- **Thực thi nguyên tử:**
  1. Xóa sạch toàn bộ 9 bảng lịch sử (`alert_deliveries`, `behavior_handling_transitions`, `behavior_occurrences`, `event_handling_transitions`, `event_transitions`, `event_evidence`, `event_group_handling_operations`, `events`, `event_groups`) đúng thứ tự ràng buộc `ON DELETE RESTRICT`, giữ nguyên 6 bảng cấu hình/hệ thống (`users`, `cameras`, `rois`, `config_revisions`, `alert_channels`, `alembic_version`).
  2. Ghi nhận mốc `history-reset-cutoff-v1` (ISO UTC) vào Redis để `event-consumer` tự ACK và bỏ qua bản tin `update`/`end` cũ còn trên stream (không kẹt `MissingBehaviorStart`).
  3. Gọi `ai-worker` Media RPC reset trạng thái active đang theo dõi trên RAM và xóa sạch toàn bộ thư mục con trong `events/`, `behaviors/`, `_roi_clips_cache/` (giữ nguyên `bussiness-test/`, `samples/`, `demo/`, `config-snapshots/`, `live/`, `live-v2/`).
- **Response 200:** thống kê số bản ghi DB & dung lượng file đã giải phóng.

