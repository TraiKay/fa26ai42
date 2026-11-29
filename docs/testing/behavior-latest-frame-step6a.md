# Bước 6A — Ưu tiên khung mới trong MP4 mô phỏng

## Thay đổi

Trong chế độ MP4 lặp, khi `ENABLE_BEHAVIOR_TRACKING`, `ENABLE_BEHAVIOR_OUTPUT` và `SIMULATE_VIDEO_LOOP` đều bằng 1, nguồn video đọc theo timestamp MP4 và chỉ công bố khung mới nhất đã đến hạn. Khi worker bận, khung chưa được xử lý có thể nhường chỗ cho khung mới hơn. Số khung nguồn, timestamp và ID phiên được giữ để ghép ảnh Live và tính hành vi. MP4 chạy một lượt vẫn đọc tuần tự. RTSP tiếp tục dùng cơ chế đọc khung mới nhất đã có.

Khi tắt clip sự kiện an ninh, bộ đệm chỉ giữ một ảnh để chụp bằng chứng và giải phóng trạng thái lưu ảnh khi sự kiện kết thúc. Trong chế độ MP4 ưu tiên ảnh mới, clip an ninh dùng FPS trung bình theo mốc thời gian của các ảnh đã lấy mẫu. Cách này giữ tổng thời lượng xấp xỉ khoảng đã ghi. Nhịp từng khung trong clip có thể khác video nguồn.

## Kiểm thử

- 264 ca worker đạt, gồm smoke model 8 camera. Coverage theo nhánh gộp ba module runtime, video source và evidence manager đạt 90%. Evidence manager đạt 100%.
- Ca quá tải xử lý khung 1 và 7, bỏ qua 5 khung, phát đúng ảnh Live v2 và đo được 240 ms. MP4 không lặp xử lý đủ 7 khung.
- Ảnh của 4 camera đọc từ volume Docker thử khớp với metadata v2 theo JPEG marker, phiên và sequence. Validator hợp đồng và 15 nguồn FE_SPEC đạt.
- Ca ghi clip an ninh lấy ba ảnh ở 0, 0,4 và 0,85 giây từ nguồn 20 FPS. MP4 tạo ra đọc lại đủ ba ảnh với thời lượng 0,900 giây. OpenCV báo thử trình mã hóa libopenh264 không thành công trong ca native và vẫn hoàn tất qua đường ghi có sẵn.

## Đo lại với cùng bộ MP4

Dùng cùng image, YOLOv10 CoordAttn, các video lặp, ROI thử, Redis thử, volume riêng và giới hạn 6 CPU/3 GiB RAM như bước 6. Warm-up 30 giây. Đo 4 camera trong 30 phút và 8 camera trong 2 phút. Bản chính cùng dùng GPU. Hai lượt đều lấy mẫu mỗi 5 giây.

| Chỉ số | 4 camera trước → sau | 8 camera trước → sau |
| --- | ---: | ---: |
| Độ trễ tích lũy cao nhất theo timeline | 35,26 → 0,19 giây | 90,18 → 0,73 giây |
| FPS xử lý trung vị của nguồn gần 19 FPS | 16,99–17,16 → 16,85–16,91 | 7,35–11,14 → 7,54–8,11 |
| RAM container trung vị | 2.491 → 1.299 MiB | 2.987 → 1.380 MiB |
| RAM container cao nhất | 3.071 → 1.367 MiB | 3.068 → 1.389 MiB |
| Mẫu theo từng camera có khung mới, sau tối ưu | 1.440/1.440 | 192/192 |

Độ trễ tích lũy đo từ khung đã xử lý đầu tiên của mỗi phiên, theo cách tính ở bước 6. Log bổ sung đo thời gian từ mốc phát khung theo lịch đến cuối xử lý trong worker. Bốn phiên khởi động đầu tiên ghi nhận tối đa 10,37 giây trước mốc bắt đầu đo 4 camera. 108 phiên còn lại có mức cao nhất dưới 1 giây. Mức cao nhất ghi nhận ở đợt đo 8 nguồn là 0,80 giây theo chỉ số này. Chưa đo thời gian tới trình duyệt.

Đã giải mã đủ 42 JPEG toàn khung. FFprobe xác nhận đủ 42 clip H.264/yuv420p dài 7,00–14,50 giây. 106 bản tin hành vi theo đúng vòng đời tạo 42 lượt hiện diện lâu. Đợt thử cũng xác minh 2.106 bản tin an ninh v1. Worker thoát mã 0 và không bị OOM. Cổng chính trả HTTP 200 ở 384 lượt lấy mẫu.

## Giới hạn

Ở 8 camera, worker lấy khoảng 7,5–8,1 FPS từ các nguồn gần 19 FPS để giữ khung mới. Hành vi ngắn nằm hoàn toàn giữa hai khung xử lý có thể bị bỏ sót. Nguồn hiện có chưa gán nhãn nên số lượt phát hiện chỉ dùng kiểm tra đầu ra, chưa đối chiếu độ chính xác. Đợt 8 camera kéo dài 2 phút và cần được phân biệt với phép đo 30 phút ở 4 camera. Đo tải đi đến đầu ra worker, Redis và volume. Bản chính 18082 đang chạy D5.

## Chạy lại

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project'
Push-Location '.\ai-worker'
$env:RUN_MULTI_CAMERA_MODEL = '1'
& '.\.venv\Scripts\python.exe' -m pytest -q --cov=app.video.source --cov=app.media.evidence_manager --cov=app.runtime --cov-branch
Pop-Location
node '.\tools\validate_contracts.mjs'
& '.\tools\start_behavior_soak.ps1' -Minutes 30 -EightCameraSeconds 120
$run = (Get-Content -Raw '.\ai-worker\.runtime\behavior-step6-current.txt').Trim()
& '.\backend\.venv\Scripts\python.exe' '.\tools\report_behavior_soak.py' $run
```

Phần mềm và image thử dùng phiên bản đã có trong bước 6. Báo cáo cũ và artifact chạy mới nằm trong các thư mục riêng. [Phép đo trước khi tối ưu](behavior-soak-step6.md)

Kết quả hiện tại ở `ai-worker/.runtime/behavior-step6/a5bcb477cebe4c76acac884f39b54c89`. File `assessment.json` có số liệu theo camera và loại bản tin. File `media-audit.json` có kết quả kiểm tra ảnh, codec và thời lượng. File `manifest.json` giữ mã băm runtime, nguồn video và evidence manager.
