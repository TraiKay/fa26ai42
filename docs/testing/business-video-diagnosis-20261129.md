# Kiểm tra video thật và sửa nối ID trên bản thử 60381

## Kết quả

Đợt kiểm tra ngày 29/11/2026 dùng tám file trong `media/bussiness-test`, model YOLOv10n có hai lớp CoordAttn và ROI do chủ dự án vẽ. Chủ dự án chọn tạo ROI toàn khung và bật lịch cả ngày cho hai camera gần xe.

| Camera | Thay đổi tại 60381 và kết quả |
| --- | --- |
| CAM 01 | Người có điểm chân trong ROI liên tục tối đa 0,6 giây ở lần phát lại. Ngưỡng chống nhiễu 0,5 giây tạo được một sự kiện trong file gốc. Đã lưu riêng ngưỡng này trên ROI, giữ polygon hiện tại. API đã có sự kiện xâm nhập thật |
| CAM 02–03 | Đã có sự kiện xâm nhập. Cửa sổ nối ID riêng theo camera tăng từ 1,5 lên 2 giây sau khi đối chiếu file gốc. Số lần cùng raw ID trở lại sau khoảng quá hạn giảm từ 1/6 xuống 0/0 ở phép phát lại |
| CAM 04 | Bật hiện diện lâu riêng camera ở ngưỡng 60 giây. File có nhiều đoạn vắng người và cắt cảnh. Thời gian quan sát lâu nhất trên một track là 9,94 giây. Chưa tạo lượt đạt 60 giây |
| CAM 05 | Tạo ROI toàn khung loại loitering với ngưỡng riêng 60 giây, bật luật gần xe theo ROI. Hai khoảng lịch liên tiếp phủ cả ngày. Khoảng cách gần xe thử tăng riêng ROI từ 4% lên 10% đường chéo ảnh. Đã có lượt gần xe, ảnh và clip thật |
| CAM 06 | Có cùng ROI toàn khung và lịch cả ngày, khoảng cách vẫn 4%. Xe và người bị model/tracker lẫn bbox và class khi che nhau. Thử ngoại tuyến ở 10% chỉ có tiếp xúc đạt điều kiện tối đa 0,19 giây. Chưa tạo lượt đủ 2 giây |
| CAM 07 | Bật Tụ tập riêng camera, giữ ngưỡng 30 giây. File chỉ có 136 khung trong khoảng 41 giây. Tracker giữ đủ 3 người trong 32 khung. Không có khung đủ 3 người đứng ổn định qua cửa sổ 3 giây |
| CAM 08 | Bật Tụ tập riêng camera, giữ ngưỡng 30 giây. 1.063 khung giữ được 3 người, nhưng chỉ 9 khung có cả 3 đủ điều kiện đứng tại chỗ. Nhóm đủ điều kiện lâu nhất 0,25 giây |

Các lần điều chỉnh ngưỡng CAM 01 và CAM 05 là lựa chọn hiệu chỉnh của người thực hiện sau khi đo trên chính file thử. Chưa đo báo nhầm cho hai giá trị đó. Cảnh gần xe CAM 06 và tụ tập CAM 07–08 còn cần cải thiện nhận diện hoặc video phù hợp để nghiệm thu. Quy tắc tụ tập xét cả khoảng cách nhóm, chuyển động, ID và thời gian quan sát.

## Bản sửa ID

`TrackStateManager` trước đây bỏ ánh xạ raw ID → canonical ID ngay khi một frame không thấy đối tượng. ByteTrack có thể nhận lại chính raw ID đó sau khoảng ngắn, nhưng bộ nối phải ghép lại theo vị trí và đôi lúc cấp canonical ID mới.

Đã giữ ánh xạ raw ID trong cửa sổ đã cấu hình. Nếu canonical ID đã nối sang raw ID khác, ánh xạ cũ được thu hồi để tránh hai đối tượng dùng cùng ID. Kiểm thử lỗi đi từ ID 1 sang ID 2 trước bản sửa, và giữ ID 1 sau bản sửa. Các ca khoảng mất dấu quá hạn, ghép mơ hồ và raw ID cũ quay lại sau chuyển ID đều được kiểm.

Phát lại với cùng detections ghi nhận số lần canonical ID đổi dù raw ID vẫn như cũ giảm từ 1 xuống 0 trên CAM 04, từ 2 xuống 0 trên CAM 06 và từ 3 xuống 0 trên CAM 08. Đây là phép đo lỗi ánh xạ đã sửa. Đo ID switch theo danh tính người thật cần nhãn tracking.

Mã sửa được snapshot và mount riêng vào AI worker 60381 tại `business-worker-fix/track_state_manager.py`. Restart tạo phiên tracking mới. ROI đã lưu được đối chiếu trước và sau restart.

## Chứng cứ CAM 04 và CAM 06

