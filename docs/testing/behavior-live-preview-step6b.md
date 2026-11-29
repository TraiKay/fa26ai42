# Bước 6B — Chạy thử hành vi trên giao diện

Bản thử 18110 đã cập nhật phần bố trí nhãn ở bước 6C. Các phép đo và ảnh bên dưới ghi nhận mốc 6B. [Kết quả mới](live-overlay-labels-step6c.md)

## Bản thử

Mở [Giám sát trực tiếp tại cổng 18110](http://127.0.0.1:18110/live). Tài khoản quản trị thử là `behavior-preview`. Lấy mật khẩu thử từ PowerShell trong thư mục `reuse_project`:

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project'
$previewDir = (Get-Content -Raw '.\infra\.runtime\behavior-ui-current.txt').Trim()
Select-String -LiteralPath (Join-Path $previewDir 'preview.env') -Pattern '^BOOTSTRAP_ADMIN_PASSWORD='
```

Đây là Docker Compose riêng, có PostgreSQL revision `e15e20261128`, Redis, worker, API và volume bằng chứng riêng. Đã tạo tám camera từ năm MP4 hiện có, lặp ba nguồn để đủ tám ô. Vùng giám sát chỉ phục vụ kiểm tra và giờ hiện diện lâu dùng mặc định 60 giây. Ghi clip an ninh cũ được tắt trong bản thử. Bằng chứng hành vi được ghi vào volume thử. Bản chính ở cổng 18082 tiếp tục chạy D5.

Chọn **Full** để xem tám camera, **4 camera** để chuyển giữa hai nhóm, hoặc bấm trong vùng ảnh để mở một camera. Khi có nhãn vàng hiện diện lâu, bấm nhãn để mở đúng lượt trong tab **Sự kiện → Hành vi**. Có thể mở tab Hành vi bất kỳ lúc nào để xem lượt đã lưu, ảnh và clip từ video.

## Sửa lỗi bấm trên Live

Ở bố cục nhiều camera, nút trong suốt dùng để mở chi tiết đã chặn liên kết hành vi. Liên kết hiện nằm trên nút mở camera và chỉ nhận click trong vùng của từng liên kết. Phần ảnh trống vẫn mở chi tiết bằng chuột. Khi có liên kết hành vi, thông báo trạng thái lên mép trên của video để chừa chỗ cho liên kết. Cả hai nằm trong viewport có kích thước cố định.

## Kết quả

- Chrome 158 kiểm tra Full/1/4/8, nhóm camera 5–8, bấm vào ảnh mở đúng chi tiết và xem ở chiều rộng 375 px. ROI và canvas trùng vị trí ảnh. Tám HTTP JPEG v2 đều khớp marker phiên/số khung. GET metadata v1 tiếp tục trả dữ liệu.
- Khi mô phỏng 10 phản hồi ảnh lỗi trong hai đợt và một lỗi tải ROI, UI giữ ảnh cũ, tự tải lại và giữ tọa độ/kích thước ô, viewport và hàng thông tin.
- Bấm nhãn vàng trong Full mở đúng UUID lượt. Chrome đọc JPEG bằng chứng, phát và tua clip H.264 dài 7,25 giây do worker ghi. Form quản trị đọc đúng ngưỡng 60 giây. Không có lỗi JavaScript trong trang ở lượt kiểm thử đạt.
- Build và 355 ca frontend đạt, coverage 100% cho câu lệnh, nhánh, hàm và dòng. Validator hợp đồng và 15 khối FE_SPEC đạt. Bảy dịch vụ thử healthy. Cổng 18110 và 18082 đều trả HTTP 200.

Trong 10 giây ở Full, Chrome ghi nhận 371 khung Live v2 được giải mã, 28–54 khung tùy camera. Mức p95 từ lúc gửi yêu cầu metadata đến lúc ảnh giải mã và sẵn sàng vẽ là 153,2 ms. Tính riêng từ lúc gọi API ảnh là 92,1 ms. Bundle thử chờ 125 ms giữa các lượt tải. Phép đo trình duyệt chưa bao gồm thời gian từ phát nguồn MP4 đến lúc Chrome gửi yêu cầu.

Trên lưới Full, nhãn ID của các đối tượng sát nhau vẫn có thể chồng lên nhau. Bộ MP4 chưa có nhãn đối chiếu. Lượt kiểm thử có clip thực của hiện diện lâu.

Ảnh và báo cáo nằm trong `infra/.runtime/behavior-ui/9cba0d10cd4d491d90fa28de65aa10dc/chrome-1795910146448`, gồm `live-full.png`, `live-detail.png`, `live-mobile.png`, `live-status-overlay.png`, `behavior-real-evidence.png`, `performance.json` và `result.json`. Bản thử 18110 đang chạy để chủ dự án tự thao tác.

## Chạy lại

Lệnh kiểm thử dùng Chrome đã cài trên máy, tạo ảnh và JSON kết quả trong thư mục thử.

```powershell
node '.\frontend\tools\check_behavior_live_preview.mjs'
node '.\tools\validate_contracts.mjs'
node '.\tools\validate_fe_spec.mjs'
```

Nếu cần dựng một bản thử mới, chạy `& '.\tools\start_behavior_live_preview.ps1'`. Script chọn một cổng trong khoảng 18110–18130 và in địa chỉ. Để dừng bản thử hiện tại và giữ lại dữ liệu cùng bằng chứng:

```powershell
$previewDir = (Get-Content -Raw '.\infra\.runtime\behavior-ui-current.txt').Trim()
$preview = Get-Content -Raw -LiteralPath (Join-Path $previewDir 'preview.json') | ConvertFrom-Json
docker compose --env-file (Join-Path $previewDir 'preview.env') -p $preview.project -f compose.yaml -f infra/behavior-live-preview.yaml stop
```
