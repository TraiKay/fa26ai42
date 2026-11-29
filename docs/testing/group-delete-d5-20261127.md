# Xóa nhóm đã xử lý — D5 đã triển khai, 27/11/2026

Mốc model trong tài liệu này là lịch sử D5. Từ28/11, AI giữ nguyên image nhưng đã dùng loader/model CoordAttn mới và sửa snapshot che khuất; DB/backend/bundle D5 giữ nguyên. Xem [nghiệm thu model mới](coordattn-model-20261128.md).

## 1. Bản đang chạy

Chủ dự án cho continue sau D4. Đã nâng đồng bộ DB/backend/UI trên **http://127.0.0.1:18082/events**, dùng tài khoản cũ, giữ mật khẩu/JWT, camera/ROI/cấu hình và volume media. Có gián đoạn bảo trì; sau khởi động năm video đã chạy lại. Restart AI tạo phiên tracking mới, không đổi thuật toán hoặc sửa ID lịch sử.

| Thành phần | Đã kiểm chứng |
|---|---|
| DB/API |DB schema1.4.0, revision d14e20261126; Dashboard API2.3.0 |
| Backend/migrate/consumer/exporter/alert-worker |fa26ai42-group-delete-backend:d5-20261126172300-e9d49f25 |
| Image ID mới |sha256:cd463bf4f6e622d5201972e1a8562b7528fc5793f9e1c6416db374c3a8cd9d03 |
| Dependency |49 package và Python3.12.14 trong image mới khớp nguyên image cũ; refresh offline, không cài package |
| AI |Giữ fa26ai42-task04-policy:20261126 / sha256:bc93d6f09d8de7c5e2596e5ddff7f89c2b97a3da7e3cabef3b62fbf61154e65f |
| Frontend/Nginx |Giữ image sha256:c0176f36db93cdf245b4c1275d98530c56e56e132e12637e8391eadb9bb952af |
| Bundle triển khai |frontend/.runtime/group-delete-release-20261126172300_e9d49f25; bản sao riêng từ D4, không build vào đây |
| Index SHA256 |500097f41342375b63e9ae43225f4b3f9e5792136216f047f6181e4f24412a6b; kiểm tra cả asset JS/CSS |
| Model |Host/AI cùng SHA2564efeedea5e4c349f8a131ff4f8897c75d06d934c2e465503d0afe88d16b467ae |
| Event/config |Event JSON1.0.0, attrs profile1.1, runtime config2.0 không đổi |

Overlay active vẫn **infra/alerts-release.yaml**, dùng sau compose.yaml và infra/preview-camera-wall.yaml. Manifest frontend hiện tại ở infra/.runtime/frontend-release-current.json. Không ghi đè bundle cấu hình cũ, bundle D3/D4 hoặc preview15187/API18007. Preview15187 vẫn là D3, không phải bản sản phẩm.

## 2. Bạn thử trên giao diện

1. Mở18082/events; nếu đang mở bản cũ, Ctrl+F5 rồi đăng nhập bằng admin hiện có.
2. Chọn **Đã xử lý**, chọn một nhóm; nút **Xóa nhóm** nằm trong chi tiết bên phải. User thông thường không có nút; trang Live không có nút xóa.
3. Nhóm phải không còn lần chưa xử lý và không có hiện diện AI đang diễn ra. Nếu không đủ điều kiện, nút bị khóa hoặc server từ chối409; tải lại và xem nhóm thay vì cố gửi lại.
4. Bấm Xóa nhóm để xem loại/camera/ROI/tổng số lần. **Hủy** nhận focus đầu tiên; Escape hoặc Hủy đóng hộp và giữ nguyên dữ liệu.
5. Chỉ bấm **Xác nhận xóa** khi thực sự muốn ẩn nhóm. Đây là xóa mềm từng nhóm: giữ event, audit xử lý, ảnh/clip và định danh gốc. Danh sách/bộ đếm Live/Sự kiện tải lại từ server. Nếu kết quả mạng chưa rõ, chọn **Kiểm tra trạng thái**; UI không tự gửi lại DELETE.
6. Xem lại Full/1/4/8 và mở CAM05; UI hiện5 nguồn vì hiện có5 camera bật. Một phiên tracking mới sau restart có ID riêng; UUID/canonical ID cũ vẫn giữ trong lịch sử.

