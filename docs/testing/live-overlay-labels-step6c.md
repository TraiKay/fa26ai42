# Bước 6C — Tách nhãn ID trên Live

Mở [bản thử ở cổng 18110](http://127.0.0.1:18110/live). Tài khoản và cách lấy mật khẩu thử vẫn theo hướng dẫn 6B. [Cách đăng nhập](behavior-live-preview-step6b.md)

## Bố trí nhãn

Nhãn ID, nhãn hành vi và chú thích ROI cùng kiểm tra vùng đã dùng trên canvas. Nhãn ID được đặt trước, theo thứ tự `canonical_track_id`. Vị trí ưu tiên nằm sát bbox. Khi vị trí đó bận, nhãn thử các vị trí lân cận và có đường nối màu bbox nếu được dịch. Đảo thứ tự detections với cùng tọa độ và ID vẫn cho cùng vị trí.

Nếu hết chỗ quanh bbox, khung, màu và vệt theo dõi vẫn được vẽ. Canvas có thể tạm ẩn nhãn thiếu chỗ để các nhãn đang hiển thị tiếp tục đọc được. Bấm nhãn vàng mở lịch sử hành vi vẫn dùng liên kết bên trong ô camera.

## Kết quả

- Ca hồi quy trước sửa phát hiện ba nền nhãn giao nhau. Sau sửa, ba ID hiển thị tách biệt và giữ vị trí khi đảo mảng. Ca ảnh chật vẫn vẽ đầy đủ bbox và dành chỗ cho nhãn ID trước chú thích hành vi.
- Chrome trên bản thử thật kiểm 2.755 nền nhãn trong quá trình thao tác, gồm 482 lượt canvas vẽ ít nhất hai nhãn. Số cặp giao nhau và số nhãn vượt khung đều bằng 0. Full/1/4/8, chi tiết, mobile, giữ ảnh qua lỗi JPEG/ROI và mở lượt hành vi qua nhãn vàng đều đạt. Clip bằng chứng thật dài 7,75 giây được phát và tua.
- Build, 357 ca frontend và coverage 100% cho bốn chỉ số đều đạt. Validator hợp đồng và 15 khối FE_SPEC đạt. Cổng 18110 và 18082 đều trả HTTP 200.
- Mẫu đo 10 giây trên Chrome ghi 24–42 ảnh mỗi camera. P95 từ yêu cầu metadata đến ảnh sẵn sàng vẽ là 134,2 ms. Hai lượt đo UI dùng các thời điểm video khác nhau, nên số liệu chưa xác định riêng ảnh hưởng của bố trí nhãn lên FPS.

Ảnh và kết quả mới nằm tại `infra/.runtime/behavior-ui/9cba0d10cd4d491d90fa28de65aa10dc/chrome-1795911521142`. Bản chính 18082 đang chạy D5.

## Chạy lại

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project'
node '.\frontend\tools\check_behavior_live_preview.mjs'
Push-Location '.\frontend'
npm test -- src/pages/LiveOverlay.test.tsx
Pop-Location
```
