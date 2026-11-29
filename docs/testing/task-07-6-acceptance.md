# Task 7.6 — Nghiệm thu local và tái lập

Ngày kiểm chứng 21/11/2026. Task 7 hoàn tất trong phạm vi triển khai local một camera. Chưa phải nghiệm thu production hoặc đánh giá độ chính xác.

## Kết quả đã chạy

| Hạng mục | Kết quả |
| --- | --- |
| Validator Task 6 | Đạt toàn bộ, gồm regression Task 1–5 |
| Backend | 152 test đạt; 1.745 statement và 286 branch đạt coverage 100% |
| Frontend | 150 test đạt; statement/branch/function/line đều 100%; typecheck/build đạt |
| E2E native | 7 test Chrome đạt, không skip |
| AI regression | 86 test đạt; mô-đun live-frame có 12 test riêng và coverage statement/branch 100% |
| Geometry/ROI và model | 27 test nền đạt; model đúng SHA-256; CUDA và smoke 30 frame đạt |
| Validator Task 7 | Đạt trên Windows PowerShell 5.1.26100.9818 |
| Compose nghiệm thu | Tám dịch vụ healthy; migration/bootstrap mã 0; DB ở head 76ad87b294e0 |
| Event và Redis | 19 event ended, 38 transition trong PostgreSQL khớp 38 message Redis; pending bằng 0 |
| Cảnh báo dashboard | 21 delivery sent, gồm 19 event và hai lần gửi thử; mỗi event có đúng một delivery |
| Media | 19 clip đọc được frame; snapshot/clip có thật và nằm trong MEDIA_ROOT; SHA-256 snapshot cấu hình khớp |
| Runtime config | Revision toàn cục đổi debounce từ 1 sang 1,2 rồi 1,3. Mỗi lần tạo session AI mới; giá trị thực tế xuất hiện trong snapshot sự kiện |
| Browser qua Nginx | Đăng nhập, SPA deep route, snapshot thật và lịch sử Đã gửi đạt; không có pageerror |

Coverage toàn package AI được đo riêng ở bước 7.5 là 83,07%. Coverage 100% ở đây áp dụng cho backend, frontend và live-frame với phạm vi đã nêu, không áp dụng toàn bộ AI.

Artifact của lần nghiệm thu cuối nằm tại:

`infra/.runtime/task76-20261121100947547/`

- `services.json` ghi trạng thái Compose trước smoke.
- `smoke.json` ghi camera/session/event test, JWT/JPEG/SSE và hai session sau đổi revision.
- `backend.json` ghi số event, transition, delivery, pending và giá trị debounce thực tế.
- `ai.json` ghi GPU, PyTorch/Ultralytics, model hash và số clip đọc được.
- `browser/events.png` và `browser/alerts.png` là ảnh sau đăng nhập.

Các số đếm thay đổi khi chạy lại vì giữ lịch sử test. Đây là bằng chứng luồng tích hợp, không phải số liệu precision, recall, mAP hoặc false-alarm rate.

## Lỗi phát hiện trong nghiệm thu

Lượt Task 6 đầu tiên có một test backend thất bại vì revision mới đứng sau revision cũ. API đã có khóa phụ ID khi thời gian bằng nhau, nhưng vẫn phụ thuộc thời gian hệ thống làm khóa chính.

Regression tái hiện riêng ba trường hợp thời gian bình thường, bằng nhau và đồng hồ lùi. Trường hợp đồng hồ lùi trả thứ tự revision 1 rồi 2 và thất bại. API hiện sắp theo ID giảm dần để giữ thứ tự tạo revision. Toàn bộ validator Task 6 chạy lại đạt sau sửa. Không đổi schema DB, định dạng event hoặc cấu trúc cấu hình.

Backend image mới được build và áp dụng cho project nghiệm thu. Dependency không đổi. ID mới nằm trong requirement.txt. Bộ smoke giới hạn đích HTTP ở localhost và không ghi token/mật khẩu vào artifact.

