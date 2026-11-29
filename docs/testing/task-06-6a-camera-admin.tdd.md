# Task 6.6a — Quản trị camera

- **RED** — Test trang quản trị báo thiếu `CameraAdminPage` trước khi triển khai.
- **GREEN** — Test bao phủ danh sách, thêm và sửa camera, bỏ tham chiếu bí mật, kiểm tra nguồn video, xác nhận gỡ, lỗi API và hủy request khi rời trang. Frontend đạt 89 test, coverage 100% cho câu lệnh, nhánh, hàm và dòng. Typecheck, build và validator contract đều đạt.
- **Demo** — Đăng nhập bằng tài khoản quản trị, tạo camera tắt, đổi tên thành `Camera thử 6.6a` và tải lại danh sách. Tên và trạng thái vẫn đúng sau khi tải lại. Form sửa để trống nguồn và tham chiếu bí mật. Đã mở xác nhận gỡ rồi hủy để giữ bản ghi demo cho người dùng kiểm tra. Test tự động xác minh luồng xác nhận và phản hồi DELETE 204.

Chạy từ thư mục gốc dự án:

```powershell
& '.\reuse_project\tools\validate_task_06_4.ps1'
node '.\reuse_project\tools\validate_contracts.mjs'
```

Với demo đang chạy, mở `http://127.0.0.1:5173/admin/cameras`. Kiểm tra đã thực hiện với FastAPI và PostgreSQL demo. Camera thử dùng đường dẫn mẫu và để ở trạng thái tắt. Phạm vi bước này là cấu hình camera qua API. Chưa xác minh AI worker áp dụng thay đổi nguồn hoặc trạng thái khi đang chạy.
