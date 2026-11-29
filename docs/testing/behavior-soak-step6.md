# Bước 6 — Đo tải theo dõi hành vi

## 1. Dữ liệu và điều kiện đo

Chạy trong Docker worker thử riêng với YOLOv10 CoordAttn, PyTorch 2.7.1+cu128, Ultralytics 8.4.189 và RTX 5060 Laptop GPU. Checkpoint SHA-256 bắt đầu bằng a57ea975. Redis dùng DB 14 và khóa riêng. JPEG và clip thử dùng một volume Docker riêng. Worker hạn mức 6 CPU và 3 GiB RAM. Bản chính 18082 cùng dùng GPU của máy.

Năm MP4 được đối chiếu SHA-256 với nguồn WSL do chủ dự án chỉ định. Video có kích thước 640 × 360, thời lượng 17,95–195,15 giây, FPS trung bình khoảng 4 hoặc 18,48–19,00. Đợt chạy 4 camera dùng bốn file lớn nhất. Đợt 8 camera dùng cả năm và lặp ba nguồn. Mỗi file khi hết sẽ quay lại đầu với phiên tracking mới. Thời gian khởi động ổn định là 30 giây sau khi đủ luồng. Lấy mẫu cách nhau 5 giây.

Đợt thử bật cả ba luật hành vi. Người ở gần xe dùng ROI toàn khung và lịch 00:00–23:59 để kiểm tra tải. Worker vẫn phát bản tin an ninh v1. Ghi bằng chứng an ninh cũ tắt trong benchmark để giới hạn I/O, bằng chứng hành vi vẫn bật. Giữ các ngưỡng hành vi đã duyệt.

## 2. Hiệu năng hệ thống

| Phép đo | 4 camera | 8 camera |
| --- | ---: | ---: |
| Thời gian đo ở FPS nguồn | 1.800,20 giây | 120,02 giây |
| Số lần lấy mẫu | 360 | 24 |
| Có khung và ID khung mới so với lần lấy mẫu trước | 1.440/1.440 | 192/192 |
| FPS xử lý trung vị của các nguồn khoảng 19 FPS | 16,99–17,16 | 7,35–11,14 |
| FPS xử lý trung vị của nguồn khoảng 4 FPS | 4,19 | 4,16–4,21 |
| Độ trễ tích lũy cao nhất so với timeline video | 35,26 giây | 90,18 giây |
| RAM container trung vị / đỉnh | 2.491 / 3.071 MiB | 2.987 / 3.068 MiB |
| CPU container trung vị / đỉnh | 117,94% / 184,22% | 126,09% / 130,17% |
| GPU toàn máy trung vị / đỉnh | 63% / 68% | 62% / 66% |
| VRAM toàn máy trung vị / đỉnh | 3.564 / 3.977 MiB | 4.000 / 4.202 MiB |
| HTTP 18082 /health | 360/360 phản hồi 200 | 24/24 phản hồi 200 |

Docker tính 100% CPU theo một nhân logic. GPU và VRAM là số liệu toàn máy, gồm cả bản chính. Worker thử thoát mã 0, không có cờ OOM. Các số FPS nguồn và FPS xử lý lấy từ log từng phiên. Trong ca MP4 không ghi nhận frame bị worker bỏ qua, nên khi FPS xử lý thấp hơn FPS đầu vào, khung hình có thể dồn lại dù luôn tìm thấy ảnh mới lúc lấy mẫu.

Độ trễ tích lũy là chênh lệch giữa thời gian xử lý đã qua theo đồng hồ đơn điệu của worker và thời gian đã qua trên video, đều tính từ khung xử lý đầu tiên của phiên. Chỉ số này không tính độ trễ ban đầu hay thời gian truyền tới trình duyệt. Ở lượt đo ngắn 60 giây mỗi bố cục, mức tích lũy cao nhất lần lượt là 10,98 và 62,53 giây, xác nhận xu hướng tăng khi thêm camera.

