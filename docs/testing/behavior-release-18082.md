# Bước 6E — Triển khai Hành vi lên 18082 ngày 29/11/2026

Chủ dự án duyệt bảo trì, sao lưu PostgreSQL ngay trước khi nâng và giữ volume media hiện tại. Dữ liệu media đo trước bảo trì khoảng 9,35 GiB. Dùng weights YOLOv10n hiện có với hai lớp CoordAttn, SHA256 `a57ea97558a90704b173e9b3f67bc5df960d37257b0e25c3ec05ce90acd538bc`.

## Kết quả trên 18082

| Hạng mục | Kết quả |
| --- | --- |
| Ứng viên | Backend `fa26ai42-behavior-backend:20261129-eb0b7e71ed`, image ID `sha256:7d8d148317dd221c46f02e42cab89bd99097608fab8f7c3906728b3d60fc2459`. Build ngoại tuyến từ image D5 với lockfile Python khớp. Giữ image AI/Nginx/PostgreSQL/Redis hiện có |
| Diễn tập lần cuối | Đúng backend ứng viên, mã AI/cấu hình đóng băng và bundle 6C. PostgreSQL riêng qua vòng nâng/hạ/nâng, 7 truy vấn API cũ, 5 nguồn tiến sequence với JPEG v2 đúng marker |
| Backup trước bảo trì | 3.329.984 byte, 9.726 sự kiện, 5.084 bản ghi bằng chứng, 7 nhóm. SHA256 `87a0dce1d2b66e03360b8056b9b4d98dbd71aa534282078dcb050323be343dbf`. Restore vào DB riêng, đối chiếu 12 bảng |
| Nguồn sau bảo trì | Revision `e15e20261128`, `alembic check` đạt, dữ liệu 12 bảng cũ khớp ở mốc trước khi mở lại worker. 8 dịch vụ healthy, 5 camera bật có khung v2 tiến sequence. Container PostgreSQL và Redis duy trì cùng phiên chạy |
| Hành vi phát hiện từ video | Tại lần đối chiếu có 13 lượt hiện diện lâu đã kết thúc, cả 13 có ảnh và clip. Redis Hành vi pending 0, lag 0 |
| Chrome | Full/1/4/8, chi tiết camera, 375 px, lịch sử Hành vi và form ngưỡng 60 giây. Bằng chứng Hành vi nhận Range 206; clip dài 8 giây phát và tua tới 4 giây. Clip sự kiện cũ dài 13,03 giây phát và tua tới 6,51 giây. Không có lỗi JavaScript trong trang, chỉ ghi yêu cầu đăng nhập |

Bản phát hành nằm tại `infra/.runtime/behavior-release/eb0b7e71ed`. Kết quả Chrome cuối nằm trong thư mục con `chrome-1795914468605`. Image và bundle D5, bản sao DB và media được giữ. Docker Compose có thể nhắc về container migration chạy một lần của đợt phát hành, container này được giữ cùng log.

## Cách mở

Đăng nhập bằng tài khoản hiện tại tại [Giám sát trực tiếp](http://127.0.0.1:18082/live). Chọn Full/1/4/8 hoặc bấm vào một ô để xem riêng camera. Số ô tối đa theo số nguồn đang bật. Khi có hành vi đủ điều kiện, chọn nhãn vàng để mở lịch sử lượt. Có thể vào **Sự kiện → Hành vi** để xem lượt đã lưu và mở bằng chứng khi sẵn sàng. Ngưỡng mặc định cho hiện diện lâu của người là 60 giây. Các công tắc và ngưỡng đặt tại phần cấu hình Hành vi.

## Kiểm tra tại máy

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project'
& '.\backend\.venv\Scripts\python.exe' '.\tools\deploy_behavior_release.py' verify
node '.\frontend\tools\check_behavior_release.mjs' --require-behavior-evidence
docker ps --filter name=fa26ai42-wall-preview --format '{{.Names}} {{.Status}}'
```

Lệnh `verify` dùng đối chiếu tại thời điểm bàn giao. Nếu sau đó bạn đổi cấu hình camera, ROI hoặc runtime, đối chiếu với mốc mới. Chrome dùng tài khoản cũ, chặn ghi ứng dụng ngoài đăng nhập và giữ ảnh + báo cáo theo từng lần chạy. Chế độ `--require-behavior-evidence` cần một lượt Hành vi còn đủ ảnh và clip. Bài kiểm tra cũng chọn một sự kiện cũ có ảnh và clip để kiểm tra Range và thao tác tua. Giữ dump và file có hậu tố `-private` trên máy.

## Vận hành và quay lui

Chạy cổng 18082 bằng ba file Compose theo đúng thứ tự, với env đang dùng:

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project'
docker compose -p fa26ai42-wall-preview --env-file infra/.runtime/wall-preview.env -f compose.yaml -f infra/preview-camera-wall.yaml -f infra/alerts-release.yaml up -d --no-build --pull never --wait --wait-timeout 240
```

Giữ overlay D5 cũ trong artifact của đợt phát hành. Khi cần dừng phát hiện, đặt `ENABLE_BEHAVIOR_OUTPUT` và `ENABLE_BEHAVIOR_TRACKING` về `0` trong override đã kiểm và áp dụng riêng cho AI worker. Giữ backend e15 để truy cập lịch sử. Chỉ cân nhắc downgrade khi lịch sử Hành vi còn rỗng và các dịch vụ ghi đã dừng. Khi đã có lịch sử, e15 chặn downgrade. Nếu khôi phục từ backup D5, restore vào DB tách biệt và giữ DB e15 để đối chiếu dữ liệu phát sinh sau backup. [Kết quả thử downgrade](behavior-release-rehearsal-step6d.md)

Backup PostgreSQL giữ bản ghi và tham chiếu ảnh/clip. Volume media là bản file hiện có trên máy. Độ chính xác cho ba hành vi vẫn chờ nhãn video đối chiếu.
