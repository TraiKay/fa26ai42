# Kiểm thử bước 2 · Quản lý camera trên Live

Bước 2 của [kế hoạch giao diện VI/EN](../../docs-ai/viec/task-ui-en-vi-20261128.md) đưa thao tác camera vào **Giám sát trực tiếp**. Bản kiểm thử nằm ở `frontend/.runtime/ui-en-vi-step2-dist`.

## Các việc đã kiểm tra

- [x] Admin thấy **+ Thêm camera** và **Quản lý camera**, kể cả khi chưa có nguồn bật. Bảo vệ bị chặn khi mở đường dẫn quản trị hoặc gửi yêu cầu ghi camera.
- [x] Form dùng lại kiểm tra RTSP/RTSPS và đường dẫn tệp tương đối. **Bật camera** được chọn sẵn khi tạo. **Tùy chọn nâng cao** nhận tên biến bí mật. Để trống nguồn và tham chiếu khi sửa sẽ giữ giá trị đã lưu.
- [x] Một danh sách dùng cho Live và hộp quản lý. Hộp quản lý có nguồn bật, tắt và chờ suất. Live nhận tối đa tám camera bật theo thứ tự tạo và giữ nguồn đang xem khi nguồn đó còn hợp lệ.
- [x] Bật/tắt nhanh chỉ gửi `enabled` trong PATCH. Gỡ có xác nhận, dùng soft delete và giữ lịch sử sự kiện. Sau lỗi chưa rõ kết quả, phải tải lại danh sách trước lần ghi kế tiếp. HTTP 409 và 422 giữ bản nháp.
- [x] Đường dẫn `/admin/cameras` của admin mở hộp quản lý tại `/live?manage=cameras`. Escape đóng hộp khi rảnh. Xác nhận gỡ đưa tiêu điểm về **Hủy** trước. Khi đóng hộp, tiêu điểm quay về nút mở trên Live.

## Kết quả

| Kiểm tra | Kết quả |
|---|---|
| RED | Ca mở link Camera cũ thất bại trên UI trước thay đổi. 18 ca khác đạt trong `src/App.test.tsx`. |
| Vitest | 321/321 ca đạt trong 31 tệp. Coverage 100% cho 50 tệp nguồn: statements 2201/2201, branches 1586/1586, functions 593/593 và lines 1666/1666. Có ca gửi form liên tiếp chỉ phát một yêu cầu ghi. |
| Build | Typecheck và Vite build đạt. SHA256 của index `fb12dce326d469febc7097de2ed82bdce969f6237475f2f4e760fdbeb96a50b6`. |
| Hợp đồng | Validator hợp đồng và đối chiếu 15 đoạn mã FE_SPEC đều đạt. |
| Chrome | 23/23 ca đạt trong lượt cuối. Quản lý camera chạy với API thật của môi trường test. Hồi quy có tám nguồn, overlay ROI/bbox, ID tracking, bố cục khi lỗi ảnh, Demo, sự kiện và phân quyền. |

[Báo cáo Playwright](../../frontend/.runtime/ui-en-vi-evidence/dfae1102e6aa409a84870d22e8d4dc8c/report.json) · [Form thêm camera desktop](../../frontend/.runtime/e2e/dfae1102e6aa409a84870d22e8d4dc8c/camera-management.pw.mjs-q-696dd-EN-giữ-quyền-và-xác-nhận-gỡ/add-camera-en.png) · [Quản lý camera ở 320 px](../../frontend/.runtime/e2e/dfae1102e6aa409a84870d22e8d4dc8c/camera-management.pw.mjs-q-696dd-EN-giữ-quyền-và-xác-nhận-gỡ/manage-cameras-320.png)

## Chạy lại trên máy dự án

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\frontend'
npm run test:coverage -- --maxWorkers=2
npm run build -- --outDir .runtime/ui-en-vi-step2-dist
node '..\tools\validate_fe_spec.mjs'
node '..\tools\validate_contracts.mjs'
& '..\tools\validate_task03_alert_ui.ps1' -DistDir '.runtime/ui-en-vi-step2-dist' -BrowserOnly -BrowserArguments @('camera-management.pw.mjs')
```

Bỏ `-BrowserArguments` để chạy toàn bộ hồi quy Chrome. Runner dùng frontend 15173, API 18000 và schema PostgreSQL cùng khóa Redis riêng cho mỗi lần chạy test. Credentials dùng trong runner thuộc môi trường thử nghiệm.

Đợt này xác minh quản lý nguồn qua API test. Ca RTSP dùng địa chỉ giả, và tệp đăng ký mới chưa có dữ liệu khung hình. Xác minh luồng hình thật cần nguồn thực tế. Nội dung giám sát ngoài hộp quản lý camera sẽ được dịch ở bước 3. Bản đang vận hành ở 18082 chưa nhận bundle này.
