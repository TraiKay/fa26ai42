# Cấu hình hiển thị giá trị cụ thể — 26/11/2026

## 1. Thay đổi

Quản trị → Cấu hình hiển thị số cụ thể ở các ô tham số, cùng Bật/Tắt ở tùy chọn. Dữ liệu lấy từ API cấu hình hiệu lực toàn hệ thống hiện có, sau đó áp dụng ghi đè camera rồi ROI theo phạm vi chọn. Giữ đúng số 0 và false, không điền giá trị phỏng đoán khi tải lỗi/thiếu dữ liệu.

Mở form không tạo revision. Chỉ các mục người dùng thay đổi được lưu vào ghi đè của phạm vi đó; những mục còn lại vẫn giữ quan hệ cấu hình hiện có. Ô số phải có giá trị trước khi lưu. CAS/revision/checksum, lịch sử và ba mức sự kiện tiếp tục hoạt động. API/DB/Event JSON/config runtime không đổi, không cài dependency, không sửa AI/model/tracking.

## 2. Bạn kiểm tra

1. Mở http://127.0.0.1:18082/admin/config, tải lại trang và đăng nhập admin hiện có.
2. Ở Toàn hệ thống, mở các nhóm tham số: các ô đã có số; tùy chọn chỉ có Bật/Tắt. Nút Lưu revision bị khóa nếu chưa sửa.
3. Chuyển Camera rồi chọn CAM 05. Chuyển Vùng giám sát, chọn CAM 05 và ROI đã lưu: tham số hiển thị giá trị đúng phạm vi.
4. Khi cần thay đổi thật, nhập số rồi bấm Lưu revision. Chỉ các mục sửa được ghi. Xóa trống ô số sẽ bị chặn lưu; số 0 hợp lệ ở trường cho phép bằng 0.
5. Khi tải lỗi có nút thử lại; khi revision bị thay từ phiên khác phải tải lại và kiểm tra. Form không khẳng định worker đã áp dụng chỉ từ phản hồi lưu thành công.

## 3. Kiểm chứng source/test

- RED: bốn ca phát hiện ô trống, thiếu fallback camera/ROI và thao tác xóa bị hiểu thành bỏ override.
- Cuối: 272 tests/29 test files, 42 source files coverage 100%: statements 1951/1951, branches 1393/1393, functions 534/534, lines 1486/1486. Typecheck/build/contracts/15 frozen FE_SPEC sources đạt.
- Lượt cuối **19/19 Chrome** đạt, không retry. Test mới dùng API/DB test riêng: global/camera/ROI, 0/false, payload đúng mục sửa, chặn trống, lưu và reload. Test không dùng deployment thật để ghi dữ liệu kiểm thử.
- Build riêng `frontend/.runtime/config-values-dist-20261126`, JS `index-C6Bqsfzy.js`, CSS `index-CkjXlHev.css`; index SHA256 `c96c3ebd0c8c37202cb26372eacff3e7d3cbcd4e68bbbc477897ecbf38ec7042`.
- Logs: `frontend/.runtime/config-values-unit-final.log`, `config-values-build.log`, `config-values-browser-accepted.log`. Các log lỗi/test cũ vẫn được giữ để xem lại.

Chạy unit/build/contracts từ frontend (build vào thư mục riêng, không ghi bundle đang mount):

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\frontend'
npm.cmd run test:coverage
npm.cmd run build -- --outDir '.runtime/config-values-verification-dist'
node '..\tools\validate_contracts.mjs'
node '..\tools\validate_fe_spec.mjs'
```

Chrome với schema test mới/Redis prefix riêng, không gọi 18082 để ghi:

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project'
& '.\tools\validate_task03_alert_ui.ps1' -BrowserOnly -DistDir '.runtime/config-values-dist-20261126'
```

## 4. Áp dụng và kiểm tra bản thật

**Đã áp dụng và kiểm chứng trên 18082.** Chỉ recreate frontend bằng image cũ, giữ backend/AI/DB/Redis/media và bundle Task 6. Overlay `infra/alerts-release.yaml` chọn bundle mới. Tám dịch vụ healthy; API đối chiếu hash mới và năm JPEG tăng sequence đạt.

Chrome chỉ đọc trên bản thật xác nhận global/camera/ROI hiển thị số từ API/ghi đè đúng phạm vi, tất cả ô số có giá trị và required, không có placeholder/option Kế thừa, không tự tạo revision (0 revision trước và sau lượt kiểm tra), mobile 375 px không tràn ngang và không pageerror. Không bấm lưu cấu hình trên bản thật để thử. Ảnh/check JSON tại `infra/.runtime/config-values-20261126/`.

Công cụ sau chỉ đăng nhập/GET, chọn các phạm vi và chụp ảnh, **không bấm lưu** trên bản thật:

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\frontend'
node '.\tools\check_config_values_production.mjs'
```

`tools/check_alerts_live_release.py --frames` tiếp tục kiểm tra bản hiện tại; nếu có `infra/.runtime/frontend-release-current.json`, lấy hash bundle đã triển khai từ biên bản vận hành này. Manifest phê duyệt cutover/backup cũ được giữ nguyên. Biên bản frontend là artifact triển khai, không phải cấu hình runtime mới của ứng dụng.

Lệnh Compose dừng/mở lại vẫn dùng đủ ba file theo [hướng dẫn 18082](alerts-18082-deployed.md); không build ghi đè bundle đang mount. Overlay cũ đã copy tới `infra/.runtime/config-values-20261126/overlay-before.yaml`, bundle trước còn tại `frontend/.runtime/task06-dist`. Không xóa file/image/volume. Báo cáo tổng hợp: `docs-ai/designs/config-values-20261126-results.json`.

## 5. Giới hạn

API effective hiện chỉ hỗ trợ global. Camera/ROI dùng lịch sử tối đa 500 revision để áp dụng ghi đè; nếu không xác minh được scope/ancestor do lịch sử bị cắt, form chặn chỉnh thay vì đoán số. Không bổ sung endpoint/schema mới trong yêu cầu này. Chưa có acknowledgement worker áp dụng trên form. Task 8.1 vẫn chờ lựa chọn video và tình trạng nhãn.
