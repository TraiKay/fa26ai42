# Task 7.2 — Hàng đợi cảnh báo và thử lại

- **RED** — Test trên PostgreSQL ghi event `start` thành công nhưng không tìm thấy hai delivery mong đợi.
- **GREEN** — Test xác nhận rollback cùng lúc event và delivery, chỉ tạo delivery cho kênh đang bật, replay và `end` không thêm delivery. PostgreSQL bỏ qua hàng đang khóa và cho nhận lại khi hết hạn. Kết quả từ lần gửi cũ không ghi đè lần nhận mới.
- **Migration** — Revision `76ad87b294e0` cho phép nhiều delivery gửi thử trong cùng kênh mà không cần event. Test thực hiện downgrade khi có bản ghi gửi thử và xác nhận migration từ chối, dữ liệu vẫn còn. Downgrade, upgrade và kiểm tra schema đều đạt trên DB test.
- **Kết quả** — 96 test backend, coverage câu lệnh và nhánh 100%. Validator hợp đồng xác minh cấu hình cảnh báo, Security Event JSON và Live Frame.

Sau khi cấu hình `TEST_DATABASE_URL` và `TEST_REDIS_URL` dành riêng cho kiểm thử, chạy từ thư mục gốc:

```powershell
& '.\reuse_project\tools\validate_task_05.ps1'
node '.\reuse_project\tools\validate_contracts.mjs'
```

Mặc định timeout gửi là 10 giây, thời hạn giữ việc 30 giây, tối đa 4 lần thử với khoảng chờ 5, 30 và 120 giây. Worker thử lại theo lịch sau lỗi tạm thời và ghi mã lỗi cố định, không ghi nguyên văn lỗi của bộ gửi.

Các test dùng bộ gửi giả. Transport thật và việc thực thi giới hạn gửi theo kênh thuộc 7.3. Nếu nhà cung cấp đã nhận nhưng worker chưa kịp lưu `sent`, lần thử tiếp theo có thể tạo bản sao ở nhà cung cấp.
