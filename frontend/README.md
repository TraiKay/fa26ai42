# Cảnh báo độc lập — source 29/11/2026

Live và Sự kiện dùng API 3: mỗi event_id hoặc occurrence_id là một hàng, counts theo bản ghi, handling và xóa an ninh theo đúng UUID/revision. Hai tab an ninh/Hành vi và camera wall Full/1/4/8 giữ nguyên. Dấu đỏ CAM 01 khôi phục qua feed từng event trong đúng phiên. Các component UI gom nhóm không còn được sản phẩm dùng đã chuyển nguyên file cùng kiểm thử cũ vào `../check2delete/individual-alerts-20261129/retired-group-ui`; không xóa file. Link nhóm cũ chỉ hiện danh sách member để người dùng tự chọn, không xử lý cả nhóm.

Kiểm tra từ reuse_project: `& .\tools\validate_individual_alerts_ui.ps1 -Browser -Coverage`. Không dùng bundle mới trên backend API nhóm cũ. Trạng thái triển khai phải xem biên bản riêng. Các mục dưới là lịch sử phát triển.

# Frontend

Ngày 29/11/2026 đã ẩn Demo theo yêu cầu. Route và mục menu được gỡ, source và tài sản riêng được lưu tại `../check2delete/demo-hidden-20261129`. [Tiến độ](../docs-ai/viec/task-hide-demo-20261129.md).

Source bản promote cho phép giữ bbox/vệt đỏ đã xác nhận cho đúng CAM 01 public ID d7c668ac-da24-4d21-815e-026e28f4e6f9 tại http://127.0.0.1:60381 và http://127.0.0.1:18082, sau khi bản chính nhận đúng camera từ bản thử. Các origin/camera khác giữ phạm vi cũ. Sự kiện intrusion backend là nguồn xác nhận để giữ dấu đỏ đến hết phiên của track. State tồn tại qua đổi bố cục và khôi phục qua lịch sử khi tải lại. Nhãn nhỏ hơn 20% và tối thiểu 10 CSS px. [Kiểm tra và giới hạn](../docs/testing/confirmed-intrusion-highlight-20261129.md)

Sau đăng nhập vào Live. Admin có Cài đặt với ba tab và quản lý camera ngay trên Live. Công tắc VI/EN áp dụng cho đăng nhập, thanh điều hướng, Live và Sự kiện. Trên Sự kiện, đổi ngôn ngữ giữ bộ lọc, lần đang xem, bản nháp và vị trí tua clip. Bản 18082 vẫn dùng bundle vận hành. [Kết quả và lệnh kiểm thử bước 4](../docs/testing/ui-en-vi-step4-20261128.md)

## Xóa mềm nhóm — đã lên18082 ngày27/11/2026

Trang Sự kiện có Xóa nhóm cho admin trong chip Đã xử lý, xác nhận số lần, giữ lịch sử/media, chống retry khi chưa rõ kết quả bằng GET đối soát. Client deleteEventGroup UUID/If-Match/204 dùng backend API2.3/DB1.4 đã triển khai. Bundle sản phẩm là bản sao riêng frontend/.runtime/group-delete-release-20261126172300_e9d49f25, index500097F4...; không build vào thư mục này. D4 qua303 FE/100%, build/contracts/15 frozen sources và20 Chrome. D5 Chrome thật mở-hủy xác nhận/desktop/mobile/cấu hình/năm video/ảnh bbox/clip đạt, không gửi DELETE/PATCH thật. [Hướng dẫn D5](../docs/testing/group-delete-d5-20261127.md). Preview15187/API18007 và bundle D3/D4 cũ được giữ nguyên.

Task 1B đã bổ sung nhãn/kiểu false_alarm (Báo nhầm), được xem là trạng thái cuối và tách biệt dismissed (Bỏ qua). Task 3 đã ghép list nhóm vào Live/Sự kiện; form quản trị mức độ sẽ triển khai cùng API/config 2.0 ở Task 4 theo phê duyệt. API nhóm hiện có ở backend và được mô tả trong docs/contracts/dashboard-api-v2.md.

Nhãn bbox Live dùng tên lớp theo VI/EN cùng hậu tố của `canonical_track_id`, ví dụ **Người · ID 8** hoặc **Person · ID 8**. Vệt di chuyển khóa bằng toàn bộ canonical ID. Trang Live giữ phiên theo camera qua các bố cục và báo **Phiên tracking mới** / **New tracking session** trong 4 giây khi đổi phiên. Danh sách/chi tiết sự kiện tra tên camera qua GET camera và tên ROI qua danh sách vùng của camera. Thiếu tên thì dùng 8 ký tự cuối của định danh đã bỏ dấu gạch nối. Mã sự kiện bắt đầu SK- với tiền tố 8 ký tự, kéo dài để phân biệt các ID trùng tiền tố đã gặp trong phiên UI. Mục Thông tin kỹ thuật có đầy đủ ID và nút sao chép.