![Các khung liên tiếp có bước nhảy nội dung ở CAM 04](../../infra/.runtime/behavior-rule-check/6c3442cd07/condition-trace-20261129/CAM04-source-cuts.png)

Ở khung 594–595 của CAM 04, timestamp MP4 đi từ 47,765 đến 47,823 giây. Vị trí người đổi từ giữa ảnh sang mép trái. Đồng hồ in trên ảnh nhảy khoảng 3 giây. Khung 1182–1183 có bước nhảy tương tự. Nối cùng ID qua các đoạn đã cắt cần bằng chứng nhận dạng theo ngoại hình, vượt khả năng nối hiện tại dựa trên ByteTrack và vị trí.

![Bbox xe và người ở CAM 06](../../infra/.runtime/behavior-rule-check/6c3442cd07/condition-trace-20261129/CAM06-target-conditions.png)

Xe đen ở CAM 06 có bbox bao sang người rồi đổi class từ xe sang người. Track xe mới xuất hiện tại khoảng 7,76 giây. Khi track đó đủ điều kiện đứng 3 giây thì người bắt đầu rời. Ở khoảng cách thử 10%, 77 khung có người trong tầm nhưng chỉ 9 khung có một ứng viên xe đã đứng đủ lâu. Tiếp xúc 2 giây chưa đạt.

## Video và giao diện

CAM 01–03 và CAM 07 chứa khoảng trống thời gian dài giữa các khung đã mã hóa. Khoảng p95 của file gốc CAM 02 là 1.750 ms, CAM 03 là 1.600 ms và CAM 07 là 1.750 ms. Chrome trước điều chỉnh có khoảng p95 giữa ảnh hiển thị tương ứng khoảng 1.784, 1.810 và 1.686 ms.

Đã build bundle riêng với `VITE_LIVE_FRAME_POLL_MS=50`, thay 125 ms của bản thử trước. Trong lượt đo 40 giây, CAM 05/06/08 hiển thị 255/261/269 ảnh, trước đó là 218/219/215 ảnh. Khoảng p95 mới là 255/253/257 ms. Hai lượt đo cùng máy và video đang chạy, chưa đồng bộ thời điểm phát và tải GPU. Đây là hai lượt quan sát, chưa phải benchmark có kiểm soát. Lưới giữ kích thước, Chrome không có lỗi JavaScript trong trang.

## Lệnh kiểm tra

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project'
node '.\frontend\tools\check_business_live.mjs'
Push-Location '.\ai-worker'
& '.\.venv\Scripts\python.exe' -m pytest -q tests/unit/test_track_state_manager.py
Pop-Location
```

Chrome kiểm 8 ảnh đang cập nhật, tìm lịch sử xâm nhập CAM 01–03, mở ảnh và phát/tua clip gần xe CAM 05. Lượt cuối ghi tại `browser-business-1795952717800/result.json`. Một lượt công cụ trước đó đọc nhầm `/events` như đối tượng phân trang, đã sửa đúng danh sách JSON rồi chạy lại.

Để phát lại chẩn đoán từng khung:

```powershell
$env:PYTHONIOENCODING = 'utf-8'
$env:OMP_NUM_THREADS = '2'
$snapshot = '.\infra\.runtime\behavior-rule-check\6c3442cd07\business-config-after.json'
$output = Join-Path '.\infra\.runtime\behavior-rule-check\6c3442cd07' ('trace-' + [guid]::NewGuid().ToString('N'))
& '.\ai-worker\.venv\Scripts\python.exe' '.\tools\trace_business_conditions.py' $snapshot $output
```

Snapshot này là mốc sau khi bật luật và trước hiệu chỉnh riêng CAM 01/CAM 05/CAM 02–03. Công cụ giữ timestamp nguồn, ghi JSONL detections, raw tracks, canonical tracks và điều kiện hành vi.

## Kiểm thử và vận hành

- Bộ AI có 265 ca đạt và một ca model nhiều camera bỏ qua khi chưa bật cờ. Chạy riêng `RUN_MULTI_CAMERA_MODEL=1` với `tests/integration/test_multi_camera.py`, 2 ca đều đạt, gồm ca opt-in.
- 33 ca `test_track_state_manager.py` đạt. Hai ca hồi quy mới kiểm mất dấu ngắn và raw ID cũ trở lại sau chuyển ID.
- Build frontend, validator hợp đồng và FE_SPEC đạt. Công cụ chẩn đoán qua kiểm tra cú pháp.
- Cổng 60381 dùng overlay `business-tracking-fix.yaml` và `business-live-poll.yaml` sau `business-camera-inputs.yaml`. Các file này nằm trong thư mục lần thử. Cổng 18082 tiếp tục dùng release 6E.

Artifact nằm dưới `infra/.runtime/behavior-rule-check/6c3442cd07`. Bản build thử ở `frontend/.runtime/business-live-50ms-20261129` được giữ riêng.
