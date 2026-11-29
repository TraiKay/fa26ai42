# Kiểm thử bước 1 giao diện VI/EN

Ngày 28/11/2026, đã hoàn thành đăng nhập, thanh điều hướng và các tab Cài đặt theo [kế hoạch đã duyệt](../../docs-ai/viec/task-ui-en-vi-20261128.md). Bản build dùng để kiểm thử nằm ở `frontend/.runtime/ui-en-vi-step1-dist`.

- Mặc định VI. Công tắc VI/EN dịch trang đăng nhập, thanh trên, menu phiên, trạng thái khôi phục phiên, lỗi route và nhãn tab Cài đặt. Lựa chọn dùng lại sau khi tải lại hoặc đăng xuất. Trình duyệt khóa bộ nhớ vẫn đổi được trong lần mở trang hiện tại.
- Nhập tên đăng nhập và mật khẩu, đổi locale sau khi nhận lỗi và gửi lại. Form giữ giá trị đã nhập và dịch lỗi ngay. Mật khẩu không được lưu cùng locale.
- Sau đăng nhập mở `/live`. Bảo vệ có hai mục, admin có thêm Cài đặt. Ba route quản trị cũ mở đúng trang và tab tương ứng. Link Tài khoản cũ chuyển admin về Live. Route Camera cũ vẫn sử dụng được bằng URL với quyền admin trong bước 1.
- Phần nội dung Live, Sự kiện và các form quản trị vẫn dùng tiếng Việt. Phần dịch nghiệp vụ thực hiện ở các bước 3–5. Việc chuyển thao tác Camera vào Live thuộc bước 2. Bản 18082 vẫn dùng bundle vận hành đã triển khai.

## Bằng chứng

| Kiểm tra | Kết quả |
|---|---|
| RED | `npm test -- src/App.test.tsx --maxWorkers=1` trước sửa có 6/13 ca thất bại vì trang mặc định, các link quản trị và công tắc vẫn theo giao diện cũ. |
| GREEN | Cùng lệnh sau khi tích hợp, 13/13 ca đạt. Sau đó thêm ca cho lỗi cần dịch và bộ nhớ bị chặn. |
| Hồi quy Vitest | 309 ca đạt trong 30 tệp kiểm thử. Coverage 100% từ 47 tệp nguồn, gồm statement 2099/2099, branch 1509/1509, function 566/566 và line 1583/1583. |
| Build | Typecheck và Vite build đạt. SHA256 của index `dbc1a64b29cb0ea5050a425e820880d7fc26acdb1bbc4d29d2b7644814d9015f`. |
| Chrome | 20/20 đạt, không bỏ qua và không chạy lại do lỗi. Có VI/EN, bàn phím, khôi phục phiên, admin/bảo vệ, 320/375 px, tám nguồn Live, SSE, ROI, cấu hình và xóa nhóm với dữ liệu test. |
| Hợp đồng | Cả hai validator đạt, gồm 15 đoạn mã nguồn đối chiếu trong FE_SPEC. |

Chrome dùng API test cổng 18000, frontend test cổng 15173 và PostgreSQL/Redis test. [Báo cáo Playwright](../../frontend/.runtime/ui-en-vi-evidence/7aef401e73fa4ee3bd48e57496289ffe/report.json) · [Ảnh điều hướng desktop](../../frontend/.runtime/ui-en-vi-evidence/7aef401e73fa4ee3bd48e57496289ffe/grouped/events-1600-fixtures.png) · [Ảnh màn hẹp](../../frontend/.runtime/ui-en-vi-evidence/7aef401e73fa4ee3bd48e57496289ffe/grouped/events-375-fixtures.png)

## Chạy lại trên máy dự án

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\frontend'
npm run test:coverage -- --maxWorkers=2
npm run build -- --outDir .runtime/ui-en-vi-step1-dist
& '..\tools\validate_task03_alert_ui.ps1' -DistDir '.runtime/ui-en-vi-step1-dist' -BrowserOnly
```

Có thể truyền thêm `-BrowserArguments @('dashboard.pw.mjs')` để chạy riêng các ca điều hướng, quyền và màn hẹp. Runner dùng Chrome và hai container PostgreSQL/Redis kiểm thử hiện có. Dùng biến `PLAYWRIGHT_JSON_OUTPUT_NAME` và tham số `--reporter=list,json` nếu cần báo cáo JSON riêng.
