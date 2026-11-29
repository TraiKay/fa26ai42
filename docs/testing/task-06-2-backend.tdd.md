# Bằng chứng TDD Task 6.2 - Backend dashboard

## Phạm vi

- Trạng thái xử lý event độc lập với lifecycle AI và audit append-only.
- Redis notification stream cùng authenticated SSE.
- Latest live-frame metadata/image với kiểm tra camera, sequence và media path.
- Alembic migration DB contract `1.1.0` có upgrade/downgrade.

## RED

Viết trước 5 integration test trong `backend/tests/integration/test_dashboard_api.py`, sau đó chạy:

```powershell
Set-Location '.\reuse_project\backend'
$env:TEST_DATABASE_URL = '<PostgreSQL test URL>'
$env:TEST_REDIS_URL = '<Redis test URL>'
& '.\.venv\Scripts\python.exe' -m pytest -q tests/integration/test_dashboard_api.py
```

Kết quả RED ban đầu: `5 failed`. Nguyên nhân đúng kỳ vọng: handling/live endpoints chưa tồn tại, `/events/stream` bị dynamic UUID route bắt và Settings chưa có `media_root`.

## GREEN và kiểm thử biên

Sau khi triển khai, 5 test contract đầu tiên chuyển GREEN. Các test bổ sung phủ:

- transition hợp lệ, terminal transition, idempotent retry, audit và publisher failure;
- SSE authentication, cursor, heartbeat, event bị thiếu và lỗi broker không rò chi tiết;
- Redis sync/async adapters với bytes/string, invalid payload và lỗi vận chuyển;
- live metadata sai schema/camera, stale sequence, file thiếu, extension/path traversal/resolved escape;
- toàn bộ nhánh validation class mapping, bbox, foot point và source dimensions.

Lệnh xác nhận đầy đủ:

```powershell
Set-Location '.\reuse_project'
$env:TEST_DATABASE_URL = '<PostgreSQL test URL>'
$env:TEST_REDIS_URL = '<Redis test URL>'
& '.\tools\validate_task_05.ps1'
```

Kết quả ngày 2026-10-29:

- `76 passed`.
- `1390` statements, `0` miss.
- `212` branches, `0` partial/miss.
- Coverage tổng: `100.00%`.
- Alembic `downgrade base`, `upgrade head`, `check`: đạt; `No new upgrade operations detected`.
- OpenAPI export và PostgreSQL/Redis readiness: đạt.

## Quyết định an toàn đã kiểm chứng

- Cả `admin` và `user` đã xác thực được xử lý event; endpoint quản trị cũ giữ nguyên RBAC.
- JWT không xuất hiện trong SSE query string.
- Redis dashboard stream chỉ chứa `event_id`; dữ liệu trả cho client được đọc lại từ PostgreSQL.
- Redis live metadata không chứa binary; JPEG chỉ được resolve dưới `MEDIA_ROOT`.
- Lỗi public không trả Redis exception hoặc filesystem path nội bộ.
