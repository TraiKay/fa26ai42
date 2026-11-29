# Task 6.7 — Kiểm thử trình duyệt và regression

## Chạy lại trên Windows

Cần Node/npm, Google Chrome và hai môi trường Python `.venv` của backend và AI worker. Dùng `npm ci` trong frontend nếu chưa có dependency theo lockfile. PostgreSQL và Redis phải chạy trên localhost. Tạo database riêng `fa26ai42_migration_test` nếu chưa có. Validator kiểm thử Alembic downgrade/upgrade trên database này. Dành Redis DB 12 cho lần chạy.

Với các container demo đã có trên máy hiện tại, đoạn lệnh dưới đây đọc mật khẩu từ container vào biến phiên PowerShell. PostgreSQL dùng database test riêng.

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector'
docker start fa26ai42-task65a-postgres fa26ai42-task65a-redis
$task67DbPassword = docker exec fa26ai42-task65a-postgres sh -c 'printf %s "$POSTGRES_PASSWORD"'
if ($LASTEXITCODE -ne 0 -or -not $task67DbPassword) { throw 'Không đọc được credential test.' }
$env:TEST_DATABASE_URL = 'postgresql+psycopg://fa26ai42_test:' + [Uri]::EscapeDataString($task67DbPassword) + '@127.0.0.1:55432/fa26ai42_migration_test'
$env:TEST_REDIS_URL = 'redis://127.0.0.1:56379/12'
& '.\reuse_project\tools\validate_task_06.ps1'
```

Để chỉ chạy E2E sau khi khai báo hai biến trên:

```powershell
Set-Location '.\reuse_project\frontend'
npm run build
npm run test:e2e
```

## Phạm vi kiểm thử

1. Sai mật khẩu, đăng nhập bằng bàn phím, khôi phục phiên sau tải lại và đăng xuất.
2. Bảo vệ bị chặn trên UI và API. Quản trị viên mở được trang cấu hình.
3. Tải ảnh bằng chứng và chuyển trạng thái sự kiện qua hai bước có ghi chú.
4. Ngắt SSE từ trình duyệt, xác minh yêu cầu nối lại gửi cursor cũ và danh sách tải bù qua REST.
5. Mở JPEG thật từ FastAPI, vẽ ROI trên ảnh, lưu và mở lại đúng các đỉnh.
6. Kiểm tra landmark, nhãn điều khiển và chiều rộng trang tại viewport 375 px. Đây là các kiểm tra tiếp cận cụ thể trên Chrome, chưa phải đánh giá toàn bộ WCAG.

Playwright khởi tạo schema PostgreSQL riêng `browser_<run_id>` và key Redis riêng có TTL. Schema và media test được giữ để đối chiếu. Test dùng JPEG tổng hợp 16 × 9 và event fixture theo contract. Backend phục vụ HTTP, JWT, Redis và PostgreSQL thật. Cơ chế ngắt SSE chỉ ngắt request ở browser. Ảnh khi test thất bại nằm trong `frontend/.runtime/e2e/<run_id>`.

## Kết quả đã kiểm chứng

| Bộ kiểm tra | Kết quả |
| --- | --- |
| Playwright trên Chrome Windows | 6 đạt, 0 bỏ qua |
| Frontend | 137 đạt, coverage 100% cho câu lệnh, nhánh, hàm và dòng |
| Backend | 82 đạt, coverage câu lệnh và nhánh 100%. Alembic downgrade, upgrade và kiểm tra schema đạt |
| AI worker | 76 đạt. Mô-đun live-frame đạt thêm 12 test với coverage câu lệnh và nhánh 100%, Redis JSON và JPEG đạt |
| Task 1–5 | Đạt. Task 2 chạy 27 test geometry/ROI. Task 3 chạy YOLOv10n với CUDA 12.8 trên 30 khung hình. Task 4 tạo JPEG, clip MP4 và JSON start/end hợp lệ |

Validator Task 2 dùng `.venv` của AI worker thay cho thư mục pytest tạm đã mất. Validator giới hạn Vitest ở 2 worker và FFmpeg ở 1 luồng trong các lượt regression AI để chạy ổn định trên máy Windows hiện tại.

Các script PowerShell trong chuỗi validator có thông báo tiếng Việt được lưu ở UTF-8 có BOM để Windows PowerShell 5.1 đọc đúng. Nếu sửa các script này, giữ nguyên encoding khi lưu.

Phạm vi bộ Task 6 kiểm chứng dashboard, dữ liệu và luồng cập nhật. Task 7.6 đã kiểm chứng riêng camera/ROI từ DB tới AI worker và đổi global override khi video đang chạy trong Compose. Xem [báo cáo nghiệm thu Task 7.6](task-07-6-acceptance.md).