Trong nghiệm thu D5 chỉ mở rồi hủy hộp xác nhận, **không gửi DELETE/PATCH dữ liệu thật**. Browser chặn mọi request ghi ngoài đăng nhập. Xóa thực tế và các nhánh lỗi được kiểm tra trên DB test riêng ở D2–D4.

## 3. Lệnh kiểm tra chỉ đọc

Các đường dẫn tuyệt đối dùng được từ bất kỳ thư mục nào; Docker Desktop cần đang chạy:

```powershell
& 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\backend\.venv\Scripts\python.exe' 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\tools\check_group_delete_release.py' --frames
node 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\frontend\tools\check_group_delete_release.mjs' live
node 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\frontend\tools\check_group_delete_release.mjs' evidence
docker ps --filter name=fa26ai42-wall-preview --format '{{.Names}} {{.Status}}'
```

Đây là kiểm tra cho trạng thái bàn giao13 camera/5 nguồn bật. Nếu chủ dự án thay số nguồn/ROI hoặc xử lý/xóa hết nhóm hợp lệ, điều chỉnh kỳ vọng kiểm tra theo dữ liệu mới, không đổi dữ liệu để ép test đạt. Chế độ paused đã chạy trước khi mở lại writers; không cần dừng hệ thống để chạy lại.

Muốn chạy bộ regression D4, dùng tools/validate_group_delete_d4.ps1 theo guide D4. Bộ test đó chỉ dùng DB/Redis test mới và bundle D4 riêng; bundle triển khai là bản sao riêng nên không bị build đè.

## 4. Backup và kiểm chứng

- Đã diễn tập trước bảo trì trên DB clone mới: backup5367 sự kiện, candidate Docker chạy migration/check và API nhóm/counts/chi tiết/các lần/401/428. Tất cả cột/hàng của12 bảng ứng dụng khớp trước–sau migration và sau API; không dùng DB nguồn để thử DELETE.
- Sau khi dừng AI/exporter/sender, chờ consumer pending0/lag0 rồi dừng UI/API/consumer. Backup mới chứa **5372 sự kiện**, **1702891 byte**, SHA256 **d9ecf4df0592cb2b9338a3d282a4641211196ccbc68e1e95083a26a03a0e8602**. Restore độc lập vào fa26ai42_rollout_restore_20261126172300_e9d49f25, schemaa13 và fingerprint12 bảng khớp nguồn đã dừng.
- Nâng nguồn bằng candidate trong network namespace PostgreSQL, kiểm tra đúng DB/user/approval/run/hash backup và trạng thái dừng. Chỉ chạy migration d14 đã duyệt; không backfill/chuyển cấu hình hoặc reset admin. Alembic check đạt; mọi cột/hàng gốc của12 bảng giữ nguyên,0 tombstone ở mốc trước mở writers.
- Backend/UI khởi động trước writers; API và Chrome mở–hủy xác nhận/cấu hình trên desktop/mobile đạt. Sau đó mở consumer/exporter/sender rồi AI; migrate container dùng đúng image mới/exit0, tám service healthy.
- Năm JPEG có xác thực tăng sequence. Chrome kiểm tra Full/1/4/8, chi tiết camera, hình không tràn375px, nút xóa chỉ ở Sự kiện và không có pageerror/request ghi. Ảnh toàn khung/bbox/ID khớp API; clip thực640×360 dài13,027463 giây phát/tua tới6,513731 giây được, Range206/1024 byte.
- Snapshot kiểm tra dịch vụ:5433 sự kiện/5 nhóm,0 ungrouped,0 nhóm bị xóa,0 kênh, consumer pending0/lag0. Số này tiếp tục tăng tự nhiên từ video; không phải số nghiệm thu cố định.
- 33 guard tests đạt100% statements/branches **trong module guard**. App source/bundle không đổi sau D4:236 backend/303 FE đều100%,20 Chrome/no retry là bằng chứng D4 đã khóa, không tuyên bố chạy lại toàn bộ suite trong D5. Docker engine28.5.1, Node24.12.0, npm11.6.2, PowerShell7.6.9, Chrome158.0.8127.88.

