# DMO1 — Kiểm tra nguồn Replay ngày 28/11/2026

Đã kiểm lại bộ thử ngoại tuyến CoordAttn `20261127164426_545b343d`. Trong bảy MP4 đầu vào, kết quả đã lưu có năm clip bằng chứng H.264. Cả năm phát được trong Chrome và tua được đến giữa clip. Nguồn ảnh là video thật của bộ thử. Các sự kiện được pipeline sinh khi chạy luật Xâm nhập với ROI thử phủ toàn khung. Các clip này là ứng viên nội bộ cho buổi Demo.

## Kiểm kê bộ clip

| Clip | Loại sự kiện do pipeline sinh | Khung hình | Thời lượng | Mốc ảnh chụp trong clip | Cách dùng đề xuất |
|---|---|---|---|---|---|
| `video-01` | Xâm nhập · Người | 1920×1080 · 120 khung | 4,793 giây | 0,998596 giây, khung có chỉ số 25 tính từ 0 | Ứng viên chính. Phát clip, tua tới ảnh chụp và mở ảnh bbox. |
| `video-03` | Xâm nhập · Xe máy | 640×360 · 120 khung | 6,494 giây | Chưa xác nhận, các khung gần giống nhau | Phát/tua thường và ảnh bbox riêng. |
| `video-04` | Xâm nhập · Xe máy | 640×360 · 120 khung | 6,468 giây | Chưa xác nhận, các khung gần giống nhau | Phát/tua thường và ảnh bbox riêng. |
| `video-05` | Xâm nhập · Xe máy | 640×360 · 120 khung | 6,317 giây | Chưa xác nhận, khung gần nhất thay đổi theo độ phân giải đối chiếu | Phát/tua thường và ảnh bbox riêng. |
| `video-07` | Xâm nhập · Người | 640×360 · 52 khung | 13,027 giây | 4,509506 giây, khung có chỉ số 18 tính từ 0 | Ứng viên dự phòng. Phát clip, tua tới ảnh chụp và mở ảnh bbox. |

`video-02` và `video-06` có nguồn MP4 nhưng lượt thử này không tạo clip hoặc sự kiện. Bảng trên không gán lại loại sự kiện của bất kỳ clip nào.

Hash SHA-256 của MP4 và JPEG, tọa độ bbox tại thời điểm chụp, kết quả trình duyệt và điểm so khớp nằm trong [báo cáo JSON](../../docs-ai/designs/demo-console-20261128/replay-source-audit.json). Đường dẫn `clip` và `capture.file` trong JSON tính từ `reuse_project/ai-worker/.runtime/coordattn-video/20261127164426_545b343d`.

## Mốc tua được đối chiếu thế nào

1. Ghép clip với bản ghi start/end theo cùng UUID sự kiện. Đọc ảnh `full.jpg` và bbox từ metadata ảnh chụp. Kiểm tra kích thước ảnh và video trùng nhau, bbox nằm trong khung.
2. Giải mã các khung MP4. So sánh ảnh chụp với từng khung theo sai số trung bình pixel xám ở hai kích thước 96×54 và 192×108. Chỉ giữ mốc khi cùng một khung đứng đầu ở cả hai lần, sai số trung bình tối đa 2 và sai số khung thứ hai cao hơn ít nhất 20% ở cả hai lần. Ngưỡng này chỉ dùng để phân loại độ rõ khi đối chiếu ảnh trong audit.
3. Lấy thời gian trình bày của khung đó từ FFprobe. Mở lại chính MP4 trong Chrome, kiểm tra phát, tua giữa clip và `seeked` tại mốc được giữ. Chrome đã đi tới cả hai mốc.

Mốc này xác định vị trí **ảnh chụp** bằng so khớp hình ảnh độc lập trên clip. Nó không phải timestamp gốc đã lưu trong MP4 hoặc đánh giá độ chính xác của model. Với ba clip mơ hồ, báo cáo lưu các khung gần nhất để đối chiếu, còn `event_seek_seconds` để trống.

## Quyết định dữ liệu cho ba kịch bản

| Kịch bản | Ứng viên ở mốc này | Hiển thị dự kiến |
|---|---|---|
| Xâm nhập | `video-01` chính, `video-07` dự phòng | Clip ngoại tuyến và ảnh bbox đã đối chiếu. Có thể cung cấp **Tua tới ảnh sự kiện** tại mốc ước lượng đã kiểm tra. Khi trình diễn clip cho người khác, chủ dự án chọn nguồn được phép chia sẻ. |
| Vi phạm vùng cấm | Chưa có clip tương ứng trong bộ lưu | Dùng kịch bản ghi nhãn **Mô phỏng** cho preview cho đến khi có clip phù hợp. |
| Lảng vảng | Chưa có clip tương ứng trong bộ lưu | Dùng kịch bản ghi nhãn **Mô phỏng** cho preview cho đến khi có clip phù hợp. |

Nguồn lưu hiện có chỉ chứa `events.json` và `live-frame.json` cuối của từng video. Clip encoder ghi frame nguồn, còn bbox bằng chứng lưu riêng ở ảnh chụp. Vì vậy **0/5 clip có timeline tracking đồng bộ đã lưu**. Với clip thật từ bộ này, chỉ bật video, mốc tua đã kiểm tra và ảnh bbox tĩnh. Chế độ Focus/bộ lọc/vệt theo từng khung cần fixture mô phỏng tương ứng hoặc bộ dữ liệu theo thời gian xuất trong một lần xử lý ngoại tuyến riêng.

## Lệnh kiểm tra lại

Yêu cầu môi trường đã dùng gồm Chrome 158.0.8127.88, Node/Playwright cục bộ và FFmpeg/FFprobe trên PATH. Lệnh đọc năm clip, phát/tua bằng Chrome headless rồi in JSON. Nó không ghi lại báo cáo nguồn và không kết nối 18082.

```powershell
node 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\frontend\tools\check_demo_replay_sources.mjs'
```

DMO1 đã hoàn tất phần kiểm kê và xác minh. DMO2 chưa bắt đầu. Không sao chép clip vào gói frontend trong lượt kiểm tra này.
