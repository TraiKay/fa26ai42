# Task 6.6c — Quản trị cấu hình

- **RED** — Vitest chưa tìm thấy trang `ConfigAdminPage` trước khi triển khai.
- **GREEN** — 137 test frontend với coverage 100% cho câu lệnh, nhánh, hàm và dòng. Test bao phủ ba phạm vi, kiểm tra dữ liệu và cặp ngưỡng, bỏ một mục ghi đè, giữ mục cũ, lịch sử revision, xung đột và hủy request khi rời trang. Typecheck, build và validator contract đều đạt.
- **Demo** — Trên `Camera thử 6.6a` đang tắt, lưu revision 1 với chống nhiễu 1,25 giây và chờ trước khi kết thúc 2 giây. Revision 2 chỉ sửa chống nhiễu lên 1,75 giây. Sau khi tải lại trang, revision 2 vẫn có đúng hai giá trị và revision 1 hiển thị đã thay thế. Thao tác lưu và tải đi qua FastAPI và PostgreSQL demo.

Chạy từ thư mục gốc dự án:

```powershell
& '.\reuse_project\tools\validate_task_06_4.ps1'
node '.\reuse_project\tools\validate_contracts.mjs'
```

Mở `http://127.0.0.1:5173/admin/config`, chọn phạm vi **Camera**, rồi chọn **Camera thử 6.6a**.

API trả tối đa 500 revision mới nhất. Form chặn lưu nếu chạm giới hạn và chưa xác định được bản đang lưu. Việc đối chiếu revision và checksum diễn ra trước khi gửi POST. Hai phiên vẫn có thể cùng lưu trong khoảng giữa hai yêu cầu vì API hiện chưa hỗ trợ điều kiện ghi theo revision. Chưa kiểm chứng việc AI worker nạp cấu hình từ PostgreSQL.
