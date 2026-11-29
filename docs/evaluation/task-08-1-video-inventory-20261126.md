# Task 8.1 — Kiểm kê năm video hiện có, 26/11/2026

## 1. Phạm vi và trạng thái

Sau khi triển khai panel lên 18082 và chủ dự án cho tiếp tục, đã rà lại Task 8.1 đang chờ dữ liệu. Chỉ đọc đúng năm file trong `infra/.runtime/business-simulation.json`, dưới `media/simulation-business`, cùng `models/manifest.json` và weights tương ứng. Không quét toàn bộ workspace hoặc thư mục dữ liệu WSL; không sao chép thêm nguồn, không inference/benchmark, không sửa dịch vụ 18082.

Hai nội dung đang hỏi chủ dự án: dùng năm video hiện có để thử/gán nhãn hay bộ khác; đã có nhãn bbox/event chưa và đường dẫn nhãn nếu có. Chưa coi việc dùng video giả lập trên Live là phê duyệt đưa chúng vào tập nghiệm thu độc lập.

Biên bản máy đọc được: [task-08-1-video-inventory-20261126.json](task-08-1-video-inventory-20261126.json). Đây là **báo cáo kiểm kê**, không phải cấu hình thực thi hoặc schema đánh giá mới.

## 2. Kết quả đọc thực tế

AI venv Python 3.12.12 / OpenCV 4.12.0 hiện có. Không cài dependency. Cả năm file mở được, giải mã khung đầu thành công; tổng 22.377.960 byte, năm SHA256 khác nhau. Model YOLOv10n khớp SHA256 đã duyệt `4efeedea5e4c349f8a131ff4f8897c75d06d934c2e465503d0afe88d16b467ae`.

| Camera | File trong media/simulation-business | Kích thước ảnh | FPS danh nghĩa từ metadata | Số frame metadata | Thời lượng ước tính (giây) |
|---|---|---|---:|---:|---:|
| CAM 01 | 1795253659105_181015681728680741_8205407839574998137.mp4 | 640×360 | 18,478 | 1.797 | 97,250 |
| CAM 02 | 1795253659114_181015681728680741_8205407839574998137.mp4 | 640×360 | 18,552 | 333 | 17,950 |
| CAM 03 | 1795253659121_181015681728680741_8205407839574998137.mp4 | 640×360 | 18,996 | 787 | 41,430 |
| CAM 04 | 1795253659127_181015681728680741_8205407839574998137.mp4 | 640×360 | 18,745 | 3.658 | 195,150 |
| CAM 05 | 1795253659134_181015681728680741_8205407839574998137.mp4 | 640×360 | 3,992 | 628 | 157,332 |

Tổng thời lượng ước tính **509,112 giây**, khoảng 8 phút 29 giây. Công thức là frame count / nominal FPS do OpenCV đọc; chưa kiểm tra timeline PTS, VFR hoặc giải mã hết file. Những con số này **không phải FPS xử lý AI hay tốc độ hiển thị UI**. CAM 05 có metadata FPS thấp hơn các nguồn khác; chưa kết luận đây là nguyên nhân duy nhất của cảm nhận giật và không thay FPS/model để ép số đo.

## 3. Tình trạng nhãn và tính độc lập

- Nhãn bbox: **UNKNOWN**. Nhãn event: **UNKNOWN**. Không phát hiện nhãn trong phép đọc này không đồng nghĩa dữ liệu bên ngoài không có nhãn.
- Nguồn gốc tập train và việc trùng train: **UNKNOWN**; hash khác nhau chỉ chứng minh năm file không giống byte nhau.
- Năm video đã dùng cho Live, kiểm tra ROI và phát triển UI/luật. Ghi nhận vai trò hiện có là **dữ liệu phát triển**, chưa phải tập test nghiệm thu giữ kín.
- Nếu chưa có nhãn event: làm công cụ gán nhãn ở 8.2 sau khi chốt đầu vào của 8.1. Không lấy event dự đoán hoặc nhóm cảnh báo trên DB làm ground truth.
- Nếu chưa có nhãn bbox/test split: phần mAP/P/R/F1 detector ở 8.3 ghi chưa đánh giá; có thể tiếp tục thử và gán nhãn event mà không dựng số liệu giả.

## 4. Hướng tiếp theo

1. Nhận lựa chọn nguồn và tình trạng nhãn, đối chiếu đúng các file được cung cấp.
2. Chốt phần đủ/thiếu dữ liệu trong 8.1; giữ chỉ YOLOv10n, CSV sáu trường và hướng JSON đánh giá riêng đã duyệt. Chưa thêm trường hay chốt cấu trúc thực thi.
3. Dừng báo cáo 8.1 để duyệt trước khi viết công cụ gán nhãn 8.2. Matching/tIoU vẫn chưa chốt, thử trên dữ liệu phát triển ở 8.4 rồi khóa trước nghiệm thu.
4. Benchmark một camera warm-up 30 giây/đo 10 phút đã duyệt về thời lượng; video ngắn cần lặp và ghi rõ vòng lặp/phiên. Chưa chạy tải dài hoặc tự dừng năm camera đang vận hành để đo.

## 5. Kiểm tra nhanh biên bản

Lệnh PowerShell chỉ đọc báo cáo, chạy được từ bất kỳ thư mục nào:

```powershell
$videoInventory = Get-Content -LiteralPath 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\docs\evaluation\task-08-1-video-inventory-20261126.json' -Raw | ConvertFrom-Json
$videoInventory.videos | Select-Object camera,width,height,nominal_fps,estimated_duration_seconds,first_frame_decoded,event_labels
$videoInventory | Select-Object unique_file_hashes,total_bytes,total_estimated_duration_seconds,model_hash_matches
```

Kỳ vọng: năm dòng nguồn, first_frame_decoded=True, unique_file_hashes=5, model_hash_matches=True. Các mục nhãn để UNKNOWN đến khi nhận được thông tin thực tế. Không có thay đổi DB/Event/config/dependency hoặc xóa file.