Trang Live dành sẵn viewport 16:9 cho từng camera. Thông báo trạng thái nằm trên video và được đọc qua aria-live polite. Ảnh và canvas cùng object-fit contain. Tên và phần thông tin có chiều cao cố định. Các ô camera ghép liền bằng Grid gap 0 với đường phân cách mảnh.

React dashboard cho đăng nhập, live monitoring, event handling, ROI management, statistics, health và account management.

## Task 6.4 hiện có

- React + TypeScript + Vite với version được khóa trong `package-lock.json`.
- API client dùng `/api/v1` mặc định và Bearer JWT.
- JWT chỉ lưu trong `sessionStorage`; mật khẩu không được ghi vào browser storage.
- Phục hồi phiên qua `GET /api/v1/auth/me`.
- 401 tự xóa phiên; 403 giữ phiên và hiển thị trang không đủ quyền.
- Route guard và navigation tách `admin`/`user`.
- App shell responsive. Trang **Giám sát trực tiếp** hỗ trợ xem JPEG mới nhất và overlay từ bước 6.5a–6.5b.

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

Trang **Giám sát trực tiếp** có bố cục 1, 4 và 8 camera. Với 1–3 camera bật, trang mở chế độ một camera. Với 4–8 camera, trang mở chế độ Full. Mỗi ô có tên, giờ chụp, ảnh, ROI và trạng thái tải riêng. Ở chế độ bốn ô có thể chọn nhóm 1–4 hoặc 5–8. `VITE_LIVE_FRAME_POLL_MS` cấu hình khoảng chờ giữa các lượt tải, mặc định 1000 ms. Đổi cấu hình thì build lại trước khi chạy preview. Bấm **Làm mới ảnh** để tải lại ngay, kể cả danh sách ROI.

Trang **Sự kiện** tải nhóm/counts từ API, mở nhóm và từng lần để bảo vệ xác nhận, đánh dấu đã xử lý, báo nhầm hoặc bỏ qua. Ghi chú là tùy chọn. Khi chưa xác nhận được kết quả lưu, bấm **Tải lại chi tiết** để lấy trạng thái từ máy chủ. Mục **Ảnh bằng chứng** tải JPEG theo mã sự kiện bằng Bearer JWT.

Danh sách **Sự kiện** nhận cập nhật qua SSE và hiển thị trạng thái kết nối. Khi đứt luồng, trang tự nối lại sau 1 giây, gửi cursor gần nhất nếu có và tải lại danh sách qua REST. API từ chối xác thực hoặc quyền thì trang dừng kết nối SSE.

Ở đầu **Giám sát trực tiếp**, quản trị viên có **+ Thêm camera** và **Quản lý camera** để thêm, sửa, bật/tắt và gỡ. Link cũ `/admin/cameras` đưa admin tới hộp quản lý. Khi sửa, để trống ô nguồn video và tham chiếu bí mật để giữ giá trị hiện tại. Nếu đổi loại nguồn, nhập nguồn mới. Chọn **Bỏ tham chiếu bí mật hiện tại** trong **Tùy chọn nâng cao** để gỡ liên kết tới biến môi trường. **Gỡ** yêu cầu xác nhận, sau đó tắt và ẩn camera khỏi danh sách. Lịch sử sự kiện vẫn được giữ.

Trong **Quản trị → Vùng giám sát**, chọn camera rồi thêm hoặc sửa một vùng. Bấm quanh biên vùng trên khung hình tham chiếu hoặc nhập lần lượt từng cặp X/Y theo phần trăm. Góc trên bên trái là 0%/0%. Nếu chưa có ảnh, lưới vẫn cho phép vẽ và lưu. Xâm nhập và hiện diện quá lâu dùng nhóm theo dõi. Vùng cấm theo nhóm dùng nhóm bị cấm. Với hiện diện quá lâu, nhập thêm số giây lớn hơn 0. Sau khi lưu, tải lại trang và mở form sửa để xem lại đa giác.

Trong **Quản trị → Cấu hình**, chọn phạm vi toàn hệ thống, camera hoặc vùng giám sát. Mỗi ô số hiển thị giá trị hiệu lực cụ thể; tùy chọn hiển thị **Bật/Tắt**. Giá trị lấy từ API effective toàn hệ thống, rồi áp dụng override camera và ROI theo đúng thứ tự; giữ đúng 0 và false. Chỉ mục bạn sửa được lưu khi bấm **Lưu revision**, không chép tất cả defaults thành override. Ô số không được để trống khi lưu. Lỗi tải/thiếu giá trị hoặc lịch sử bị cắt không xác minh được thì chặn chỉnh, có nút thử lại/tải lại. Nếu có revision khác, tải lại và kiểm tra trước khi lưu. API/schema/config runtime không đổi; trạng thái AI worker áp dụng cấu hình chưa được xác minh tại form.

Trong **Quản trị → Kênh cảnh báo**, admin thêm kênh, đổi tên và bật/tắt. Chọn **Gửi thử**, xác nhận rồi xem trạng thái trong **Lịch sử**. **Chờ gửi** nghĩa là backend đã lưu yêu cầu, còn **Tải lịch sử mới nhất** đọc lại kết quả sau khi worker chạy. Người nhận và thông tin xác thực cấu hình ở backend.

