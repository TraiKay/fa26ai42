# Chạy hệ thống bằng Docker Compose

**Cập nhật 29/11/2026:** bản 18082 đã triển khai Hành vi tại revision `e15e20261128`, release `eb0b7e71ed`. Tiếp tục dùng `compose.yaml` + `infra/preview-camera-wall.yaml` + `infra/alerts-release.yaml` và env hiện có. Overlay cuối ghim backend mới, snapshot mã/config AI đã kiểm, bundle frontend 6C và dùng volume media hiện tại. [Cách kiểm tra và vận hành bản 18082](../docs/testing/behavior-release-18082.md)

**Cập nhật28/11/2026:** AI worker18082 đã restart chạy weights YOLOv10 a57ea975.../2 CoordAttn bằng source loader bind hiện tại. Image bc93d6f0... và7 dịch vụ khác giữ nguyên. Cần đủ compose.yaml + infra/preview-camera-wall.yaml + infra/alerts-release.yaml để giữ app/models mounts; base image đứng riêng chưa chứa loader mới. Không cần build lại cho deployment bind này. [Kiểm tra model và khôi phục](../docs/testing/coordattn-model-20261128.md). Mốc D5 phía dưới giữ nguyên như lịch sử triển khai DB/backend/UI.

Compose dùng frontend/Nginx, API, Redis consumer, config exporter, alert worker, AI worker, PostgreSQL và Redis. Migration và bootstrap admin chạy trước API và worker. File Compose nằm tại `reuse_project/compose.yaml`.

## Panel trên bản năm video18082 — cập nhật D5 ngày27/11/2026

Xóa nhóm đã xử lý đã triển khai đồng bộ: DBd14e20261126/API2.3, backend fa26ai42-group-delete-backend:d5-20261126172300-e9d49f25 (cd463bf4...), bundle frontend/.runtime/group-delete-release-20261126172300_e9d49f25 (500097F4...). Overlay active vẫn infra/alerts-release.yaml; luôn đủ ba Compose như lệnh vận hành bên dưới. Backup mới5372 event đã restore kiểm chứng, media/model/AI/dependency giữ nguyên. [Kết quả và hướng dẫn D5](../docs/testing/group-delete-d5-20261127.md). Các đoạn Task6/config-values/cutover26/11 bên dưới là mốc lịch sử, không phải bundle/backend hiện tại.

Frontend mới nhất dùng `frontend/.runtime/config-values-dist-20261126` để hiển thị số hiệu lực cụ thể trong Cấu hình; bundle Task 6 bên dưới là mốc cutover trước lần cập nhật này. Overlay active vẫn cùng đường dẫn, chọn bundle mới; image và dịch vụ backend/AI không đổi. Xem [kết quả form](../docs/testing/config-values-20261126.md).

Chủ dự án đã duyệt nâng bản thật/giữ media. Bản 18082 chạy DB a13e20261125, backend nhóm mới, AI Task 4 và bundle Task 6; tám dịch vụ healthy, backup mới/restore kiểm chứng. Luôn dùng overlay active **infra/alerts-release.yaml** sau compose.yaml và infra/preview-camera-wall.yaml, env wall-preview.env. Xem [hướng dẫn vận hành và kết quả](../docs/testing/alerts-18082-deployed.md). Không build đè bundle đang mount hoặc quay riêng một dịch vụ về image cũ. Giữ volume/ảnh/clip cũ; chưa full media backup hoặc cold GPU recovery. Image AI 0.1.0 tự nó chỉ có một camera; mốc fallback nhiều camera là Task 2 và app/config snapshot tương ứng.

## Khởi động lần đầu

Cần Docker Desktop với Linux containers và hỗ trợ GPU NVIDIA. Model của chủ dự án phải có tại `reuse_project/models/yolov10n.pt`. Đặt video đầu vào trong `reuse_project/media/samples`. Tất cả image nền được ghim version và digest trong Dockerfile hoặc Compose.

Lần build sạch cần đủ chỗ cho bộ PyTorch/CUDA, môi trường Python và các lớp image. Trên máy dự án đã xảy ra đầy ổ trong lần build lại. Nên chuẩn bị ít nhất 30 GB trống trên ổ chứa dữ liệu Docker trước khi build sạch. Đây là mức dự phòng thực hành, chưa phải số đo dung lượng tối thiểu.

