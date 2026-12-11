# Frontend

React dashboard cho đăng nhập, live monitoring, event handling, ROI management, statistics, health và account management.

## Kiến trúc hiện có

- React + TypeScript + Vite với version được khóa trong `package-lock.json`.
- API client dùng `/api/v1` mặc định và Bearer JWT.
- JWT chỉ lưu trong `sessionStorage`; mật khẩu không được ghi vào browser storage.
- Phục hồi phiên qua `GET /api/v1/auth/me`.
- 401 tự xóa phiên; 403 giữ phiên và hiển thị trang không đủ quyền.
- Route guard và navigation tách `admin`/`user`.
- App shell responsive với bố cục Live 1, 4 và 8 camera cùng trang `/stream` toàn khung.
- Song ngữ VI/EN áp dụng cho đăng nhập, thanh điều hướng, Live và Sự kiện.

Frontend guard chỉ phục vụ UX. Backend vẫn là nơi thực thi phân quyền cuối cùng.

## Chạy local

Yêu cầu Node `24.x` và npm `11.6.2`:

```powershell
Set-Location 'reuse_project\frontend'
Copy-Item '.env.example' '.env'
npm install --ignore-scripts --no-audit --no-fund
npm run dev
```

`VITE_API_BASE_URL` là cấu hình public được nhúng vào browser bundle, không được đặt secret trong biến `VITE_*`.
Khi chạy local, Vite proxy `/api` sang `DEV_API_PROXY_TARGET` để frontend và backend giữ cùng origin trong trình duyệt.
FastAPI phải chạy tại target này trước khi đăng nhập.

Nếu Vite dev server gặp lỗi native Rolldown trên máy local, chạy production preview đã được kiểm chứng:

```powershell
npm run build
npm run preview -- --host 127.0.0.1 --port 5173
```

Mở `http://127.0.0.1:5173`. Preview cũng proxy `/api` sang cùng `DEV_API_PROXY_TARGET`.

## Trang Giám sát trực tiếp

Trang Live dành sẵn viewport 16:9 cho từng camera. Thông báo trạng thái nằm trên video và được đọc qua aria-live polite. Ảnh và canvas cùng object-fit contain. Tên và phần thông tin có chiều cao cố định. Các ô camera ghép liền bằng Grid gap 0 với đường phân cách mảnh.

Trang có bố cục 1, 4 và 8 camera. Với 1–3 camera bật, trang mở chế độ một camera. Với 4–8 camera, trang mở chế độ Full. Mỗi ô có tên, giờ chụp, ảnh, ROI và trạng thái tải riêng. Ở chế độ bốn ô có thể chọn nhóm 1–4 hoặc 5–8. `VITE_LIVE_FRAME_POLL_MS` cấu hình khoảng chờ giữa các lượt tải, mặc định 1000 ms. Bấm **Làm mới ảnh** để tải lại ngay, kể cả danh sách ROI.

Live tải ảnh cách 50 ms sau request trước, giữ thẻ ảnh ổn định. ROI tải lại mỗi 2 giây. Bbox đỏ khi điểm chân của nhóm theo dõi/bị cấm vào ROI intrusion/restricted, vàng khi nhóm theo dõi hiện diện trong ROI loitering. Nhãn Trong ROI và vệt 20 điểm chân mô tả vị trí hiện tại. Sự kiện qua debounce và dwell ở worker.

Ở đầu trang, quản trị viên có **+ Thêm camera** và **Quản lý camera** để thêm, sửa, bật/tắt và gỡ. Khi sửa, để trống ô nguồn video và tham chiếu bí mật để giữ giá trị hiện tại. **Gỡ** yêu cầu xác nhận, sau đó tắt và ẩn camera khỏi danh sách. Lịch sử sự kiện vẫn được giữ.

## Trang Sự kiện

Trang Sự kiện tải nhóm/counts từ API, mở nhóm và từng lần để bảo vệ xác nhận, đánh dấu đã xử lý, báo nhầm hoặc bỏ qua. Ghi chú là tùy chọn. Khi chưa xác nhận được kết quả lưu, bấm **Tải lại chi tiết** để lấy trạng thái từ máy chủ. Mục **Ảnh bằng chứng** tải JPEG theo mã sự kiện bằng Bearer JWT.

Danh sách Sự kiện nhận cập nhật qua SSE và hiển thị trạng thái kết nối. Khi đứt luồng, trang tự nối lại sau 1 giây, gửi cursor gần nhất nếu có và tải lại danh sách qua REST. API từ chối xác thực hoặc quyền thì trang dừng kết nối SSE.

## Quản trị

Trong **Quản trị → Vùng giám sát**, chọn camera rồi thêm hoặc sửa một vùng. Bấm quanh biên vùng trên khung hình tham chiếu hoặc nhập lần lượt từng cặp X/Y theo phần trăm. Góc trên bên trái là 0%/0%. Sau khi lưu, tải lại trang và mở form sửa để xem lại đa giác.

Trong **Quản trị → Cấu hình**, chọn phạm vi toàn hệ thống, camera hoặc vùng giám sát. Giá trị lấy từ API effective toàn hệ thống, rồi áp dụng override camera và ROI theo đúng thứ tự; giữ đúng 0 và false. Chỉ mục bạn sửa được lưu khi bấm **Lưu revision**, không chép tất cả defaults thành override. Nếu có revision khác, tải lại và kiểm tra trước khi lưu.

Trong **Quản trị → Kênh cảnh báo**, admin thêm kênh, đổi tên và bật/tắt. Chọn **Gửi thử**, xác nhận rồi xem trạng thái trong **Lịch sử**. Người nhận và thông tin xác thực cấu hình ở backend.

## Kiểm thử

Chạy unit test:

```powershell
npm test
```

Playwright dùng Google Chrome đã cài sẵn. Chạy `npm ci` trong thư mục frontend nếu chưa có các gói theo lockfile. Khai báo PostgreSQL và Redis test, sau đó chạy:

```powershell
npm run build
npm run test:e2e
```

Playwright tự mở backend test tại cổng 18000 và Vite preview tại cổng 15173.
