# Task 4 — Mức độ quản trị, cooldown vùng và hiện diện

Ngày kiểm chứng: 26/11/2026. Thực hiện theo hợp đồng đã duyệt và yêu cầu tiếp tục sau Task 3. Không đổi schema DB 1.3.0, Event JSON top-level 1.0.0, model hoặc thuật toán tracking. Dashboard API tăng 2.2.0 để ghi nhận các API config đã được duyệt; source config/events.yaml chuyển 2.0.0.

## Những gì đã làm

- Quản trị → Cấu hình, scope toàn hệ thống có ba ô Xâm nhập/Vi phạm vùng cấm/Lảng vảng. Mỗi ô chọn Thấp/Trung bình/Cao/Nghiêm trọng, mặc định Cao. UI không còn cho nhập điểm/cộng thời lượng cũ; mục Thông tin kỹ thuật vẫn có score tương thích.
- GET effective đọc đúng global active override/defaults; POST v2 bắt buộc expected_revision. Lưu toàn bộ override, giữ mục chưa chỉnh. CAS/advisory transaction lock bảo vệ cả hai request đầu tiên; stale 409 không ghi đè. Kiểm tra quyền admin, schema, finite numbers, scope và mâu thuẫn cấu hình kế thừa. Client 1.x không được ghi đè scope đã dùng v2.
- Form mức độ có loading/error/retry/saving/success, giữ draft khi 409, yêu cầu reload sau kết quả lưu chưa chắc chắn. Lưu mức cập nhật lịch sử, không làm mất draft tham số. Hủy request lịch sử cũ để phản hồi muộn không ghi đè revision vừa lưu.
- Worker đọc v1/v2; mặc định source mới là v2. Mức/score/checksum chốt lúc start, update/end không tăng theo thời gian/confidence/số lần. LOW20/MEDIUM40/HIGH70/CRITICAL90 chỉ là số tương thích, không phải xác suất. Runtime policy checksum trỏ cùng config-snapshot archive lúc start; lịch sử không đổi.
- Cooldown mặc định 10 giây từ start được nhận theo camera+ROI+loại; chặn start khác trong cửa sổ, không chặn update/end. Giữ debounce của ứng viên đang đợi; thứ tự first_qualified_at rồi canonical_track_id. Owner cache ở process qua EOF loop/reconnect/config reload; không giữ sau restart process.
- Exporter mang config_version. Backend grouping dùng cùng defaults runtime/global override. Camera/ROI không override risk/grouping; ROI chỉ rules/timing/media vì detector/tracker chạy ở camera.
- Banner dùng nhóm active còn mới do server chọn, mức ongoing thay vì max lịch sử, +N từ counts toàn scope. Nhóm ưu tiên có thể ngoài chip/trang đang tải. Lỗi/tải/thiếu detail không khẳng định hiện diện; bản ghi active stale không được ghi là còn trong vùng. Thời điểm cập nhật server được hiển thị.
- Giữ Full/1/4/8, tên/UUID/canonical ID, viewport/canvas/ROI/trails và overlay lỗi. Đã đo ít nhất tám hàng đầy đủ trong viewport 1600×1080 thực (clamp theo innerHeight), không chỉ trong bounds danh sách. 375 px không tràn ngang.

## Lệnh kiểm tra từ bất kỳ thư mục PowerShell

```powershell
& 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\tools\validate_task04.ps1'
```

Script dùng các venv/test containers hiện có, không cài dependency. Nó kiểm tra AI/model smoke + 100% năm module quan trọng, backend 100%, frontend 100% bốn chỉ số, build/typecheck/contracts/15 frozen FE_SPEC sources, Linux offline và Chrome. Bản build mới nằm frontend/.runtime/task04-dist; không ghi đè dist 18082. Backend chỉ ghi schema test riêng; sender thử là fake, không gửi ra ngoài.

Kết quả của lượt nghiệm thu cuối nằm trong docs-ai/designs/alerts-review-20261125/task-4-results.json và log frontend/.runtime/task04-final.log. AI coverage là năm module config/events/runtime_config/evidence/encoder, không phải toàn bộ package AI. Model smoke dùng weights sẵn có và ảnh/video tổng hợp; không phải accuracy/FPS benchmark.

`-BrowserOnly` chỉ chạy lại Chrome trên bundle đã build. `-SkipDocker` bỏ kiểm tra Linux, không được mô tả là kiểm chứng đầy đủ Linux. Linux validator đã được thực thi bằng Windows PowerShell 5.1 thật; full suite dùng PowerShell 7.6.9. Cú pháp các script còn lại được parse bằng PS5, không suy diễn full suite đã chạy dưới PS5.

## Bản xem thử Task 4

Mở http://127.0.0.1:15184. Dùng admin để thấy form mức độ, guard để xem Live/Sự kiện. Credentials test/PID ở manifest do pointer dưới đây chỉ tới:

