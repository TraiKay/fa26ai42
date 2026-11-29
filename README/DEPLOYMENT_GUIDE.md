# Hướng dẫn bàn giao và triển khai FA26AI42

Ngày soạn: 29/11/2026. Bản bàn giao cảnh báo độc lập sử dụng DB `f16e20261129`, Dashboard API `3.0.0`, cấu hình sự kiện `3.0.0` và Event JSON AI `1.0.0`.

## 1. Phạm vi và bằng chứng

Hệ thống gồm giao diện React/Nginx, FastAPI, PostgreSQL, Redis, AI worker, event consumer, config exporter và alert worker. Mỗi `event_id` hoặc `occurrence_id` là một cảnh báo riêng; Tụ tập vẫn giữ các thành viên và `group_id` của nhóm người thực tế.

Các kiểm thử source đã đạt gồm 383 kiểm thử frontend sau bổ sung phạm vi CAM 01 cho bản chính, với coverage 100% cả bốn chỉ số; 325 kiểm thử backend IA4; 50 kiểm thử bảo vệ công cụ triển khai; hai luồng Chrome trên API/DB test cô lập. Bộ AI trước đó đạt 283 ca, bỏ qua một smoke model nhiều camera cần bật riêng. Những số liệu này kiểm tra chức năng và tích hợp, không phải độ chính xác AI trên tập video có nhãn.

Bản thử 60381 đã có kiểm tra trình duyệt với video thật, ảnh/clip và bố cục camera; dấu đỏ CAM 01 tiếp tục được kiểm tra riêng. Bằng chứng cục bộ: `infra/.runtime/individual-alerts-browser/trial-1795964286411/result.json` và biên bản sticky intrusion của bản thử. Không dùng kết quả trên máy dự án để khẳng định đã nghiệm thu trên một máy vật lý khác. Kết quả cập nhật 18082 và gói di chuyển máy phải đọc trong biên bản bàn giao cuối cùng.

## 2. Máy đích cần có gì

