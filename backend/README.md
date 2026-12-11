# Backend FA26AI42

FastAPI quản lý tài khoản, camera, ROI, event, runtime config và kênh cảnh báo. PostgreSQL là nguồn dữ liệu chính; Redis Streams vận chuyển event JSON từ AI worker. Phân quyền `admin`/`user` luôn được kiểm tra ở backend.

## Thành phần

- Schema PostgreSQL v1.7 theo `../docs/contracts/db-schema-v1.md`.
- Alembic revisions gộp schema đầu, event handling, delivery gửi thử, nhóm cảnh báo, xóa mềm nhóm, behavior occurrences, cảnh báo độc lập và detection policy.
- JWT HS256 có issuer/audience/expiry cố định từ settings; mật khẩu dùng Argon2.
- API quản trị: users, cameras, ROIs, config revisions và alert channels.
- API chung: login, current user, camera read, event/timeline read, event handling/audit, SSE và latest live frame.
- Redis Streams consumer lưu event current state và append transition theo idempotency key của contract.
- Redis dashboard stream chỉ mang `event_id`; SSE luôn đọc lại EventResponse hiện tại từ PostgreSQL.
- Live-frame metadata là JSON trong Redis; JPEG vẫn nằm dưới `MEDIA_ROOT` và chỉ được đọc qua relative path an toàn.
- OpenAPI đã xuất tại `docs/openapi-v1.json`.
- `scripts/export_worker_config.py` xuất camera, ROI và override đang lưu sang key Redis nội bộ có TTL để AI worker đọc cấu hình triển khai.

## Cài môi trường

Các lệnh dưới đây chạy khi PowerShell đang ở đúng thư mục `reuse_project/backend`:

```powershell
Copy-Item '..\.env.example' '.\.env'
uv sync --group dev
```

Điền `DATABASE_*`, `REDIS_*`, `JWT_SECRET` tối thiểu 32 ký tự và các giá trị bootstrap trong `.env`. Không đưa `.env` vào source control.

## Migration

```powershell
uv run alembic -c alembic.ini upgrade head
uv run alembic -c alembic.ini check
```

Kiểm tra rollback trên database test, không chạy tùy tiện trên production:

```powershell
uv run alembic -c alembic.ini downgrade base
uv run alembic -c alembic.ini upgrade head
```

## Tạo admin đầu tiên

Password chỉ đọc từ `BOOTSTRAP_ADMIN_PASSWORD`, không truyền trên command line và không ghi log:

```powershell
uv run python .\scripts\bootstrap_admin.py
```

Script idempotent: nếu admin active cùng username đã tồn tại thì không đổi password.

## Chạy API và Redis consumer

Mở hai terminal trong `reuse_project/backend`:

```powershell
uv run uvicorn fa26ai42_backend.asgi:app --host 0.0.0.0 --port 8000
```

```powershell
uv run python .\scripts\run_event_consumer.py
```

Swagger UI: `http://localhost:8000/api/v1/docs`.

AI worker publish JSON UTF-8 vào stream `REDIS_EVENT_STREAM`, field `payload`. Consumer group chỉ ACK sau khi validation và transaction PostgreSQL thành công. Message sai được giữ pending để kiểm tra/xử lý lại.

Consumer phát ID event đã lưu sang `REDIS_DASHBOARD_EVENT_STREAM`. Dashboard gọi SSE bằng Bearer JWT tại `/api/v1/events/stream`; không đặt token trong query string. Live frame dùng key `${REDIS_LIVE_FRAME_PREFIX}:{camera_id}` và contract `../docs/contracts/live-frame-schema-v1.json`.

Backend tạo delivery `pending` cho từng kênh đang bật cùng giao dịch với event `start` mới. Worker nhận delivery, gọi bộ gửi bên ngoài giao dịch và lưu kết quả hoặc lịch thử lại theo `config/alerts.yaml`. Dashboard tiếp tục nhận sự kiện qua SSE/REST hiện có.

Khi triển khai và đã cấu hình người nhận được duyệt, chạy worker từ thư mục backend:

```powershell
uv run python .\scripts\run_alert_worker.py
```

Telegram đọc `TELEGRAM_BOT_TOKEN` và `TELEGRAM_CHAT_ID`. Gmail đọc `GMAIL_SMTP_USER`, `GMAIL_SMTP_APP_PASSWORD` và `GMAIL_SMTP_RECIPIENT`. Chỉ định `MEDIA_ROOT` trùng với nơi AI worker ghi bằng chứng. Đặt các giá trị thật trong `.env` của môi trường chạy. Telegram dùng HTTPS và Gmail dùng SMTP qua TLS trên cổng 465.

Giới hạn gửi dùng cửa sổ Redis theo từng kênh. Nếu hết quota nội bộ, delivery chờ hết cửa sổ và giữ nguyên số lần đã gửi. Nếu Telegram trả `retry_after` hợp lệ, worker chờ theo thời gian nhà cung cấp yêu cầu và tính lần gọi vào số lần thử. JPEG thiếu hoặc không đọc được sẽ chuyển sang tin chữ.

API admin có `POST /api/v1/alert-channels/{public_id}/test-send` để đưa mẫu vào hàng đợi và `GET /api/v1/alert-channels/{public_id}/deliveries` để xem kết quả. Gửi thử tạo delivery không gắn sự kiện. Với kênh cũ lưu tham chiếu sai loại, admin có thể dùng PATCH đặt `secret_ref: null` để quay về biến môi trường mặc định của nhà cung cấp.

## Kiểm thử backend

Khởi động PostgreSQL và Redis test, sau đó khai báo hai URL chỉ dành cho test:

```powershell
$env:TEST_DATABASE_URL = 'postgresql+psycopg://fa26ai42_test:fa26ai42_test_password@127.0.0.1:55432/fa26ai42_migration_test'
$env:TEST_REDIS_URL = 'redis://127.0.0.1:56379/0'
uv run pytest
```

## Biên an toàn

- Camera credential, SMTP password và token không được lưu trong DB; chỉ lưu `secret_ref`.
- `source_uri` từ chối credential nhúng trong URL.
- Event media path phải là đường dẫn tương đối, không nhận path tuyệt đối hoặc `..`.
- Live-frame image chỉ nhận `.jpg`/`.jpeg`, phải nằm trong `MEDIA_ROOT`, và response dùng `Cache-Control: no-store`.
- Ảnh bằng chứng tại `GET /api/v1/events/{event_id}/snapshot` dùng cùng kiểm tra đường dẫn JPEG, yêu cầu Bearer JWT và trả `Cache-Control: private, no-store`.
- Event SSE và live-frame đều bắt buộc Bearer JWT; ID Redis hoặc filesystem path nội bộ không bị trả trong lỗi.
- Config override chỉ nhận các root đã whitelist và từ chối key có dấu hiệu chứa secret.
- API không trả `password_hash`, camera `source_uri` hay giá trị bí mật.
