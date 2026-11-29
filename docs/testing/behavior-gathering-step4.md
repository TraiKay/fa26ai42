# Bước 4. Tụ tập tại chỗ

Worker thử xét người trên toàn khung hình. Một nhóm cần ít nhất ba canonical ID người đang được quan sát. Xe máy không tính vào số người. Với cặp `person_moto`, luật lấy đúng một ID người từ quan sát gốc. Tín hiệu đi với ID nhóm, ID lượt, danh sách thành viên, khung bao và đồng hồ. Phạm vi không phụ thuộc ROI.

Trong cấu hình thử, khoảng cách giữa mọi cặp điểm chân trong nhóm tối đa 12% đường chéo ảnh. Mỗi người phải ổn định trong cửa sổ 3 giây, với mức dịch chuyển tối đa 1,5% đường chéo. Các thành viên ban đầu cũng phải ở gần vị trí lúc hình thành nhóm. Điều kiện này chặn cả nhóm đi chậm như một khối và trường hợp A gần B, B gần C nhưng A cách xa C. Các tỷ lệ cần hiệu chỉnh theo góc nhìn.

Khi đã đủ điều kiện đứng tại chỗ, đồng hồ bắt đầu tính 30 giây theo giá trị thử mặc định. Ví dụ nhóm đứng yên từ giây 0 có tín hiệu `Tụ tập · 3 người · 00:00:30` tại giây 33. Cử động nhỏ nằm trong ngưỡng vẫn hợp lệ. Một người chỉ hiển thị trong một nhóm trên cùng camera và frame.

Đồng hồ giữ nguyên ID lượt khi còn ít nhất ba thành viên ban đầu đủ điều kiện. Người mới có thể nhập nhóm sau khi đủ điều kiện đứng tại chỗ và ở trong khoảng cách nhóm. Nếu lõi còn hai người, nhóm cũ tạm mất tín hiệu. Nhóm đủ ba người ở cấu hình mới tính từ đầu. Một gián đoạn ngắn và phục hồi được cùng nhóm sẽ giữ đồng hồ, bỏ thời gian thiếu quan sát. Nhóm cũ hết hạn khi mất điều kiện hơn 2 giây. Hết file hoặc dừng phiên sẽ kết thúc lượt.

`config/behaviors.yaml` phiên bản `1.3.0` mặc định tắt tụ tập. Có thể bật và chỉnh ngưỡng toàn cục hoặc theo camera. Ví dụ phần ghi đè bên dưới dành cho snapshot của camera thử.

```json
{
  "scope": "camera",
  "scope_public_id": "22222222-2222-4222-8222-222222222222",
  "config": {
    "behaviors": {
      "gathering": {"enabled": true, "threshold_seconds": 30}
    }
  }
}
```

## Kiểm tra nhanh

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\ai-worker'
& '.\.venv\Scripts\python.exe' -m pytest -q tests/unit/test_gathering.py tests/unit/test_behavior_config.py tests/integration/test_runtime_gathering.py
```

- 38 test tập trung đạt. Toàn bộ 259 test AI đạt với smoke model 8 camera. Coverage tổng hợp của module tụ tập và cấu hình thử là 90,25%.
- Các ca kiểm ở 4, 5, 15 và 30 FPS. Kiểm tra 2 hoặc 3 người, hai cụm tách xa, chuỗi người cách nhau, đi cùng nhau, đi chậm, thay người luân phiên, mất dấu ngắn và thay thành viên nhóm.
- Ca tích hợp đi qua `run_camera`. Camera tắt mặc định, camera bật dùng ngưỡng 30 giây hoặc 4 giây, nhóm đi qua vẫn im và người trong `person_moto` vẫn được xét riêng. Live v1 giữ định dạng hiện hữu. Contract và FE_SPEC đạt.
- Regression phát hiện và kiểm chứng đã sửa ca hai người đứng sát nhau lấy mất một thành viên của bộ ba hợp lệ. Thuật toán tìm bộ ba trước rồi mở rộng nhóm.
- YOLOv10 CoordAttn và ByteTrack thật chạy qua CUDA với 137 frame tại timeline 4 FPS. Khung thử ghép ba bản sao của một vùng người từ video mẫu rồi lặp để quy định thời gian. Tín hiệu xuất ở frame 133, đồng hồ 30 giây và giữ cùng ID tới giây 31. Bản cuối giữ ảnh đầu vào PNG và `result.json` tại `ai-worker/.runtime/gathering-step4/final-3886bcc8/`. Quét 420 ảnh mẫu tự nhiên chưa tìm được cảnh phù hợp. Khi lấy JPEG đã nén làm đầu vào cho một lượt chạy lại, không nhận được tín hiệu. Bản PNG phục hồi ca dương tính. Đây là kiểm tra kết nối pipeline và đồng hồ trên dữ liệu kiểm soát, chưa phải số liệu phát hiện tụ tập thật.

Highlight của bước này là dữ liệu xuất từ worker thử. Viền vàng, màn quản trị, lịch sử và kênh gửi trên 18082 thuộc bước tích hợp. Cần cảnh tụ tập thật, cảnh đi ngang và footage bị che khuất để hiệu chỉnh ngưỡng trước khi đưa vào vận hành.
