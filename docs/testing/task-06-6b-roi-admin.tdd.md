# Task 6.6b — Quản trị vùng giám sát

- **RED** — Vitest chưa tìm thấy trang `RoiAdminPage` trước khi triển khai.
- **GREEN** — Frontend đạt 111 test với coverage 100% cho câu lệnh, nhánh, hàm và dòng. Kiểm tra gồm chọn camera, vẽ trên JPEG hoặc lưới, nhập tọa độ, hoàn tác, bảo toàn polygon pixel, kiểm tra nhóm và thời gian hiện diện, xác nhận gỡ, retry và hủy request khi rời trang. Typecheck, build và validator contract đều đạt.
- **Demo** — Trên `Camera demo`, tạo `Vùng thử 6.6b` với bốn đỉnh (15%, 20%), (75%, 20%), (72%, 70%), (18%, 65%). Vùng theo dõi nhóm Người với ngưỡng hiện diện 30 giây và được lưu ở trạng thái tắt. Sau khi tải lại toàn trang, form sửa hiển thị đúng bốn đỉnh, nhóm, ngưỡng và trạng thái. Đã bấm trên lưới để thêm đỉnh rồi hoàn tác và đối chiếu lại tọa độ. FastAPI và PostgreSQL demo xử lý thao tác lưu và tải.

Chạy từ thư mục gốc dự án:

```powershell
& '.\reuse_project\tools\validate_task_06_4.ps1'
node '.\reuse_project\tools\validate_contracts.mjs'
```

Mở `http://127.0.0.1:5173/admin/rois`, chọn **Camera demo** và mở **Sửa Vùng thử 6.6b**. Camera demo chưa có ảnh tại thời điểm kiểm tra trên trình duyệt nên dùng lưới. Nhánh JPEG có test tự động. Bước này xác minh cấu hình ROI lưu qua API. Chưa xác minh AI worker nạp thay đổi ROI khi đang chạy.
