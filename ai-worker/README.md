# AI Worker

## IA3 cảnh báo độc lập — source 29/11/2026

Source mặc định dùng events config 3.0.0. Cooldown tính từ start theo camera, phiên, ROI, loại và toàn bộ canonical ID, để hai người không chặn cảnh báo của nhau. Parser tiếp tục đọc v1/v2. 283 test AI đạt, một smoke model opt-in bỏ qua. Ba module sửa đạt 100% dòng/nhánh. [Hướng dẫn IA3](../docs/testing/individual-alerts-ia3-20261129.md).

Chưa triển khai source/config mới lên 60381/18082. Giữ tracker/model và các ngưỡng đã lưu. Các ghi chú runtime 2.0 ở dưới là lịch sử. Không đưa riêng config 3 vào worker cũ hoặc đổi bundle khi chưa có bước triển khai đồng bộ.

- Thử nối lại canonical ID theo timestamp và đo hiện diện lâu với `ENABLE_BEHAVIOR_TRACKING=1` và `config/behaviors.yaml`. Log `frame_rates` tách FPS nguồn và FPS xử lý. Xem [cách kiểm tra bước 1](../docs/testing/behavior-tracking-step1.md) và [bước 2](../docs/testing/behavior-presence-step2.md).
- Luật thử người ở gần xe dùng cùng cờ, bật riêng cho ROI có lịch. Xem [kiểm tra bước 3](../docs/testing/behavior-near-moto-step3.md).
- Luật thử tụ tập xét nhóm từ ba người đứng gần trên toàn khung và tùy chỉnh theo camera. Xem [kiểm tra bước 4](../docs/testing/behavior-gathering-step4.md).

**Model đang chạy18082, 28/11/2026:** YOLOv10 SHA a57ea975.../2 CoordAttn. `app/detection/model_loader.py` dùng chung cho detector và runtime, đăng ký đúng custom class trước YOLO; log receipt ra stderr. Giữ class mapping0–4. Sửa snapshot base của person_moto trong grace che khuất, giữ canonical ID và association hiện có.164 test và7 video/840 frame đạt; [kết quả/cách kiểm tra](../docs/testing/coordattn-model-20261128.md). Image AI không đổi; overlay sản phẩm bind app/models read-only. Các ghi chú “deployment chưa nâng” bên dưới là lịch sử trước cutover.

Task 2 đã bổ sung ảnh raw toàn khung cùng bbox/kích thước/captured_at tại frame start; update/end giữ descriptor. Ảnh/clip được công bố sau ghi hoàn chỉnh; lỗi media không làm mất event. Crop API cũ tiếp tục hoạt động. Clip mới dùng H.264/MP4 yuv420p để Chrome phát/tua; image Linux ghim FFmpeg 7:5.1.9-0+deb12u1, Windows dùng encoder H.264 có sẵn. File .part không phải bằng chứng sẵn sàng. Legacy clip mp4v chưa tự chuyển đổi.

Xem ../docs/testing/alerts-task-02-media.md và chạy ../tools/validate_task02_media.ps1 -DockerSmoke. Mức độ/cooldown mới đã có trong source Task 4; file config trong source đã chuyển version 2.0.0 ở Task 4; deployment cũ chưa nâng.

Phạm vi: video source, detector, ByteTrack, track state, ROI, SecurityEventEngine, risk score, snapshot, event clip, Security Event Redis publisher và latest live-frame publisher.

`app/live/live_frame_publisher.py` ghi atomic JPEG vào `MEDIA_ROOT/live/{camera_id}/latest.jpg`, giới hạn tần suất bằng `LIVE_FRAME_MAX_PUBLISH_FPS` và chỉ đưa JSON metadata `live-frame-v1` vào Redis. JPEG quality dùng `LIVE_FRAME_JPEG_QUALITY`; Redis key dùng `REDIS_LIVE_FRAME_PREFIX:{camera_id}`.

Không chứa backend HTTP, database access, React hoặc bí mật triển khai.

Entry point triển khai là `python -m app.runtime`. Backend exporter cung cấp camera, ROI và revision qua Redis. Runtime xử lý đồng thời tối đa tám camera đang bật theo thứ tự tạo, dùng chung trọng số YOLO và giữ tracker, ROI, sự kiện, bằng chứng và phiên riêng cho từng camera, áp dụng tọa độ ROI theo kích thước frame và dùng lại detector, tracker, event engine, evidence manager, live publisher. MP4 chạy một lượt. Thay đổi cấu hình tạo phiên xử lý mới. Xem `../infra/README.md` để khởi động bằng Compose.

Chế độ mô phỏng cục bộ có SIMULATE_VIDEO_LOOP=1 trong overlay preview-camera-wall.yaml. Hết mỗi MP4, worker đóng phiên, hoàn tất bằng chứng và tạo phiên mới để phát lại. Khi bỏ biến này hoặc đặt 0, MP4 chạy một lượt như trước.

Với MP4 lặp và hai cờ hành vi đang bật, trình đọc phát theo timestamp nguồn và chỉ giữ một khung đã đến hạn cho suy luận. Khung mới thay khung chờ khi worker bận. Frame sequence, timestamp nguồn và phiên tracking tiếp tục đi cùng ảnh. Log `frame_rates` ghi số frame bỏ qua và độ trễ xử lý cao nhất trong phiên. Clip sự kiện cũ dùng FPS trung bình của các ảnh đã lấy mẫu để giữ thời lượng. Khi tắt ghi clip, worker chỉ giữ một ảnh để chụp bằng chứng.

Task 4 (26/11/2026): source/test đã có effective/CAS config 2.0.0, mức cố định global theo loại mặc định HIGH, cooldown vùng tính từ start giữ qua phiên trong process và form/banner. Những ghi chú chờ Task 4 phía trên là lịch sử. Hướng dẫn: docs/testing/alerts-task-04-policy.md (tính từ reuse_project). Deployment 18082 chưa nâng; không gửi cấu hình mới cho worker cũ chưa nâng đồng bộ.