| Thành phần | Yêu cầu và giới hạn |
| --- | --- |
| Kiến trúc | Linux containers `linux/amd64` tương ứng với các image được bàn giao. Chưa nghiệm thu ARM/macOS |
| Windows | Docker Desktop sử dụng WSL 2 và Linux containers. NVIDIA GPU được Docker Desktop hỗ trợ qua WSL 2; làm theo [hướng dẫn GPU chính thức](https://docs.docker.com/desktop/features/gpu/) và [WSL 2](https://docs.docker.com/desktop/features/wsl/) |
| Linux native | Docker Engine/Compose và NVIDIA runtime theo [hướng dẫn NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/install-guide.html). Máy Linux native mới chưa được nghiệm thu trong lần bàn giao này |
| GPU | Bản image AI dùng PyTorch `2.7.1+cu128`; Docker phải truy cập được GPU NVIDIA. Máy dự án đã chạy RTX 5060 Laptop GPU. Không suy ra FPS/VRAM tối thiểu cho máy khác từ kết quả này |
| Dung lượng | Cần chỗ cho các image, giải nén gói, PostgreSQL/Redis và media tăng theo thời gian. Dự án từng hết dung lượng; dự phòng 30 GB trước khi dựng sạch là khuyến nghị vận hành, chưa phải số đo tối thiểu |
| Trình duyệt | Chrome đã được kiểm với JPEG, canvas overlay và clip H.264/MP4. Trình duyệt khác cần thử lại |
| Công cụ host | Docker CLI và Compose plugin. Các lệnh PowerShell bên dưới dùng được trên Windows PowerShell 5.1. Không cần cài `.venv`, Node hoặc npm trên host để chạy image đã bàn giao |

Chạy kiểm tra ban đầu:

```powershell
docker version
docker compose version
nvidia-smi
```

Các version runtime và dependency chính xác nằm trong `requirement.txt`, file khóa và `image-pins.json` của gói. `requirement.txt` là inventory, không phải file để chạy `pip install -r`.

## 3. Thành phần của gói di chuyển máy

Giữ nguyên quan hệ đường dẫn giữa các thành phần trong gói. Thư mục `portable` là nơi chạy các lệnh cài đặt:

```text
imageparts/            # copy TẤT CẢ part từ máy nguồn vào cùng thư mục này trên máy đích
  FA26AI42-20261129-images.tar.gz.part001
  FA26AI42-20261129-images.tar.gz.part002
  ...
  FA26AI42-20261129-images.tar.gz.manifest.json
package/
  portable/
    compose.yaml
    image-pins.json
    setup.ps1
    start.ps1
    import-images.ps1
    ai-app/
    config/
    frontend/
    models/yolov10n.pt
    videos/
```

Image AI, model và thư mục `portable/ai-app` phải đi cùng nhau. Image AI nền tự đứng riêng chưa đủ để nạp model CoordAttn và toàn bộ logic hiện tại. Không thay thư mục `portable/frontend` bằng bundle cũ hoặc chỉ nâng một service trong bộ này.

Model đang được cấp có SHA-256:

```text
a57ea97558a90704b173e9b3f67bc5df960d37257b0e25c3ec05ce90acd538bc
```

Kiểm tra từ thư mục `portable`:

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath '.\models\yolov10n.pt'
```

Phải kiểm danh sách file thực tế và manifest của gói. Không mặc định rằng archive image, video mẫu, DB hoặc ảnh/clip cũ đã được copy chỉ vì có tên thư mục trong hướng dẫn.

## 4. Image, môi trường và khởi động

Gói image bàn giao giữ các tag và ID trong `portable/image-pins.json`. Nếu chuyển image bằng archive, phải nạp archive đã thực sự có trong manifest rồi đối chiếu ID. Nếu chưa có image local tương ứng, Compose không thể tự tải một tag chỉ tồn tại trên máy dự án; cần nhận archive hoặc thực hiện quy trình build source riêng.

Không copy `.env` thật từ máy dự án sang tài liệu, repository hoặc một người nhận khác. Mỗi triển khai mới cần mật khẩu DB, JWT secret và mật khẩu admin riêng. Các trường bắt buộc gồm `DATABASE_PASSWORD`, `JWT_SECRET`, `BOOTSTRAP_ADMIN_USERNAME`, `BOOTSTRAP_ADMIN_PASSWORD`, `WEB_PORT` và public origin phù hợp với máy đích nếu dùng kênh gửi ngoài. Các thông tin Telegram/Gmail để trống cho tới khi có người nhận được chủ dự án cho phép.

Cài mới trên Windows, ví dụ giải nén gói vào `D:\FA26AI42`. Mở PowerShell trong thư mục `portable`:

```powershell
Set-Location 'D:\FA26AI42\portable'
& '.\setup.ps1' -WebPort 18082 -Project fa26ai42-handover
& '.\start.ps1' -ImageManifest '..\..\imageparts\FA26AI42-20261129-images.tar.gz.manifest.json'
```

`setup.ps1` tạo `.env` riêng với bí mật DB/JWT ngẫu nhiên và hỏi mật khẩu admin bằng nhập bảo mật. Không có mật khẩu admin cố định trong gói. Script từ chối ghi đè môi trường đã có. Nếu cổng 18082 đang được dùng, chọn cổng khác ngay khi setup, ví dụ `-WebPort 18093`; chọn project khác khi dựng một bản độc lập.

`start.ps1 -ImageManifest` xác minh SHA256, kích thước và thứ tự từng part, ghép archive bằng luồng nhị phân trên **máy nhận**, nạp Docker images và kiểm đủ ID trước khi khởi động migration cùng tám service. Cần dung lượng cho cả các part, archive ghép và image đã nạp; dự phòng 30 GB. Các part từng được lưu trên ổ D hoặc C của máy nguồn phải được copy về **cùng thư mục imageparts** ở máy nhận. Chỉ coi bộ image hoàn tất khi có manifest ghi `gzip_crc_verified=true` và `docker_export_exit_code=0`; không bàn giao part đang xuất dở như bản hoàn chỉnh. Không tự xóa các part hoặc archive sau nhập.

Nếu đã có một archive hoàn chỉnh được xác minh, thay tham số bằng `-ImageArchive '<đường dẫn archive>'`. Không truyền hai tham số đồng thời. Chạy `start.ps1` không tham số chỉ dùng image đã có local, không tự nạp archive. Nếu không có đủ image, phải nhận bộ image từ máy nguồn hoặc dựng lại source theo quy trình riêng; không đổi sang tag ngẫu nhiên trên registry.

Khi `.env` và image đã có, các lệnh vận hành chuẩn sau đây chạy **ngay trong thư mục `portable`**:

```powershell
docker compose --env-file .env -f compose.yaml config --quiet
docker compose --env-file .env -f compose.yaml up -d --no-build --pull never --wait --wait-timeout 240
docker compose --env-file .env -f compose.yaml ps --all
```

Không chạy `config` không có `--quiet` khi chia sẻ màn hình hoặc log, vì output có thể chứa biến môi trường bí mật. Không sửa ngẫu nhiên tag khi lệnh báo thiếu image.

Migration phải thoát mã 0; tám service chạy lâu dài phải healthy. Mở URL theo `WEB_PORT` đã tạo trên máy đích, đăng nhập bằng admin trong `.env` của chính lần cài đó. Không dùng mật khẩu của 60381/18082.

## 5. Thêm camera và thử bản ghi mới

1. Đăng nhập admin, mở Giám sát trực tiếp → Quản lý camera.
2. Copy video vào `portable/videos` là thư mục video được bind trong Compose. Nhập đường dẫn tương đối bên dưới video root, ví dụ `test.mp4` hoặc `thu-nghiem/test.mp4`, với dấu `/`. Không nhập `D:\...` hoặc đường dẫn WSL của máy cũ vào Video source.
3. Tạo camera ở trạng thái tắt, lưu; vào Vùng giám sát, chọn đúng camera và vẽ ROI cần dùng.
4. Mở Cấu hình, chọn global/camera/ROI, kiểm số hiệu lực, ngưỡng và mức độ. Mức mặc định theo loại là Cao; không tự đổi ngưỡng test 5 giây thành ngưỡng vận hành nếu chưa được chủ dự án chốt.
5. Bật camera, chờ exporter và AI nhận cấu hình. Mở Full/1/4/8, kiểm tên camera, nhãn loại/ID, ROI và vệt tracking khớp ảnh.
6. Tạo điều kiện đủ debounce/dwell. Mở Live hoặc Sự kiện, xác nhận mỗi đối tượng/lượt có một cảnh báo đúng UUID. Start/update/end của một UUID phải cùng một hàng.
7. Mở ảnh, clip và Lịch sử; xử lý một cảnh báo rồi kiểm cảnh báo khác giữ trạng thái. Chỉ thử xóa mềm cảnh báo đã xử lý khi có quyền admin và xác nhận đúng bản ghi.
8. Nếu cần âm báo, người dùng tự bật tại Live/Sự kiện. Không có âm ở lần mở trang không đồng nghĩa AI không tạo cảnh báo.

Worker nhận tối đa tám camera đang bật. FPS và độ trễ cần đo lại trên máy đích và video thật. Dấu đỏ đã xác nhận được giữ theo đúng CAM 01 có public ID `d7c668ac-da24-4d21-815e-026e28f4e6f9` tại hai origin đã duyệt `http://127.0.0.1:60381` và `http://127.0.0.1:18082`, khi bản chính đã nhận đúng cấu hình CAM 01 từ bản thử. Không tự áp dụng cho camera mới có UUID khác, origin khác hoặc cổng portable khác.

Fresh install tạo DB và tài khoản mới, không phải phục hồi thiết lập của máy cũ. Chỉ xem camera/ROI/cấu hình là đã chuyển khi có receipt import hoặc backup/restore riêng xác minh điều đó.

## 6. Dừng, backup và phục hồi

Dừng mà giữ dữ liệu:

```powershell
docker compose --env-file .env -f compose.yaml stop
```

Không dùng `down -v`, xóa volume, `prune` hoặc xóa media để xử lý lỗi. Người phụ trách vẫn giữ quyền xóa file vật lý.

Ví dụ sao lưu DB theo cách không chuyển byte nhị phân qua toán tử `>` của Windows PowerShell 5.1. Chạy trong `portable`, chọn thư mục backup riêng và dừng writer trước khi chụp dữ liệu:

```powershell
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$backup = Join-Path (Get-Location) ('backups\' + $stamp)
New-Item -ItemType Directory -Path $backup -ErrorAction Stop | Out-Null

docker compose --env-file .env -f compose.yaml stop ai-worker event-consumer alert-worker config-exporter backend frontend
if ($LASTEXITCODE -ne 0) { throw 'Không dừng được writer; chưa tiếp tục backup.' }

docker compose --env-file .env -f compose.yaml exec -T postgres pg_dump -U fa26ai42 -d fa26ai42 -Fc --no-owner --no-acl -f "/tmp/backup-$stamp.dump"
if ($LASTEXITCODE -ne 0) { throw 'pg_dump thất bại.' }
$postgres = docker compose --env-file .env -f compose.yaml ps -q postgres
docker cp "${postgres}:/tmp/backup-$stamp.dump" (Join-Path $backup 'database.dump')
if ($LASTEXITCODE -ne 0) { throw 'Chưa copy được backup DB.' }
Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $backup 'database.dump')
```

Sau đó copy volume media tương ứng và nguồn video tới nơi lưu riêng, bảo vệ `.env` theo quyền truy cập của chủ dự án. Không đánh dấu backup hoàn tất trước khi đã restore thử DB và kiểm đủ media. Phục hồi portable chưa có lệnh một bước được nghiệm thu: cần dựng project/volume mới, restore dump bằng `pg_restore --no-owner --no-acl --exit-on-error --single-transaction`, đưa media về đúng volume với quyền ghi của worker, kiểm schema/image/config rồi mới mở writer. Tài khoản được restore giữ mật khẩu đã lưu trong DB, không tự nhận mật khẩu admin của một lần setup mới.

Backup đầy đủ cần DB custom dump và volume media tương ứng; Redis cần được giữ/đối soát theo ranh giới phiên nếu phục hồi cả worker. Công cụ reset lịch sử của máy dự án không nằm trong bộ portable và không được chạy cho project mới. DB có đường dẫn ảnh/clip nhưng không chứa byte của file media; chỉ có DB dump không bảo đảm xem lại được bằng chứng.

Trong lần chuyển cảnh báo độc lập, lịch sử được dọn sau backup/restore kiểm chứng, các bảng tài khoản/camera/ROI/config/kênh được giữ và media không bị xóa. Archive lịch sử không được tự đưa vào DB mới đang nhận sự kiện. Phục hồi cần bảo trì, dừng các writer, xác minh đúng phiên bản schema/config/image và dùng DB đích mới; không tự downgrade migration f16 khi đã có dữ liệu phụ thuộc.

## 7. Tìm nguyên nhân lỗi

| Triệu chứng | Kiểm tra và hướng xử lý |
| --- | --- |
| Docker không kết nối được | Mở Docker Desktop, chọn Linux containers; kiểm `docker version` và WSL 2 |
| AI báo không có CUDA | Kiểm `nvidia-smi`, driver và GPU access theo tài liệu chính thức; không tự thay Torch/Ultralytics hoặc weights để chữa lỗi |
| `image ... not found` | So tag/ID với `image-pins.json`; nhận và nạp đúng archive. Một local tag không phải địa chỉ registry |
| `bind source path does not exist` | Giải nén đủ gói, giữ đường dẫn tương đối và chạy từ đúng thư mục; kiểm `ai-app`, `config`, `frontend`, model và video |
| Video source bị từ chối | Dùng đường dẫn tương đối dưới video root; không dùng ổ đĩa host, `..` hoặc đường dẫn tuyệt đối |
| Không thấy ảnh Live | Kiểm camera bật, file tồn tại, AI/exporter/consumer healthy; xem log riêng từng service |
| Không có cảnh báo | Kiểm loại ROI, nhóm đối tượng, debounce/dwell, lịch gần xe và công tắc từng camera. Ảnh bbox vào ROI chưa tự chứng minh đã có event được xác nhận |
| Không thấy sự kiện cũ | Fresh install hoặc lịch sử đã được dọn; kiểm receipt backup/reset. Không chạy backfill nhóm mới |
| 401/403 | 401 cần đăng nhập lại; 403 cần quyền đúng. Không đổi quyền trực tiếp trong DB để bỏ qua guard |
| Không lưu cấu hình | Tải lại revision khi 409. Form mới phải dùng config 3; không ghép frontend mới với backend cũ |
| Clip 404 | Bằng chứng có thể chưa hoàn tất hoặc file không có trên volume tương ứng; tải lại chi tiết, kiểm media, không đoán đường dẫn từ UUID |
| Delivery `uncertain` | Kết quả gửi ngoài chưa được xác minh; hệ thống không tự gửi lại để tránh trùng. Kiểm nhà cung cấp trước khi quyết định thao tác tiếp |
| Hết dung lượng | Dừng tạo thêm media nếu cần, sao lưu và để chủ dự án quyết định dữ liệu/file có thể xóa; không tự prune |

Log phục vụ chẩn đoán, không gửi kèm `.env` hoặc toàn bộ config có thông tin xác thực:

```powershell
docker compose --env-file .env -f compose.yaml logs --tail 100 backend event-consumer config-exporter
docker compose --env-file .env -f compose.yaml logs --tail 100 ai-worker alert-worker
```

## 8. Kiểm nghiệm thu máy đích

- [ ] Image ID và model hash khớp manifest, không tự nâng dependency.
- [ ] Migration thành công; tám service healthy.
- [ ] Đăng nhập bằng tài khoản mới, đăng xuất và đăng nhập lại được.
- [ ] Có ít nhất một video thật đọc được và một sự kiện mới sau debounce.
- [ ] Hai UUID khác nhau hiển thị hai hàng; xử lý một hàng không tác động hàng còn lại.
- [ ] Full/1/4/8 và mở camera không đổi ID hiển thị của cùng canonical track.
- [ ] Ảnh và clip của bản ghi mới xem/phát/tua được.
- [ ] Ngưỡng/lịch/công tắc và mức độ lưu bằng revision mới, đọc lại khớp.
- [ ] Tạo một kênh dashboard và gửi thử nội bộ trước; chỉ gửi Telegram/email khi được duyệt người nhận.
- [ ] Sao lưu được và có biên bản restore kiểm chứng; media được bảo vệ riêng.

## 9. Giấy phép và giới hạn bàn giao

Metadata của Ultralytics `8.4.189` trong môi trường dự án ghi `AGPL-3.0`; giữ thông tin giấy phép của dependency khi chuyển gói. Giấy phép riêng cho mã dự án, weights được chủ dự án cung cấp và từng video: **UNKNOWN** nếu chưa có tài liệu từ chủ sở hữu. Hướng dẫn này không xác nhận quyền phân phối các tài sản đó.

RTSP thật, kênh Telegram/Gmail thật, TLS/public Internet, máy vật lý khác và độ chính xác AI với nhãn chuẩn cần biên bản kiểm riêng. Hệ thống dùng JPEG polling trên Live; không coi đây là chứng nhận một mức FPS cố định cho 4–8 camera trên mọi máy.
