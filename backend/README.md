## Cảnh báo độc lập API 3 — source 29/11/2026

IA4 source đã có feed/count từng event hoặc occurrence, xóa mềm từng event theo revision, SSE Hành vi, audit/delivery riêng và trạng thái gửi uncertain. 325 test backend đạt; 77 ca IA4 chạy Windows PowerShell 5.1 đạt. [Biên bản IA4](../docs/testing/individual-alerts-ia4-20261129.md). Đang chuẩn bị nâng đồng bộ hai môi trường và dọn lịch sử theo duyệt; không dùng bundle nhóm cũ với mutation đã ngừng. Các mốc bên dưới là lịch sử.

# Backend FA26AI42

## IA3 cấu hình 3.0 — source 29/11/2026

Đã có CAS/effective revision 3, giữ cấu hình Hành vi qua hai form và chặn client cũ ghi scope đã lên 3. Công cụ chuyển có dry-run/checksum/savepoint, không ghi đè nội dung lịch sử. 248 backend test đạt, năm module sửa 100% dòng/nhánh. [Biên bản IA3](../docs/testing/individual-alerts-ia3-20261129.md). Chưa triển khai 60381/18082, API alerts và UI vẫn chờ IA4/IA5. Các trạng thái IA2 ở dưới là mốc trước đó.

## IA2 cảnh báo độc lập — source29/11/2026

Đã thêm migrationf16/DB1.6, event revision/tombstone và delivery uncertain, ngừng attach event mới vào nhóm. API nhóm mới PATCH/DELETE trả410, receipt xử lý cũ replay và GET lịch sử vẫn giữ. 224test đạt, năm module sửa100% dòng/nhánh. Clone60381 giữ mọi cột/hàng gốc qua round-trip. [Hướng dẫn](../docs/testing/individual-alerts-ia2-20261129.md).

Chưa triển khai lên60381/18082. API3feed/count/SSE và worker uncertain cònIA4, cooldown config3 cònIA3, UI cònIA5. Không nâng riêng backend này trên bundle nhóm cũ. Các ghi chúD5 bên dưới là lịch sử triển khai.

D5 đã triển khai DB1.4/API2.3 và nút xóa trên18082 ngày27/11/2026, backend image cd463bf4...; backup mới5372 event/restore độc lập, mọi cột/hàng của12 bảng giữ nguyên sau migration. D4 có236 backend/100%,303 FE/100%,20 Chrome/no retry; source backend không đổi sau D2/D4. [Kết quả và lệnh D5](../docs/testing/group-delete-d5-20261127.md). Preview15187/API18007 vẫn D3; các ghi chú Task1B/2 bên dưới là lịch sử.

## Source mới — xóa mềm nhóm, DB1.4/API2.3

Chủ dự án duyệt ngày26/11/2026. Migration d14e20261126 và DELETE nhóm chỉ admin/If-Match giữ lịch sử/media và ngăn gom vào tombstone; đã kiểm tra D2/D4 và nâng nguồn trong D5. Luôn dùng overlay infra/alerts-release.yaml cùng hai Compose gốc, không quay riêng backend cũ về DB/UI mới hoặc chạy source mới trên DB chưa migrate. [Lệnh test và giới hạn D2](../docs/testing/group-delete-d2-20261126.md) là bằng chứng lịch sử.

FastAPI quản lý tài khoản, camera, ROI, event, runtime config và kênh cảnh báo. PostgreSQL là nguồn dữ liệu chính; Redis Streams vận chuyển event JSON từ AI worker. Phân quyền `admin`/`user` luôn được kiểm tra ở backend.

## Task 1B — nhóm cảnh báo

Schema 1.3.0 và migration mới a13e20261125 bổ sung nhóm/alias, batch operations, evidence và false_alarm. API nhóm/counts/occurrences xử lý nguyên tử với audit, revision và operation_id. Hợp đồng hiện hành tại ../docs/contracts/dashboard-api-v2.md; prefix vẫn /api/v1 theo phương án nâng đồng bộ đã duyệt. Migration cũ được giữ nguyên.

Kiểm tra an toàn bằng ../tools/validate_alert_groups.ps1 -FullValidation; xem ../docs/testing/alerts-task-1b.md. Backfill lịch sử có dry-run trong scripts/backfill_event_groups.py và không tự chạy trên DB ứng dụng. Worker config 2.0.0 và media API mới chờ các task tiếp theo.

## Thành phần

Task 2 đã có GET event full-snapshot/clip/deliveries với CurrentUser, Range clip, descriptor ảnh bất biến và upsert event_evidence trong transaction ingest. Dashboard contract hiện là 2.1.0; DB vẫn 1.3.0, Event JSON vẫn 1.0.0. Xem ../docs/testing/alerts-task-02-media.md. Các API media mới chưa được triển khai lên backend preview.

- Schema PostgreSQL v1.3 theo `../docs/contracts/db-schema-v1.md`.
- Alembic revisions gồm schema đầu `134311a92a89`, event handling `f4d2e6a1b903`, delivery gửi thử `76ad87b294e0` và nhóm cảnh báo `a13e20261125`.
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

