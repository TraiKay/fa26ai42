# YOLOv10 CoordAttn — đã áp dụng lên 18082

## 1. Kết quả và phạm vi

Theo yêu cầu “tích hợp đoạn mã đó vào loader, kiểm tra video rồi restart AI worker chạy model mới”, đã nạp đúng weights mới vào worker sản phẩm. Chốt kiểm tra ngày28/11/2026, Asia/Saigon; các artifact giữ giờ UTC ngày27/11.

| Thành phần | Kết quả thực tế |
|---|---|
| Weights | `models/yolov10n.pt`,5817548 byte |
| SHA256 mới | `a57ea97558a90704b173e9b3f67bc5df960d37257b0e25c3ec05ce90acd538bc` |
| Custom layer |2 `CoordAttn`, đã initialized trong checkpoint; đúng class/forward người dùng gửi |
| Class mapping |0:moto,1:truck,2:bus,3:person,4:car |
| Runtime |Docker Python3.12.14; native AI Python3.12.12; Ultralytics8.4.189/PyTorch2.7.1+cu128; CUDA/RTX5060 Laptop GPU |
| Image AI giữ nguyên |`fa26ai42-task04-policy:20261126`, SHA256 `bc93d6f09d8de7c5e2596e5ddff7f89c2b97a3da7e3cabef3b62fbf61154e65f` |
| AI process sau áp dụng |StartedAt `2026-11-27T16:24:14.399185633Z`; receipt từ chính process: SHA mới,5 names,2 lớp |
| Native AI tests |164 passed,0skip, gồm opt-in8camera và regression mới |
| Coverage giới hạn |`coord_attention.py` + `model_loader.py`:61 statements,10 branches,100%; không tuyên bố toàn bộ AI app100% |
| Video thử riêng |7 MP4 ×120 decoded frames =840; detector/shared runtime/ByteTrack/ROI/event/evidence;5 clip H.264 phát/tua Chrome158.0.8127.88 |
| Live sản phẩm |5 JPEG tươi;42 mẫu trong210 giây có sequence tiến hoặc phiên mới khi MP4 lặp;8 service healthy |
| UI thực |Full/1/4/8,5 camera hiện có,chi tiếtCAM05/overlay/nhãnID và mobile375 đạt;0page errors/0writes bị chặn |
| Bảo toàn |Camera/ROI/effective config không đổi;7 service khác không restart;DB/API/Event/config/dependency/image/backend/frontend không đổi |

Không build lại image vì deployment hiện tại bind `ai-worker/app` và `models` read-only. Khi chạy Compose phải giữ đủ `compose.yaml`, `infra/preview-camera-wall.yaml`, `infra/alerts-release.yaml` và env sản phẩm hiện có. Base image đứng riêng chưa chứa source loader mới. `models/manifest.json` đã đổi size/SHA giá trị của model hiện tại; cấu trúc manifest/mapping giữ nguyên.

## 2. Những gì đã sửa

- Thêm `app/detection/coord_attention.py` với đúng class người dùng cung cấp, đăng ký vào `ultralytics.nn.modules`, `ultralytics.nn.tasks`, `__main__`.
- Thêm `app/detection/model_loader.py`; detector và shared runtime cùng gọi loader này trước khi nạp YOLO. Kiểm tra weights không thay trong lúc load, từ chối attention checkpoint thiếu initialized/layers để tránh random khởi tạo. Receipt JSON ra stderr để không phá stdout JSON của CLI.
- Sửa `app/tracking/track_state_manager.py`: khi semantic `person_moto` còn trong grace che khuất, bổ sung snapshot canonical base từ track hiện hữu nếu frame đang thiếu. Không tạo ID, không thêm observation, không đổi association/grace/ngưỡng. Lỗi trước đó làm publisher báo “Semantic entity has no base track snapshot” và event adapter từ chối frame; regression tái hiện rồi đạt sau sửa.
- Thêm unit loader/attention tests, regression publisher/event adapter và công cụ thử video/Live/Chrome. Không sửa UI sản phẩm hoặc thuật toán ByteTrack.

## 3. Kiểm tra lại

Mở **http://127.0.0.1:18082/live**, đăng nhập bằng tài khoản hiện có. Chọn Full để xem5 nguồn đang bật; thử4/8/1 và mởCAM05. Bbox/ID/ROI tiếp tục hiện theo nội dung frame. Restart tạo phiên tracking mới; MP4 loop cũng tạo phiên mới theo hành vi sẵn có.

Lệnh chỉ đọc nhanh, chạy từ bất kỳ thư mục nào; cần Docker Desktop và quyền đọc Docker:

```powershell
& 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\backend\.venv\Scripts\python.exe' 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\tools\check_coordattn_live.py'
```

Theo dõi lại210 giây nếu cần, không phải restart:

```powershell
& 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\backend\.venv\Scripts\python.exe' 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\tools\check_coordattn_live.py' --watch-seconds 210
```

