# Lựa chọn tái sử dụng Task 02

## Copy và cô lập

| Nguồn | Phần giữ lại | Phần bắt buộc loại bỏ hoặc thay thế |
|---|---|---|
| `src/core/detector.py` | `Detection`, detector interface, Ultralytics adapter | Mapping 19 class và mặc định YOLOv8 hard-code |
| `src/core/tracker.py` | `TrackedObject`, tracker interface, ByteTrack adapter, position history | Mapping 19 class; class mapping phải được inject từ config |
| `src/core/track_history_manager.py` | Track history, class observation, canonical ID recovery | U-turn, violation state, biển số, OCR và stationary rule |
| `src/core/zone_manager.py` | Polygon ROI, foot-point containment và zone lookup | `lane_control`, `direction_control`, wrong-lane/wrong-way và class mapping giao thông |
| `src/engines/debounce.py` | Ý tưởng candidate/confirmation theo thời gian | Tên violation và `time.time()` ẩn; timestamp phải do caller truyền |
| `src/utils/geometry.py` | Point-in-polygon, anchor, vector, angle và IoU | Shapely ở seam geometry; dùng implementation cục bộ để test không cần I/O/dependency ngoài |
| `src/utils/zone_drawer.py` | Scale, parse, serialize và cập nhật polygon | Form field sai làn/ngược chiều |
| `src/pages/zone_drawing_page.py` | Đọc frame, vẽ polygon và transform tọa độ | UI lane/direction, danh sách 19 class và thao tác đổi tên file tạm |
| `src/output/evidence_cropper.py` | Crop bbox, padding, lưu ảnh theo session | Thuật ngữ violation đổi thành event; clip lifecycle để Task 04 |
| `src/output/video_writer.py` | Open/write/close MP4 writer | Không có phần traffic-specific |
| `src/output/visualizer.py` | Vẽ zone, bbox, track và label | Rule-engine, biển số, lane color và violation type giao thông |
| `src/utils/logger.py` | Interface `get_logger` dùng chung | Loguru global side effect; dùng logging chuẩn và cấu hình ở entrypoint sau |

## Test

- Copy và chuyển `tests/test_geometry.py` sang import package mới.
- Copy ý tưởng ROI từ `tests/test_zone_manager.py`, thay fixture lane/direction bằng intrusion/restricted/loitering.
- Không copy `tests/test_motion_classifier.py`: toàn bộ scenario là stopping/crossing/wrong-way, ngoài phạm vi FA26AI42.

## Ranh giới Task 02

Task này tạo candidate cô lập và test seam geometry/ROI. Model loading, ByteTrack runtime, hợp nhất TrackStateManager, event lifecycle và UI calibration hoàn chỉnh vẫn thuộc Task 03, 04 và 06.
