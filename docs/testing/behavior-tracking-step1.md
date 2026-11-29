# Bước 1. Kiểm tra nối ID theo thời gian

Đã triển khai chế độ thử đọc `config/behaviors.yaml`. Cửa sổ mặc định 1,5 giây. Một raw ID mới chỉ lấy lại canonical ID khi cùng loại, còn trong cửa sổ, có IoU đủ hoặc điểm chân đủ gần, và là cặp ứng viên duy nhất theo cả hai chiều. Ngưỡng khoảng cách thử là 4% đường chéo ảnh. Bbox cũ được đổi về kích thước frame hiện tại trước khi so sánh. Điều này xử lý thay đổi độ phân giải cùng góc quay. Camera đổi góc cần hiệu chỉnh riêng.

Nhịp theo dõi dùng timestamp nguồn của MP4 và đồng hồ đơn điệu lúc đọc RTSP. `frame_rates` trong log ghi FPS nguồn, FPS xử lý và số frame đọc bị bỏ qua giữa hai frame AI đã xử lý. Hai FPS là số đo của lượt thử và chỉ dùng theo dõi hiệu năng. Ngưỡng thời gian sử dụng trực tiếp timestamp. Số frame bỏ của báo cáo không nhìn thấy phần rớt trước đầu đọc hoặc trước frame đầu của lượt đo.

Chế độ thử chỉ hoạt động khi đặt `ENABLE_BEHAVIOR_TRACKING=1`. Script Docker bên dưới truyền biến đó vào một container mới. Máy chạy 18082 dùng cấu hình hiện có. Giao diện chỉnh theo camera, chính sách hợp đồng quản trị 2.1, các luật mới và triển khai sản phẩm nằm ở các bước sau. ByteTrack buffer, cửa sổ vote class và số frame ghép/tách `person_moto` hiện vẫn theo thiết kế cũ. Khi có các ứng viên mơ hồ, chế độ thử chọn cấp ID mới. Điều này ưu tiên tránh gán nhầm nhưng có thể làm tăng số ID tách.

## Kiểm tra nhanh trên Windows

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\ai-worker'
& '.\.venv\Scripts\python.exe' -m pytest -q tests/unit/test_track_state_manager.py tests/unit/test_behavior_config.py tests/unit/test_video_source.py tests/integration/test_runtime_session.py
```

Các ca đối chứng có 4, 5, 15, 30 FPS, ngưỡng 1/1,5/2 giây, mất dấu, bước nhảy frame, ứng viên mơ hồ, thay độ phân giải cùng góc, phiên mới và đồng hồ lịch RTSP nhảy lùi. Suite đầy đủ đạt 197 test, đã bật `RUN_MULTI_CAMERA_MODEL=1`. Coverage tổng hợp cho `track_state_manager`, `behavior_config` và `runtime` là 86,83%. `validate_contracts.mjs` và `validate_fe_spec.mjs` đạt.

## Kiểm tra thêm bằng video thật

```powershell
& 'C:\Users\LECOO\.cache\codex-runtimes\codex-primary-runtime\dependencies\native\powershell\pwsh.exe' -NoProfile -File 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\tools\validate_coordattn_model.ps1' -AllBusiness -BehaviorTracking
```

Script dùng thư mục kết quả riêng, container Docker không có mạng và volume media test riêng. Đọc `docker.log` và `result.json` trong thư mục mà `ai-worker/.runtime/behavior-tracking-video-current.txt` trỏ tới. Thử trên các đoạn video hiện có kiểm tra khả năng chạy xuyên pipeline và đo FPS. Việc so sánh tỷ lệ ID switch hoặc nối nhầm giữa ba ngưỡng trên cảnh thật cần dữ liệu có nhãn danh tính theo frame. Ca RTSP ở bước này dùng nguồn giả trong test.

Lượt `20261128114136_97da2ef8` chạy chế độ thử ở 1,5 giây bằng CUDA. Bảy video, 120 frame đầu mỗi video, tổng 840 frame. Pipeline tạo 5 clip H.264. Các số dưới đây đo lần lượt trên từng đoạn, không phải benchmark 7 camera đồng thời.

| Video theo thứ tự chạy | FPS nguồn đo từ timestamp | FPS AI xử lý |
|---|---:|---:|
| Mẫu 1 | 25,000 | 10,732 |
| Mẫu 2 | 25,000 | 15,068 |
| Business 1 | 18,594 | 19,044 |
| Business 2 | 18,889 | 19,326 |
| Business 3 | 19,371 | 19,777 |
| Business 4 | 18,450 | 18,965 |
| Business 5 | 4,677 | 4,700 |

Nguồn MP4 đọc tuần tự, 0 frame bỏ trong lượt đo này. Ca kiểm thử mô phỏng có bước nhảy số frame.
