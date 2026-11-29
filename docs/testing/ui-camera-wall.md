# Giao diện và bản xem thử 8 camera

**Cập nhật 26/11/2026:** bản 18082 hiện chạy năm video nghiệp vụ với panel Task 1–6 đã triển khai. Dùng [hướng dẫn vận hành hiện tại](alerts-18082-deployed.md); những kết quả tám nguồn phía dưới là lịch sử. Không chạy lại công cụ đăng ký/toggle tám camera mẫu trên bản hiện tại.

## 2026-11-23 — Định danh để kiểm tra ID switch

Nhãn bbox dùng tên loại tiếng Việt và hậu tố canonical_track_id sau dấu hai chấm cuối. Ví dụ session_uuid:8 hiển thị Người · ID 8. Nhãn có nền tối, chữ trắng, được giới hạn trong ảnh và tăng cỡ chữ theo tỷ lệ hiển thị. Vệt vẫn khóa bằng canonical ID đầy đủ. Phiên được nhớ theo camera trong trang Live, báo Phiên tracking mới trong 4 giây khi camera_session_id thay đổi, kể cả sau đổi bố cục. ID switch trong cùng phiên hiển thị ID mới ngay.

GET /cameras/{public_id} và GET /cameras/{public_id}/rois hiện có được dùng tra tên, gom request theo từng camera trong danh sách. Khi ROI đã gỡ hoặc lookup lỗi, có thể dùng roi_name trong metadata lịch sử rồi đến nhãn dự phòng. Tên dự phòng có dạng Camera/Vùng · 8 ký tự cuối ID đã bỏ gạch nối. Mã SK lấy tiền tố event_id, bắt đầu 8 ký tự và kéo dài tới khi phân biệt với các ID đã gặp trong phiên chạy UI. Việc gặp thêm ID trùng có thể làm tiền tố hiển thị dài hơn. UUID gốc tiếp tục dùng cho mọi request.

Chi tiết có thời gian kèm giây, tên bản ghi, đối tượng cùng ID ngắn và phần Thông tin kỹ thuật thu gọn. Nút sao chép tạo JSON với event_id, camera_id, roi_id, canonical_track_id và session lấy từ canonical. Với ID lịch sử thiếu dấu hai chấm, phần session ghi Không được cung cấp.

Đã đạt build, 168 test frontend với coverage 100% và 10 Chrome. Test mới identifiers.pw.mjs dùng sự kiện fixture từ API thật, đối chiếu ID 8 ở bbox và sự kiện, thay đổi thứ tự detection/class, đổi qua Full/1/4/8, mở camera, đổi ID 8 thành 9 trong cùng phiên, rồi reset phiên về ID 8. Kiểm tra sao chép đối chiếu đầy đủ định danh gốc. Các test xử lý sự kiện và ảnh bằng chứng tiếp tục đạt. Chỉ dữ liệu fixture E2E có track mới dạng session:8, thuật toán tracking sản phẩm tiếp tục chạy như hiện tại.

## 2026-11-23 — Overlay trạng thái và lưới liền kề

Vùng video dành sẵn tỷ lệ 16:9 cho mọi trạng thái. Ảnh và canvas cùng dùng object-fit contain để căn đúng nguồn dọc hoặc ngang. Thông báo tải ảnh, lỗi kết nối và lỗi ROI nằm trong overlay absolute trên video, dùng aria-live polite. Khi lỗi tải ảnh, ảnh và metadata đang hiển thị tiếp tục được giữ cho đến khi tải thành công. Tên camera cao 40 px, thông tin bên dưới cao 60 px. Lưới dùng gap 0, ô vuông cạnh và đường phân cách 1 px.

Build và 160 test frontend đạt với coverage 100% ở bốn tiêu chí. Chín test Chrome đạt. Test mới tại frontend/e2e/live-layout.pw.mjs đo vị trí và kích thước tile, tên, viewport và footer từ loading sang lỗi kết nối, chưa có ảnh, ảnh sẵn sàng, lỗi ROI và ba vòng lỗi JPEG/phục hồi. Hình học giữ nguyên, gồm cả hàng camera phía dưới. Test đổi sang JPEG nguồn dọc thật được tạo trong browser, đối chiếu vùng object-fit của ảnh/canvas và kiểm tra pixel bbox đỏ. Tại viewport 375 px, các ô giữ hình học qua lỗi và trang vừa chiều rộng.

Chạy lại từ thư mục frontend sau khi đặt TEST_DATABASE_URL và TEST_REDIS_URL theo hướng dẫn kiểm thử Task 6:

