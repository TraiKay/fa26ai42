# Xóa nhóm — D3 giao diện, 26/11/2026

## Kết quả và phạm vi

Đã làm source UI theo DB1.4/API2.3 đã duyệt ở D1/D2. **Chưa đưa lên ứng dụng 18082.** Nút Xóa nhóm nằm trong chi tiết trên trang Sự kiện, chỉ admin ở chip Đã xử lý và nhóm nằm trong danh sách đang lọc. Nút bị khóa nếu có pending/fresh active. Live vẫn nhận danh sách/counts từ backend; không thêm nút xóa tại panel camera trong D3.

Hộp xác nhận ghi camera/ROI/loại/số lần, giữ nguyên ID đầy đủ trong request. Hủy được focus mặc định, khóa cuộn nền, giữ Tab/Escape an toàn, không có phím xóa. Gửi DELETE chỉ sau xác nhận, If-Match đúng revision, nhận204 không parseJSON. Bảo vệ double submit/response sau unmount.

409/phản hồi từ chối yêu cầu đóng và xem lại. Nếu lỗi mạng/5xx chưa biết kết quả, nút Kiểm tra trạng thái gửi GET, không tự retry DELETE. GET404 xác nhận nhóm mất; GET200 đúng snapshot cho phép một lần xác nhận mới; snapshot đổi hoặc pending/fresh trở lại thì chặn. Hàng chỉ ẩn sau204 hoặc GET404 xác minh; ID đã mất được giữ trong trang để phản hồi cũ không làm hiện lại. Selection/focus chuyển an toàn, số đếm lấy lại từ server.

## Kiểm tra tự động đã chạy

- RED hai ca: chưa có nút xác nhận và client chưa có DELETE.
- **303 frontend tests / 30 test files / 43 source files**, coverage100%: statements2063/2063, branches1497/1497, functions557/557, lines1548/1548.
- Typecheck/build/contracts/15 frozen FE_SPEC sources đạt. Build riêng `frontend/.runtime/group-delete-d3-dist-20261126`, JS `index-BnemAxKA.js`, CSS `index-cKnyckuk.css`; index SHA256 `fa7682958d43edc7d7f032d4b5c59e9106785e601b688985410489621c515cb9`.
- **Một Chrome test luồng mới** trên API thật/schema browser test riêng đạt, không retry: user/admin, tab/phạm vi, số lần, mặc định Hủy/Tab/Escape, desktop/mobile375, request UUID/If-Match/body rỗng, counters/selection/focus và lịch sử event giữ nguyên. Mô phỏng server commit rồi mất response, GET404 đối soát và không có DELETE thứ ba cũng đạt.
- Lượt Chrome cuối 5,5 giây cho case, tổng12,6 giây; đây là thời gian test chức năng, không phải benchmark hệ thống.
- **Chưa chạy toàn bộ Chrome regression D4** trong bước này. Backend236 tests/100% là bằng chứng D2, không tuyên bố chạy lại backend ở D3.

Log nằm ở `frontend/.runtime/group-delete-d3-red.log`, `group-delete-d3-unit-final.log`, `group-delete-d3-build.log`, `group-delete-d3-browser-final.log`. Ảnh/kết quả browser ở `docs-ai/designs/group-delete-d3-20261126/`.

Từ frontend (outDir mới để không ghi đè bundle đang chạy):

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\frontend'
npm.cmd run test:coverage
npm.cmd run build -- --outDir '.runtime/group-delete-d3-verification-dist'
node '..\tools\validate_contracts.mjs'
node '..\tools\validate_fe_spec.mjs'
```

Chạy riêng Chrome mới trên schema test mới, không gọi 18082 để ghi:

```powershell
& 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\tools\validate_task03_alert_ui.ps1' -BrowserOnly -DistDir '.runtime/group-delete-d3-dist-20261126' -BrowserArguments @('group-delete.pw.mjs')
```

Helper `backend/scripts/seed_group_delete_browser.py` chỉ nhận DB test cố định55432 và schema browser_<E2E_RUN_ID>, xác minh current_schema trước khi tạo camera/ROI/group giả. Test xóa mềm đúng các UUID fixture, không xóa file, không gửi ra Telegram/email và không coi dữ liệu giả là ground truth chất lượng.

## Bản bạn có thể thao tác

**http://127.0.0.1:15187** — API18007, PostgreSQL test55432/Redis56379/12, schema/Redis prefix browser_run_id riêng. Một camera nguồn test có JPEG tổng hợp, cùng camera/ROI dành riêng luồng xóa; không phải năm video nghiệp vụ. Hai nhóm đã xử lý và một nhóm chờ của fixture để bạn thử. Xóa ở đây chỉ tác động dữ liệu test.

1. Lấy thông tin đăng nhập từ manifest private: username admin `e2e-admin`, user `e2e-guard`, cùng mật khẩu test theo run. Sao chép mật khẩu test vào clipboard:

```powershell
$previewFolder = (Get-Content 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\frontend\.runtime\group-delete-preview-current.txt' -Raw).Trim()
(Get-Content -LiteralPath (Join-Path $previewFolder 'preview.json') -Raw | ConvertFrom-Json).test_password | Set-Clipboard
```

2. Đăng nhập admin, vào Sự kiện, chọn camera **Camera thử xóa nhóm**, bấm **Đã xử lý**, rồi chọn một nhóm. Nút **Xóa nhóm** ở phần chi tiết bên phải. Có thể Hủy hoặc xác nhận để thử; user không thấy nút này.
3. Sau xóa, kiểm tra hàng biến mất, số nhóm/số lần và selection cập nhật. Lịch sử event vẫn ở DB test. Không thử thao tác này trên 18082 ở D3 vì chưa có backend/UI mới tại đó.

Preview đã được Chrome đăng nhập admin/user, mở rồi hủy hộp xác nhận, không gửi DELETE/PATCH và không có pageerror. Manifest/fixture/PIDs/log và `admin-confirmation.png`/`readonly-check.json` trong thư mục pointer trên; không in thông tin DB/JWT vào báo cáo.

Nếu cần tạo lại preview sau khi bạn dừng process cũ, dùng script sau; script từ chối nếu cổng đang dùng, không tự dừng/xóa môi trường cũ:

```powershell
& 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\tools\start_group_delete_preview.ps1'
```

Kiểm tra preview chỉ đọc từ frontend:

```powershell
node '.\tools\check_group_delete_preview.mjs'
```

Checker chỉ đọc này kiểm tra fixture ban đầu (nhóm primary còn tồn tại). Nếu bạn đã xóa nhóm đó khi thao tác, lỗi không tìm thấy hàng không có nghĩa hệ thống xóa bị hỏng. Để kiểm thử lại chức năng sau khi đã thao tác dữ liệu preview, dùng lệnh Chrome bên trên: mỗi lượt tạo schema/fixture mới, tách khỏi preview đang mở.

## Việc chưa làm

D4 full regression/ghép bộ kiểm chứng và D5 backup mới/diễn tập/nâng đồng bộ 18082 còn chờ duyệt. Không sửa thêm DB/Event/config runtime/dependency/image/model/tracking trong D3. Không thay active release overlay, frontend manifest hiện tại của18082 hoặc volume media. Không xóa nhóm thật, không xóa file. Task8.1 tiếp tục chờ video/nhãn.
