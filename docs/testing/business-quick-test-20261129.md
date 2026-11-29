# Bản thử sáu camera và ngưỡng 5 giây

Ngày 29/11/2026, chủ dự án yêu cầu tắt CAM 02–03, sửa đổi ID CAM 01 và giảm thời gian thử các hành vi xuống 5 giây. Chủ dự án xác nhận tắt gộp class người + xe máy và giữ luật cảnh báo gần xe.

## Cấu hình đang áp dụng trên 60381

| Mục | Giá trị |
| --- | --- |
| Camera đang bật | CAM 01, CAM 04, CAM 05, CAM 06, CAM 07, CAM 08 |
| CAM 02 và CAM 03 | Tạm tắt qua API camera. Lịch sử và ROI vẫn lưu |
| Hiện diện lâu CAM 04 | Bật, ngưỡng 5 giây |
| Tụ tập CAM 07 và CAM 08 | Bật, ngưỡng 5 giây, giữ điều kiện tối thiểu 3 người và đứng tại chỗ |
| Gộp người + xe máy | `association.person_moto.enabled=false` trong cấu hình global của bản thử |
| Cảnh báo gần xe | Vẫn bật theo hai ROI CAM 05–06 và lịch thử cả ngày đã lưu |
| Nối ID CAM 01 | `recovery_seconds=2.0`, `recovery_distance_ratio=0.12`, ghi đè riêng camera |

Các thay đổi dùng API và cấu trúc cấu hình hiện có. Mốc cấu hình trước thay đổi được lưu tại file `quick-test-before-*.json` trong artifact của bản thử. Exporter chuyển cấu hình sang worker, mỗi camera bị đổi cấu hình khởi tạo phiên tracking mới.

## Nguyên nhân đổi ID CAM 01 và phép kiểm

Khung 61 có timestamp 10,6 giây. File nhảy tới timestamp 12 giây ở khung 62. Người đi khoảng 80,12 pixel giữa hai vị trí quan sát. ByteTrack trả raw ID mới tại khung 63. Giới hạn khoảng cách cũ 4% đường chéo của ảnh 640×360 chỉ khoảng 29,37 pixel nên bộ nối cấp canonical ID mới.

Phát lại cùng detections với cửa sổ 2 giây cho kết quả:

| Khoảng cách | ID xuất hiện trên toàn file |
| --- | --- |
| 4% | ID 1, ID 2 |
| 10% | ID 1, ID 2 |
| 12% | ID 1 |

Đã áp dụng 12% riêng CAM 01. Khoảng cách này tương ứng khoảng 88 pixel. Kiểm Live trong 65 giây ghi nhận 3 vòng phát đầy đủ, mỗi vòng chỉ có một canonical ID cho người. Mỗi lần phát lại video bắt đầu phiên tracking mới. Phép kiểm so ID được thực hiện trong từng phiên.

Đây là hiệu chỉnh theo video hiện tại. Phép thử bỏ thêm một khung ngay sau khoảng nhảy nguồn cho thấy cấu hình 12% vẫn có thể mất liên kết. Kết quả 3 vòng đã đo xác nhận hoạt động của lần chạy, chưa chứng minh giữ ID qua mọi mức tải hoặc video khác.

## Kiểm tra trên giao diện

Mở [Live 60381](http://127.0.0.1:60381/live), tải lại trang và chọn Full. Giao diện hiển thị sáu camera. Người và xe máy có bbox/ID riêng. Chọn CAM 04 để quan sát nhãn vàng sau khi một người đủ 5 giây. Các lượt đã kết thúc nằm trong [Sự kiện → Hành vi](http://127.0.0.1:60381/events?view=behaviors).

Ở lần đối chiếu sau cấu hình, CAM 04 đã có 4 lượt Hiện diện lâu kết thúc, thời lượng lớn nhất khoảng 9,94 giây. Luật gần xe CAM 05 tiếp tục tạo lượt. CAM 07–08 dùng ngưỡng 5 giây nhưng vẫn yêu cầu đủ ba người đứng tại chỗ theo điều kiện chuyển động đã cấu hình.

## Lệnh kiểm tra

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project'
& '.\backend\.venv\Scripts\python.exe' '.\tools\check_cam01_identity.py' --seconds 65
node '.\frontend\tools\check_business_live.mjs'
```

Lệnh Python quan sát các phiên phát đầy đủ của CAM 01 và báo lỗi nếu có nhiều hơn một ID người trong cùng phiên. Lệnh Chrome kiểm số camera hiện tại, giá trị 5 giây, class gộp đã tắt, lịch sử xâm nhập CAM 01 và clip gần xe CAM 05.

Chrome lượt cuối đạt tại `browser-business-1795954135848`. Có ảnh `cam04-presence-alert.png` xác nhận mở được lượt Hiện diện lâu mới và ảnh bằng chứng, cùng kết quả sáu camera và clip gần xe. Validator hợp đồng và kiểm tra cú pháp các công cụ cũng đạt.

Artifact nằm dưới `infra/.runtime/behavior-rule-check/6c3442cd07`. Các file `business-quick-test-settings.json` và `cam01-distance-fix.json` ghi lựa chọn mới. `cam01-live-identity-1795954032311174100.json` ghi ba phiên đã kiểm. Phát lại ngoại tuyến có dữ liệu trong `ai-worker/.runtime/cam01-trace-agent`. Model/dependency/image sử dụng các phiên bản hiện có.