Không chạy `--before` sau triển khai: nó dùng để lưu baseline trước restart. Lệnh check đối chiếu baseline hiện có, không ghi config/handling/delete; chỉ đăng nhập và GET. GET401 được đăng nhập lại một lần rồi vẫn bắt buộc200. JPEG tải thiếu body được thử lại và phải đủ marker đầu/cuối; đợt210 giây cuối có0reauth/0IncompleteRead retry. Theo dõi tiến độ dùng metadata atomic, JPEG kiểm tra tại các đầu mốc.

Lặp thử video trong container riêng (mất thời gian và tạo artifact/container/volume mới, không đụng DB/Redis sản phẩm):

```powershell
& 'C:\Users\LECOO\.cache\codex-runtimes\codex-primary-runtime\dependencies\native\powershell\pwsh.exe' -NoProfile -File 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\tools\validate_coordattn_model.ps1' -AllBusiness
node 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\frontend\tools\check_coordattn_preview.mjs'
```

Thử giao diện thực chỉ đọc bằng Chrome cài sẵn:

```powershell
node 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\frontend\tools\check_coordattn_live.mjs'
```

Lệnh native AI đã chạy, từ đúng thư mục `ai-worker`:

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\ai-worker'
$env:RUN_MULTI_CAMERA_MODEL = '1'
& '.\.venv\Scripts\python.exe' -m pytest -q --cov=app.detection.coord_attention --cov=app.detection.model_loader --cov-branch --cov-report=term-missing --cov-fail-under=100
```

## 4. Bằng chứng được giữ

- `ai-worker/.runtime/coordattn-release-current.txt` → `coordattn-release/20261127123020_4ae3a834`: source/manifest trước sửa, baseline,164test log,model probe,legacy model probe,Live report/42mẫu,Chrome report/screenshots và log lần áp dụng đầu.
- `ai-worker/.runtime/coordattn-video-current.txt` → `coordattn-video/20261127164426_545b343d`:7video result/source hashes,Docker log,media,5clip vàbrowser-playback.json. Container/volume riêng giữ nguyên.
- Báo cáo gọn: `docs-ai/designs/coordattn-model-20261128-results.json`.
- Weights cũ: `models/v1/yolov10n.pt`,5803642byte,SHA256 `4efeedea5e4c349f8a131ff4f8897c75d06d934c2e465503d0afe88d16b467ae`. Đã thử load/inferenceCPU với loader mới thành công,0CoordAttn.
- Bản sao weights mới: `models/coordattn-20261127/yolov10n.pt`. Không xóa model/source/container/volume/log.

Nếu cần quay model cũ, phải khôi phục đồng bộ file hiện tại và manifest từ bản lưu, rồi restart riêng AI và kiểm tra lại; giữ weights mới ở archive. Không tự chạy rollback ở bước này. Bản lưu source gồm runtime/detector/track-state-manager; loader mới vẫn nạp được model cũ. Không cần restore DB để đổi model.

## 5. Lỗi đã gặp và giới hạn

Lượt Docker smoke đầu ghi media lên Windows bind gặp `OSError12 Cannot allocate memory`, container không bị OOMKilled. Chưa xác định nguyên nhân gốc; chuyển riêng storage test sang Docker named volume giống kiểu storage sản phẩm, giữ nguyên inference và giới hạn frame, đã đạt. Không tăng RAM hoặc đổi model để che lỗi; artifact thất bại giữ lại.

Lần restart đầu phát hiện lỗi snapshot che khuất nói trên, đã regression/fix/test/restart lại. Tool kiểm tra cũng được sửa để chờ receipt lúc worker khởi động; đăng nhập lại khi GET401; thử lại JPEG body thiếu; chỉ kết luận camera đứng khi đã quan sát đủ5giây, tránh khoảng cuối ngắn hơn một frame. Chrome helper chạy trong sandbox từng treo; chỉ dừng cây tiến trình test đã xác minh, chạy lại ngoài sandbox và5clip đều đạt. Không dừng trình duyệt của người dùng.

7video ở đây là hai video mẫu và năm video mô phỏng business, chỉ120frame đầu mỗi video, ROI toàn khung giả lập và Redis sink trong bộ nhớ/networknone. Hai đoạn không có track được publish; không kết luận không có đối tượng. Counts là số lần đối tượng xuất hiện trong metadata đã publish, không là raw detections/số người duy nhất/accuracy. Native8camera là kiểm thử chức năng, không benchmark8camera thật. Live18082 giữ ROI/config thực.

Version thư viện lúc training, tình trạng trùng tập train và nhãn chuẩn: **UNKNOWN**. Chưa đo mAP/ID-switch/precision-recall hoặc khẳng định model mới chính xác hơn; Task8 vẫn chờ video/nhãn từ chủ dự án. Không tạo full backup media mới; giữ volume theo phê duyệt trước. Hoàn tất yêu cầu model hiện tại, không triển khai YOLOv8 hoặc chuyển task tiếp.
