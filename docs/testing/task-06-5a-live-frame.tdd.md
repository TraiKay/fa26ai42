# Kiểm thử bước 6.5a — Xem ảnh camera mới nhất

Theo kế hoạch `docs-ai/viec/task-06-react-dashboard-roi.md`, nhân viên bảo vệ hoặc admin mở mục **Giám sát trực tiếp**, chọn camera và bấm **Làm mới ảnh**.

## RED → GREEN

- `npm test -- src/pages/LivePage.test.tsx` ban đầu thất bại vì chưa có module `LivePage`.
- Cùng lệnh sau triển khai đạt 5 test. Các test kiểm tra Bearer JWT, JPEG đúng sequence, HTTP 204, thử lại sau HTTP 404, danh sách trống và đổi camera khi ảnh cũ đang tải.
- Bốn test bổ sung kiểm tra kết quả hoặc lỗi trả về muộn sau khi rời trang hoặc đổi camera.
- Validator frontend hiện có đạt 34 test. Coverage 100% gồm 192 statements, 84 branches, 57 functions và 180 lines. Typecheck và Vite production build đều đạt.

## Chạy lại

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector'
& '.\reuse_project\tools\validate_task_06_4.ps1'
```

Validator giữ tên từ bước 6.4 và chạy toàn bộ test frontend hiện tại.

## Kiểm tra thao tác

Chạy FastAPI và Vite preview theo `frontend/README.md`. Đăng nhập, mở **Giám sát trực tiếp**, chọn camera rồi bấm **Làm mới ảnh**. Camera có metadata và JPEG đã được AI worker publish sẽ hiện ảnh. Camera trả HTTP 204 sẽ hiện thông báo chưa có khung hình.

Ngày 2026-11-07, demo localhost dùng FastAPI, Vite preview và hai container riêng. Backend áp dụng migration đến `f4d2e6a1b903` trong DB demo. AI worker publish một ảnh tổng hợp cho **Camera demo**. API ảnh qua proxy trả `200 image/jpeg` với Bearer token và đúng sequence. Công cụ trình duyệt lỗi khi khởi tạo, nên phần hiển thị và thao tác trên trình duyệt thật còn chờ xác nhận.
