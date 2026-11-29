# Kiểm thử bước 4 · VI/EN cho Sự kiện và bằng chứng

Bản build thử nằm trong `frontend/.runtime/ui-en-vi-step4-dist`. [Kế hoạch đã duyệt](../../docs-ai/viec/task-ui-en-vi-20261128.md)

## Các mục nghiệm thu

- [x] Dịch bộ lọc camera và loại sự kiện, bốn chip, kết nối SSE, bộ đếm, danh sách nhóm, tab chi tiết, trạng thái AI/xử lý và lịch sử gửi thông báo. Mã lọc, dữ liệu và thời điểm gốc dùng giá trị API hiện có.
- [x] Đổi VI/EN giữ camera, loại sự kiện, chip, nhóm, lần đang chọn, tab và bản nháp. Lớp đối tượng đổi ngôn ngữ, tracking ID và tên camera/ROI giữ theo dữ liệu gốc. Thông tin kỹ thuật và trạng thái sao chép dùng ngôn ngữ đã chọn.
- [x] Ảnh toàn khung, bbox, ảnh cắt và clip có mô tả theo VI/EN. Đổi ngôn ngữ giữ Blob URL của ảnh/clip đã tải và vị trí tua. Mô phỏng mất kết nối clip, đổi ngôn ngữ trên thông báo lỗi rồi thử tải lại.
- [x] Hộp xử lý nhóm dịch trạng thái và hướng dẫn phím tắt. Hủy hộp thoại giữ bản nháp. Kiểm thử thao tác từ bàn phím và yêu cầu PATCH mang UUID, revision, số lần và ghi chú gốc.
- [x] Admin có thể mở, hủy và xác nhận xóa mềm nhóm đã xử lý trong DB thử nghiệm. Kiểm thử quyền của bảo vệ, giữ tiêu điểm, dùng đúng `If-Match`, giữ lịch sử, và đọc lại nhóm sau khi mất phản hồi DELETE.

Ca RED trước thay đổi đạt 16/17. Ca mới thất bại vì tiêu đề vẫn bằng tiếng Việt sau khi chọn EN. Bộ ca tập trung sau triển khai đạt 97/97 trước khi bổ sung ca thông tin phiên còn thiếu và trạng thái sao chép.

## Kết quả

| Kiểm tra | Kết quả |
|---|---|
| Vitest | 335/335 ca đạt trong 32 tệp. Coverage 100% cho 56 tệp nguồn. Statements 2318/2318, branches 1709/1709, functions 629/629, lines 1773/1773. |
| Build | Typecheck và Vite đạt. SHA256 của index `4a0ce6b142e0b1530bc61e8cc82a594299a6817d17aeb9575816da1b8165aead`. |
| Hợp đồng | Kiểm tra hợp đồng và đối chiếu 15 đoạn mã nguồn trong FE_SPEC đều đạt. |
| Chrome | 27/27 ca đạt trên bản build cuối, gồm SSE, quyền, xóa mềm có đối soát, phân trang 250 nhóm, ảnh/clip, theo dõi Live và Demo. |

[Báo cáo Playwright](../../frontend/.runtime/ui-en-vi-evidence/fdf3ba788e9c4de5bf7d6d86d08c361f/report.json) · [Ảnh chi tiết sự kiện EN](../../frontend/.runtime/e2e/fdf3ba788e9c4de5bf7d6d86d08c361f/event-media.pw.mjs-Events--f5438-ayback-when-switching-VI-EN/events-en-occurrence.png) · [Ảnh xác nhận xóa nhóm EN](../../frontend/.runtime/ui-en-vi-evidence/fdf3ba788e9c4de5bf7d6d86d08c361f/delete/confirmation-en.png)

## Chạy lại

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\frontend'
npm run test:coverage -- --maxWorkers=2
npm run build -- --outDir .runtime/ui-en-vi-step4-dist
node '..\tools\validate_fe_spec.mjs'
node '..\tools\validate_contracts.mjs'
$env:E2E_BROWSER_API_PORT = '18015'
$env:E2E_BROWSER_UI_PORT = '15195'
& '..\tools\validate_task03_alert_ui.ps1' -DistDir '.runtime/ui-en-vi-step4-dist' -BrowserOnly -BrowserArguments @('(event-media|group-delete|grouped-alerts|z-keyboard-groups).pw.mjs')
```

Runner dùng API, schema PostgreSQL và khóa Redis thử nghiệm. Hồi quy toàn frontend dùng cổng API `18000` để chạy được ca policy, đồng thời bỏ tham số `-BrowserArguments`. Các editor trong Cài đặt thuộc bước 5. Bản `18082` vẫn dùng bundle vận hành.