~~~powershell
npm.cmd run build
npm.cmd run test:coverage
npm.cmd run test:e2e
~~~

## Sửa giật và highlight ROI

Nhịp tải Live mặc định hiện là 50 ms sau khi request trước hoàn tất. Thẻ img được giữ qua các lần đổi ảnh. Overlay xem thử cấu hình LIVE_FRAME_MAX_PUBLISH_FPS=15. Nhịp này là giới hạn xuất ảnh, FPS thực phụ thuộc inference, bằng chứng, CPU/GPU và độ trễ API.

Đo trên năm video đang bật trong cùng 6 giây:

| Chỉ số | Trước sửa | Sau sửa |
|---|---|---|
| Số lần tạo lại thẻ img | 18 lần trên cả năm ô | 0 |
| Số ảnh mới từng camera | Chưa ghi riêng từng nguồn | 54, 56, 56, 48, 25 |
| FPS từng camera | Poll mặc định 1.000 ms | 9,00 / 9,33 / 9,33 / 8,00 / 4,17 |

Kết quả đo nằm trong frontend/.runtime/live-fix/performance-final.json. JPEG polling hiện chưa đạt 25–30 FPS.

Bbox dùng điểm chân và nhóm đối tượng từ metadata đã có, cùng polygon ROI đã lưu. Intrusion/restricted đúng nhóm và nằm trong ROI được vẽ đỏ, loitering đúng nhóm trong ROI được vẽ vàng để chỉ trạng thái hiện diện. Nhãn ghi Trong ROI. Bbox thường giữ xanh. Vệt theo dõi chứa tối đa 20 điểm chân theo canonical_track_id, xóa khi đối tượng mất hoặc đổi phiên. Sự kiện vẫn do backend/worker xử lý debounce và thời gian loitering. ROI trên Live tự tải lại mỗi 2 giây.

Kiểm chứng gồm 160 test frontend với coverage 100% ở bốn tiêu chí, 8 Chrome và validator contracts đạt. Test Chrome đưa một object thuộc nhóm people vào ROI fixture và kiểm tra lệnh vẽ bbox màu đỏ. Dữ liệu camera của bản xem thử được giữ nguyên. CAM 05 có ROI intrusion theo dõi people tại lúc kiểm tra.

## Bản cập nhật Full và chi tiết camera

Bản xem thử hiện tại ở cổng 18082 sử dụng năm video gốc từ `\\wsl.localhost\Ubuntu-22.04\home\thinhnh36\fa26ai42\data\Data_test_business`, copy vào `reuse_project/media/simulation-business`. Mỗi file là một camera, đặt tên CAM 01 đến CAM 05 theo thứ tự tên file. File manifest `infra/.runtime/business-simulation.json` ghi ánh xạ chính xác. Tám camera mẫu cũ ở trạng thái tắt.

1. Mở http://127.0.0.1:18082/live và chọn **Full · Tất cả camera**.
2. Quan sát cả năm nguồn phát cùng lúc, giờ chụp và số đối tượng/ROI.
3. Bấm ảnh hoặc tên một camera để mở ảnh lớn, bảng đếm và lịch sử riêng.
4. Bấm một cảnh báo để mở ảnh bằng chứng, ghi chú và các thao tác xử lý.
5. Bấm **Full · Tất cả camera** để quay lại toàn bộ nguồn.

Worker tự phát lại MP4 nhờ `SIMULATE_VIDEO_LOOP=1` chỉ trong overlay xem thử. Mỗi lượt tạo mã phiên mới và đóng bằng chứng của lượt cũ. Đã quan sát video CAM 02 chuyển sang phiên mới qua API. Mỗi video giữ nguyên độ phân giải 640 × 360. Các camera giả lập mới đang có 0 ROI, vì vậy lịch sử hiện trống. Admin có thể tạo ROI theo luật mong muốn ở trang Vùng giám sát.

Để đăng ký lại các nguồn sau khi copy video vào thư mục trên, chạy từ thư mục reuse_project:

~~~powershell
& '.\ai-worker\.venv\Scripts\python.exe' '.\tools\setup_business_simulation.py'
~~~

Các kết quả cập nhật gồm build đạt, 156 test frontend với coverage 100% ở cả bốn tiêu chí, 8 kiểm thử Chrome đạt, AI worker đạt 91 test và bỏ qua 1 phép thử model opt-in. Chrome trên bản Docker thực đã giải mã đủ năm JPEG, mở chi tiết, kiểm tra viewport 375 px và xác nhận phát lặp. Phần dưới lưu cách kiểm tra tám đoạn mẫu ở lần trước. Muốn sử dụng lại bộ tám mẫu cần duyệt việc chuyển nguồn trước vì script cũ chỉ chấp nhận bộ tên mẫu đó.

