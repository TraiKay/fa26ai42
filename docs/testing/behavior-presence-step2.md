# Bước 2. Hiện diện lâu toàn camera

Chế độ thử đọc `config/behaviors.yaml` phiên bản `1.1.0`. Mặc định đếm người trên toàn khung, ngưỡng 60 giây. Khi đủ thời gian, worker tạo một ID lượt, cung cấp khung người và đồng hồ để hiển thị vàng. Sau đó vẫn đếm dưới cùng ID lượt. Xe máy và xe các loại không làm phát sinh lượt hiện diện lâu. Với cặp `person_moto`, worker đọc phần quan sát người gốc một lần và loại snapshot giữ lại chỉ vì che khuất.

Đồng hồ dựa trên timestamp nguồn. Khi không thấy người ở một frame hoặc khoảng giữa hai lần quan sát vượt 1 giây, phần gián đoạn không được cộng vào đồng hồ. Mất hơn 2 giây thì kết thúc lượt. Nếu ID đã đổi sang track mới, đồng hồ của track mới tính lại. Hết file, dừng camera hoặc kết thúc phiên cũng đóng lượt. Ca nguồn trực tiếp dùng clock đơn điệu và kiểm tra hết hạn cả khi không có frame mới.

Luật toàn khung và lảng vảng ROI có công tắc riêng. Trong kiểm thử, một camera nhận ghi đè `config.behaviors.presence`, `config.behaviors.roi_loitering` theo cùng cấu trúc đã duyệt. Khi cả hai bật, người có thể đủ 60 giây toàn camera rồi tiếp tục đủ thời gian của ROI sau khi bước vào vùng. API và form chỉnh công tắc sẽ được nối ở bước tích hợp. Hình và lịch sử sản phẩm 18082 chưa được áp dụng ở bước này.

## Kiểm tra nhanh

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\ai-worker'
& '.\.venv\Scripts\python.exe' -m pytest -q tests/unit/test_long_presence.py tests/integration/test_runtime_long_presence.py tests/integration/test_person_moto_occlusion_publish.py
& '.\.venv\Scripts\python.exe' '.\scripts\preview_long_presence.py'
```

Mở `ai-worker/.runtime/long-presence-step2/index.html` trong trình duyệt để xem trước ngưỡng, đúng 60 giây và sau 64 giây. Bản xem này dùng track mô phỏng chạy qua bộ luật thật. Khung xe giữ màu thường.

## Kết quả

- Suite AI: 208 test đạt với `RUN_MULTI_CAMERA_MODEL=1`. Coverage của bộ luật mới và bộ đọc cấu hình là 91,57%.
- Các test dùng 4, 5, 15 và 30 FPS. Test tích hợp chạy nguồn mô phỏng 64 giây, xác nhận camera mặc định, ngưỡng riêng 62 giây và hai công tắc độc lập. Kiểm tra giữ ID và thời lượng từ start tới EOF, loại xe khỏi luật, giữ ảnh và hợp đồng Live v1 cho khách cũ.
- Chạy thêm YOLOv10 CoordAttn và ByteTrack thật qua CUDA, lặp một ảnh lấy từ video mẫu để mô phỏng một người ở yên trong 64 giây với timeline 4 FPS. Tổng 257 frame. Lượt bắt đầu ở frame 241, đúng 60 giây, và kết thúc ở 64 giây với cùng ID. Kết quả lưu ở `ai-worker/.runtime/long-presence-step2/runtime-accc909f/result.json`. Ca lặp ảnh chỉ xác nhận khung thời gian và kết nối pipeline, chưa đo tracking qua di chuyển và che khuất thực tế kéo dài.
- `validate_contracts.mjs` và `validate_fe_spec.mjs` đạt.
