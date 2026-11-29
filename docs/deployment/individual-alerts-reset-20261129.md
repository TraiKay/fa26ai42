# Làm sạch lịch sử và nâng bản cảnh báo độc lập

Ngày 29/11/2026. Chủ dự án đã duyệt xóa lịch sử cảnh báo ở cả bản thử 60381 và bản chính 18082 sau sao lưu, giữ camera, ROI, tài khoản, cấu hình và kênh cảnh báo. Không xóa file vật lý hoặc volume. Tài liệu này là quy trình chuẩn bị; không phải biên bản đã triển khai.

## 1. Phạm vi và trạng thái khảo sát

| Môi trường | Docker Compose project | Origin | Trạng thái chỉ đọc lúc khảo sát |
| --- | --- | --- | --- |
| Chính | `fa26ai42-wall-preview` | `http://127.0.0.1:18082` | e15; 13 camera, 1 ROI, 1 user, 0 config revision, 0 kênh; 10.774 event và 590 occurrence |
| Thử | `fa26ai42-rule-check-6c3442cd07` | `http://127.0.0.1:60381` | e15; 14 camera, 8 ROI, 1 user, 21 config revision, 0 kênh; 708 event và 1.081 occurrence |

Số cảnh báo tiếp tục tăng khi AI đang chạy. Số ở bảng không dùng làm điều kiện xóa; backup mới sau khi dừng ứng dụng mới là mốc dữ liệu chính xác. Lúc khảo sát không có delivery ngoài đang chờ và không gửi thử Telegram/email.

Các service chính gồm postgres, redis, backend, frontend, ai-worker, event-consumer, config-exporter, alert-worker. Bản thử lúc khảo sát chưa có alert-worker. Bản nâng cấp sẽ chạy service alert-worker đã có trong Compose cho cả hai môi trường để hỗ trợ cảnh báo độc lập; hiện cả hai không có kênh đã lưu.

Backend đang chạy `fa26ai42-behavior-backend:20261129-eb0b7e71ed`, image ID `sha256:7d8d148317dd221c46f02e42cab89bd99097608fab8f7c3906728b3d60fc2459`. AI dùng `fa26ai42-task04-policy:20261126`, ID `sha256:bc93d6f09d8de7c5e2596e5ddff7f89c2b97a3da7e3cabef3b62fbf61154e65f`. Frontend Nginx dùng image hiện có và bundle bind riêng. Image/backend mới phải được ghi lại sau khi build và kiểm chứng; không tự coi tag cũ là mã nguồn mới.

## 2. Dữ liệu sẽ xóa và dữ liệu giữ

Xóa toàn bộ hàng trong đúng chín bảng lịch sử:

1. `events`
2. `event_transitions`
3. `event_handling_transitions`
4. `event_groups`
5. `event_group_handling_operations`
6. `event_evidence`
7. `behavior_occurrences`
8. `behavior_handling_transitions`
9. `alert_deliveries`, gồm cả lịch sử gửi thử cũ

Giữ nguyên `users`, `cameras`, `rois`, `alert_channels`, `config_revisions` và `alembic_version` trong thao tác reset. Migration f16 và converter config 3 thực hiện sau bước reset, theo hợp đồng đã được duyệt, là thao tác nâng phiên bản riêng.

Reset dùng một transaction `TRUNCATE ... CONTINUE IDENTITY RESTRICT`: không `CASCADE`, không reset sequence. Khóa whitelist bảng và kiểm FK trước khi chạy. Có bảng mới hoặc FK từ dữ liệu khác vào lịch sử thì dừng để kiểm tra. Tránh tái dùng integer ID, vốn tham gia tạo delivery reference.

Không sửa ảnh, clip, video đầu vào, weights hoặc nội dung volume media. DB backup giữ mapping và các định danh của bằng chứng cũ. Đây là backup DB cộng giữ volume hiện tại; **không phải bản sao media độc lập**.

## 3. Ranh giới Redis và phiên tracking mới

