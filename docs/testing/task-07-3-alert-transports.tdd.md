# Task 7.3 — Kênh cảnh báo và giới hạn gửi

- **RED** — Test transport chưa thể thu thập do thiếu giao diện `SendDelay` và bộ gửi.
- **GREEN** — Test giả lập HTTPS/SMTP kiểm tra multipart JPEG, tin chữ, đính kèm MIME, lỗi mạng, lỗi 4xx/5xx và `retry_after`. Kiểm tra ảnh bao gồm đường dẫn vượt thư mục, ảnh thiếu, lỗi đọc, chữ ký JPEG và giới hạn đọc 5 MiB.
- **Tích hợp** — PostgreSQL và Redis thật xác minh worker lấy dữ liệu từ transition `start` kể cả khi event đã `end`. Hai Redis client dùng cùng quota. Khi quota nội bộ hết, lịch gửi đổi mà số lần thử giữ nguyên. Giá trị trong `secret_ref` chỉ có thể trỏ đến biến đã định cho đúng nhà cung cấp.
- **Dashboard** — Delivery xác nhận event đã có trong backend và tiếp tục dùng luồng REST/SSE hiện có. Giới hạn gửi áp dụng cho delivery, luồng sự kiện dashboard vẫn nhận cập nhật đầy đủ.
- **Kết quả** — 143 test backend đạt, coverage câu lệnh và nhánh 100%. Alembic downgrade, upgrade, schema check và validator hợp đồng đều đạt.

Sau khi khai báo `TEST_DATABASE_URL` và `TEST_REDIS_URL` dành riêng cho kiểm thử, chạy:

```powershell
& '.\reuse_project\tools\validate_task_05.ps1'
node '.\reuse_project\tools\validate_contracts.mjs'
```

Các test dùng kết nối Telegram/Gmail giả. Chưa xác minh nhà cung cấp nhận tin thật. Khi provider đã nhận mà worker chưa lưu kết quả, lần thử tiếp có thể tạo bản sao.
