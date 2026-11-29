# Chuẩn bị nâng panel trên bản 18082 — 26/11/2026

**Trạng thái mới nhất 26/11/2026: đã triển khai lên 18082 theo phê duyệt “Duyệt triển khai, giữ volume media”.** Xem [kết quả thực tế và lệnh vận hành đúng overlay](../testing/alerts-18082-deployed.md). Các phần bên dưới là hồ sơ chuẩn bị/diễn tập trước cutover, không phải trạng thái nguồn hiện tại. Bản mới dùng DB 1.3.0/migration a13e20261125, Event JSON 1.0.0, Dashboard API 2.2.0 và config 2.0.0 đã duyệt; không thiết kế thêm hợp đồng trong đợt triển khai.

## 1. Bản đang chạy và bộ ứng viên

- Project Docker: `fa26ai42-wall-preview`, UI `http://127.0.0.1:18082`.
- Kiểm tra trước/sau chuẩn bị: tám dịch vụ đang healthy, không restart; DB nguồn vẫn `76ad87b294e0`.
- Có 13 camera, trong đó 5 video giả lập bật và 8 mẫu cũ tắt; một ROI. Snapshot sao lưu có 4.556 sự kiện và 10.938 transition. Số nguồn tiếp tục tăng vì không dừng AI trong bước chuẩn bị.
- Không có kênh/delivery hay config revision trong snapshot. Không phải chuyển override hiện hữu; ba mức mặc định ở code/config 2.0 đều HIGH. Vẫn phải dry-run lại ở thời điểm áp dụng nếu người dùng chỉnh cấu hình sau snapshot.
- Media tree đo được 6.038.364 KiB, khoảng 5,76 GiB, gồm các bind mount nguồn video. Chưa sao lưu toàn bộ media. Volume gốc và video đầu vào chưa bị sửa/xóa bởi bước chuẩn bị.
- Bằng chứng lịch sử tiếp tục là dữ liệu cũ: không thể tự tạo lại full-frame từ ảnh crop, không tự chuyển codec clip cũ. Các clip mp4v lịch sử có thể chưa phát được trên Chrome; H.264/full-frame của worker mới áp dụng cho lần ghi mới. Bước chuẩn bị mới kiểm tra metadata, chưa đọc/giải mã toàn bộ media cũ.
- Kiểm tra dung lượng lần đầu: C 3,85 GB/D 6,53 GB; kiểm tra sau diễn tập: C 5,72 GB/D 6,53 GB. Số trống thay đổi theo hệ thống; không có thao tác dọn/xóa trong công việc này. Không build lại CUDA hoặc tải dependency.

| Thành phần | Bản ứng viên |
|---|---|
| Backend/migrate/consumer/exporter/alert-worker | `fa26ai42-alerts-backend:20261126` |
| Backend image ID | `sha256:ed6d6378440da913955e6b7e5baa17d5ca5d4ae4197c2dcee584cbdff41c08b6` |
| Runtime backend tái sử dụng | `sha256:8792ac0e747aac27ca27a6b2733cc5feba76df273560416845620803793788cc` |
| AI | `fa26ai42-task04-policy:20261126` |
| AI image ID | `sha256:bc93d6f09d8de7c5e2596e5ddff7f89c2b97a3da7e3cabef3b62fbf61154e65f` |
| UI | `frontend/.runtime/task06-dist`, JS `index-DSQvOX15.js` |
| UI index SHA256 | `3a1d0963b05a7751e86e5ca990331fcfb4cf898f09b535e957ccbf43d4ea122f` |
| Overlay để duyệt | `infra/alerts-release.proposal.yaml`, đã `docker compose config --quiet` thành công, chưa up/run |

Image backend mới chỉ copy mã/migrations/scripts/config/contracts; Dockerfile kiểm tra nguyên byte pyproject.toml/uv.lock với runtime cũ và build `--network none`. Đã so khớp danh sách package Python giữa runtime nguồn và image ứng viên: không đổi. Không thay package locks. AI dùng lại image đã kiểm chứng ở Task 4, không build lại hay đổi model.

Overlay chỉ chọn image cho các service có sẵn và thay bind mount UI sang bundle Task 6. Giữ nguyên `.env`, JWT, tài khoản, PostgreSQL/Redis/media volumes, model, đường dẫn năm video và ROI. Không chạy script đăng ký tám camera mẫu hoặc tạo lại bộ dữ liệu.

## 2. Bằng chứng đã chạy

