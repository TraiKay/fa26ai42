# Hạ tầng Docker Compose & Triển khai (`infra/`)

Thư mục này chứa Dockerfile, cấu hình Nginx reverse proxy, entrypoint tự phục hồi Redis AOF (`redis-entrypoint.sh`) và công cụ khởi tạo/kiểm tra dịch vụ cho stack **FA26AI42**.

## Kiến trúc dịch vụ (`compose.yaml`)

Stack Docker Compose gồm 8 dịch vụ cốt lõi:
- **`frontend`**: Nginx phục vụ static bundle React + reverse proxy `/api/` về Backend (tắt buffering để hỗ trợ SSE real-time).
- **`backend`**: FastAPI REST API (`uvicorn`).
- **`migrate`**: chạy `alembic upgrade head` và khởi tạo tài khoản `admin` ban đầu (`bootstrap_admin.py`) trước khi API/Worker chạy.
- **`config-exporter`**: đồng bộ cấu hình camera, ROI và `ConfigRevision` từ PostgreSQL sang Redis theo chu kỳ 5 giây.
- **`event-consumer`**: đọc stream sự kiện và hành vi từ Redis để ghi bền vững xuống PostgreSQL.
- **`alert-worker`**: xử lý hàng đợi cảnh báo Dashboard SSE, Telegram và Gmail.
- **`ai-worker`**: chạy YOLOv10 (ONNX Runtime / PyTorch) + ByteTrack, engine luật an ninh & hành vi, xuất JPEG live và MP4 bằng chứng.
- **`postgres` & `redis`**: PostgreSQL 17 và Redis 8.8 (bật AOF kèm self-healing entrypoint).

## Yêu cầu chuẩn bị

- Docker Desktop (WSL 2 Linux containers trên Windows) hoặc Docker Engine + Compose v2 trên Linux, kèm NVIDIA Container Toolkit nếu chạy GPU.
- Đặt trọng số model tại `models/yolov10n.pt` (khuyến nghị xuất thêm `models/yolov10n.onnx` qua `python ai-worker/scripts/export_onnx.py`).
- Đặt video kiểm thử nguồn trong `media/samples/` (trên giao diện khai báo đường dẫn tương đối, ví dụ `samples/video.mp4`).

## Khởi tạo `.env` và khởi động

```powershell
# Tạo file .env từ .env.example (có thể đặt sẵn mật khẩu admin >= 8 ký tự cho môi trường đánh giá)
python infra/initialize_environment.py --admin-password "<mat-khau-admin-toi-thieu-8-ky-tu>"

# Build và khởi động toàn bộ stack
docker compose --env-file .env up -d --build --wait --wait-timeout 180
docker compose --env-file .env ps
```

Mở trình duyệt tại `http://127.0.0.1:8080` (hoặc theo biến `WEB_PORT` trong `.env`) để đăng nhập.

## Lưu ý vận hành

- Để bảo mật RTSP, khai báo biến `TEN_BIEN=user:password` trong `infra/.env.ai-worker` và chỉ nhập `secret_ref` tương ứng trên giao diện khi thêm camera RTSP.
- AI Worker mặc định xử lý tối đa **8 camera bật đồng thời**; các camera bật vượt suất sẽ chờ tới khi có camera khác được tắt.
- Để dừng dịch vụ mà vẫn giữ dữ liệu volume PostgreSQL, Redis và media:
  ```powershell
  docker compose --env-file .env stop
  ```
