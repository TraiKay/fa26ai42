# Cấu hình hệ thống (`config/`)

Thư mục `config/` lưu toàn bộ tham số mặc định cho mô hình AI, hậu xử lý tracking, luật an ninh, hành vi, chính sách áp dụng cấu hình runtime, lưu trữ media và kênh gửi cảnh báo. Toàn bộ file YAML được định dạng chuẩn JSON-compatible để kiểm tra schema tự động qua `tools/validate_contracts.mjs`.

- `ai.yaml`: chuỗi nạp model (`models/yolov10n.onnx` ưu tiên trước, fallback về `models/yolov10n.pt`), ánh xạ 5 class (`person`, `moto`, `car`, `truck`, `bus`), ngưỡng detector, tham số ByteTrack và cấu hình đọc nguồn video.
- `postprocess.yaml`: hậu xử lý detection theo lịch sử track (`cross_class_suppression` chống đảo nhãn ngắn hạn giữa các cặp class gần nhau như `person` / `moto`, `class_aware_tracking`, `track_grace_frames`, ngưỡng `containment_exempt_min_confidence`).
- `events.yaml`: nhóm đối tượng (`people`, `two_wheelers`, `four_wheelers`), thời gian chống nhiễu/debounce, cooldown theo từng track trong phiên, khung tính mức độ rủi ro, khóa chống trùng và chuẩn bằng chứng media.
- `behaviors.yaml`: thông số phục hồi canonical ID ngắn hạn (`recovery_seconds`), hiện diện lâu (`presence`), công tắc lảng vảng ROI (`roi_loitering`) và người ở gần xe máy (`near_moto` hỗ trợ đếm ngược & khung giờ).
- `detection.yaml`: cấu hình chu kỳ phát và TTL trạng thái áp dụng cấu hình từ AI Worker qua Redis (`status.publish_interval_seconds`, `status.ttl_seconds`), đồng bộ cùng `ConfigRevision 3.1.0`.
- `storage.yaml`: chính sách giữ vòng đời file media (`clip_retention_days`, `snapshot_retention_days`, `history_retention_days`) cho trang **Kho lưu video**.
- `alerts.yaml`: cấu hình hàng đợi gửi cảnh báo (`lease_seconds`, `timeout_seconds`, `max_attempts`, `retry_delays_seconds`).

> Thông tin nhạy cảm (mật khẩu DB, JWT secret, token Telegram, SMTP Gmail) không được lưu trong `config/` mà truyền hoàn toàn qua `.env` lúc triển khai.
