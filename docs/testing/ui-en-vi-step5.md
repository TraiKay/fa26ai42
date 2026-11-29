# Kiểm thử bước 5 · VI/EN cho Cài đặt

Bản build thử nằm trong `frontend/.runtime/ui-en-vi-step5-dist`. [Kế hoạch bảy bước](../../docs-ai/viec/task-ui-en-vi-20261128.md)

## Các mục nghiệm thu

- [x] **Vùng giám sát.** Dịch danh sách, biểu mẫu, khung hình tham chiếu, vùng vẽ, kiểm tra dữ liệu và xác nhận gỡ. Chrome giữ tên vùng, đa giác ba đỉnh, nhóm `people`, thời gian 12,5 giây và trạng thái tắt khi đổi VI/EN. API test nhận các giá trị gốc trong lần lưu.
- [x] **Cấu hình.** Dịch tên trường, phạm vi, lịch sử revision, mức độ và lỗi. Đổi VI/EN giữ số đang nhập, phần đang mở và mức rủi ro đang chọn. Ô số hiển thị giá trị hiệu lực cụ thể, gồm `0`, và tùy chọn hiển thị `Bật/Tắt`. Lưu bản ghi đè dùng cùng khóa, kiểu dữ liệu và `expected_revision`.
- [x] **Kênh cảnh báo.** Dịch form, xác nhận gửi thử, trạng thái hàng đợi, lịch sử và lỗi. Chrome giữ tên kênh đang nhập và trạng thái chờ khi đổi ngôn ngữ. Ca gửi thử dùng kênh Dashboard trên backend thử nghiệm.
- [x] **Tương thích.** Ba URL quản trị hiện có và tab tương ứng tiếp tục hoạt động. Định danh, tên đã lưu, tọa độ, mã cấu hình và payload tiếp tục dùng dữ liệu gốc.

Ba ca RED trên bản trước sửa lần lượt không tìm thấy nhãn EN của ô vùng, cấu hình và tên kênh. 62 ca cũ đạt. Sau triển khai, 74 ca kiểm thử tập trung đạt trước khi bổ sung ca kiểm tra mục Hành vi có cờ tính năng.

## Chạy lại

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\frontend'
npm run build -- --outDir .runtime/ui-en-vi-step5-dist
$env:E2E_BROWSER_API_PORT = '18016'
$env:E2E_BROWSER_UI_PORT = '15196'
& '..\tools\validate_task03_alert_ui.ps1' -DistDir '.runtime/ui-en-vi-step5-dist' -BrowserOnly -BrowserArguments @('(settings-localization|config-values).pw.mjs')
```

Đặt cổng API về `18000` và bỏ `-BrowserArguments` để chạy toàn bộ Chrome gồm ca policy. Runner dùng API, PostgreSQL và Redis riêng cho test. Bản đang chạy ở `18082` vẫn dùng bundle vận hành.
