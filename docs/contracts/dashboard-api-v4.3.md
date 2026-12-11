# Hợp đồng Dashboard API 4.3.0 — Chọn nguồn video sẵn có & Xác thực tệp camera

Ngày khóa: 10/12/2026 (được chủ dự án duyệt qua bộ câu hỏi triển khai). Kế thừa và tương thích ngược với [dashboard-api-v4.2.md](dashboard-api-v4.2.md), giữ nguyên prefix `/api/v1`, database migration `g17e20261130` và mount `/workspace/media:ro` của backend.

## Thay đổi so với 4.2.0

1. Bổ sung `GET /api/v1/cameras/media-sources` (`admin` only) trả về danh sách tệp video sẵn có trong kho `MEDIA_ROOT` / `VIDEO_ROOT` của máy chủ/AI worker để chọn nhanh khi thêm/sửa camera nguồn tệp.
2. Bổ sung bước xác minh tồn tại tệp video trong `VIDEO_ROOT` / `MEDIA_ROOT` khi `POST /api/v1/cameras` hoặc `PATCH /api/v1/cameras/{public_id}` cập nhật nguồn `source_type = "file"` (khi dịch vụ AI media RPC đang hoạt động hoặc `app_env == "production"`), trả `422 Unprocessable Entity` rõ ràng nếu tệp chưa tồn tại trên kho máy chủ.
3. Chuẩn hóa dấu phân cách `\` → `/` cho đường dẫn tương đối hợp lệ (không có ổ đĩa `:` / `..` / dấu `/` đầu chuỗi) để đồng bộ với `resolve_source` của `ai-worker`.

---

## 1. `GET /api/v1/cameras/media-sources`

- **Phân quyền:** Chỉ `admin` (`user` trả `403`).
- **Hành vi:**
  - Giao tiếp qua `MediaRpcClient` tới `ai-worker` (hoặc quét `media_root` cục bộ trong môi trường test/dev) trên thư mục gốc `MEDIA_ROOT`, loại trừ các thư mục nội bộ (`events`, `behaviors`, `_roi_clips_cache`, `config-snapshots`, `live`, `live-v2`).
  - Lọc các tệp video mở rộng `.mp4`, `.mkv`, `.mov`, `.avi` (bỏ qua `.part.mp4`).
- **Response 200:**
  ```json
  {
    "media_root": "/workspace/media",
    "items": [
      {
        "relative_path": "bussiness-test/xam-nhap/example.mp4",
        "size_bytes": 4035241,
        "directory": "bussiness-test/xam-nhap"
      }
    ]
  }
  ```

---

## 2. Xác thực tệp nguồn khi `POST /api/v1/cameras` & `PATCH /api/v1/cameras/{public_id}`

- Giữ nguyên cấu trúc request/response hiện có (`CameraCreate`, `CameraUpdate`, `CameraResponse`).
- Khi `source_type == "file"`:
  - Chặn đường dẫn tuyệt đối (ổ đĩa `:`, bắt đầu `/` hoặc `\`, `..`) ở cả frontend và backend schema (`422`).
  - Khi nguồn video mới được gửi (`POST` hoặc `PATCH` thay đổi `source_uri` / chuyển `source_type` sang `"file"`) và `ai-worker` Media RPC đang online (`media-rpc-online-v1`) hoặc `app_env == "production"`:
    - Backend gọi RPC `check_media_source` xác minh tệp thực sự tồn tại trong `VIDEO_ROOT` / `MEDIA_ROOT`.
    - Nếu thiếu tệp → trả `422 Unprocessable Entity` kèm thông báo chỉ rõ đường dẫn tương đối còn thiếu.
    - Nếu ở chế độ `production` nhưng dịch vụ kiểm tra media tạm thời không phản hồi → trả `503 Service Unavailable`.
  - Môi trường dev/test không bật `media-rpc-online-v1` giữ hành vi tương thích để không phá các test fixture tổng hợp.