Artifact private được trỏ bởi **infra/.runtime/group-delete-release/current.txt**. Có manifest, rehearsal/fresh DB dump, env riêng, hash/fingerprint, log migration, API/Chrome/ảnh và package inventory. Dump/env chứa dữ liệu nhạy cảm, không chia sẻ. Manifest cutover cũ vẫn giữ nguyên; không ghi đè backup cũ. Báo cáo công khai đã lọc ở docs-ai/designs/group-delete-d5-20261127-results.json.

## 5. Lỗi kiểm tra và giới hạn

Lần kiểm tra sequence đầu ngay sau restart chưa đạt đủ5 nguồn; không sửa worker/config hoặc nới tiêu chí. Probe sau đó cho cả5 tăng sequence, và chạy lại nguyên lệnh đã đạt. Không lưu được các cặp sequence của lượt lỗi đầu nên chỉ ghi nhận là tình trạng tạm thời sau khởi động, chưa kết luận nguyên nhân chính xác.

Lượt kiểm tra clip đầu nhận404 cho event đã có metadata end. Probe sau đó có5 clip mới trả206. Tool evidence đã bổ sung chờ tối đa30 giây **cho đúng UUID đã chọn**, theo trạng thái chờ của EvidenceClip; cuối cùng vẫn bắt buộc206/1024 byte, ảnh/bbox/ID đúng và clip phát/tua được. Không sửa thuật toán/codec hoặc chấp nhận404 như thành công.

Giữ volume fa26ai42-wall-preview_media theo lựa chọn của chủ dự án; **chưa có bản sao đầy đủ media**. Backup DB chỉ giữ bản ghi và tham chiếu file. Không dọn/xóa file, DB clone, image hoặc volume. Chưa có xóa hàng loạt/vĩnh viễn/màn khôi phục, RTSP vật lý, benchmark dài4–8 camera thật hoặc đánh giá độ chính xác. Task8.1 vẫn chờ video/nhãn.

## 6. Vận hành và phương án khôi phục

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project'
docker compose -p fa26ai42-wall-preview --env-file infra/.runtime/wall-preview.env -f compose.yaml -f infra/preview-camera-wall.yaml -f infra/alerts-release.yaml up -d --no-build --pull never --wait --wait-timeout 240
```

Luôn đủ ba file Compose; không khởi động riêng image cũ với DB/UI mới, không chạy lại công cụ khởi tạo camera hoặc build đè bundle đang mount. Không chạy lại các phase prepare/quiesce/upgrade/activate như lệnh kiểm tra hằng ngày. Chúng chỉ phục vụ đợt triển khai đã khóa và giữ trạng thái bảo trì khi lỗi.

Khôi phục chưa được áp dụng lên nguồn. Nếu cần: dừng writers và drain queue, giữ nguyên DB hiện tại/Redis AOF/media cùng bản backup mới; restore archive đã kiểm chứng vào **DB mới**, không DROP/clean/ghi đè DB cũ. Dùng overlay riêng chọn cả bộ backend cũ ed6d6378... và bundle config-values-dist-20261126, cho migrate/backend/consumer/exporter/alert-worker cùng trỏ DB khôi phục. AI/config runtime/media giữ tương ứng. Kiểm tra schemaa13, dữ liệu và API trước khi mở writers.

Không dùng downgrade để bỏ audit: migration chủ động chặn khi có tombstone; cũng không cho backend cũ nhìn DB mới rồi làm nhóm đã xóa hiện lại. Sau khi writers đã mở, cần chốt điểm khôi phục và đối soát sự kiện phát sinh sau backup; chúng vẫn còn trong DB hiện tại được giữ lại. Diễn tập restore đã chứng minh archive đọc được và dữ liệu khớp, chưa phải diễn tập toàn bộ khôi phục GPU/Redis/media hoặc SLA downtime.