Chỉ xóa DB sẽ làm consumer đọc lại bản tin cũ hoặc làm Live tiếp tục hiển thị metadata phiên cũ. Vì vậy sau reset DB, khi mọi ứng dụng vẫn dừng, đổi tên các key lịch sử sang `history-reset:<run>:<tên key cũ>`:

- `security-events-v1`
- `security-events-v1:behavior-transition`
- `dashboard-event-updates-v1`
- `live-frame-v1:<camera UUID>` và `live-frame-v1-v2:<camera UUID>`

`RENAME` thực hiện bằng một Lua transaction, giữ stream, consumer group và pending cũ trong key lưu trữ; không ACK giả, không FLUSH, không DEL. Key lưu trữ được bỏ TTL để giữ metadata phục vụ điều tra. Lua từ chối đè key lưu trữ đã tồn tại. Stream mới được consumer tạo theo cơ chế hiện có. AI restart tạo session UUID mới; không nối track phiên cũ vào lượt test mới.

Giữ `worker-runtime-v1` và key không thuộc whitelist. Chạy config-exporter mới trước AI và xác minh config 3 mới đã xuất; không để AI đọc bản runtime cũ trong lúc nâng.

## 4. Lệnh chuẩn bị và kiểm tra công cụ

Từ bất kỳ PowerShell, dùng đường dẫn tuyệt đối để tránh lặp `reuse_project`:

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project'
& '.\backend\.venv\Scripts\python.exe' -m pytest -q '.\tools\tests\test_reset_alert_history.py'
& '.\backend\.venv\Scripts\python.exe' '.\tools\rehearse_alert_history_reset.py'
& '.\backend\.venv\Scripts\python.exe' '.\tools\reset_alert_history.py' inspect --target trial
& '.\backend\.venv\Scripts\python.exe' '.\tools\reset_alert_history.py' inspect --target main
```

Kết quả đã chạy: 25 ca guard đạt. Diễn tập PostgreSQL trên DB test mới xóa 3.106 hàng lịch sử clone, giữ fingerprint các bảng được bảo vệ và giá trị sequence. Redis test DB14 kiểm tra đổi ranh giới, giữ group/pending, replay idempotent và chặn collision. Artifact: `backend/.runtime/individual-alerts-history-rehearsal/a8a5e85bab1a4661bbcc368052803fca/result.json`. Cả hai deployment nguồn chưa bị dừng/reset bởi lượt diễn tập này.

## 5. Trình tự bảo trì từng môi trường

Làm bản thử trước, nghiệm thu rồi mới bản chính. Công cụ reset **không tự dừng hoặc khởi động service**, không tự deploy.

1. Hoàn tất test/build và khóa bundle, source AI/config snapshot và image backend. Build backend offline bằng `infra/refresh-alerts-backend.Dockerfile` với base image hiện tại đã đối chiếu ID; file này kiểm `pyproject.toml` và `uv.lock` nguyên byte. Không cài dependency mới.
2. Lưu Compose overlay hiện tại và hash/mount/image/model. Không ghi env đã nội suy hoặc secret vào báo cáo. Dùng đúng env của từng môi trường.
3. Bắt đầu bảo trì: dừng frontend/backend để chặn thao tác người dùng, dừng alert-worker nếu có, dừng AI có grace period để đóng bằng chứng, rồi dừng consumer và exporter. Giữ postgres/redis chạy. Không chạy process ghi ngoài Docker trong lúc này.
4. Chạy snapshot theo target. Tool bắt buộc mọi application container của target phải dừng, đúng Compose project và cổng đã khóa. Backup custom-format mới, kiểm TOC, restore vào DB test mới `fa26ai42_history_restore_<run>` trong `fa26ai42-task65a-postgres`, so fingerprint tất cả bảng. DB test được giữ lại.

```powershell
& '.\backend\.venv\Scripts\python.exe' '.\tools\reset_alert_history.py' snapshot --target trial --approved-history-reset
# Đọc manifest.json vừa được in; thay <run> bằng chuỗi 32 ký tự của lần đó.
& '.\backend\.venv\Scripts\python.exe' '.\tools\reset_alert_history.py' reset --target trial --run '<run>' --approved-history-reset
```

5. Kiểm receipt `state=completed`, chín bảng bằng 0, fingerprint bảng bảo vệ bằng trước reset và Redis key cũ đã nằm dưới prefix lưu trữ. Đường dẫn backup/manifest trong `infra/.runtime/individual-alerts-history-reset/<run>/`. File dump/Redis snapshot chứa dữ liệu riêng, không chia sẻ hoặc đưa vào Git.
6. Nâng DB f16/config 3 bằng bộ mới đã kiểm. Không bootstrap lại tài khoản, đăng ký camera mẫu, backfill group hoặc dùng nguồn test ghi đè thiết lập của môi trường còn lại.
7. Áp dụng source snapshot/bundle/image đồng bộ. Giữ mount video hiện tại, volume DB/Redis/media, model và thiết lập. Khởi động backend + config-exporter/consumer trước, kiểm config effective/Redis có version 3, sau đó AI và frontend; alert-worker hiện có trong Compose được khởi động trên cả hai môi trường. Không tự tạo kênh hoặc gửi thử ra ngoài.
8. Kiểm bản ghi mới từ video: session mới, feed/count từng UUID, một start/update/end không thành nhiều hàng, handling đúng một event, ảnh/clip đúng ID, bbox/track đỏ CAM 01 đúng phạm vi và Full/1/4/8 không đổi ID. Không tạo cảnh báo giả trên DB chính để lấp số liệu.
9. Khi bản thử đạt, lặp snapshot/reset với `--target main` và run riêng cho 18082. Không dùng receipt của trial cho main. Cập nhật inventory/image/bundle/versions và biên bản sau khi kiểm thực tế.

## 6. Compose/mount phải giữ

Main dùng `compose.yaml`, `infra/preview-camera-wall.yaml`, overlay release đang chạy; env `infra/.runtime/wall-preview.env`. Label backend/frontend lúc khảo sát trỏ overlay snapshot `infra/.runtime/behavior-release/eb0b7e71ed/overlay-candidate.yaml`; AI/worker trỏ bản nội dung tương đương tại `infra/alerts-release.yaml`. Khi tạo overlay mới cần thay toàn bộ app service đồng bộ, không chỉ thay file đang có tên ổn định.

Trial dùng cùng base và các overlay trong `infra/.runtime/behavior-rule-check/6c3442cd07/`: `fixtures.yaml`, `business-camera-inputs.yaml`, `business-tracking-fix.yaml`, `business-live-poll.yaml`, `confirmed-intrusion.yaml`, theo thứ tự sau overlay release. Env riêng `test-private.env`. Camera test dùng bind `media/bussiness-test` tại `/workspace/media/bussiness-test`. Không gỡ mount này khi cập nhật app. File tracking fix bind vào riêng module cần được thay bằng snapshot source mới đã kiểm; không để bind cũ đè source mới ngoài ý muốn.

Volume media riêng `fa26ai42-wall-preview_media` và `fa26ai42-rule-check-6c3442cd07_media`. Không dùng `docker compose down -v`, Docker prune, xóa volume hoặc sửa video để làm sạch lịch sử.

## 7. Dừng an toàn và khôi phục

Nếu snapshot, fingerprint, FK, port, checksum, inventory hoặc Lua không đạt, công cụ dừng và **không tự resume**. Phải xem manifest và trạng thái: `snapshotted`, `database_reset` hoặc `completed`. Thất bại sau DB reset vẫn giữ backup đã restore kiểm chứng, Redis dump và mọi media; giữ dịch vụ dừng cho đến khi hoàn tất ranh giới Redis hoặc khôi phục đồng bộ.

Không downgrade f16 để né guard. Nếu cần quay về dữ liệu cũ, restore dump vào DB trống mới, kiểm fingerprint và đổi kết nối sang DB đó cùng image/bundle/config snapshot tương ứng. Không ghi đè hoặc drop DB đang có. Redis stream/key cũ được giữ dưới prefix trong receipt; không đưa lại stream cũ vào consumer đang chạy trên DB đã reset. Rollback cụ thể cần kiểm đồng bộ phiên/consumer trước khi cho writers chạy.
