# Bước 6F — Thử luật Người ở gần xe và Tụ tập

## Phạm vi

Chạy model YOLOv10n CoordAttn, ByteTrack và bản Hành vi đã phát hành trên một project Docker riêng. Project thử có PostgreSQL, Redis và volume media riêng. Các mục cấu hình luật được lưu qua API như thao tác quản trị. Cổng 18082 tiếp tục dùng cấu hình sản phẩm. Người ở gần xe và Tụ tập vẫn mặc định tắt.

## Các tình huống

| Tình huống | Dữ liệu và cấu hình | Kỳ vọng |
| --- | --- | --- |
| Người gần xe, trong lịch | Lặp ảnh gốc có người và xe trong video Bến Đình. ROI bao quanh chân xe. Dùng lịch Việt Nam đang mở | Có tín hiệu gắn với đúng xe, đúng ROI sau thời gian xác nhận mặc định 2 giây |
| Cùng cảnh, ngoài lịch | Cùng video và ROI. Lịch lệch 12 giờ | Vẫn quan sát được người/xe, không tạo cảnh báo |
| Nhóm đứng tại chỗ | Lặp ảnh ghép đã kiểm ở bước 4, chạy camera bật Tụ tập và ngưỡng mặc định 30 giây | Tín hiệu gắn với ít nhất ba ID và giữ cùng mã lượt đến hết clip |
| Cùng nhóm đang di chuyển | Dịch ngang ảnh ghép theo thời gian, giữ camera bật và ngưỡng như ca trước | Có người được theo dõi qua chuyển động, không tạo cảnh báo |
| Nhóm đứng nhưng tắt luật theo camera | Cùng clip đứng yên, giữ trạng thái mặc định tắt | Có người được theo dõi, không tạo cảnh báo |
| Đoạn đầu MP4 gốc | Chạy video chưa chỉnh sửa với hai luật bật trong môi trường thử và ghi số lượt quan sát được | Quan sát đầu ra để chọn cảnh cần nhãn sau này |

Mỗi ca dương phải xuất hiện trên Live v2 và lịch sử cùng mã lượt và ID tracking. Worker phải khép lượt khi hết clip và lưu ảnh JPEG cùng clip nhận Range 206. Chrome kiểm trực tiếp ảnh, phát và tua clip trong giao diện Hành vi. Những ca có ảnh lặp và ảnh ghép dùng để kiểm logic và tích hợp. Đo precision, recall và báo nhầm trên cảnh tự nhiên cần video có nhãn.

## Kết quả ngày 29/11/2026

| Tình huống | Kết quả lần chạy `6c3442cd07` |
| --- | --- |
| Người gần xe trong lịch | 1 lượt, mẫu Live đầu tiên ghi nhận 2,5 giây và lúc kết thúc 12,75 giây. Mã lượt, ROI và ID xe khớp giữa Live v2 và lịch sử |
| Cùng cảnh ngoài lịch | 0 lượt, có 16 mẫu Live thấy người và xe |
| Nhóm đứng tại chỗ | 1 lượt, đúng 3 ID người và mã nhóm, tín hiệu ở 30 giây, đóng ở 39,75 giây khi hết nguồn |
| Cùng nhóm đang di chuyển | 0 lượt, có 46 mẫu với ít nhất 3 người. Vị trí ngang trung bình của mép trái các bbox chênh 258,3 px giữa hai mẫu xa nhất |
| Nhóm đứng nhưng tắt luật | 0 lượt, có 53 mẫu với ít nhất 3 người |
| Đoạn đầu MP4 gốc | Quan sát đến frame 472 của file `1795253659127_181015681728680741_8205407839574998137.mp4`. Chưa thấy lượt nào trong đoạn đã chạy |
| Bằng chứng | Cả hai ảnh trả 200, hai clip trả Range 206. Chrome mở đúng từng lượt, phát clip 15 giây và tua tới 7,5 giây |
| Kiểm thử | 56 ca tự động, validator hợp đồng và FE_SPEC đều đạt |

Lượt Docker đầu dừng do công cụ đọc nhầm `detections` thay cho `objects` trong Live v2. Đã sửa công cụ và chạy lại với project thử mới. Container và dữ liệu của cổng 18082 được giữ trong cùng phiên chạy. Bản thử nằm tại [Lịch sử hành vi 60381](http://127.0.0.1:60381/events?view=behaviors).

Kết quả API nằm trong `infra/.runtime/behavior-rule-check/6c3442cd07/result.json`. Hai ảnh giao diện và kết quả Chrome nằm ở thư mục con `chrome-1795915829066`.

## Lệnh chạy

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project'
& '.\ai-worker\.venv\Scripts\python.exe' '.\tools\check_remaining_behaviors.py'
node '.\frontend\tools\check_remaining_behaviors.mjs'
```

Cần Docker Desktop hỗ trợ GPU, Python trong môi trường AI hiện có, FFmpeg trên PATH, Chrome và release 6E. Công cụ in địa chỉ thử và lưu kết quả dưới `infra/.runtime/behavior-rule-check`. Khi đạt, worker thử dừng sau lượt chạy và giao diện lịch sử còn mở được để xem hai clip. Tài khoản thử là `behavior-rule-check`. Chạy đoạn sau để sao chép riêng giá trị mật khẩu. Có thể chạy từ thư mục bất kỳ.

```powershell
$pointer = 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\infra\.runtime\behavior-rule-check\current.txt'
$testDir = (Get-Content -LiteralPath $pointer -Raw -ErrorAction Stop).Trim()
$entry = Get-Content -LiteralPath (Join-Path $testDir 'test-private.env') -ErrorAction Stop |
    Where-Object { $_ -like 'BOOTSTRAP_ADMIN_PASSWORD=*' } | Select-Object -First 1
if (-not $entry) { throw 'Không tìm thấy mật khẩu của bản thử.' }
$password = ($entry -split '=', 2)[1].Trim()
Set-Clipboard -Value $password
Write-Host 'Đã sao chép mật khẩu. Dán bằng Ctrl+V trong ô Mật khẩu.'
```

Mở đúng cổng của lần chạy hiện tại. Địa chỉ nằm trong `origin` của `result.json` dưới `$testDir`.

## Tám camera từ video của chủ dự án

Bản thử 60381 đang phát lặp video trong `media/bussiness-test`. Sáu camera của lượt thử kiểm soát ở trạng thái tắt. Lịch sử vẫn đọc được ở **Sự kiện → Hành vi**.

| Camera | Thư mục nguồn |
| --- | --- |
| CAM 01–03 · Xâm nhập | `xam-nhap` |
| CAM 04 · Lảng vảng | `lang-vang` |
| CAM 05–06 · Gần xe máy | `gan-xe-may` |
| CAM 07–08 · Tụ tập | `tu-tap` |

Đã kiểm 8/8 ảnh Live v2 tiến sequence và 8/8 ảnh JPEG cho trình vẽ ROI. Tất cả camera mới được tạo với danh sách ROI rỗng. Mở [Giám sát trực tiếp](http://127.0.0.1:60381/live) để xem tám nguồn hoặc mở [Vùng giám sát](http://127.0.0.1:60381/admin/rois), chọn CAM 01–08 và bấm **Thêm vùng** để vẽ.

Bản kê lưu trong `infra/.runtime/behavior-rule-check/6c3442cd07/business-cameras.json`. Khi cần tạo lại worker của đúng project thử này, thêm `business-camera-inputs.yaml` trong cùng thư mục sau `fixtures.yaml` trong lệnh Compose. Overlay đó gắn thư mục video chỉ đọc và bật phát lặp.
