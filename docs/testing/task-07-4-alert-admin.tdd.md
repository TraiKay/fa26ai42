# Task 7.4 — Quản trị kênh và gửi thử

- **RED** — Backend trả `404` vì endpoint gửi thử chưa có. Vitest chưa tìm thấy trang quản trị kênh.
- **GREEN** — 148 test backend và 150 test frontend đều đạt coverage 100%. Backend xác minh RBAC, kênh tắt, tham chiếu secret theo loại kênh, hai lần gửi thử độc lập, phân trang và ẩn mã lỗi cũ chưa chuẩn hóa. Worker dùng JPEG tổng hợp cho kênh ngoài.
- **Playwright** — 7 test đạt, không bỏ qua. FastAPI và PostgreSQL test xác nhận bảo vệ bị chặn, admin tạo kênh dashboard, đưa yêu cầu vào hàng đợi rồi thấy `Đã gửi` sau khi worker với bộ gửi giả xử lý. Tải lại toàn trang vẫn thấy lịch sử.
- **Hợp đồng** — Dashboard API 1.2.0 bổ sung hai endpoint quản trị. Validator contract đạt. Schema DB và dữ liệu sự kiện tiếp tục dùng các phiên bản hiện có.

Sau khi khai báo hai URL test như [hướng dẫn Task 6](task-06-7-e2e.md), chạy từ thư mục gốc:

```powershell
& '.\reuse_project\tools\validate_task_05.ps1'
& '.\reuse_project\tools\validate_task_06_4.ps1'
node '.\reuse_project\tools\validate_contracts.mjs'
Push-Location '.\reuse_project\frontend'
try { npm run test:e2e } finally { Pop-Location }
```

Khi API và frontend local đã khởi động với bản mới, đăng nhập admin và mở `/admin/alerts`. Có thể chọn kênh dashboard để kiểm tra hàng đợi và lịch sử. Bước này dùng môi trường test tách riêng và chưa gửi tin tới Telegram/Gmail thật.
