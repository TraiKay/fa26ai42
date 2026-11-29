# Bước 3. Người ở gần xe theo ROI và khung giờ

Worker thử dùng `config/behaviors.yaml` phiên bản 1.2.0. Luật gần xe mặc định tắt. Quản lý cấu hình thử bật riêng cho ROI bãi xe và đặt lịch. Trong cùng ROI, bộ luật dùng một lượt cho mỗi xe, kèm canonical ID của xe, ID người liên quan, bbox xe và thời gian. Giao diện sẽ dùng nhãn **Người ở gần xe** ở bước tích hợp.

Mặc định thử xe đủ ổn định 3 giây rồi mới xác nhận một người ở gần trong 2 giây. Đo gần bằng khoảng cách hai điểm chân, mặc định 4% đường chéo ảnh. Xe được coi là dịch chuyển khi điểm chân lệch quá 1,5% đường chéo so với vị trí đầu đoạn đứng. Các ngưỡng dùng đơn vị ảnh và cần hiệu chỉnh theo góc camera. Chân xe phải nằm trong ROI đang bật. Một người trong tầm của nhiều xe ở cùng khung thì tạm thời chưa gán vào xe cụ thể, kể cả khi có xe gần bên ngoài ROI.

Lịch dùng giờ Việt Nam UTC+7. Với lịch thứ Hai `23:00–05:00`, thứ Hai 23:00 bắt đầu và thứ Ba 05:00 đóng. Có thể có nhiều khoảng lịch. Ngày lấy từ giờ bắt đầu và giờ kết thúc là mốc loại trừ. Lịch cần ít nhất một khoảng khi bật. Giờ sai, giờ đầu bằng giờ cuối hoặc ngày trùng bị từ chối.

Trường hợp nhiều người liên quan đã xác nhận cạnh cùng xe thì dùng chung ID lượt. Khi một người rời và vẫn còn người đã xác nhận, lượt tiếp tục. Nếu ra ngoài tầm quan sát trong thời gian ngắn, highlight tạm ẩn và bộ đếm bỏ qua khoảng gián đoạn. Xe di chuyển, xe rời ROI, người cuối rời tầm gần, mất dấu quá thời gian chờ hoặc hết lịch sẽ đóng lượt. Worker lấy hai track người và xe từ quan sát gốc, kể cả khi Live v1 hiển thị chúng dưới nhãn ghép `person_moto`.

Ví dụ đội tích hợp có thể truyền override sau trong bản snapshot của camera thử. Thay `scope_public_id` bằng đúng ID ROI kiểm thử.

```json
{
  "scope": "roi",
  "scope_public_id": "22222222-2222-4222-8222-222222222222",
  "config": {
    "behaviors": {
      "near_moto": {
        "enabled": true,
        "schedules": [{"days": [1], "start": "23:00", "end": "05:00"}]
      }
    }
  }
}
```

## Cách kiểm tra

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\ai-worker'
& '.\.venv\Scripts\python.exe' -m pytest -q tests/unit/test_person_near_moto.py tests/unit/test_behavior_config.py tests/integration/test_runtime_near_moto.py
```

Ca tích hợp dùng mốc giờ mô phỏng, đi qua entry point `run_camera` và ghi luồng Live v1 vào bộ nhớ. Case đúng lịch có tín hiệu gắn vào bbox xe ở frame 21 của nguồn 4 FPS. Ba case tắt luật, tắt ROI và ngoài giờ đều không phát lượt.

## Kết quả

- 31 test tập trung đạt. Suite AI có 234 test đạt khi bật smoke model 8 camera. Coverage tổng hợp của bộ luật và bộ đọc cấu hình là 88,21%.
- So sánh ở 4/15/30 FPS. Có ca xe đang chạy, xe ngoài vùng, người đi ngang, xe đỗ sát nhau, nhiều người đứng cùng xe, xe bắt đầu chạy, rời ROI, mất dấu và hết lịch qua nửa đêm.
- Kiểm tra YOLOv10 CoordAttn và ByteTrack thật trên GPU với 25 frame ở timeline 4 FPS. Dùng một ảnh lấy từ video mẫu, lặp ảnh và đặt ROI thử quanh một xe. Ngưỡng khoảng cách 4% đường chéo. Bắt đầu ở frame 21, giữ cùng ID đến EOF với đồng hồ gần xe từ 2 đến 3 giây. Báo cáo `ai-worker/.runtime/near-moto-step3/runtime-c2ab2ee2/result.json`. Lượt tìm ảnh đầu chưa đạt điều kiện chọn mẫu một người và một xe. Lượt sau chọn một cặp phù hợp trong cảnh nhiều đối tượng. Kiểm tra này xác minh pipeline và đồng hồ trên ảnh lặp.
- Lượt thử ban đầu trong sandbox báo lỗi handle Windows `0xc0000008` ở encoder H.264 khi chạy test hiện có. Suite đầy đủ chạy lại ngoài sandbox có exit code 0, gồm các test ghi clip.
- `validate_contracts.mjs` và `validate_fe_spec.mjs` đạt.

Bước này tạo tín hiệu nội bộ và log start/end trong chế độ thử. Nối màu lên Live 18082, lịch sử và form quản trị ở bước tích hợp. Bãi xe thực tế còn cần clip có nhãn để hiệu chỉnh khoảng cách và đo báo nhầm khi xe đỗ dày hoặc bị che.