Backend tạo delivery `pending` cho từng kênh đang bật cùng giao dịch với event `start` mới. Worker nhận delivery, gọi bộ gửi bên ngoài giao dịch và lưu kết quả hoặc lịch thử lại theo `config/alerts.yaml`. Dashboard tiếp tục nhận sự kiện qua SSE/REST hiện có. Delivery của dashboard ghi nhận sự kiện đã có thể đọc từ backend, còn feed sự kiện vẫn nhận đầy đủ cập nhật.

Khi triển khai và đã cấu hình người nhận được duyệt, chạy worker từ thư mục backend:

```powershell
uv run python .\scripts\run_alert_worker.py
```

Telegram đọc `TELEGRAM_BOT_TOKEN` và `TELEGRAM_CHAT_ID`. Gmail đọc `GMAIL_SMTP_USER`, `GMAIL_SMTP_APP_PASSWORD` và `GMAIL_SMTP_RECIPIENT`. Chỉ định `MEDIA_ROOT` trùng với nơi AI worker ghi bằng chứng. Đặt các giá trị thật trong `.env` của môi trường chạy. Telegram dùng HTTPS và Gmail dùng SMTP qua TLS trên cổng 465. [Telegram Bot API](https://core.telegram.org/bots/api), [Tài liệu Gmail SMTP](https://knowledge.workspace.google.com/admin/gmail/send-email-from-a-printer-scanner-or-app)

Giới hạn gửi dùng cửa sổ Redis theo từng kênh. Nếu hết quota nội bộ, delivery chờ hết cửa sổ và giữ nguyên số lần đã gửi. Nếu Telegram trả `retry_after` hợp lệ, worker chờ theo thời gian nhà cung cấp yêu cầu và tính lần gọi vào số lần thử. JPEG thiếu hoặc không đọc được sẽ chuyển sang tin chữ.

API admin có `POST /api/v1/alert-channels/{public_id}/test-send` để đưa mẫu vào hàng đợi và `GET /api/v1/alert-channels/{public_id}/deliveries` để xem kết quả. Gửi thử tạo delivery không gắn sự kiện. Với kênh cũ lưu tham chiếu sai loại, admin có thể dùng PATCH đặt `secret_ref: null` để quay về biến môi trường mặc định của nhà cung cấp.

Các biến kỹ thuật mới có mặc định an toàn trong `.env.example`: `REDIS_DASHBOARD_EVENT_STREAM`, `REDIS_LIVE_FRAME_PREFIX`, `SSE_BLOCK_MILLISECONDS`, `MEDIA_ROOT`.

## Kiểm thử backend Task 5 và Task 6.2

Khởi động PostgreSQL và Redis test, sau đó khai báo hai URL chỉ dành cho test:

```powershell
$env:TEST_DATABASE_URL = 'postgresql+psycopg://fa26ai42_test:fa26ai42_test_password@127.0.0.1:55432/fa26ai42_migration_test'
$env:TEST_REDIS_URL = 'redis://127.0.0.1:56379/0'
& '..\tools\validate_task_05.ps1'
```

Validator tự tìm `reuse_project` từ vị trí script nên không phụ thuộc thư mục PowerShell hiện tại.
Validator cũng tự chờ PostgreSQL và Redis sẵn sàng tối đa 60 giây; không cần chạy lệnh ngay đúng thời điểm container vừa khởi động.

## Biên an toàn

- Camera credential, SMTP password và token không được lưu trong DB; chỉ lưu `secret_ref`.
- `source_uri` từ chối credential nhúng trong URL.
- Event media path phải là đường dẫn tương đối, không nhận path tuyệt đối hoặc `..`.
- Live-frame image chỉ nhận `.jpg`/`.jpeg`, phải nằm trong `MEDIA_ROOT`, và response dùng `Cache-Control: no-store`.
- Ảnh bằng chứng tại `GET /api/v1/events/{event_id}/snapshot` dùng cùng kiểm tra đường dẫn JPEG, yêu cầu Bearer JWT và trả `Cache-Control: private, no-store`.
- Event SSE và live-frame đều bắt buộc Bearer JWT; ID Redis hoặc filesystem path nội bộ không bị trả trong lỗi.
- Config override chỉ nhận các root đã whitelist và từ chối key có dấu hiệu chứa secret.
- API không trả `password_hash`, camera `source_uri` hay giá trị bí mật.

Task 4 (26/11/2026): source/test đã có effective/CAS config 2.0.0, mức cố định global theo loại mặc định HIGH, cooldown vùng tính từ start giữ qua phiên trong process và form/banner. Những ghi chú chờ Task 4 phía trên là lịch sử. Hướng dẫn: docs/testing/alerts-task-04-policy.md (tính từ reuse_project). Deployment 18082 chưa nâng; không gửi cấu hình mới cho worker cũ chưa nâng đồng bộ.
