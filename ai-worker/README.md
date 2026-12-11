# AI Worker

Worker suy luận YOLOv10 + ByteTrack cho hệ thống FA26AI42. Phạm vi: video source, detector, ByteTrack, track state, ROI, SecurityEventEngine, risk score, snapshot, event clip, Security Event Redis publisher và latest live-frame publisher.

Source mặc định dùng events config 3.0.0; parser tiếp tục đọc được v1/v2. Cooldown tính từ start theo camera, phiên, ROI, loại và toàn bộ canonical ID. Behavior engine gồm `long_presence`, `person_near_moto` và `gathering`, bật qua `ENABLE_BEHAVIOR_TRACKING=1` cùng `config/behaviors.yaml`.

`app/live/live_frame_publisher.py` ghi atomic JPEG vào `MEDIA_ROOT/live/{camera_id}/latest.jpg`, giới hạn tần suất bằng `LIVE_FRAME_MAX_PUBLISH_FPS` và chỉ đưa JSON metadata `live-frame-v1` vào Redis. JPEG quality dùng `LIVE_FRAME_JPEG_QUALITY`; Redis key dùng `REDIS_LIVE_FRAME_PREFIX:{camera_id}`.

Không chứa backend HTTP, database access, React hoặc bí mật triển khai.

## Chạy

Entry point triển khai là `python -m app.runtime`. Backend exporter cung cấp camera, ROI và revision qua Redis. Runtime xử lý đồng thời tối đa tám camera đang bật theo thứ tự tạo, dùng chung trọng số YOLO và giữ tracker, ROI, sự kiện, bằng chứng và phiên riêng cho từng camera, áp dụng tọa độ ROI theo kích thước frame và dùng lại detector, tracker, event engine, evidence manager, live publisher. MP4 chạy một lượt. Thay đổi cấu hình tạo phiên xử lý mới. Xem `../infra/README.md` để khởi động bằng Compose.

Chế độ mô phỏng cục bộ có `SIMULATE_VIDEO_LOOP=1` trong overlay preview-camera-wall.yaml. Hết mỗi MP4, worker đóng phiên, hoàn tất bằng chứng và tạo phiên mới để phát lại. Khi bỏ biến này hoặc đặt 0, MP4 chạy một lượt như trước.

Với MP4 lặp và hai cờ hành vi đang bật, trình đọc phát theo timestamp nguồn và chỉ giữ một khung đã đến hạn cho suy luận. Khung mới thay khung chờ khi worker bận. Frame sequence, timestamp nguồn và phiên tracking tiếp tục đi cùng ảnh. Log `frame_rates` tách FPS nguồn và FPS xử lý, ghi số frame bỏ qua và độ trễ xử lý cao nhất trong phiên. Clip sự kiện cũ dùng FPS trung bình của các ảnh đã lấy mẫu để giữ thời lượng. Khi tắt ghi clip, worker chỉ giữ một ảnh để chụp bằng chứng.

Clip mới dùng H.264/MP4 yuv420p để Chrome phát/tua; image Linux ghim FFmpeg 7:5.1.9-0+deb12u1, Windows dùng encoder H.264 có sẵn. File `.part` không được tính là bằng chứng sẵn sàng. Ảnh/clip được công bố sau khi ghi hoàn chỉnh; lỗi media không làm mất event.

## Model

Model chạy là YOLOv10 với CoordAttention, tải qua `app/detection/model_loader.py` dùng chung cho detector và runtime, đăng ký custom class trước YOLO và log receipt ra stderr. Class mapping `0:moto`, `1:truck`, `2:bus`, `3:person`, `4:car`. Manifest checksum nằm ở `../models/manifest.json`; xác minh bằng `scripts/verify_model.py`, xuất ONNX bằng `scripts/export_onnx.py`.

## Kiểm thử

```powershell
uv sync --group dev
uv run pytest
```