- `tools/prepare_alerts_rollout.py` mặc định chỉ in help, phải có `--rehearse` mới sao lưu/diễn tập. DB nguồn được đọc bằng pg_dump; toàn bộ migration/backfill/config apply diễn ra trên DB test mới, tên bị khóa bằng regex. Không có lựa chọn apply lên DB nguồn, `--clean`, DROP, cleanup hoặc restart.
- 12 unit tests đạt, gồm chặn nhầm target, binary backup không qua pipeline text, không ghi đè file, giữ archive hỏng/partial để xem lại và mặc định không thực thi.
- Archive custom-format: **1.290.653 byte**, SHA256 `04185f46988d3e679c769b873d2dc6ccad684e5a9baffbb6dcded16cfa5ef65d`.
- Clone nâng `76ad87b294e0 → a13e20261125`; Alembic check không phát hiện chênh lệch. Backfill gán đủ 4.556 event, chạy lần hai gán thêm 0. Cấu hình có 0 revision cần chuyển, không blocker.
- SHA256 trên các cột gốc của chín bảng khớp trước/sau và sau restore độc lập. Loại trừ `events.updated_at` do ORM cập nhật khi gán group_id; loại trừ `config_revisions.is_active` vì converter được phép thay trạng thái này. Với snapshot hiện tại bảng config trống. Các trường event ID, camera/ROI, track, thời gian nghiệp vụ, score/level, metadata, media path và trạng thái gốc được giữ nguyên.
- API source trên clone đọc được 3 nhóm/4.556 lần chưa xử lý, 13 camera, chi tiết/các lần và effective config HIGH cho ba loại. JWT test được ký bằng secret test cho admin có sẵn; không phải kiểm tra lại mật khẩu thật.
- Restore archive vào **DB test mới thứ hai** giữ nguyên revision nguồn và toàn bộ dấu vân tay cũ. Hai DB clone được giữ lại, không xóa.
- Image backend ứng viên đã khởi động Uvicorn và gọi HTTP thật tới các endpoint metadata với `default_transaction_read_only=on` trên clone. Không khởi động consumer/exporter/sender/AI hay đọc body media ở phép thử này. Không mở cổng host.
- Lượt backup/migration/backfill/API/restore native mất khoảng 60,3 giây theo thời gian filesystem; không dùng làm cam kết downtime trên bản thật.
- UI Task 6 vẫn là bundle đã qua 263 tests/100% bốn chỉ số, 18 Chrome. Không sửa app backend/AI/frontend trong bước chuẩn bị; chỉ bổ sung công cụ/Dockerfile/overlay đề xuất/tài liệu.

Report chi tiết và archive nằm trong thư mục private do `infra/.runtime/alerts-rollout/current.txt` trỏ tới. `.runtime` bị ignore. Archive chứa bản ghi người dùng/cấu hình: không đưa vào Git hoặc chia sẻ. Báo cáo tổng hợp không chứa mật khẩu/token; không in Docker Compose config đã nội suy env.

## 3. Điểm cần biết về khôi phục

Migration a13e20261125 **từ chối downgrade nếu đã có group/evidence/batch-operation/false_alarm**. Không dùng lệnh downgrade để hoàn tác sau backfill, không sửa migration cũ hoặc xóa dữ liệu để vượt guard. Nếu cần quay dữ liệu lại, giữ bản hiện tại để điều tra và restore archive vào DB trống mới; chỉ chuyển kết nối theo phương án được duyệt, không DROP hoặc ghi đè DB cũ.

Không chỉ quay AI về tag `fa26ai42-ai-worker:0.1.0`: mã nằm trong image đó chỉ hỗ trợ một camera. Bản năm camera hiện tại dùng bind mount app từ host, trong khi mã host đã cập nhật qua các task. Tag cũ không phải checkpoint chính xác của mã Python đang nằm trong bộ nhớ process cũ.

Đã lưu riêng mã trong image cũ và bundle frontend cũ. Mốc dự phòng nhiều camera là image Task 2 `fa26ai42-task02-media:20261125`, ID `sha256:500548aaa14b2c8a63f949e74467b88fc7b624c26528b3f45e44c03c23c84c1d`, cùng app/config 1.0.0 lấy từ chính image đó. Phép thử ngoại tuyến xác nhận 5 job camera đồng thời, đường phát lặp và FFmpeg. Đây là worker giả, chưa phải diễn tập phục hồi GPU/năm video thật; không cam kết khôi phục nguyên trạng tiến trình cũ.

Nếu phải quay về trước Task 4: backend cũ + DB restore revision cũ + bundle UI cũ + image/app/config Task 2 phải được dùng đồng bộ; tuyệt đối không gắn app host hiện tại vào image 0.1.0 rồi coi là rollback. Dùng snapshot app Task 2 để thay bind mount `/workspace/ai-worker/app`, không lấy nhầm snapshot một-camera. Không trộn schema cũ với backend nhóm mới. Cần kiểm tra lại live/video trước khi cho tác vụ ghi tiếp tục.

