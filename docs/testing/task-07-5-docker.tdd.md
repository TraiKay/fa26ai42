# Task 7.5 — Docker, Nginx và entry point AI

Kiểm chứng ngày 21/11/2026. Phạm vi là deployment local một camera với model đã cấp, không phải nghiệm thu production.

## Kết quả

| Kiểm tra | Kết quả |
| --- | --- |
| Backend trên PostgreSQL/Redis thật | 150 test đạt, statement và branch coverage 100% qua validator Task 5 |
| AI worker native | 86 test đạt, coverage toàn `app` 83,07%; không loại module khỏi phép đo |
| Contracts | Toàn bộ validator Task 1 đạt; không đổi hợp đồng DB/event/config |
| Docker build | Backend và frontend build đạt; AI build sạch ban đầu đạt, bản mã cuối dùng refresh từ image dependency local |
| Compose | Tám dịch vụ healthy; migration/bootstrap thoát mã 0 |
| GPU trong Linux container | PyTorch 2.7.1+cu128, Ultralytics 8.4.189, CUDA True, RTX 5060 Laptop GPU; phép cộng tensor CUDA đạt |
| Smoke qua Nginx | JWT, test-send dashboard, cấu hình camera/ROI, phiên video mới, JPEG, event mới, snapshot, dashboard delivery và SSE heartbeat đạt |
| Trình duyệt Chrome headless | Đăng nhập, deep routes, đọc snapshot thật và lịch sử Đã gửi đạt; không có pageerror |
| Bằng chứng video | Sáu event trong phiên mới sau sửa bbox đều ended và có clip; 18 clip đã tạo đọc được frame bằng OpenCV |
| Backend được tạo lại | Health đạt và proxy Nginx trả 401 đúng cho request thiếu token, thay vì 502 |

Toàn bộ phiên bản Python và package OS được đọc trực tiếp từ các container đang chạy rồi ghi vào `requirement.txt`. Ảnh giao diện nằm tại `infra/.runtime/task75-browser/events.png` và `alerts.png`. Thông tin đăng nhập ở file môi trường ignored, không sao chép vào tài liệu.

## Lỗi được tái hiện và sửa

1. Runtime backend trong wheel tra cấu hình theo đường dẫn package sai. Image dùng source đã copy qua `PYTHONPATH`.
2. Nginx read-only không tạo được temp directory. Chuyển các thư mục temp sang tmpfs `/tmp`.
3. Consumer timeout trước khi lệnh đọc Redis stream kết thúc. Timeout socket được nâng qua thời gian block.
4. Sau khi backend đổi container, Nginx giữ IP cũ và request đăng nhập trả 502 trong khi kết nối nội bộ trực tiếp trả healthy. Upstream dùng Docker DNS resolver và resolve động; smoke sau sửa và proxy sau recreate đạt.
5. ByteTrack có thể dự đoán bbox âm ở mép ảnh. Kiểm tra message pending xác nhận schema từ chối `object.bbox.x1 < 0`. Ba regression case thất bại trước bản sửa. Pipeline hiện clip bbox vào kích thước frame trước track state/ROI, bỏ bbox không còn diện tích trong ảnh. Ba case và toàn bộ AI regression đạt.

Hai regression bổ sung chạy entry point session với nguồn và detector giả, nhưng dùng event engine, live publisher và evidence writer thật. Chúng kiểm tra kết thúc MP4 có start/end, snapshot và clip đọc được, snapshot cấu hình đúng SHA-256, cùng việc đóng nguồn khi cấu hình đổi. Inference thật được kiểm tra riêng trong Compose.

## Lệnh tái kiểm tra

Từ đúng `reuse_project`:

```powershell
Set-Location 'D:/thinh/backup_code_bussiness/traffic-violation-detector/reuse_project'
docker compose --env-file infra/.runtime/task75.env -p fa26ai42-task75-test ps --all
& './backend/.venv/Scripts/python.exe' './infra/validate_compose.py' --env-file './infra/.runtime/task75.env'
node './infra/validate_browser.mjs'
node './tools/validate_contracts.mjs'
Push-Location './ai-worker'
try {
    & './.venv/Scripts/python.exe' -m pytest -q -p no:cacheprovider --cov=app --cov-fail-under=80 --basetemp ('.runtime/task75-' + (Get-Date -Format 'yyyyMMddHHmmssfff'))
} finally {
    Pop-Location
}
```

Smoke test tạo bản ghi và phát lại video mẫu, chỉ chạy với project test riêng. Validator backend dùng `tools/validate_task_05.ps1` với `TEST_DATABASE_URL` và `TEST_REDIS_URL` của môi trường test theo hướng dẫn Task 5. Không chạy migration round-trip trên database deployment.

## Giới hạn và dữ liệu cũ được giữ

- Bốn message có bbox âm từ lần chạy trước bản sửa vẫn pending trong Redis test. Có bốn event cũ còn active vì transition cuối bị từ chối. Giữ nguyên message và lịch sử; không xóa hoặc ACK giả. Sau bản sửa số pending vẫn là bốn, phiên mới kết thúc đầy đủ.
- Ổ chứa Docker từng hết dung lượng trong lần rebuild. Bản cuối dùng `infra/refresh-ai.Dockerfile` từ image dependency được ghi ID trong inventory. Dockerfile so sánh hai file dependency nguyên byte trước khi dùng lại. Chưa lặp lại clean install của bản cuối trên máy sạch.
- Chưa chạy camera RTSP thật trong Compose. Test source/reconnect hiện có vẫn thuộc regression AI.
- Chỉ một camera đang bật; MP4 chạy một lượt, tắt rồi bật để phát lại.
- Chưa gửi Telegram/Gmail thật, chưa cấu hình TLS hoặc kiểm thử backup/restore.
- Chưa chạy nghiệm thu tổng bước 7.6. Coverage toàn AI 83,07% không phải coverage backend 100%; các phép đo có phạm vi khác nhau.

Workspace hiện không có Git repository, nên không có commit checkpoint. Bằng chứng RED/GREEN được ghi ở đây và trong output kiểm thử.