Mở http://127.0.0.1:18082, đăng nhập bằng tài khoản admin của bản xem thử, chọn **Giám sát trực tiếp** rồi chuyển giữa **1 camera**, **4 camera** và **8 camera**. Ở bố cục 4 ô, chọn nhóm 1–4 hoặc 5–8. Tại mỗi ô, đối chiếu tên nguồn, ảnh và giờ chụp. MP4 phát một lượt, sau đó ô giữ ảnh cuối.

Các lệnh dưới đây dùng PowerShell từ đúng thư mục của dự án.

~~~powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project'
(Get-Content -LiteralPath '.\infra\.runtime\wall-preview.env' | Where-Object { $_ -like 'BOOTSTRAP_ADMIN_PASSWORD=*' }) -replace '^BOOTSTRAP_ADMIN_PASSWORD=', '' | Set-Clipboard
~~~

Dán mật khẩu vào form đăng nhập. Để chạy lại tám clip và quan sát số thứ tự khung hình tăng qua API, mở sẵn trang Live rồi chạy:

~~~powershell
& '.\ai-worker\.venv\Scripts\python.exe' '.\tools\validate_camera_wall.py'
~~~

Script chỉ làm việc với môi trường xem thử cổng 18082 và tám camera mẫu. Script đăng ký nguồn ở lần đầu. Ở lần chạy sau, script tắt nguồn mẫu, chờ exporter rồi bật lại cả tám. Các clip 480 × 270, 5 FPS được trích ở các thời điểm khác nhau từ hai video ngày/đêm trong media/samples. Cùng một lần kiểm tra phải nhận đủ tám mã phiên, tám ảnh JPEG có xác thực và ít nhất hai số thứ tự khung hình trên từng nguồn.

## Dừng và mở lại bản xem thử

~~~powershell
docker compose -p fa26ai42-wall-preview --env-file infra/.runtime/wall-preview.env -f compose.yaml -f infra/preview-camera-wall.yaml -f infra/alerts-release.yaml stop
docker compose -p fa26ai42-wall-preview --env-file infra/.runtime/wall-preview.env -f compose.yaml -f infra/preview-camera-wall.yaml -f infra/alerts-release.yaml up -d --no-build --pull never --wait --wait-timeout 180
~~~

Bản này có database và volume riêng. Overlay gắn frontend/dist và ai-worker/app ở chế độ chỉ đọc vào các image đã có. Khi sửa frontend, chạy npm run build trong frontend. Khi sửa worker, khởi động lại dịch vụ ai-worker của bản xem thử. Để khởi tạo lần đầu trên máy đã có các image của dự án, build frontend, tạo thư mục infra/.runtime/wall-clips và chạy lệnh dưới đây trước lệnh compose up. Trên máy hiện tại file môi trường đã có.

~~~powershell
& '.\backend\.venv\Scripts\python.exe' infra/initialize_environment.py --output infra/.runtime/wall-preview.env --web-port 18082
~~~

## Đối chiếu kết quả

| Kiểm tra | Kết quả |
|---|---|
| TypeScript và Vite | Build thành công |
| React/Vitest | 152 test đạt, 100% dòng, nhánh, hàm và câu lệnh |
| Playwright với Chrome, PostgreSQL và Redis test | 8 test đạt, gồm bố cục 8 nguồn, đổi nhóm 4 và viewport 375 px |
| AI worker với RUN_MULTI_CAMERA_MODEL=1 | 88 test đạt, gồm tám pipeline dùng model YOLOv10n của dự án |
| Docker, API, Redis và model với dữ liệu mẫu | Đủ tám mã phiên, JPEG và sequence tăng cho cả tám nguồn |
| Chrome với chính bản Docker xem thử | Hiển thị tám JPEG, đổi sang nhóm bốn, kiểm tra các trang còn lại ở 375 px, không có lỗi JavaScript được trình duyệt báo |
| Hợp đồng sự kiện, live-frame và cấu hình | Validator đạt |

Hai nguồn gốc là bản ghi MP4. FPS, độ trễ và RAM/VRAM khi chạy dài với 4–8 camera RTSP vật lý cùng ROI và ghi clip bằng chứng cần đo trên thiết bị đích. Các số liệu kiểm thử trên xác nhận luồng chức năng.
