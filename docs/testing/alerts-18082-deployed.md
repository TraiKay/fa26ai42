# Bản panel đã triển khai trên 18082 — 26/11/2026

**Bản hiện tại sau D5 ngày27/11:** đã lên DB1.4/API2.3, backend cd463bf4... và bundle group-delete-release-20261126172300_e9d49f25 để xóa mềm nhóm. [Kết quả/cách thử/lệnh kiểm tra D5](group-delete-d5-20261127.md). Backup và kết quả bên dưới là cutover26/11 được giữ nguyên làm lịch sử; active overlay vẫn cùng đường dẫn nhưng đã chọn bộ D5.

**Cập nhật frontend cùng ngày:** form Cấu hình đã chuyển sang số hiệu lực cụ thể/Bật-Tắt theo yêu cầu, bundle hiện tại `frontend/.runtime/config-values-dist-20261126`. Xem [kết quả thay đổi form](config-values-20261126.md). Overlay active vẫn `infra/alerts-release.yaml`; bundle Task 6 và manifest/backup cutover cũ được giữ lại. Các số liệu cutover bên dưới là snapshot trước lần cập nhật frontend này.

Chủ dự án đã duyệt triển khai có bảo trì, tạo backup DB mới và giữ volume media. Bản mới đang chạy tại **http://127.0.0.1:18082/live**; đăng nhập bằng tài khoản hiện có. Không tạo tài khoản hay đổi mật khẩu để kiểm thử. Bộ preview test 15186/API 18006 tiếp tục là môi trường riêng.

## 1. Kết quả thực tế

- Tám dịch vụ chạy healthy; migrate thoát mã 0. Backend/consumer/exporter/sender dùng `fa26ai42-alerts-backend:20261126`, AI dùng `fa26ai42-task04-policy:20261126`; frontend dùng bundle `frontend/.runtime/task06-dist`. Image IDs được đối chiếu manifest, không cài thêm package hoặc build lại CUDA.
- DB nguồn nâng lên `a13e20261125`. Snapshot sau dừng writers có **4.642 sự kiện**: backfill đủ, chạy lại thêm 0, dấu vân tay các cột lịch sử được giữ nguyên theo phạm vi đối chiếu trong kế hoạch. Không sửa score/level/tracking hoặc bằng chứng lịch sử.
- Backup mới **1.313.903 byte**, SHA256 `49fa36bc7fd423e4b5039642b6cad7b17712243c1b501c3a2ab1a3874d186181`; đã restore độc lập vào DB test mới trước khi nâng nguồn. Backup/env nằm trong thư mục private được trỏ bởi `infra/.runtime/alerts-cutover/current.txt`, không chia sẻ archive/env.
- Vẫn 13 camera: đúng **5 video nghiệp vụ bật**, 8 mẫu cũ tắt; giữ một ROI. Năm JPEG có xác thực giải mã được và sequence tăng. Model host/container cùng SHA256 `4efeedea5e4c349f8a131ff4f8897c75d06d934c2e465503d0afe88d16b467ae`.
- Chrome thật trên 18082: đăng nhập, danh sách/chi tiết nhóm, J/K/Enter, form ba mức mặc định Cao, âm mặc định tắt, Full/1/4/8, mở CAM 05 và mobile 375 px đạt, không pageerror. Chế độ 8 chỉ hiển thị 5 nguồn vì chỉ có 5 camera bật; không tạo thêm nguồn giả.
- UI chi tiết tải được ảnh toàn khung có bbox và clip thực tế; clip H.264 640×360, 12,777 giây phát/tua được trong UI Chrome. API clip có xác thực trả `206` cho `Range: bytes=0-1023`; ảnh toàn khung trả JPEG.
- Snapshot cuối: **4.675 sự kiện / 4 nhóm**, gồm **33 sự kiện mới kết thúc có clip**, cả 33 áp dụng `manual_per_type`, HIGH/70. Không còn event chưa gán nhóm; Redis consumer pending=0, lag=0. Đây là số tại thời điểm kiểm tra, tiếp tục tăng khi video lặp.
- Không có kênh hay delivery; alert-worker được bật sau khi xác nhận điều này. Không tạo kênh hoặc gửi Telegram/email để kiểm thử.
- 28 guard tests công cụ backup/source đạt; FE_SPEC đối chiếu đủ 15 frozen sources. Bộ app source/bundle đã qua 263 FE tests, coverage 100% bốn chỉ số và 18 Chrome ở Task 6; không chạy bộ E2E ghi dữ liệu test lên DB thật.

## 2. Bạn kiểm tra trên UI

