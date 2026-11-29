# Kiểm thử bước 3 · VI/EN cho Giám sát trực tiếp

Bản build của [bước 3](../../docs-ai/viec/task-ui-en-vi-20261128.md) nằm trong `frontend/.runtime/ui-en-vi-step3-dist`.

## Các mục nghiệm thu

- [x] Dịch chế độ Full/1/4/8, điều khiển camera, trạng thái tải và chờ suất, thời gian chụp, nhãn trợ năng và âm báo.
- [x] Canvas dịch tên lớp và nhãn trong ROI. Ví dụ `Người · ID 8` chuyển thành `Person · ID 8`. Tên camera và ROI đã lưu tiếp tục dùng dữ liệu gốc. Ảnh đã tải, vệt hiện tại và định danh phiên tiếp tục được dùng khi đổi ngôn ngữ. Thông báo phiên mới xuất hiện khi nhận khung của phiên khác.
- [x] Panel **Hoạt động camera** dịch bộ lọc, nhóm, độ rủi ro, hiện diện, ảnh nhỏ và xác nhận xử lý. Mã lọc, ID nhóm và hành vi xử lý tiếp tục dùng giá trị gốc. Link nhóm mở màn Sự kiện.
- [x] Mốc `2026-11-27T17:00:01Z` hiện là `00:00:01 · 28/11/2026` ở VI và `00:00:01 · 11/28/2026` ở EN trong Chrome theo múi giờ TP.HCM. Định dạng dùng giờ theo trình duyệt, giữ giây và giá trị `datetime`. Bộ lọc Hôm nay tiếp tục dùng cửa sổ nghiệp vụ của API.
- [x] Fixture chín camera báo một nguồn chờ. Từ nhóm 5–8 mở CAM 05, đổi ngôn ngữ và trở lại Full. Mô phỏng mất JPEG và ROI, kiểm tra `aria-live="polite"`, hình học vùng video, giữ ảnh cũ và phục hồi khi có phiên mới. Màn hẹp 375 px vừa chiều ngang.

Ca RED chạy trước thay đổi có 24/25 ca Live đạt. Ca mới không tìm thấy tiêu đề tiếng Anh sau khi chọn EN. Lượt sau đó chạy 47/47 ca Live, canvas, định danh và hoạt động camera đạt.

## Kết quả

| Kiểm tra | Kết quả |
|---|---|
| Vitest | 333/333 ca đạt trong 32 tệp. Coverage 100% cho 55 tệp nguồn. Statements 2316/2316, branches 1690/1690, functions 629/629, lines 1771/1771. |
| Build | Typecheck và Vite build đạt. SHA256 của index `f52f8aa9c5df168dac2f149f5dacb280671ac7b14f65a278eba572b0b5590f9a`. |
| Hợp đồng | Validator hợp đồng và đối chiếu 15 đoạn nguồn trong FE_SPEC đều đạt. |
| Chrome tập trung | 4/4 ca đạt trên cùng bundle, gồm quản lý camera, ID tracking, hình học lưới và đổi VI/EN trên Live. |
| Hồi quy Chrome toàn frontend | 24/26 ca đạt trên bundle có mã Demo Replay hiện tại. Tất cả ca Live, camera và nghiệp vụ ngoài Demo đạt. Hai ca Demo cho admin và bảo vệ vượt chiều cao khi toàn màn hình. |

[Báo cáo Playwright của Live](../../frontend/.runtime/ui-en-vi-evidence/65d3c52f3c964b468bd65e498b383d6f/report.json) · [Báo cáo Playwright toàn frontend](../../frontend/.runtime/ui-en-vi-evidence/c20d0714aa0b47cb9dbf60971c8a7b4c/report.json) · [Ảnh Live EN khi giữ khung cũ và tự thử lại](../../frontend/.runtime/e2e/c20d0714aa0b47cb9dbf60971c8a7b4c/live-localization.pw.mjs-L-ed94c-mera-frame-and-alert-filter/live-en-retry.png)

## Lệnh kiểm tra

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\frontend'
npm run test:coverage -- --maxWorkers=2
npm run build -- --outDir .runtime/ui-en-vi-step3-dist
node '..\tools\validate_fe_spec.mjs'
node '..\tools\validate_contracts.mjs'
$env:E2E_BROWSER_API_PORT = '18013'
$env:E2E_BROWSER_UI_PORT = '15194'
& '..\tools\validate_task03_alert_ui.ps1' -DistDir '.runtime/ui-en-vi-step3-dist' -BrowserOnly -BrowserArguments @('(live-localization|live-layout|identifiers|camera-management).pw.mjs')
```

Đặt `E2E_BROWSER_API_PORT` về `18000` và bỏ `-BrowserArguments` để chạy toàn bộ hồi quy Chrome, gồm ca policy dùng AI worker. Runner dùng schema PostgreSQL và khóa Redis riêng cho mỗi lần chạy.

Kiểm thử browser dùng dữ liệu mô phỏng và API của môi trường test. Phần Sự kiện đầy đủ thuộc bước 4, phần Cài đặt thuộc bước 5. Bản 18082 vẫn dùng bundle vận hành. Thay đổi trong bước 3 dùng dependency hiện có.