## 4. Trình tự đã duyệt — hồ sơ kế hoạch trước thực thi

1. Chủ dự án duyệt nâng 18082 và quyết định có cần bản sao media đầy đủ trước hay chấp nhận backup DB + giữ nguyên volume hiện có. Nếu chọn full media, phải bố trí thêm dung lượng; agent không tự xóa file.
2. Kiểm tra lại image IDs/bundle SHA/Compose/env file và dung lượng, không pull/build sạch. Lưu snapshot mới của thông tin camera/ROI/config/worker state. Không thao tác xử lý hoặc chỉnh quản trị trong khoảng bảo trì.
3. Dừng AI có thời gian đóng clip, dừng exporter/alert-worker; giữ consumer đọc hết stream. Chỉ dừng consumer sau khi pending=0/lag=0. Không ACK giả, không xóa stream, không tự sửa các event active lịch sử.
4. Dừng API/frontend để không có thao tác người dùng xen vào; tạo **backup DB mới sau quiesce**, tính checksum và kiểm tra TOC/restore. Archive diễn tập hiện tại không thay cho backup lúc cutover vì nguồn đã tiếp tục có sự kiện mới. Giữ nguyên Redis/media volumes và các image/bundle cũ.
5. Với overlay đề xuất, chạy service migrate ứng viên một lần (upgrade + bootstrap idempotent không đổi password của admin sẵn có). Dry-run backfill/config lại trên DB thực. Chỉ apply đúng plan mới đã kiểm tra; không dùng checksum của clone cho một plan khác. Backfill theo batch, kiểm tra 0 ungrouped và chạy lại trả 0. Nếu có blocker/config thay đổi ngoài kế hoạch thì dừng, giữ artifacts và báo chủ dự án.
6. Khởi động API/frontend ứng viên, kiểm tra login hiện có, groups/counts/handling đọc, mức mặc định/cấu hình và media cũ. Không thực hiện thao tác xử lý thật để kiểm thử. Chưa cho producer/sender chạy nếu read smoke không đạt.
7. Khởi động consumer/exporter rồi AI bằng image Task 4; xác minh chính xác năm camera vẫn bật, ROI cũ còn, metadata/JPEG mỗi nguồn tiếp tục tăng, Full/1/4/8, chi tiết, bbox/trails/session. Phiên tracking đổi khi restart là bình thường, UI phải báo phiên mới. Kiểm tra event/media mới qua pipeline thật và clip H.264; không đổi model/thuật toán để che ID switch.
8. Chỉ bật alert-worker khi đã xác nhận danh sách kênh và không kích hoạt gửi ra ngoài chưa được duyệt. Snapshot hiện tại có 0 kênh; nếu thực tế thay đổi, kiểm tra lại trước khi bật sender. Theo dõi lag/pending, lỗi config và dung lượng; ghi báo cáo ba mục rồi dừng nghiệm thu.

Ví dụ **chỉ kiểm tra cấu hình, không triển khai**, chạy từ thư mục reuse_project:

```powershell
docker compose -p fa26ai42-wall-preview --env-file infra/.runtime/wall-preview.env -f compose.yaml -f infra/preview-camera-wall.yaml -f infra/alerts-release.proposal.yaml config --quiet
```

Nếu có lỗi trước khi cho tác vụ ghi chạy lại: giữ các writers dừng, không restart liên tục hoặc tự downgrade. Ưu tiên sửa tiếp ở bản mới khi lỗi chỉ ở mã. Nếu phải phục hồi DB, tạo DB phục hồi mới từ backup mới nhất và kiểm chứng trước khi chuyển kết nối; giữ DB đang lỗi và mọi media/artifact. Nếu đã cho ghi mới, sao lưu trạng thái mới rồi trình rõ chênh lệch dữ liệu trước quyết định restore; không tự làm mất các sự kiện mới.

Đây là kế hoạch có gián đoạn bảo trì, chưa phải triển khai không downtime hoặc rollback tự động. Chưa nghiệm thu cold recovery GPU/video thật hay full media disaster recovery.

## 5. Tái lập và xem kết quả an toàn

```powershell
& 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\backend\.venv\Scripts\python.exe' -m pytest -q --override-ini='addopts=' 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\tests\unit\test_alerts_rollout.py'
```

Muốn tạo một backup/diễn tập **mới** (không triển khai bản thật):

```powershell
& 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\backend\.venv\Scripts\python.exe' 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\tools\prepare_alerts_rollout.py' --rehearse
```

Mỗi lượt tạo archive và hai DB test mới, không ghi đè/xóa lượt cũ. Docker phải truy cập được; dùng backend venv hiện có. Không cài thêm thư viện. Báo cáo công khai: `docs-ai/designs/alerts-review-20261125/rollout-preparation-results.json`.