```powershell
$previewRoot = (Get-Content -LiteralPath 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\frontend\.runtime\task04-preview-current.txt' -Raw).Trim()
Get-Content -LiteralPath (Join-Path $previewRoot 'preview.json') | ConvertFrom-Json | Select-Object url, username, admin_username, test_password
```

Nếu bản test chưa chạy:

```powershell
& 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\tools\start_task04_preview.ps1'
```

Script từ chối mở khi cổng đang được dùng. API 18004/schema/Redis prefix là test riêng; không có model worker hoặc sender ngoài đang chạy trong preview này. Ảnh/clip ban đầu là tổng hợp. Mức lưu trong form chưa phải acknowledgement của AI worker thực.

Sau khi lưu mức, có thể chạy engine thật trên dữ liệu đối tượng tổng hợp để xem event theo cấu hình mới:

```powershell
& 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\tools\demo_task04_policy.ps1'
```

Lệnh chỉ chấp nhận API test 18004, đọc policy hiện tại, chạy parser/engine thật, gửi start/update qua ingester thật và kiểm tra mức giữ nguyên sau 60 giây thời lượng nguồn. Không chạy YOLO/nhận diện video thật. Sau khi ngừng cập nhật, banner hết xác nhận hiện diện theo freshness server (mặc định 15 giây). Chạy lại tạo event test khác; cooldown không được bảo đảm qua hai process demo riêng.

## Chuyển đổi override cũ

Không tự chuyển DB ứng dụng. Công cụ mặc định chỉ dry-run; DATABASE_URL phải trỏ môi trường được người vận hành chọn. Không in connection string/secret.

```powershell
& 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\backend\.venv\Scripts\python.exe' `
  'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\backend\scripts\convert_config_v2.py'
```

Xem blockers, các scope/revision, removed_risk, preserved_roots và plan_checksum. Chỉ sau khi duyệt đúng dry-run, chạy lại với --apply, --actor tên admin active và --expected-plan-checksum của kế hoạch đó. Kế hoạch thay đổi bị từ chối. Công cụ append revision v2 và giữ lịch sử; global risk cũ thành HIGH từng loại, bỏ risk camera/ROI và giữ mục khác. Scope chỉ có risk tạo revision rỗng để kế thừa. Field cũ không được hỗ trợ (ví dụ video.fps) là blocker, không tự xóa. Mâu thuẫn giữa scope rollback toàn bộ.

Core dry-run/apply/CAS/actor/blocker/rollback đã được test trên DB riêng. Chưa áp dụng công cụ lên DB 18082. Việc nâng ứng dụng phải phối hợp backend/exporter/worker/config/UI cùng phiên bản.

## Bằng chứng và giới hạn

- task04/admin-default-high-preview.png: ba ô mặc định Cao trên preview thật.
- task04/admin-severity-real-api.png, ongoing-real-engine.png: Chrome UI → API config → Python engine thật → ingester/event UI; kiểm tra 409 và mức lịch sử, đợi server freshness hết hạn.
- task04/regression: bố cục Live/Sự kiện/các lần/mobile với counts fixture ghi rõ, ảnh/clip tổng hợp có JWT. Ảnh Task 3 giữ ở thư mục riêng.
- effective-config-defaults.fixture.json được tạo từ backend defaults/response model, không phải cấu hình live. FE_SPEC có bản nhúng để AI khác chạy độc lập.
- ai-worker/.runtime/task04-image.json ghi image nguồn/test và inventory; Python/OS packages không đổi. H.264/yuv420p 160×96, 1,5 giây, seek 0,75 giây xác nhận trên Chrome; không suy rộng thành benchmark clip dài.
- requirement.txt có block image do Linux validator cập nhật theo ID thực mỗi lần build; uv.lock/package-lock.json không đổi. Dockerfiles đóng gói contracts cho parser v2.
- Không xóa file. Legacy config v1 được copy vào ai-worker/tests/fixtures/events-v1.json để các test công thức/cooldown lịch sử vẫn chạy.
- Chưa nâng deployment 18082; bản năm video tiếp tục dùng phiên bản trước. Task 5 (realtime/tín hiệu chú ý) chưa bắt đầu; badge/toast/tab/audio toàn ứng dụng vẫn phụ thuộc phạm vi chưa được trả lời. Chưa benchmark clip dài, FPS/latency/model accuracy hoặc cooldown qua restart/nhiều worker.

Dừng sau Task 4 để chủ dự án nghiệm thu. Không tự bắt đầu Task 5.

Rà soát validation cuối: test HTTP thực xác nhận client cũ không ghi được risk formula/field runtime không hỗ trợ và NaN trả 422, không làm lỗi serialize 500 hoặc lưu revision. Kết quả backend ở backend/.runtime/task04-backend-final.log thay cho lượt backend trong log full trước đó nếu có thay đổi validation sau lượt full.