Thử trừ timestamp phát mô phỏng khỏi thời điểm đọc metadata cho ra mẫu âm cả với giờ Windows (365/1.440 mẫu ở 4 camera và 43/192 ở 8 camera) và giờ Redis cùng Docker (11/48 và 22/96 ở lượt đo ngắn). Vì vậy báo cáo giữ các số tuổi khung để chẩn đoán và dùng độ trễ tích lũy ở bảng trên cho kết luận. Chưa đo độ trễ đến màn hình trình duyệt.

## 3. Đầu ra và độ chính xác

- Kiểm 4 JPEG đã đọc trực tiếp từ worker với metadata đi kèm. JPEG giải mã 640 × 360 và marker trong ảnh khớp phiên cùng sequence. Mỗi camera đồng thời có metadata Live v1.
- 1.756 bản tin an ninh khớp schema v1, gồm 402 lần bắt đầu xâm nhập với ROI thử toàn khung. 90 bản tin hành vi tạo 36 lượt hiện diện lâu, đều có end và thứ tự hợp lệ. Giữ danh sách Redis đầu ra để đối chiếu.
- Kiểm đủ 36 ảnh toàn khung và 36 clip thử trong volume. FFprobe đọc được H.264/yuv420p, thời lượng 9,25–14,00 giây, dưới giới hạn 15 giây.
- Nguồn video phát triển chưa có nhãn. Trong lượt đo, worker chỉ phát sinh lượt hiện diện lâu. Chưa đánh giá precision, recall, FP/FN, mAP hoặc ID switch trên video nghiệm thu. Các bước trước có ca quy tắc với cảnh kiểm soát cho cả ba hành vi.
- Luồng UI và xử lý cảnh báo qua Dashboard đã kiểm trên bản thử riêng ở bước 5. Đợt đo tải lần này đến đầu ra Redis và volume. Chưa thử gửi Telegram/email hoặc làm khảo sát người dùng.

## 4. Kiểm tra lại

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project'
$reportDir = '.\ai-worker\.runtime\behavior-step6\7c143884310543fdb079c3fd6fc208e9'
Get-Content -Raw (Join-Path $reportDir 'assessment-timeline.json')
Get-Content -Raw (Join-Path $reportDir 'media-audit.json')
node '.\tools\validate_contracts.mjs'
node '.\tools\validate_fe_spec.mjs'
```

Chạy lại 30 phút với 4 camera và 2 phút với 8 camera. Script tạo container, volume và thư mục kết quả riêng, dừng container thử khi đo xong và giữ log. Bản hiện tại dùng giờ Redis để đo tuổi khung.

```powershell
& '.\tools\start_behavior_soak.ps1' -Minutes 30 -EightCameraSeconds 120
$runDir = (Get-Content -Raw '.\ai-worker\.runtime\behavior-step6-current.txt').Trim()
& '.\backend\.venv\Scripts\python.exe' '.\tools\report_behavior_soak.py' $runDir
```

Bản đối chiếu ngắn nằm ở `ai-worker/.runtime/behavior-step6/7560ddd7341041d799531bf8014bd22f/assessment.json`. Chạy lại bằng `.\tools\start_behavior_soak.ps1 -CalibrationOnly -EightCameraSeconds 60`. Container thử đã dừng sau khi đo. Volume, log và kết quả được giữ lại.

## 5. Kết luận nghiệm thu

Worker chạy liên tục và có khung mới từ cả 4 và 8 nguồn ở tất cả lần lấy mẫu. Các file gần 19 FPS vẫn tích lũy độ trễ khi worker xử lý chậm hơn tốc độ phát. Vì vậy chưa đạt mục tiêu giám sát mượt ở FPS nguồn trên máy thử. Đề xuất bước kế tiếp đo và giới hạn lượng khung đưa vào suy luận theo thời gian nguồn, tránh tiếp tục xử lý hàng đợi khung cũ, rồi đo lại với 4 và 8 camera. Cần video có nhãn để đối chiếu tác động lên ba luật. Bản chính 18082 vẫn phục vụ D5.
