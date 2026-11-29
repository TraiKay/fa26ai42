# Dấu đỏ sau xâm nhập được xác nhận

## Hành vi

Thử riêng camera public_id `d7c668ac-da24-4d21-815e-026e28f4e6f9` tại origin `http://127.0.0.1:60381`. CAM 01 nhận màu đỏ khi frontend đọc sự kiện intrusion đã xác nhận qua luồng backend hoặc API lịch sử. Việc điểm chân vào ROI vẫn có thể hiện nhãn vùng, còn bbox và vệt dùng màu thường cho đến khi có xác nhận.

Dấu đỏ khóa theo camera, phiên và toàn bộ canonical_track_id. Sự kiện AI đã kết thúc hoặc đã được bảo vệ xử lý vẫn xác nhận track. Đối tượng ra khỏi ROI và quay lại với cùng ID giữ đỏ. Khi phiên camera thay đổi, frontend dùng tập đánh dấu mới.

State nằm tại LivePage nên đổi Full/1/4/8 hoặc remount ô camera tiếp tục dùng cùng dữ liệu. Luồng SSE sử dụng eventBus hiện có. API đối soát dùng danh sách nhóm intrusion theo camera với chip all và duyệt toàn bộ cursor các lần sự kiện. Không giới hạn khôi phục ở 100 hoặc 200 bản ghi gần nhất. Kết quả từ request của phiên cũ bị loại sau khi phiên đã đổi. Nhóm có event_count giữ nguyên được bỏ qua ở những lượt đối soát kế tiếp, khi SSE nối lại thì đọc lại lịch sử.

## Nhãn và bbox

Viền bbox và vệt tracking đã vẽ chuyển đỏ cho track được xác nhận, kể cả khi có tín hiệu hành vi màu vàng cùng track. Nhãn ID giữ nền tối và chữ trắng. Chữ và padding của CAM 01 giảm khoảng 20%, cỡ chữ tính theo tỷ lệ canvas để đạt tối thiểu 10 CSS px. Nhãn tiếp tục được đặt trong vùng video theo cơ chế tránh chồng hiện có.

Các camera khác tiếp tục dùng cách vẽ hiện tại. Mã thử xác định camera bằng public_id và origin, không tra theo tên hiển thị.

## Kiểm tra

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project'
node '.\frontend\tools\check_sticky_intrusion.mjs'
Push-Location '.\frontend'
npm run typecheck
npm run test:coverage -- --coverage.reportsDirectory=.runtime/coverage-confirmed-intrusion-full
Pop-Location
```

Lệnh Chrome đăng nhập bằng tài khoản bản thử, đọc sự kiện thật và đối chiếu cùng ID với canvas. Kiểm người xanh trước xác nhận, đỏ khi đã ra vùng, đổi bố cục, khôi phục qua API khi SSE bị chặn và reset khi có phiên mới. Ảnh và JSON nằm trong thư mục `sticky-intrusion-browser-*` dưới `infra/.runtime/behavior-rule-check/6c3442cd07`.

## Kết quả kiểm thử

373 ca frontend đạt. Coverage đạt 100% cả câu lệnh, nhánh, hàm và dòng. Kiểm thử bao gồm sự kiện lặp, camera/phiên/track khác, ended/handled, lỗi đối soát và nối lại, response đến muộn, phân trang vượt 200 bản ghi, đổi bố cục và làm mới ảnh. Typecheck, build, validator hợp đồng và FE_SPEC đạt.

Chrome thực tế đạt tại `sticky-intrusion-browser-1795956585230`. Khung 49 dùng màu xanh trước xác nhận. Khung 65 có cùng canonical ID, điểm chân ngoài ROI và cả bbox/vệt màu đỏ. API trả sự kiện intrusion tương ứng. Sau tải lại và chặn SSE, khung 81 của cùng phiên phục hồi dấu đỏ qua API. Ở vòng phát mới, đối tượng trở về xanh trước xác nhận mới.

| Bố cục | Cỡ chữ ID thực tế đo trên canvas |
| --- | --- |
| 1 camera | 12,10 CSS px |
| 4 camera | 11,04 CSS px |
| 8 camera | 10,40 CSS px |
| Full | 10,40 CSS px |

![Khôi phục dấu đỏ khi người đã ra khỏi ROI và SSE bị chặn](../../infra/.runtime/behavior-rule-check/6c3442cd07/sticky-intrusion-browser-1795956585230/hydrated-red-without-stream.png)

## Bản triển khai thử và giới hạn

Bundle nằm ở `frontend/.runtime/confirmed-intrusion-20261129`. Overlay `confirmed-intrusion.yaml` được dùng sau các overlay hiện tại của bản thử. Biên bản mount và SHA256 nằm trong `confirmed-intrusion-deployment.json` dưới thư mục lần thử. Cổng 18082 tiếp tục dùng release 6E.

API nhóm ẩn các nhóm đã xóa mềm. Nếu một nhóm bị xóa trước khi mở lại Live, API lịch sử nhóm hiện tại không cung cấp các lần của nhóm đó để phục hồi dấu đỏ. Dấu đã nhận trong trang hiện tại vẫn được giữ. Đây là giới hạn khi xóa nhóm, khác với thao tác xử lý sự kiện vốn đã được kiểm.
