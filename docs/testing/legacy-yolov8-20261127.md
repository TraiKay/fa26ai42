# YOLOv8 dự án cũ — copy và thử riêng Docker, 27/11/2026

## Kết quả

Đã copy nguyên byte model/vehicle/yolov8n-vehicle/yolov8n-vehicle.pt của project cũ sang **reuse_project/models/yolov8n-vehicle.pt**.22525162 byte; SHA256 **cc2802a8ebab88e0d349765b94eda03015f99ed82d998abac2a02b403e399533**. File gốc và hai bản YOLOv10 giữ nguyên, không ghi đè/xóa.

Weights YOLOv8 nạp và inference được trong image AI đang có fa26ai42-task04-policy:20261126, IDsha256:bc93d6f09d8de7c5e2596e5ddff7f89c2b97a3da7e3cabef3b62fbf61154e65f. Ultralytics8.4.189, PyTorch2.7.1+cu128, cuda:0/NVIDIA GeForce RTX5060 Laptop GPU;11142953 tham số. Tên file được giữ theo dự án cũ; không suy ra biến thể kiến trúc chỉ từ hậu tố tên file.

Đã chạy120 frame cho mỗi video mẫu, tổng240 frame. Hai preview H.2641920×1080 được decode đủ120 frame/clip, Chrome158.0.8127.88 phát/tua được. Không cài package, build image hoặc kết nối DB/Redis. Container test riêng tắt mạng, rootfs read-only, chỉ output test được ghi; Live18082 không đổi cấu hình/model hoặc restart.

| Video mẫu đã có trong reuse_project/media/samples | Kết quả |
|---|---|
| BEN DINH CAM 102_2026_01_15_6AM_46_27.mp4 |120 frame;236 bbox person_moto và1 bbox bicycle cộng qua các frame; clip4,793260 giây |
| BEN DINH CAM 102_2026_01_21_8PM_22_20.mp4 |120 frame;34 bbox car cộng qua các frame; clip4,790588 giây |

Các số bbox trên **không phải số đối tượng duy nhất**. Đây là thử khả năng nạp/chạy/hiển thị, không có tracking, ROI/event pipeline hoặc nhãn chuẩn để tính mAP/precision/recall. Dữ liệu chỉ dùng phát triển; trùng tập train hay không là UNKNOWN. Thời gian trong JSON gồm vẽ và encode, GPU còn chạy dịch vụ khác, không phải benchmark.

## Mapping phải xử lý trước khi dùng Live

Weights có19 class, metadata thực tế là nguồn ID/tên. classes.txt cũ dùng no_signal nhưng weights dùng no_signal_light; thử này không dùng file text đó để gán nhãn.

| Loại | ID native YOLOv8 | ID canonical hệ thống |
|---|---:|---:|
| moto |9 |0 |
| truck |8 |1 |
| bus |7 |2 |
| person |4 |3 |
| car |6 |4 |

9 unit tests cho mapping theo tên đã đạt, bao gồm identity mapping, thiếu class, trùng tên và không tự gán person_moto sang loại khác. Bảng mapping chỉ được xác minh/ghi báo cáo ở bước này; preview vẽ nguyên19 native classes.

**Native5 là person_moto.** Video ban ngày cho thấy class này chiếm phần lớn bbox, nên lọc chỉ5 class trên sẽ mất thông tin người đi xe máy. Cần chốt adapter/mapping và cách giữ semantic person_moto trước khi chuyển Live, giữ ID canonical nhất quán. Config hiện đòi5 class có ID liên tiếp từ0, detector còn dùng trực tiếp các ID này để lọc model; không thể chỉ trỏ path YOLOv8 rồi giữ mapping YOLOv10.

Không sửa config/ai.yaml, model_chain, models/manifest.json, schema DB, Event JSON hoặc thuật toán tracking trong bước thử. Cấu trúc cấu hình mới nếu cần cho adapter phải được trình chủ dự án duyệt trước.

## Bạn xem và chạy lại

Artifact cuối: ai-worker/.runtime/legacy-yolov8/20261127090925_71f3d7fb/. Mỗi video-01/video-02 có preview.mp4, first-frame.jpg, result.json, encoder.log. Root có result.json/run.json/docker.log/browser-playback.json. Pointer ai-worker/.runtime/legacy-yolov8-current.txt. Lượt lỗi import đầu được giữ riêng, không ghi đè/xóa.

Chạy từ bất kỳ working directory, dùng PowerShell7 đã có; cần Docker Desktop/GPU đang hoạt động:

```powershell
& 'C:\Users\LECOO\.cache\codex-runtimes\codex-primary-runtime\dependencies\native\powershell\pwsh.exe' -NoProfile -File 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\tools\validate_legacy_yolov8.ps1'
node 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\frontend\tools\check_legacy_yolov8_preview.mjs'
```

Runner tạo container/thư mục mới mỗi lượt và giữ lại khi kết thúc. Image ID/model SHA được khóa, hai nguồn mẫu đọc từ reuse_project. Lần smoke đầu thiếu PYTHONPATH khi mount script ngoài thư mục app; runner đã khai báo PYTHONPATH=/workspace/ai-worker riêng cho container test. Lượt cuối đạt, không sửa app hoặc cài thư viện để xử lý lỗi đường dẫn.

Báo cáo tổng hợp docs-ai/designs/legacy-yolov8-20261127-results.json. Dừng ở thử riêng và bàn giao clip; bước tiếp theo là phương án adapter/semantic và duyệt cấu hình trước khi đưa lên Live. YOLOv10 mới vẫn chờ mã CoordAttn.