Các lệnh sau chạy từ thư mục gốc repository:

```powershell
Set-Location 'D:/thinh/backup_code_bussiness/traffic-violation-detector'
& './reuse_project/backend/.venv/Scripts/python.exe' './reuse_project/infra/initialize_environment.py'
Set-Location './reuse_project'
docker compose up -d --build --wait --wait-timeout 180
docker compose ps --all
```

Script khởi tạo tạo `reuse_project/.env` với mật khẩu ngẫu nhiên và từ chối ghi đè file đã có. Có thể chạy bằng Python 3.12 ngoài `.venv` vì script chỉ dùng thư viện chuẩn. Nếu `.env` đã có, điền `DATABASE_PASSWORD`, `JWT_SECRET` và `BOOTSTRAP_ADMIN_PASSWORD` trước khi chạy Compose.

Mở `http://127.0.0.1:8080`. Tên đăng nhập và mật khẩu admin nằm trong `.env` ở `BOOTSTRAP_ADMIN_USERNAME` và `BOOTSTRAP_ADMIN_PASSWORD`. Có thể đổi `WEB_PORT` để dùng cổng khác.

## Camera và vùng giám sát

Tạo camera ở trạng thái tắt, khai báo đường dẫn file như `samples/video.mp4`, tạo ROI rồi bật camera. Backend xuất camera, ROI và revision đang lưu sang Redis theo chu kỳ 5 giây. AI worker dùng model và pipeline hiện có để xử lý.

Worker chạy tối đa tám camera đang bật theo thứ tự tạo. Các nguồn còn lại chờ suất. Khi cấu hình riêng của một camera đổi, worker đóng phiên và ghi nốt bằng chứng của nguồn đó. Cấu hình toàn hệ thống áp dụng cho mọi camera. MP4 chạy một lượt đến hết file rồi giữ trạng thái chờ. Để chạy lại file, tắt camera, chờ qua một chu kỳ exporter rồi bật lại; với cấu hình mặc định nên chờ ít nhất 6 giây. RTSP đọc liên tục qua bộ đệm khung hình mới nhất.

Nếu camera cần thông tin đăng nhập, đặt biến được `secret_ref` trỏ tới trong `infra/.env.ai-worker`, theo dạng `TEN_BIEN=ten_dang_nhap:mat_khau`. File này chỉ được nạp cho AI worker. Nhập URI RTSP trên UI với địa chỉ camera và đường dẫn stream.

Các ghi đè được hợp nhất theo thứ tự mặc định, toàn hệ thống, camera và ROI. Ghi đè riêng ROI áp dụng các tham số sự kiện. Trường không có trong cấu hình đã hỗ trợ sẽ khiến worker dừng với loại lỗi để admin kiểm tra. Mỗi phiên lưu snapshot cấu hình dưới media và ghi SHA-256 vào thuộc tính sự kiện.

## Dữ liệu và cảnh báo

- Volume PostgreSQL giữ dữ liệu nghiệp vụ.
- Volume Redis bật append-only.
- Volume media được AI worker ghi, API và alert worker đọc. JPEG, clip và snapshot cấu hình đều ở đây.
- PostgreSQL và Redis được truy cập trong mạng Compose. Giao diện web bind vào loopback của máy.
- Nginx chuyển `/api/` sang backend và tắt buffering để SSE có thể nhận heartbeat.

Điền biến Telegram/Gmail trong `.env` khi đã có đích gửi được duyệt. Alert worker xử lý các delivery đã xếp hàng. Có thể kiểm tra trước bằng một kênh dashboard.

## Kiểm tra bộ test local của 7.5

Bộ test dùng project `fa26ai42-task75-test`, môi trường `infra/.runtime/task75.env`, volume riêng và cổng 18080:

```powershell
Set-Location 'D:/thinh/backup_code_bussiness/traffic-violation-detector/reuse_project'
docker compose --env-file infra/.runtime/task75.env -p fa26ai42-task75-test ps --all
& './backend/.venv/Scripts/python.exe' './infra/validate_compose.py' --env-file './infra/.runtime/task75.env'
node './infra/validate_browser.mjs'
```