## Kiểm tra

Từ thư mục gốc repository:

```powershell
& '.\reuse_project\tools\validate_task_06_4.ps1'
```

Playwright dùng Google Chrome đã cài sẵn. Chạy `npm ci` trong thư mục frontend nếu chưa có các gói theo lockfile. Sau khi khai báo PostgreSQL và Redis test theo hướng dẫn [kiểm thử Task 6](../docs/testing/task-06-7-e2e.md), chạy:

```powershell
npm run build
npm run test:e2e
```

Playwright tự mở backend test tại cổng 18000 và Vite preview tại cổng 15173. Bản demo chạy ở cổng 5173 vẫn dùng dữ liệu riêng.

## Full và chi tiết camera giả lập

Trang Live có nút Full để xem đồng thời mọi nguồn đang xử lý. Bấm ảnh hoặc tên camera để mở ảnh lớn cùng lịch sử riêng. Panel lấy nhóm/counts theo camera từ API, cập nhật mỗi 3 giây và phân trang cursor. Bấm nhóm mở chi tiết trên trang Sự kiện. Bản xem thử cổng 18082 hiện dùng năm MP4 copy từ WSL, phát lặp. Xem docs/testing/ui-camera-wall.md.

Live tải ảnh cách 50 ms sau request trước, giữ thẻ ảnh ổn định. ROI tải lại mỗi 2 giây. Bbox đỏ khi điểm chân của nhóm theo dõi/bị cấm vào ROI intrusion/restricted, vàng khi nhóm theo dõi hiện diện trong ROI loitering. Nhãn Trong ROI và vệt 20 điểm chân mô tả vị trí hiện tại. Sự kiện qua debounce và dwell ở worker.

## Task 3 — Nhóm cảnh báo (25/11/2026)

Live một camera và Sự kiện dùng chung nhóm/counters từ API Dashboard 2.1.0. Danh sách có chip, lọc camera/loại, cursor; chi tiết có tổng quan, các lần, clip H.264 và delivery thật. Xử lý nhóm xác nhận số pending, retry cùng operation_id và kiểm tra revision. Form chọn mức độ dành cho Task 4 theo phê duyệt. UI nghiệp vụ hiển thị tên mức; score tương thích nằm trong Thông tin kỹ thuật.

Hướng dẫn chính xác: ../docs/testing/alerts-task-03-ui.md. Validator tools/validate_task03_alert_ui.ps1 build vào .runtime/task03-dist để không thay dist đang mount ở preview 18082. Môi trường ứng dụng cũ chưa có API groups/media mới; muốn ghép UI mới vào đó phải nâng DB/backend/worker đồng bộ. Bản thao tác test riêng ở 15183/API 18003 dùng dữ liệu tổng hợp, khởi động bằng tools/start_task03_preview.ps1. Không cài dependency mới; giữ package-lock.json.

Task 4: ba ô Mức độ theo loại sự kiện ở global, API/CAS v2 và banner ongoing dùng mức active còn mới. Không còn ô điểm/cộng thời lượng cũ trên form. Preview 15184/API 18004; tools/demo_task04_policy.ps1 sinh event bằng engine thật trong DB test sau khi lưu mức. Hướng dẫn ../docs/testing/alerts-task-04-policy.md.

Task 5: chỉ Live/Sự kiện có tín hiệu chú ý, một SSE dùng chung, đối soát REST tuần tự qua cursor, giữ cuộn/focus, nháy hàng/viền camera 600 ms và chỉ dẫn Nghiêm trọng mới. Âm báo mặc định tắt, chọn bật rõ ràng; localStorage nhớ lựa chọn nhưng phải kích hoạt lại sau khi chuyển trang/tải lại để browser cho phép âm thanh. Thời gian UI riêng ở src/alerts/attentionConfig.ts, không đổi config AI. Build .runtime/task05-dist, preview test 15185/API 18005. Chạy tools/validate_task05.ps1 từ đường dẫn tuyệt đối; hướng dẫn ../docs/testing/alerts-task-05-attention.md. Chưa nâng hệ thống 18082 hoặc làm Task 6.

Task 6: Tab/bấm vào danh sách để dùng J/K chọn, Enter mở, A xử lý, F báo nhầm. A/F chỉ mở xác nhận, không ghi trước khi xác nhận. Không bắt chữ trong input/textarea/select/contenteditable, IME, Ctrl/Alt/Meta hoặc ngoài danh sách. Hàng đang focus là anchor ưu tiên khi realtime sắp xếp lại. Giữ cursor 50 hàng; 1.000 nhóm được kiểm tra không trùng, chưa thêm virtualization do số đo chưa có long task >50 ms. Preview 15186/API 18006; tools/validate_task06.ps1, guide ../docs/testing/alerts-task-06-acceptance.md. Bundle .runtime/task06-dist; chưa nâng hệ thống 18082.