1. Mở http://127.0.0.1:18082/live và tải lại trang nếu đang mở bản cũ; đăng nhập tài khoản cũ.
2. Chọn Full để xem 5 video, chuyển 4/8 rồi mở CAM 05. Kiểm tra ROI, nhãn đối tượng/ID và vệt khi có đối tượng. Tracking restart tạo phiên mới; ID chỉ có nghĩa trong camera/phiên, không sửa thuật toán để làm đẹp ID.
3. Quan sát panel Cảnh báo, chip đếm nhóm kèm tổng số lần; mở chi tiết và các lần trong nhóm. Lần mới có ảnh toàn khung/bbox và clip H.264. Lịch sử cũ có thể chỉ có ảnh crop hoặc clip codec cũ.
4. Ở trang Sự kiện, focus danh sách rồi J/K và Enter. A/F mở xác nhận; chỉ xác nhận nếu bạn thực sự muốn cập nhật trạng thái.
5. Quản trị → Cấu hình: Xâm nhập, Vi phạm vùng cấm, Lảng vảng đều mặc định Cao. Mức mới chỉ chốt khi sự kiện mới bắt đầu. Âm báo phải tự bật trong Live/Sự kiện.

## 3. Kiểm tra bằng lệnh chỉ đọc

Các đường dẫn tuyệt đối dùng được dù PowerShell đang ở thư mục nào:

```powershell
& 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\backend\.venv\Scripts\python.exe' 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\tools\check_alerts_live_release.py' --frames
& 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\backend\.venv\Scripts\python.exe' 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\tools\check_alerts_release_evidence.py'
docker ps --filter name=fa26ai42-wall-preview --format '{{.Names}} {{.Status}}'
```

Hai script đăng nhập/GET, lưu artifact private, không cập nhật handling/config. Chúng kiểm tra đúng trạng thái nghiệm thu hiện tại (5 nguồn, một ROI, mức HIGH); nếu chủ dự án đổi cấu hình hợp lệ sau này thì cần điều chỉnh kỳ vọng trước khi dùng lại, không tự khôi phục cấu hình để ép test đạt.

Chrome kiểm tra đọc trên bản thật, từ frontend:

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\frontend'
node '.\tools\check_alerts_production.mjs' live
```

## 4. Dừng / mở lại đúng bản đã triển khai

Chạy từ `reuse_project`, luôn có đủ **ba** file Compose, đặc biệt `infra/alerts-release.yaml`. File overlay này chọn đúng backend/AI/bundle; bỏ nó sẽ chọn lại bộ cũ không tương thích schema hiện tại.

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project'
docker compose -p fa26ai42-wall-preview --env-file infra/.runtime/wall-preview.env -f compose.yaml -f infra/preview-camera-wall.yaml -f infra/alerts-release.yaml stop
docker compose -p fa26ai42-wall-preview --env-file infra/.runtime/wall-preview.env -f compose.yaml -f infra/preview-camera-wall.yaml -f infra/alerts-release.yaml up -d --no-build --pull never --wait --wait-timeout 180
```

Không chạy lại `initialize_environment.py`, `validate_camera_wall.py` hoặc công cụ đăng ký tám mẫu trên bản năm video hiện tại: các công cụ đó có ghi nguồn/cấu hình. Không ghi đè bundle đang mount bằng build mặc định. Archive/clones/images/bundle cũ được giữ lại; không dọn volume hay xóa file.

## 5. Giới hạn và khôi phục

- Volume **fa26ai42-wall-preview_media** giữ nguyên cho backend/AI; **chưa có bản sao đầy đủ media**, đúng lựa chọn đã duyệt. DB backup không chứa byte ảnh/video. Dung lượng kiểm tra cuối C ~5,59 GiB, D ~6,52 GiB; không dọn/xóa dữ liệu.
- Không chuyển codec/bổ sung ảnh toàn khung cho lịch sử cũ, không tự kết thúc event active lịch sử. Chưa nghiệm thu RTSP vật lý, độ chính xác model, hiệu năng chạy dài 4–8 camera hoặc loa thật.
- Có bảo trì trong quá trình cutover; không dùng thời gian diễn tập để khẳng định downtime thực tế hoặc SLA.
- Migration không cho downgrade sau backfill. Nếu cần khôi phục: giữ DB hiện tại, restore archive vào **DB mới**, chuyển bộ backend/UI/AI/config đồng bộ theo [kế hoạch khôi phục](../deployment/alerts-18082-rollout.md). Image AI 0.1.0 chỉ có runtime một camera; fallback Task 2 chưa thử phục hồi GPU/video thật.
- Một số lỗi công cụ kiểm chứng đã sửa trong phiên (kiểm tra nhầm version ở root runtime snapshot, console Windows không in được tiếng Việt, tên HTTP header khác hoa/thường, locator bbox trùng thumbnail). Không đổi schema/config hoặc mã thuật toán ứng dụng để xử lý các lỗi công cụ này.

Báo cáo tổng hợp: `docs-ai/designs/alerts-review-20261125/rollout-deployment-results.json`. Chi tiết private/API/Chrome/codec/service states nằm dưới pointer cutover; không đưa env/DB dump vào tài liệu chia sẻ.