## Hai deployment đang được giữ

| Deployment | URL | Môi trường | Dữ liệu |
| --- | --- | --- | --- |
| Task 7.5 cũ | http://127.0.0.1:18080 | infra/.runtime/task75.env | Giữ nguyên lịch sử, gồm bốn message lỗi cũ |
| Task 7.6 nghiệm thu | http://127.0.0.1:18081 | infra/.runtime/task76.env | Volume mới khi khởi tạo; pending 0 sau nghiệm thu |

Mỗi môi trường có mật khẩu admin riêng ở BOOTSTRAP_ADMIN_PASSWORD. Tên đăng nhập ở BOOTSTRAP_ADMIN_USERNAME. Không sao chép giá trị vào source, báo cáo hoặc log.

Project nghiệm thu có một camera Docker smoke camera, ROI intrusion và kênh Docker smoke dashboard. Hai revision test để lại giá trị debounce 1,3 giây trong DB của project này. File cấu hình mặc định không bị sửa.

## Chạy lại bộ đã dựng

Từ đúng reuse_project:

```powershell
Set-Location 'D:/thinh/backup_code_bussiness/traffic-violation-detector/reuse_project'
docker compose --env-file infra/.runtime/task76.env -p fa26ai42-task76-test up -d --no-build --wait --wait-timeout 180
& './tools/validate_task_07.ps1'
```

Script tự xác định đường dẫn từ vị trí file, kiểm tra health và migration, chạy contract, video, config reload, audit read-only và Chrome. Mỗi lần tạo thư mục artifact mới, không xóa dữ liệu cũ. Chỉ dùng với project test riêng và kênh dashboard; không chạy script tạo dữ liệu này trên production.

Task 6 dùng PostgreSQL/Redis native test ở cổng 55432/56379. Khai báo TEST_DATABASE_URL và TEST_REDIS_URL theo [hướng dẫn Task 6](task-06-7-e2e.md), rồi chạy `./tools/validate_task_06.ps1`. Validator này downgrade/upgrade riêng database fa26ai42_migration_test và dùng Redis DB 12, không dùng DB deployment.

## Dựng lại project nghiệm thu từ image đã có

Từ reuse_project, khi task76.env chưa có:

```powershell
& './backend/.venv/Scripts/python.exe' './infra/initialize_environment.py' --output './infra/.runtime/task76.env' --web-port 18081
docker compose --env-file infra/.runtime/task76.env -p fa26ai42-task76-test up -d --no-build --wait --wait-timeout 180
& './tools/validate_task_07.ps1'
```

Script khởi tạo từ chối ghi đè file môi trường. Nếu đã có file, dùng lại file đó. Máy chưa có custom image cần build theo [hướng dẫn Docker](../../infra/README.md) và đủ chỗ cho CUDA.

Để dừng project này và giữ dữ liệu:

```powershell
docker compose --env-file infra/.runtime/task76.env -p fa26ai42-task76-test stop
```

## Giới hạn còn lại

- Fresh volume và bootstrap đã kiểm chứng từ image có sẵn. Chưa lặp lại full clean build của bản cuối trên máy sạch sau sự cố dung lượng.
- Camera RTSP thật, Telegram/Gmail thật, TLS và backup/restore chưa nghiệm thu.
- Chỉ chạy một camera đang bật trong mỗi deployment; MP4 chạy một lượt. Thay đổi cấu hình tạo phiên mới và phát lại MP4. Nếu phát lại bằng nút bật/tắt camera, chờ ít nhất 6 giây giữa hai thao tác với chu kỳ exporter mặc định.
- Bốn message lỗi cũ của Task 7.5 được giữ nguyên, không xóa/ACK giả/chỉnh lịch sử.
- Đánh giá AI/System/User theo đề bài và tài liệu bàn giao tổng thuộc Task 8; chưa bắt đầu Task 8.