Smoke test đăng nhập qua Nginx, tạo kênh dashboard và lần gửi thử, chạy video mẫu, kiểm tra JPEG, sự kiện, snapshot và SSE. Chạy trên deployment dành riêng cho test vì lệnh tạo bản ghi camera/ROI. Thông tin đăng nhập demo lấy từ file môi trường của bộ test.

Kiểm tra trình duyệt dùng Playwright đã cài trong frontend và Chrome headless, đọc cùng file môi trường test. Ảnh sau đăng nhập được lưu tại `infra/.runtime/task75-browser`. Script này dành riêng cho deployment test cổng được ghi trong file môi trường đó.

## Cập nhật mã AI khi đã có image dependency local

Sau sự cố dung lượng, phiên bản Task 7.5 dùng lại image đã nạp CUDA thành công. Alias local cố định là `fa26ai42-ai-runtime:5a343e69beb8b2eecdacd87b20336ca9b64078fb8a8e3b7a76a3f851d562843a`. ID tương ứng được ghi trong `requirement.txt`. Dockerfile refresh so sánh nguyên byte `pyproject.toml` và `uv.lock` với image cũ; nếu khác sẽ từ chối build.

Chỉ dùng các lệnh sau khi alias trên đã có trên máy, từ `reuse_project`:

```powershell
docker build -f infra/refresh-ai.Dockerfile -t fa26ai42-ai-worker:0.1.0 .
docker compose --env-file infra/.runtime/task75.env -p fa26ai42-task75-test up -d --no-build --wait --wait-timeout 180
```

Máy mới hoặc thay đổi dependency dùng Dockerfile AI đầy đủ qua Compose. Không coi refresh là bằng chứng đã chạy lại build sạch trên máy mới.

## Kết quả và giới hạn hiện tại

Ngày 21/11/2026, tám dịch vụ đạt health check, migration thoát mã 0. Smoke test video qua YOLO/CUDA, Redis, PostgreSQL, JPEG và SSE đạt. Chrome kiểm tra đăng nhập, snapshot sự kiện và lịch sử gửi dashboard đạt. Phiên mới sau sửa bbox có sáu sự kiện kết thúc kèm clip; 18 clip đã tạo đọc được bằng OpenCV.

Bốn message có bbox âm của lần chạy trước bản sửa vẫn được giữ pending trong Redis test. Có bốn bản ghi sự kiện cũ còn active vì transition cuối bị từ chối. Không xóa, ACK giả hoặc chỉnh lịch sử các bản ghi này. Lần chạy sau bản sửa không làm tăng số pending.

Chưa nghiệm thu camera RTSP thật trong Compose, gửi Telegram/Gmail thật, TLS, backup/restore hoặc máy sạch. Nghiệm thu local Task 7.6 đã đạt trên project riêng ở cổng 18081.

## Chạy nghiệm thu Task 7

Từ reuse_project với project nghiệm thu đã dựng:

```powershell
docker compose --env-file infra/.runtime/task76.env -p fa26ai42-task76-test up -d --no-build --wait --wait-timeout 180
& './tools/validate_task_07.ps1'
```

Mở `http://127.0.0.1:18081`. Thông tin admin ở `infra/.runtime/task76.env`, khác file Task 7.5. Validator kiểm tra video, hai revision cấu hình, event/clip/delivery, zero pending, model hash, CUDA và Chrome. Project này dành riêng cho test và chỉ có kênh dashboard. Mỗi lần chạy giữ lịch sử và tạo thư mục artifact mới. Không gửi tới Telegram/Gmail thật.

Kết quả cuối ngày 21/11/2026 gồm 19 event ended, 19 clip đọc được và 21 delivery sent. Worker áp dụng debounce 1, 1,2 và 1,3 qua các phiên khác nhau. Giá trị test cuối 1,3 nằm trong DB của project này. Xem [báo cáo và hướng dẫn tái lập](../docs/testing/task-07-6-acceptance.md).

Để dừng dịch vụ và giữ dữ liệu:

```powershell
docker compose stop
```

Các lệnh cần cùng `--env-file` và `-p` nếu đang thao tác bộ test riêng. Project test Task 7 tách biệt với bản vận hành 18082 được mô tả ở đầu tài liệu.

