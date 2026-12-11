# Phiên bản đã kiểm chứng

## MLOps M2 chuẩn bị Git — 29/11/2026

Git host có sẵn chạy `git --version` trả về 2.51.1.windows.1. Đã khởi tạo repo local tại reuse_project/main, nối origin TraiKay/fa26ai42; 27 kiểm tra .gitignore và validator hợp đồng đạt. Không cài/nâng runtime/dependency hoặc thay lock/image. Chưa commit/push, build sạch, đăng ký runner hoặc chạy CI/CD. [Tiến độ M2](../docs-ai/viec/task-mlops-m2-source-preparation-20261129.md).

## IA3 — 29/11/2026, source/test riêng

Events config source 3.0.0 đã qua validator, parser AI và backend CAS/effective. 248 backend test đạt trên Python 3.12.14, 283 AI test đạt trên Python 3.12.12 và một smoke model nhiều camera opt-in được bỏ qua. Ba module AI có 405 statement/136 branch, năm module backend có 648 statement/172 branch, đều phủ 100%. Toàn backend phủ 96,57095%. Windows PowerShell 5.1.26100.9818 chạy 22 ca backend và 57 ca AI liên quan đạt. Clone cấu hình thật tạo 16 revision mới, giữ nội dung 21 revision lịch sử và mọi bảng khác. Không cài gói, đổi image/lock hoặc triển khai 60381/18082. [Hướng dẫn IA3](testing/individual-alerts-ia3-20261129.md).

## IA2 cảnh báo từng sự kiện — 29/11/2026, chưa triển khai

Python3.12.14/pytest8.4.2/SQLAlchemy2.1.6/Alembic1.20.1 hiện có chạy224backend test đạt. Năm module sửa100% dòng/nhánh, toànbackend95,9073%. WindowsPowerShell5.1.26100.9818 chạy11ca IA2 đạt. Migrationf16 được kiểm trên schema riêng và clone thật từe15 với512events/620occurrences/428audit,14bảng giữ toàn bộ cột/hàng gốc qua nâng-hạ-nâng.15container dịch vụ nguồn không đổi. Hợp đồng config3 được validator kiểm cùngconfig2, chưa đổi config runtime. Không cài gói hoặc đổi image/lock, chưa đưa backend/API/UI mới lên60381/18082. [Bằng chứng và lệnh](testing/individual-alerts-ia2-20261129.md).

**Model mới đã áp dụng, 28/11/2026:** `models/yolov10n.pt` SHA256 `a57ea97558a90704b173e9b3f67bc5df960d37257b0e25c3ec05ce90acd538bc`,5817548 byte; process worker xác nhận2 CoordAttn và mapping0:moto/1:truck/2:bus/3:person/4:car. Docker Python3.12.14, native AI Python3.12.12; cả hai dùng Ultralytics8.4.189/Torch2.7.1+cu128 hiện có. AI image bc93d6f0... giữ nguyên, source/model qua bind mount; không cài/nâng gói. Native164 test đạt, hai module mới61 statement/10 branch100%; Docker CUDA RTX5060 chạy840 frame/7 video,5 H.264 phát/tua Chrome158.0.8127.88 đạt. Bản18082 có5 camera tươi/42 mẫu trong210 giây,8 service healthy; chỉ AI restart. Guide docs/testing/coordattn-model-20261128.md. Hash weights D5 dưới đây là lịch sử; version training và độ chính xác mới UNKNOWN.

## YOLOv8 dự án cũ — thử riêng27/11/2026, chưa chọn cho Live

Copy22525162-byte weights sang models/yolov8n-vehicle.pt, hashcc2802a8ebab88e0d349765b94eda03015f99ed82d998abac2a02b403e399533. Nạp/inference bằng image AI hiện có bc93d6f0.../Ultralytics8.4.189/PyTorch2.7.1+cu128/cuda0/RTX5060 Laptop GPU, không cài/nâng gói hoặc đổi image/lock. 19 native class/11142953 tham số; không suy biến thể từ tênfile. Mapping5 canonical phải đổi theo tên; native5person_moto cần giữ semantic khi tích hợp.

9 test mapping đạt. Container GPU riêng không mạng chạy120 frame mỗi video mẫu, tổng240; hai H.2641920×1080 decode đủ120 frame, Chrome158.0.8127.88 phát/tua đạt. Lỗi import app ở lượt đầu được sửa bằng PYTHONPATH riêng container test; không sửa app/runtime. Artifact run20261127090925_71f3d7fb, guide docs/testing/legacy-yolov8-20261127.md và report legacy-yolov8-20261127-results.json. Chưa chạy tracker/ROI/event hoặc đưa Y8 lên18082; sốbbox/timing không là accuracy/benchmark, tập train có trùng không UNKNOWN. Các weights cũ/mới khác giữ nguyên.

**Bản vận hành mới nhất:** D5 xóa mềm nhóm đã lên18082 ngày27/11/2026, DBd14e20261126/API2.3, imagecd463bf4... và bundle release-copy500097F4.... Xem phần D5 cuối file và docs/testing/group-delete-d5-20261127.md. Các trạng thái chưa triển khai bên dưới là lịch sử tại thời điểm từng bước.

Tài liệu này chỉ ghi các phiên bản, cấu hình và mốc triển khai đã được kiểm tra thực tế trên máy dự án.

Không ghi phiên bản dự kiến, cấu hình chưa chạy hoặc kết quả chưa xác minh thành trạng thái đã hoàn thành.

## Đã kiểm chứng

Các giá trị dưới đây được ghi theo kết quả kiểm thử do chủ dự án cung cấp ngày 2026-10-28:

| Thành phần | Phiên bản hoặc giá trị | Phạm vi đã kiểm tra |
|---|---|---|
| Ultralytics | `8.4.189` | Nạp và chạy model `yolov10n.pt` |
| PyTorch | `2.7.1+cu128` | Runtime dùng trong lần kiểm tra model |
| Model | `models/yolov10n.pt` | File có tồn tại trong `reuse_project/models` |
| Class mapping | `0:moto, 1:truck, 2:bus, 3:person, 4:car` | Đối chiếu `model.names` theo kết quả kiểm thử đã cung cấp |
| Python | `3.12.14` | Compile candidate và chạy 26 test geometry/ROI của Task 02 |
| NumPy | `2.3.5` | Geometry/ROI tests của Task 02 |
| pytest | `8.4.2` | Collect 26 test và chạy 26/26 đạt trong Task 02 |

Các giá trị dưới đây được kiểm chứng trực tiếp trong Task 03 bằng `ai-worker/scripts/verify_model.py`:

| Thành phần | Phiên bản hoặc giá trị | Phạm vi đã kiểm tra |
|---|---|---|
| Python | `3.12.12` | Môi trường production khóa bởi `uv.lock` của AI worker |
| Ultralytics | `8.4.189` | Nạp model thật và inference ảnh đen 640x640 |
| PyTorch | `2.7.1+cu128` | Tạo và tính tensor thật trên `cuda:0` |
| Torchvision | `0.22.1+cu128` | Dependency khóa cùng PyTorch trong `uv.lock` |
| Ultralytics ByteTrack | `8.4.189` | Adapter thật giữ nguyên ID qua hai frame trong integration test |
| LAP | `0.5.12` | Linear assignment dependency của Ultralytics ByteTrack |
| OpenCV | `4.12.0.88` | Dependency video khóa trong `uv.lock` |
| NumPy | `2.2.6` | Dependency mảng khóa trong `uv.lock` |
| CUDA runtime | `12.8` | `torch.cuda.is_available() == true` |
| GPU | `NVIDIA GeForce RTX 5060 Laptop GPU` | Tensor CUDA trả về đúng giá trị `2.0` |
| Model chain | `yolov10n=ready`, fallback `disabled` | Trạng thái được tính từ config và file weight thật |

Task 04 không thêm dependency mới. Runtime hiện tại đã được kiểm chứng thêm với:

| Thành phần | Phiên bản hoặc giá trị | Phạm vi đã kiểm tra |
|---|---|---|
| OpenCV VideoWriter | `4.12.0.88` | Ghi và đọc lại clip MP4 351 frame ở 25.035 FPS |
| Event contract | `1.0.0` | Payload `start` và `end` sinh từ smoke test qua JSON Schema |
| Events config | `1.0.0` | Typed loader, rule timing, risk và media policy |
| AI worker tests | `64 passed` | Unit và integration Task 01–04 ngày 2026-10-28 |

Task 05 đã kiểm chứng trực tiếp trên backend bằng `tools/validate_task_05.ps1`:

| Thành phần | Phiên bản hoặc giá trị | Phạm vi đã kiểm tra |
|---|---|---|
| Python | `3.12.14` | Backend virtual environment và 40 test |
| FastAPI | `0.162.0` | OpenAPI, auth và API integration |
| SQLAlchemy | `2.1.6` | Model/repository trên PostgreSQL thật |
| Alembic | `1.20.1` | `downgrade base`, `upgrade head`, `check` đều đạt |
| Psycopg | `3.3.6` | Kết nối PostgreSQL test qua SQLAlchemy |
| PostgreSQL image | `postgres:17.11-alpine3.23` | Migration round-trip và event persistence |
| redis-py | `8.1.0` | Redis Streams publisher/consumer |
| Redis image | `redis:8.8.3-alpine3.23` | Consumer group, ACK hợp lệ và pending message lỗi |
| Pydantic Settings | `2.16.1` | Env validation và ẩn secret khỏi repr |
| PyJWT | `2.15.1` | JWT HS256 issuer/audience/expiry |
| pwdlib / Argon2 | `0.3.1` / `25.1.0` | Hash và verify password |
| jsonschema | `4.26.0` | Event contract Draft 2020-12 + format checking |
| HTTPX2 | `2.16.0` | FastAPI TestClient hiện hành |
| Backend tests | `40 passed`, coverage `100.00%` | `1081/1081` statements, `150/150` branches; unit, readiness, API, PostgreSQL và Redis integration |
| OpenAPI | `backend/docs/openapi-v1.json` | Đủ interface Task 05 và bearer security |

Regression sau Task 05:

- Task 01 contract validator: đạt toàn bộ.
- AI worker Task 01–04: `64 passed` với basetemp trong workspace.
- Validator Task 05 đã được tái kiểm tra với chuỗi `docker start` rồi chạy ngay; readiness tự chờ PostgreSQL/Redis.
- Sau khi mở lại Task 05, validator đầy đủ đạt với Alembic round-trip/check, OpenAPI export, `40 passed` và coverage `100.00%` mà không loại file hoặc dòng.
- Regression cùng lần chốt coverage: Task 01 contract validator đạt toàn bộ và AI worker Task 01–04 đạt `64 passed`.

Task 6.2 và 6.3 được kiểm chứng ngày 2026-11-04:

| Thành phần | Phiên bản hoặc giá trị | Phạm vi đã kiểm tra |
|---|---|---|
| Backend Task 6.2 | `76 passed`, coverage `100.00%` | Kết quả validator do chủ dự án chạy: migration round-trip/check, OpenAPI, event handling, SSE và live media |
| redis-py trong AI worker | `8.1.0` | Dependency khóa trong `ai-worker/uv.lock`; smoke `SET/GET/DEL` JSON với Redis test thật |
| Live Frame contract | `1.0.0` | Metadata sinh từ publisher qua JSON Schema và semantic checks |
| AI worker regression | `76 passed` | Toàn bộ unit/integration hiện có, không có test skip |
| Live publisher tests | `12 passed`, coverage `100.00%` | `106/106` statements và `28/28` branches trong `app.live` |
| AI worker tổng | coverage `81%` | Toàn bộ package `app`; module mới `app.live` được giữ riêng ở 100% |

Task 6.4 được kiểm chứng bằng validator ngày 2026-11-04 và browser/backend thật ngày 2026-11-05:

| Thành phần | Phiên bản hoặc giá trị | Phạm vi đã kiểm tra |
|---|---|---|
| Node.js | `24.12.0` | TypeScript typecheck, Vitest và Vite production build |
| npm | `11.6.2` | Dependency tree khớp `package.json` và `package-lock.json` |
| PowerShell | Windows PowerShell `5.1.26100.9711`; PowerShell `7.6.5` | Cùng chạy đầy đủ `validate_task_06_4.ps1` đạt sau regression fix lockfile parser |
| React / React DOM | `19.3.1` | Auth provider, app shell, form đăng nhập và route rendering |
| React Router DOM | `7.18.5` | Protected route, admin route, redirect 401/403/404 |
| TypeScript | `7.0.2` | Strict typecheck toàn frontend |
| Vite / React plugin | `8.3.5` / `6.2.1` | Production build 30 module đạt |
| Vitest / coverage-v8 | `5.1.0` / `5.1.0` | 25 unit/integration/config test, không skip |
| jsdom | `29.1.1` | Browser storage, form, navigation và auth lifecycle tests |
| Testing Library React / jest-dom / user-event | `16.3.3` / `7.0.1` / `14.6.8` | Kiểm thử hành vi người dùng và accessibility query |
| Frontend Task 6.4 | coverage `100.00%` | `131/131` statements, `53/53` branches, `38/38` functions, `129/129` lines |
| Browser smoke Task 6.4 | Vite preview `8.3.5` + FastAPI `0.162.0` | Login/logout thật, `/auth/me`, user 403 route admin, admin navigation/route và responsive visual check trên PostgreSQL/Redis test |

Ngày 2026-11-07, bước 6.5a dùng PostgreSQL `17.11-alpine3.23` (digest riêng cho demo trong `requirement.txt`) và Redis `8.8.3-alpine3.23`. Migration DB demo và tải JPEG qua proxy Vite `8.3.5` với FastAPI `0.162.0` đều đạt. Validator frontend đạt 34 test, coverage 100%.

Ngày 2026-11-08, Dashboard API `1.1.0` được kiểm chứng với endpoint JPEG bằng chứng. Backend đạt 81 test, frontend đạt 58 test. Hai bộ test đều đạt coverage 100%.

Ngày 2026-11-08, bước 6.5d được kiểm chứng trên FastAPI, PostgreSQL và Redis demo với redis-py `8.1.0`. Browser qua Vite nhận SSE, tự nối lại và tải bù danh sách. Backend đạt 82 test, frontend đạt 70 test, cả hai đạt coverage 100%.

Task 6.7 đã chạy Playwright Test, Playwright và Playwright Core `1.58.2` với Google Chrome `156.0.8078.80` headless trên Windows. 6 test đạt với Vite preview, FastAPI, PostgreSQL và Redis test. Vitest `5.1.0` đạt 137 test và coverage 100% khi giới hạn 2 worker.

Ngày 2026-11-10, validator tổng Task 6 chạy đầy đủ thành công trên Windows PowerShell `5.1.26100.9711` sau khi lưu các script có tiếng Việt ở UTF-8 có BOM.

Định danh file model tại thời điểm khóa hợp đồng:

- Kích thước: `5,803,642` bytes.
- SHA-256: `4EFEEDEA5E4C349F8A131FF4F8897C75D06D934C2E465503D0AFE88D16B467AE`.

Task 7.5 được kiểm chứng ngày 21/11/2026:

| Thành phần | Phiên bản hoặc giá trị | Phạm vi đã kiểm tra |
|---|---|---|
| Python trong backend/AI container | `3.12.14` | Khởi động API, worker và inference |
| uv trong container | `0.9.10` | Cài từ lock và đọc inventory |
| Node / npm image build | `24.12.0` / `11.6.2` | npm ci, typecheck và production build |
| Nginx | `1.28.0-alpine` | nginx -t, SPA deep routes, JWT proxy, JPEG và SSE |
| PyTorch / Ultralytics trong Linux | `2.7.1+cu128` / `8.4.189` | CUDA tensor, RTX 5060 Laptop GPU và video thật với model được cấp |
| Backend regression | `150 passed`, coverage `100%` | PostgreSQL/Redis thật, gồm runtime config exporter |
| AI regression | `86 passed`, coverage toàn app `83,07%` | Gồm clipping bbox tracker trước ROI/event và kết thúc/reload session |
| Compose local | Tám dịch vụ healthy, migration mã 0 | MP4 → AI → Redis → PostgreSQL → Nginx/React và delivery dashboard |
| Chrome / Playwright | Headless qua Nginx | Đăng nhập, deep routes, snapshot thật, lịch sử Đã gửi |
| Media | Sáu event phiên mới kết thúc, có clip; 18 clip đọc được | Media volume dùng chung và OpenCV đọc frame clip |

Tag/digest image và toàn bộ package Python/OS đang cài trong container được ghi tại `requirement.txt`. Clean build lần đầu đã tạo image AI; lần rebuild sau hết dung lượng. Mã cuối được đóng gói bằng refresh từ image dependency local, với hai file dependency không đổi. Chưa kiểm chứng lại cài đặt sạch sau sự cố này.

Task 7.6 được kiểm chứng ngày 21/11/2026:

| Thành phần | Phiên bản hoặc kết quả | Phạm vi |
|---|---|---|
| PowerShell Core | `7.6.9` | Validator Task 6 đầy đủ |
| Windows PowerShell | `5.1.26100.9818` | Validator Task 7 đầy đủ |
| Chrome | `157.0.8103.79` | 7 E2E native và browser qua Nginx |
| Backend | `152 passed`, coverage statement/branch `100%` | Gồm regression thứ tự revision khi đồng hồ lùi |
| Frontend | `150 passed`, cả bốn loại coverage `100%` | Typecheck/build và E2E đạt |
| AI/live | `86 passed`; live `12 passed`, coverage statement/branch `100%` | Regression và model/CUDA smoke đạt |
| Compose project mới | `fa26ai42-task76-test`, port `18081` | Fresh volume, bootstrap/migration head, tám dịch vụ healthy |
| Event/alert/media | 19 ended event, 38 transition/message, 21 sent delivery, 19 clip đọc được, pending 0 | Không xóa dữ liệu Task 7.5 |
| Runtime config reload | debounce `1 → 1,2 → 1,3` | Đổi revision tạo session mới; snapshot event xác nhận giá trị thực tế |

Backend image được build lại cho bản sửa thứ tự revision, giữ dependency cũ. ID image, phiên bản host cập nhật và artifact có trong `requirement.txt`. Hướng dẫn tái lập và giới hạn ở `docs/testing/task-07-6-acceptance.md`.

## Kiểm chứng Task 1B ngày 25/11/2026

Giữ các dependency/runtime/image đã khóa, không cài hoặc cập nhật thư viện. Backend Python 3.12.14: 175 test đạt, statement/branch coverage 100%; frontend Node 24.12.0: 169 test đạt, statement/branch/function/line coverage 100%, typecheck/build đạt; Chrome E2E 10/10 đạt. Migration a13e20261125 upgrade/check/downgrade/upgrade/check đạt trên schema test riêng; downgrade có dữ liệu nhóm bị chặn. Contract validator config 2.0/profile 1.1 và 14 frozen FE sources đạt. Xem docs/testing/alerts-task-1b.md. Chưa migrate DB ứng dụng, kích hoạt worker policy mới hoặc kiểm tra media API mới.

## Các giới hạn chưa kiểm chứng

- YOLOv11n và YOLOv8n; chưa có model path nên đang tắt trong `config/ai.yaml`.
- Tái lập full clean build của bản cuối trên máy sạch. Task 7.6 đã kiểm chứng fresh volume từ image có sẵn.
- Triển khai production, TLS, backup/restore PostgreSQL và Redis persistence/HA.
- FPS, latency, mAP, precision, recall, F1 và tracking stability.

Các mục trên chỉ được chuyển sang phần đã kiểm chứng khi task tương ứng có lệnh chạy và bằng chứng đầu ra.

## Task 2 media — kiểm chứng ngày 25/11/2026

- FFmpeg Debian `7:5.1.9-0+deb12u1` trong image AI test; H.264/yuv420p được ffprobe và Chrome xác nhận. Tag/ID nguồn và test cùng 150 OS package thêm/thay đổi có trong requirement.txt. Không đổi Python/npm lock.
- AI Windows Python 3.12.12: 118 test đạt, không skip; coverage statement/branch 100% cho hai module evidence_manager/browser_clip_writer. Gồm opt-in tám camera với weights chủ dự án, không phải benchmark/model evaluation.
- Backend Python 3.12.14: 190 test đạt, coverage statement/branch 100%. Frontend: 169 test đạt, bốn loại coverage 100%; typecheck/build đạt. Chrome: 11/11, gồm tải ảnh/clip có JWT, phát và tua Blob.
- Clip tổng hợp Windows/Linux 160×96, 1,5 giây, seek 0,75 giây; không dùng để công bố accuracy/FPS. Chưa nâng deployment preview, chuyển clip mp4v cũ hoặc clean build toàn bộ CUDA trên máy mới. Xem docs/testing/alerts-task-02-media.md.

## Task 3 UI nhóm cảnh báo — kiểm chứng 25/11/2026

Giữ dependency/image/lock hiện có. Node 24.12.0, npm 11.6.2, PowerShell 7.6.9: frontend 213 test đạt, statements/branches/functions/lines 100%, typecheck/build đạt; 13 Chrome E2E đạt. Contract validator và 15 frozen FE_SPEC sources khớp. Hai script Task 3 parse bằng Windows PowerShell 5.1.26100.9818; chưa chạy toàn bộ test dưới PS5. Bản test 15183/API 18003 đăng nhập/Live/Sự kiện không pageerror; không nâng hệ thống 18082. Chi tiết docs/testing/alerts-task-03-ui.md.

## Task 4 — kiểm chứng 26/11/2026

Giữ Python/npm/OS dependencies và lock hiện có. AI Python 3.12.12: 152 test, không skip, gồm tám camera/model smoke; coverage statement/branch 100% năm module events_config/security_event_engine/runtime_config/evidence_manager/browser_clip_writer (608 statements, 206 branches), không phải toàn AI. Backend Python 3.12.14: cuối 210 test, 100% (2419 statements/452 branches), gồm unsafe legacy request và NaN HTTP trả 422. Frontend Node 24.12.0/npm 11.6.2: 228 test/100% bốn chỉ số, typecheck/build. Chrome cuối 14/14, gồm UI/API/engine thật và server freshness.

Image fa26ai42-task04-policy:20261126 chỉ đổi code/config/contracts từ image Task 2. Python/OS inventory trước/sau giống nhau; policy 2.0/cooldown qua reset, H.264/yuv420p 160×96 1,5 giây/seek 0,75 giây đạt. ID hiện tại trong requirement.txt block TASK04_IMAGE và ai-worker/.runtime/task04-image.json. Linux validator thực thi bằng Windows PowerShell 5.1.26100.9818; full suite PowerShell 7.6.9, năm script được parse thêm bằng PS5.

API contract 2.2.0, events config source 2.0.0, DB/Event schema giữ nguyên. Bản preview 15184/API 18004 dùng test schema riêng và dữ liệu tổng hợp; form mặc định HIGH đã kiểm tra guard/admin không pageerror. Chưa nâng ứng dụng 18082 hoặc benchmark/model evaluation. Xem docs/testing/alerts-task-04-policy.md.

## Task 5 — kiểm chứng 26/11/2026

Không cài/nâng thư viện, không đổi package locks hoặc image. Node 24.12.0/npm 11.6.2/PowerShell 7.6.9: FE 257 test, 41 source files, statements 1872/1872, branches 1317/1317, functions 515/515, lines 1440/1440; build/typecheck/contracts/15 frozen sources đạt. Chrome cuối 16/16, không retry; hồi quy engine/config/freshness của Task 4 tiếp tục đạt. Ba script Task 5/validator dùng chung được parse bằng native Windows PowerShell 5.1.26100.9818 thật, không suy diễn full suite đã chạy dưới PS5.

Bundle frontend/.runtime/task05-dist, preview 15185/API 18005 dùng schema/Redis prefix test riêng; guard/admin/no pageerror, critical cue/âm opt-in/viền HIGH trong nhóm max CRITICAL được kiểm tra. Âm thanh dùng instrumentation Web Audio, chưa xác nhận loa vật lý. Toàn AI/backend pytest không chạy lại vì không sửa source hai phần này. Không nâng 18082, không gửi ngoài. Guide docs/testing/alerts-task-05-attention.md và kết quả docs-ai/designs/alerts-review-20261125/task-5-results.json.

## Task 6 — kiểm chứng 26/11/2026

Node 24.12.0/npm 11.6.2/PowerShell 7.6.9, Playwright 1.58.2, Chrome quan sát 158.0.8127.88: 263 FE tests/42 source files, statements 1918/1918, branches 1360/1360, functions 521/521, lines 1468/1468; typecheck/build/contracts/15 frozen sources đạt. 18 Chrome/no retries, gồm phím tắt xác nhận/PATCH UUID/revision/nonce và 250 nhóm cursor. Ba script parse bằng native Windows PowerShell 5.1.26100.9818 thật; không tuyên bố full suite chạy dưới PS5.

Không cài/nâng dependency hoặc browser, locks/image không đổi; cập nhật inventory theo Chrome đang cài (các số Chrome 157 trong hồ sơ cũ là lịch sử). Đo fixture 200/500/1000 hàng trên Chrome desktop 1600×1080 trước/sau, một lượt/cỡ, không trùng/0 long task >50 ms; không suy ra p95/FPS/DB scale. Giữ cursor, chưa thêm virtualization. Bundle task06-dist, preview 15186/API 18006 và kiểm tra keyboard/draft/focus/route không pageerror. Không nâng 18082; xem docs/testing/alerts-task-06-acceptance.md.

## Chuẩn bị triển khai panel 18082 — 26/11/2026

Backend Python 3.12.14, thư viện/uv.lock giữ nguyên: 12 unit guard tests đạt; pg_dump 1.290.653 byte restore clone, migration a13e20261125/check/backfill 4.556 events và lần hai 0, fingerprint cột gốc khớp, restore DB thứ hai độc lập đạt. API metadata native trên clone đạt (3 nhóm/4.556 pending/13 camera/HIGH defaults).

Đã build offline image code-only fa26ai42-alerts-backend:20261126, ID sha256:ed6d6378440da913955e6b7e5baa17d5ca5d4ae4197c2dcee584cbdff41c08b6 từ runtime backend 8792ac0e747aac27ca27a6b2733cc5feba76df273560416845620803793788cc. pyproject/uv.lock nguyên byte, package inventory Python giống nhau. Uvicorn/HTTP API trong image ứng viên trên clone với default_transaction_read_only=on đạt. Không cài package, không đổi lock, không build lại CUDA. Image AI Task 4 dùng lại; tags/IDs có trong requirement.txt và manifest private.

Overlay release đề xuất đã Compose config --quiet, chưa áp dụng. Image AI cũ 0.1.0 chỉ có một camera; snapshot app host không bằng checkpoint tiến trình đang chạy. Đã lưu code/bundle cũ và app/config Task 2; fallback Task 2 kiểm tra 5 job giả/loop/FFmpeg ngoại tuyến, chưa phục hồi GPU/video thật. Downgrade sau backfill bị migration chặn; restore dùng DB mới đã được diễn tập. Chưa có full media backup (~5,76 GiB media tree). Bản 18082 còn healthy/revision 76ad87b294e0; cần duyệt bước áp dụng và cách backup media. Xem docs/deployment/alerts-18082-rollout.md.

## Triển khai thật 18082 — 26/11/2026

Chủ dự án đã duyệt triển khai/giữ media. Tám dịch vụ healthy, migrate exit 0; DB a13e20261125. Backend/consumer/exporter/sender/migrate thực chạy image fa26ai42-alerts-backend:20261126 (ed6d6378440da913955e6b7e5baa17d5ca5d4ae4197c2dcee584cbdff41c08b6); AI fa26ai42-task04-policy:20261126 (bc93d6f09d8de7c5e2596e5ddff7f89c2b97a3da7e3cabef3b62fbf61154e65f); frontend image c0176f36db93cdf245b4c1275d98530c56e56e132e12637e8391eadb9bb952af giữ nguyên, bind bundle task06-dist. Image IDs được so khớp khi chạy, Compose active overlay hợp lệ. Không đổi package/lock/model/tracking, không cài/nâng runtime.

Backup mới sau dừng writers 1.313.903 byte, SHA256 49fa36bc7fd423e4b5039642b6cad7b17712243c1b501c3a2ab1a3874d186181, restore độc lập đạt. Backfill đủ 4.642 event, lặp lại 0; fingerprint lịch sử giữ nguyên trong phạm vi đã nêu ở kế hoạch. Snapshot cuối 4.675 event/4 nhóm/33 event mới ended có clip, tất cả manual HIGH70; 0 ungrouped, Redis pending/lag0. Năm JPEG thật có sequence tăng, giữ 13 camera/5 bật/1 ROI. Model host/worker cùng SHA256 4efeedea5e4c349f8a131ff4f8897c75d06d934c2e465503d0afe88d16b467ae.

Chrome thực trên 18082 kiểm tra login/nhóm/phím J-K-Enter/default HIGH/audio off/no admin attention/Full-1-4-8/chi tiết CAM05/mobile375; ảnh toàn khung bbox và clip phát/tua ngay trong UI, không pageerror/không ghi handling/config. Clip lấy từ authenticated API trả Range206, ffprobe H.264 640×360/12,777s, Chrome tua 6,388467s. 28 guard tests và 15 frozen sources đạt. Không coi 263 FE tests/18 Chrome của Task 6 là chạy lại trên DB thật; không gửi cảnh báo ngoài (0 kênh/0 delivery).

Volume fa26ai42-wall-preview_media giữ nguyên, chưa full media backup theo duyệt; clip/bằng chứng lịch sử không chuyển đổi hồi tố. Hướng dẫn vận hành đúng ba overlay và giới hạn: docs/testing/alerts-18082-deployed.md. Báo cáo sanitized: docs-ai/designs/alerts-review-20261125/rollout-deployment-results.json.

## Cấu hình hiển thị số cụ thể — kiểm chứng 26/11/2026

Không cài/nâng dependency, không đổi image/lock hoặc hợp đồng. Frontend React 19.3.1/TypeScript 7.0.2/Vite 8.3.5 hiện có: 272 tests/29 test files/42 source files đạt, coverage statements1951/1951, branches1393/1393, functions534/534, lines1486/1486. Typecheck/build/contracts/15 frozen sources đạt. Lượt cuối 19/19 Chrome/no retry trên schema test riêng, gồm test mới global/camera/ROI/0/false/chỉ lưu mục sửa/chặn trống/reload.

Bundle frontend/.runtime/config-values-dist-20261126, JS index-C6Bqsfzy.js/CSS index-CkjXlHev.css, index SHA256 c96c3ebd0c8c37202cb26372eacff3e7d3cbcd4e68bbbc477897ecbf38ec7042. Đã cập nhật riêng frontend 18082 bằng image c0176f36db93cdf245b4c1275d98530c56e56e132e12637e8391eadb9bb952af cũ; backend/AI/DB/media giữ nguyên. Tám dịch vụ healthy, năm JPEG sequence tăng, ảnh hiện có/login/bundle mới đạt. Chrome thật đọc ba phạm vi đúng số, không tạo revision (0 trước/sau), mobile375 không tràn, không pageerror; không lưu cấu hình để kiểm thử trên bản thật.

Overlay active chọn bundle mới; frontend-release-current.json là biên bản vận hành, không phải cấu hình runtime mới. Bundle Task6/overlay cũ/backup phê duyệt được giữ, không xóa. Guide docs/testing/config-values-20261126.md, report docs-ai/designs/config-values-20261126-results.json. API effective vẫn chỉ global; scope bị cắt lịch sử không thể xác minh thì chặn chỉnh, worker acknowledgement chưa có trên form.

## Xóa mềm nhóm D1/D2 — source/test 26/11/2026

Chủ dự án duyệt DB1.4.0/API2.3.0. Đã thêm migration d14e20261126 sau a13e20261125, endpoint DELETE admin/If-Match, audit và tombstone filtering/grouping. Event JSON1.0.0/config2.0.0 không đổi; không cài package hoặc đổi image/lock. Backend Python3.12.14 và dependency đã khóa hiện có.

Lượt cuối236 backend tests/0 skip (26 test DELETE mới), coverage statements2457/2457 và branches466/466, 33 source files hoàn toàn phủ. Alembic upgrade/check/empty round-trip đạt; test có nhóm/event/audit trước migration so sánh nguyên trạng các bảng sau downgrade/upgrade, guard từ chối downgrade có audit xóa. Đồng thời kiểm tra delete/delete, ingest thắng khi DELETE chờ scope lock, heartbeat fresh không tăng revision, rollback audit, broker fail, cursor/scoped counts và giữ byte/API media. Fixture media ở phép thử này không phải đánh giá codec/video.

Contracts/OpenAPI export/15 frozen FE_SPEC sources đạt; validator được parser native Windows PowerShell5.1.26100.9818 chấp nhận. Full suite chạy bằng host PowerShell hiện tại, không suy diễn đã chạy PS5. Tool tạo schema mới trên test PostgreSQL55432, không dùng DB nguồn. Lượt đọc cuối nguồn vẫn a13e20261125/0 cột xóa, tám service healthy; chưa deploy hoặc làm UI D3. Guide docs/testing/group-delete-d2-20261126.md, report docs-ai/designs/group-delete-d2-20261126-results.json; dừng trước D3.

## Xóa nhóm D3 frontend — source/test/preview 26/11/2026

Không cài/nâng dependency hoặc đổi package/image/lock. Frontend303 tests/30 test files/43 source files, coverage100%: statements2063/2063, branches1497/1497, functions557/557, lines1548/1548. Typecheck/build/contracts/15 frozen sources đạt; source ApiClient thêm deleteEventGroup/If-Match/204 và frozen A8 cập nhật cùng FE_SPEC.

Một Chrome test mới với API thật/schema test riêng đạt, không retry: role/tab, xác nhận số lần, mặc định Hủy/focus trap, desktop/mobile375, UUID/revision/body rỗng, backend204, row/counts/selection/focus, event history còn đọc được; commit rồi mất response được GET404 đối soát, không tự gửi DELETE thứ ba. Chưa chạy toàn bộ Chrome D4. Backend core đối chiếu hash khớp D2; không suy diễn236 backend đã chạy lại trong D3.

Bundle group-delete-d3-dist-20261126, index SHA256 fa7682958d43edc7d7f032d4b5c59e9106785e601b688985410489621c515cb9, JS index-BnemAxKA.js/CSS index-cKnyckuk.css. Preview riêng15187/API18007/schema browser_bc84e6dd243f40c19f7f178fdb6fb7a2 trên testPG55432/Redis56379/12; Chrome đăng nhập admin/user, mở/hủy modal chỉ đọc đạt. Hai script được parser nativeWindows PowerShell5.1.26100.9818 chấp nhận; không tuyên bố thực thi toàn bộ bằng PS5.

18082 đọc lại vẫn revisiona13e20261125/bundle config-values-dist-20261126 và tám dịch vụ healthy; không deploy/xóa nhóm thật hoặc file. Guide docs/testing/group-delete-d3-20261126.md, report docs-ai/designs/group-delete-d3-20261126-results.json. D4/D5 chưa làm tại mốc D3; xem cập nhật D4 bên dưới.

## Xóa nhóm D4 hồi quy đầy đủ — 26/11/2026, chưa triển khai

Không cài package hoặc đổi image/lock/runtime. Dùng Node24.12.0/npm11.6.2/PowerShell7.6.9; backend Python3.12.14/pytest8.4.2; Playwright1.58.2/Chrome158.0.8127.88. Hai validator parse bằng native Windows PowerShell5.1.26100.9818 đạt; không tuyên bố đã thực thi toàn bộ suite bằng PS5.

236 backend tests/0 skip, statements2457/2457 và branches466/466; migration upgrade/check/empty+populated round-trip, audit guard/concurrency/media preservation đạt trên schema group_delete_20261126154157_1d476a72. Backend/test/contracts hash khớp D2. OpenAPI sinh trong bộ nhớ khớp file đã lưu, DELETE If-Match/no body/204.

303 FE tests/30 test files/43 source files hoàn toàn phủ: statements2063/2063, branches1499/1499, functions557/557, lines1548/1548. Typecheck/build/contracts/15 frozen sources đạt. Lượt Chrome đầy đủ đầu17/20; đã sửa test chọn nhầm fixture và phép đo ảnh đang giải mã, cùng hồi quy thông báo D3 làm chỉ hiện7 hàng. Thông báo chuyển vào status36px đã có; giữ tiêu chí8 hàng và bổ sung list boundingBox trước/sau DELETE. Lượt liên quan5/5; toàn bộ cuối20/20, không retry/skip/flaky, JSON reporter run6295ba5530784f9a8fc36f1b97f9cacf. Không giấu log lỗi.

Bundle ứng viên D4 frontend/.runtime/group-delete-d4-dist-20261126, indexSHA256500097f41342375b63e9ae43225f4b3f9e5792136216f047f6181e4f24412a6b, JSindex-BrWky54h.js/CSSindex-BPOD121x.css. Preview15187 giữ D3/FA768295... và API18007 healthy. Tại mốc D4,18082 vẫn DBa13/bundleC96C3EBD..., chưa nâng dịch vụ. Guide docs/testing/group-delete-d4-20261126.md; report docs-ai/designs/group-delete-d4-20261126-results.json.

## D5 xóa mềm nhóm đã triển khai — 27/11/2026

Backend/migrate/consumer/exporter/alert-worker dùng fa26ai42-group-delete-backend:d5-20261126172300-e9d49f25, imageID sha256:cd463bf4f6e622d5201972e1a8562b7528fc5793f9e1c6416db374c3a8cd9d03. Refresh COPY-only offline từ ed6d6378..., pyproject/uv.lock khớp; inventory49 package/Python3.12.14 giống nguyên bản cũ. Không cài/nâng library, AI/frontend/Nginx/PostgreSQL/Redis image giữ nguyên. Docker28.5.1/Compose2.40.2-desktop.1, Node24.12.0/npm11.6.2, PowerShell7.6.9/native Python3.12.14/pytest8.4.2/Chrome158.0.8127.88 đã dùng thực tế.

DBd14e20261126/API2.3; EventJSON1.0.0/attrs1.1/runtime config2.0 không đổi. Backup mới sau dừng writers có5372 sự kiện/1702891 byte, SHA256d9ecf4df0592cb2b9338a3d282a4641211196ccbc68e1e95083a26a03a0e8602; restore độc lập/migration fingerprint12 bảng khớp mọi cột/hàng gốc. Candidate đã diễn tập trên clone5367 sự kiện trước bảo trì. Không backfill/chuyển config/reset user hoặc xóa nhóm thật.

Bundle triển khai frontend/.runtime/group-delete-release-20261126172300_e9d49f25, index500097F4... và asset hashes khớp D4. Active overlay alerts-release.yaml/hash9a7488c7...; giữ bundle/overlay/image/backup cũ. 33 guard tests mới đạt100% statements19/19/branches12/12 trong module guard; app236 backend/303 FE100% và20 Chrome là chứng cứ D4 giữ nguyên, không chạy lại toàn bộ trong D5.

Tám dịch vụ healthy/migrate0, modelhash4efeedea... khớp host/AI; năm JPEG tiến sequence. API và Chrome thật mở-hủy xác nhận xóa, cấu hình số cụ thể, desktop/mobile375/Full1/4/8, full-frame/bbox/ID và MP4 Range206/phát-tua đạt;0 pageerror/request ghi ngoài login. Clip640×360/13,027463 giây, seek6,513731. Snapshot5433 sự kiện/5 nhóm/0 deleted/0 ungrouped/0 kênh và pending0/lag0. Hai lỗi smoke ban đầu (sequence ngay khởi động, clip404 trước sẵn sàng) và cách xác minh được ghi đầy đủ trong guide.

Giữ volume media theo duyệt, chưa full media backup hoặc phục hồi GPU/Redis/media thực. Artifact private pointer infra/.runtime/group-delete-release/current.txt; guide docs/testing/group-delete-d5-20261127.md và báo cáo group-delete-d5-20261127-results.json. D1–D5[x], dừng nghiệm thu; Task8.1 vẫn chờ video/nhãn.

## Hành vi 6E trên 18082 — 29/11/2026

Backend `fa26ai42-behavior-backend:20261129-eb0b7e71ed`, ID `sha256:7d8d148317dd221c46f02e42cab89bd99097608fab8f7c3906728b3d60fc2459`. Build ngoại tuyến từ image D5, `pyproject.toml` và `uv.lock` của backend trùng với nền. AI giữ image `fa26ai42-task04-policy:20261126` và dùng bản sao mã/config cố định của release. Dùng Docker Compose 2.40.2-desktop.1, Python máy 3.12.14, Node 24.12.0, npm 11.6.2 và Playwright 1.58.2 trong bước kiểm tra.

DB ở revision `e15e20261128`. Bundle `frontend/.runtime/behavior-release-eb0b7e71ed`, index SHA256 `e31ef20ac33b4b00848c49b0a27e3f5f9ba1990d7f38a821d9db5312e4af1bfa`. Năm nguồn cập nhật JPEG v2. Chrome kiểm ảnh, phát và tua được clip Hành vi 8 giây và clip sự kiện cũ 13,03 giây. [Biên bản và cách kiểm tra](testing/behavior-release-18082.md)

## Kiểm thử hai luật còn lại — 29/11/2026

Bước 6F dùng release 6E trong Docker riêng. Tạo clip MP4 kiểm soát bằng FFmpeg Windows `N-126374-g089a48eb36-20260831` với libx264rgb, dùng Python AI .venv hiện có, Chrome và Playwright 1.58.2. 56 ca kiểm thử luật/config/runtime đạt. [Báo cáo 6F](testing/behavior-rule-check-step6f.md)

## Dấu đỏ theo intrusion đã xác nhận — 29/11/2026

Bundle thử `frontend/.runtime/confirmed-intrusion-20261129`, index SHA256 `9f21a08b7b0f00176ec3122b12f8a9af527b2f8a3200401b6e6db9096b74eca4`, áp dụng CAM 01 trên 60381. Dùng các dependency frontend và image hiện có. 373 ca frontend đạt, 100% cả bốn chỉ số coverage, build và Chrome kiểm video thật đạt. [Biên bản](testing/confirmed-intrusion-highlight-20261129.md)

## Cấu hình phát hiện & hiển thị theo camera trên 18082 — 30/11/2026

Backend `fa26ai42-detection-panel-backend:20261130-ece4c7b8c5`, ID `sha256:fdb0e1ba8f5e564066a9769c3d7a921ac1d14311fd6ae84f309189602c264cc3` (refresh ngoại tuyến `COPY`-only từ `bc969106db`, `pyproject.toml`/`uv.lock` khớp byte). AI giữ image `fa26ai42-task04-policy:20261126` (`sha256:bc93d6f09d8de7c5e2596e5ddff7f89c2b97a3da7e3cabef3b62fbf61154e65f`) và weights `yolov10n.pt` (`a57ea975...`) kèm bản sao `worker-app` và `config` (thêm `config/detection.yaml`). Frontend mount `infra/.runtime/detection-panel-release/ece4c7b8c5ec4367bcd85eae3befb1f0/frontend`, `index.html` SHA256 `1518a9e58ab3e852be87b384289fa8aebfb74f83636aec69b59f1b554e65f` (build với `VITE_ENABLE_BEHAVIORS=1`, `VITE_LIVE_FRAME_POLL_MS=50`). Không cài thêm thư viện hay đổi image Postgres/Redis/Nginx.

DB nâng từ `f16e20261129` lên `g17e20261130` (`alembic check` sạch; diễn tập trước trên clone `cp7_det_rehearsal_ece4c7b8c5`, backup idle SHA256 `0d43f7b5e2fe033e6f0929877e7e4ce98ad10a67e5afbeef40e99cde524caf2d`, giữ nguyên `14` camera, `8` ROI, `613` event, `1.488` behavior_occurrences, `37` config_revisions). Kiểm chứng sau cutover: `8/8` service healthy, `6/8` camera đang bật khớp `worker_status="applied"` (`AI đã áp dụng`), Chrome `1280×720` và `375×667` đạt không lỗi JS. [Biên bản CP7](testing/camera-detection-panel-18082.md)

## Ngưỡng thời gian toàn camera & đa ngôn ngữ VI/EN (API 4.1.0) trên 18082 — 30/11/2026

Backend `fa26ai42-detection-panel-backend:20261130-d2a05952b6`, ID `sha256:b269fcd9d473cdf8f0e73a09842fb6b10226bed9720387aae5eba0fd9db27d6e` (refresh ngoại tuyến `COPY`-only từ `bc969106db`, bổ sung [Dashboard API 4.1.0](contracts/dashboard-api-v4.1.md), giữ nguyên `pyproject.toml`/`uv.lock`). AI giữ image `fa26ai42-task04-policy:20261126` (`sha256:bc93d6f09d8de7c5e2596e5ddff7f89c2b97a3da7e3cabef3b62fbf61154e65f`), bind mount snapshot `worker-app`/`config` mới của run `d2a05952b6084e0fbb9ed49c1a74e8a2` (ghim occurrence đang mở của `Gathering` & `LongPresence` khi tăng `threshold_seconds`). Frontend mount `infra/.runtime/detection-panel-release/d2a05952b6084e0fbb9ed49c1a74e8a2/frontend`, `index.html` SHA256 `9da5984d30a60d5a878f9176ec3e7cb8237138a84f55407cf748e41ce425fed3`. Không cài thêm thư viện hay đổi image Postgres/Redis/Nginx.

DB giữ `g17e20261130` (`alembic check` sạch; diễn tập trước trên clone `cp7_det_rehearsal_d2a05952b6`, backup idle SHA256 `5af82ac9fbb1a230e9a3a052b400d09b751d52defe32c255f50362c9b92c2a3d`). Kiểm chứng thực tế: `validate_contracts.mjs` đạt, AI `288 passed, 1 skipped`, backend `330 passed` (`96%` coverage), Vitest `41 files / 415 tests` đạt `100%` Stmts/Branches/Funcs/Lines, Playwright E2E `1 passed`, `18082` `8/8` service `healthy` với `6/8` camera `worker_status="applied"` và Chrome thật `1280×720` / `375×667` đạt trên cả `VI` và `EN` (`docW=0`, `modW=0`, `0` lỗi JS). [Biên bản cập nhật](testing/camera-detection-panel-18082.md)

## Gộp trang Sự kiện & gọn tiêu đề danh sách trên 18082 — 30/11/2026

Frontend mount `infra/.runtime/detection-panel-release/2cb500072f2d4e0ea6d0bbf215e31fc5/frontend`, `index.html` SHA256 `2ca43ccebeb0755e384089b0303afb29e1f40c94cb374d4788794f7cdc0c8425`; backend image đồng bộ `fa26ai42-detection-panel-backend:20261130-2cb500072f` (`sha256:b144b7489d1cf23a53edb12eeca0a0489b1ca8f5addc6c012188d93e93dac74f`); AI image `fa26ai42-task04-policy:20261126` và DB `g17e20261130` giữ nguyên không cài thêm thư viện. Bỏ hai tab `Cảnh báo / Hành vi` trên đầu trang `/events` để gộp chung `source="all"` cùng bộ lọc `Loại sự kiện` đủ 6 loại, và xóa chữ hiển thị `J/K · Enter · A/F`. Kiểm chứng: `tsc` sạch, Vitest `41 files / 415 tests` đạt `100%` coverage, Playwright E2E `3 passed` (`camera-detection-panel.pw.mjs`, `individual-alerts.pw.mjs`), `8/8` service `healthy`, `applied=6/8`, Chrome thật `18082` xác nhận `liveShortcutCount=0`, `eventsShortcutCount=0`, `navTabCount=0`, `50` dòng gộp an ninh/hành vi, `0` lỗi JS. [Biên bản](testing/camera-detection-panel-18082.md)

## Vá lỗi lặp EOF MP4 làm bật lại `Long presence` trên AI worker (`18082`) — 30/11/2026

Cập nhật bind mount `worker-app` & `config` của run `4c4c8fcca75f4240bf75269d29404b7a` trên AI image `fa26ai42-task04-policy:20261126` (`sha256:bc93d6f09d8de7c5e2596e5ddff7f89c2b97a3da7e3cabef3b62fbf61154e65f`); backend đồng bộ `fa26ai42-detection-panel-backend:20261130-4c4c8fcca7` (`sha256:210f1538deb954a9ccd746338426194c32ec4aac34bf86608a34b14011d00959`) và tái sử dụng bundle frontend `index.html` SHA256 `2ca43ccebeb0755e384089b0303afb29e1f40c94cb374d4788794f7cdc0c8425`; giữ nguyên DB `g17e20261130` và toàn bộ lockfile/thư viện. [PolicyMailbox](../ai-worker/app/policy_runtime.py) lưu thêm `_latest` và [process_camera](../ai-worker/app/runtime.py#L519) gọi `checkout_latest()` ở mỗi vòng lặp `SIMULATE_VIDEO_LOOP=1` sau EOF thay vì dùng lại closure `(camera, overrides)` lúc khởi tạo thread. Kiểm chứng: `test_selective_policy_runtime.py` `7 passed`, toàn bộ AI worker pytest `290 passed, 1 skipped`; trên `18082` (`applied=6/8`, `ack_keys=6`), bật/tắt nóng `CAM 08` (`rev 10 -> rev 11`), quan sát đổi `camera_session_id` (`3c6f136c -> 2320c426`) qua EOF giữ nguyên `status=applied` và checksum tắt `66925d5e9f`, số `long_presence` trong `behavior_occurrences` giữ nguyên `146` sau thêm 10 giây chạy vòng mới. [Biên bản](testing/camera-detection-panel-18082.md)

## Tự phục hồi Redis AOF & Worker Backoff trên `18082` — 09/12/2026

Giữ nguyên image Redis `redis:8.8.3-alpine3.23@sha256:cc9d0aecc235bda23e80287b5ef7c131cae443045b9a332d45932feb71a1e70e`, AI image `fa26ai42-task04-policy:20261126`, DB `g17e20261130` và toàn bộ lockfile/thư viện; refresh offline backend image `fa26ai42-detection-panel-backend:20261130-4f50b9cd8a` (`sha256:44efef85773e6d3fcdf987044152965d3af3cca8f5cfd3a0b749805aad884630`), cập nhật [compose.yaml](../compose.yaml) gắn [redis-entrypoint.sh](../infra/redis-entrypoint.sh) (sao lưu xoay vòng tối đa 3 bản `/data/aof-backup-*`, sửa đuôi hoặc reset sạch nếu manifest/AOF hỏng toàn phần, `stop_grace_period: 30s`, `--aof-load-corrupt-tail-max-size 65536`) và thêm `redis_resilience.py` (exponential backoff + jitter, tham số qua `REDIS_RECONNECT_*`) cho `config-exporter`, `event-consumer`, `alert-worker` và `ai-worker`. Kiểm chứng thực tế: `validate_contracts.mjs` `PASS`; backend unit `138 passed` (`redis_resilience.py` `100%` 77/77 stmts, 20/20 branches), integration + unit từ root `335 passed, 1 failed` (`Config("alembic.ini")` thiếu CWD `backend/` — ca đó chạy từ `backend/` `1 passed`); AI worker `293 passed, 1 skipped` (`redis_resilience.py` `100%` 49/49 stmts, 12/12 branches); `tools/test_redis_self_heal.py` `PASS`; tắt `restart=no` và dừng 5 cụm test cũ (`60381`, `18080`, `18081`, `18093`, `18110`); triển khai CP7 run `4f50b9cd8add4123846449e98c8d4ce9` lên `18082` tự sửa thành công AOF lỗi thật (`repaired_truncated_tail` -> `/data/aof-backup-20261209T040334Z`), `verify` `PASS` (`8/8` healthy, `applied=6/8`), thử tắt Redis 3s cho thấy 4 worker đều `restarts=0` tự nối lại, và 6 camera trả JPEG `200 OK`. [Biên bản](testing/camera-detection-panel-18082.md)

## Màn hình giám sát toàn khung `/stream` trên `18082` — 09/12/2026

Chỉ cập nhật frontend React/TypeScript (giữ nguyên `frontend/src/api/client.ts`, backend, AI worker, DB `g17e20261130`, `package-lock.json` và toàn bộ thư viện/image nền). Frontend mount `infra/.runtime/detection-panel-release/6673456aaeb54008859ab3b5fe9fb922/frontend`, `index.html` SHA256 `1fdad7ee32e6cc999db49d2c8eda2ef4e0a76c3a0d552ef313715f29d8b4d414` (`VITE_ENABLE_BEHAVIORS=1`, `VITE_LIVE_FRAME_POLL_MS=50`); backend image đồng bộ `fa26ai42-detection-panel-backend:20261130-6673456aae` (`sha256:8ee3e0eabba03335fd7219b70588f2d843ab636a5de78444124b0846150db593`). Kiểm chứng thực tế: `npm run typecheck` sạch; Vitest `44 files / 426 tests passed` với `100%` Statements/Branches/Functions/Lines; `validate_contracts.mjs` `PASS`; Playwright `stream-wall.pw.mjs` `1 passed (10.3s)` (tổ hợp 7 spec E2E cùng bundle đạt `6/8`: `live-layout` và `live-localization` là 2 spec cũ trước `displayPrefs`/unified behavior); triển khai CP7 run `6673456aaeb54008859ab3b5fe9fb922` (`rehearse` `dump_sha256=263a78ddb131625a1652d0c6d0ffd804632ecab0debe0c3d07bf583376894798`, `idle_sha256=b563ff8cb189961b6e4ae297d0b6960add72cc71f0c3bc570ea10408e89bbbce`, `verify` `PASS` `applied=6/8`, `ack_keys=6`); Chrome thật trên `http://127.0.0.1:18082` kiểm đạt anonymous redirect `/login`, tường 8 màn (`6` JPEG + `2` ô `X`, `gap=0px`, không tràn ở `1920×1080`/`1280×720`/`375×667`, đổi `VI/EN`), bộ chọn 4 màn (`3` cam + `1` ô `X`, `gap=0px`) và `0` lỗi console/pageerror. [Biên bản](testing/camera-detection-panel-18082.md)

## Điều hướng click camera & `Trước / Sau` trên `/stream` (`18082`) — 09/12/2026

Chỉ cập nhật frontend React/TypeScript (giữ nguyên `frontend/src/api/client.ts`, backend, AI worker, DB `g17e20261130`, `package-lock.json` và toàn bộ thư viện/image nền). Frontend mount `infra/.runtime/detection-panel-release/7011b7bc17ff4e0eaa6236272d7fbd58/frontend`, `index.html` SHA256 `e5873f3615feffadf67f57fad29d19360778d00795b04cddd453856251a4833a` (`VITE_ENABLE_BEHAVIORS=1`, `VITE_LIVE_FRAME_POLL_MS=50`); backend image đồng bộ `fa26ai42-detection-panel-backend:20261130-7011b7bc17` (`sha256:9f5497856c1a1944d7ba105c30e88701cdce6ca6ee67ac10b8c23ab941639d08`). Kiểm chứng thực tế: `npm run typecheck` sạch; Vitest `44 files / 428 tests passed` đạt **100%** Statements/Branches/Functions/Lines; `validate_contracts.mjs` `PASS`; Playwright E2E `5 specs / 6 tests passed (24.8s)`; CP7 run `7011b7bc17ff4e0eaa6236272d7fbd58` (`rehearse` `dump_sha256=00fc86494da1aed62073e9dd599861b294e4ae9f08e5f98ba897739e948793f6`, `idle_sha256=75d190ee6f9109d4349af9f453ea130cddc5afeb56c41b47e8ffe8fa0e6ab45c`, `verify` `PASS` `applied=6/8`, `ack_keys=6`); Chrome thật trên `http://127.0.0.1:18082` xác nhận click ô cam ở `4/8` màn mở `/live?camera=<id>` kèm `.camera-activity` (`Back` giữ đúng `/stream`), chế độ `1` màn bấm `‹ Trước / Sau ›` và `ArrowLeft`/`ArrowRight` quay vòng camera, bấm nhãn `CAM ↗` mở `/live?camera=<id>`, `0` lỗi console/pageerror. [Biên bản](testing/camera-detection-panel-18082.md)

## Desktop Client `.exe` (Microsoft Edge WebView2) nối Server ẩn — 09/12/2026

Theo duyệt mở rộng [AGENTS.md](../AGENTS.md) Quy tắc 7 riêng cho module client [desktop/](../desktop/README.md), giữ nguyên `schema DB` (`g17e20261130`), `Event JSON 1.0.0`, `Behavior v1`, `Live v2`, `ConfigRevision 3.1.0`, `backend/`, `ai-worker/` và `frontend/`: khởi tạo workspace `desktop/pyproject.toml` + `desktop/uv.lock` trên **CPython `3.12.12`** (23 package) với **`pywebview==6.2.1`**, **`pyinstaller==6.22.3`**, **`pythonnet==3.2.1`**, **`clr-loader==0.3.1`**, **`pytest==8.4.2`**, **`pytest-cov==7.1.0`** dùng **Microsoft Edge WebView2 Runtime `158.0.4370.61`**. Kiểm chứng thực tế: unit test `desktop/tests/` `8 passed` đạt `100%` (206 statements, 42 branches); `validate_contracts.mjs` `PASS`; kiểm chứng WebView2 thật nối `http://127.0.0.1:18082` qua login → `Stream` (giữ `sessionStorage`, `6` JPEG + `2` ô `X`, `overflow=0`) → click `CAM 04` sang `/live?camera=...` → `1 màn` chuyển `Next` → `Toàn màn hình` → `Quay lại Live`; đóng gói `desktop/dist/FA26AI42-Desktop.exe` (`12.161.502` byte, SHA256 `1d3e4bb6f5fc9c96feebdc832b9b9f3a64cdf164a39a592681be131c395e68e8`), chạy thực tế cửa sổ hiển thị sau `2.283 ms` (`434,39 MB` RAM tổng `.exe` + WebView2 ở `18082` và `1.292 ms` / `418,31 MB` ở `--setup --windowed`). [Biên bản](testing/desktop-client-20261209.md)

## Tinh gọn chữ UI, Biểu tượng SVG đơn sắc & Tooltip nền trắng (`18082`) — 09/12/2026

Chỉ cập nhật frontend React/TypeScript (giữ nguyên `frontend/src/api/client.ts`, backend, AI worker, DB `g17e20261130`, `package-lock.json` và toàn bộ thư viện/image nền). Frontend mount `infra/.runtime/detection-panel-release/9d5e044d5a2b480fa3b8bd31ab6269f6/frontend`, `index.html` SHA256 `c9bb6f017b4b6ed9c9a112c53a2fac101964773ecb162f0dcb242e24bfe2c680` (`VITE_ENABLE_BEHAVIORS=1`, `VITE_LIVE_FRAME_POLL_MS=50`); backend image đồng bộ `fa26ai42-detection-panel-backend:20261130-9d5e044d5a` (`sha256:17af2c080f836addffbe43852d6e59ee25b8668f3390717ed9bb866ad702a072`). Kiểm chứng thực tế: `npm run typecheck` sạch; Vitest `45 files / 429 tests passed` đạt **100%** Statements/Branches/Functions/Lines; `validate_contracts.mjs` `PASS`; Playwright E2E `5 specs / 6 tests passed (25.1s)`; CP7 run `9d5e044d5a2b480fa3b8bd31ab6269f6` (`rehearse` `dump_sha256=5df6c94e83e481329acdd94d4e5c545a8d265deac9872239f467bcab0955ed3a`, `idle_sha256=90ce37169a39614143be47e02d6accbfd4ffcd0756cc7f5755e2bedf48184951`, `verify` `PASS` `applied=6/8`, `ack_keys=6`); Chrome thật trên `http://127.0.0.1:18082` xác nhận `117/117` SVG `.ui-icon` đơn sắc (`fill="none"`, `stroke="currentColor"`), tooltip nền trắng (`rgb(255, 255, 255)` / `rgb(24, 32, 45)`) trên VI & EN, `infoHeight=32px`, `3s` & `Live` pill, thanh `/stream` `375×667` 1 dòng (`9` nút, `overflowX=0`), `0` lỗi JS; `desktop/.venv/Scripts/pytest.exe` `8 passed (100%)` và `FA26AI42-Desktop.exe --server http://127.0.0.1:18082` mở cửa sổ `FA26AI42 · Giám sát an ninh khu dân cư` thành công. [Biên bản](testing/camera-detection-panel-18082.md)

## Cập nhật 10/12/2026 — Bằng chứng (Ảnh + Clip ROI), Kho lưu video & `Delete All` (`c61ab2a2a52b400494f8b7cf9f6f0455`)

Nâng cấp đồng bộ `ai-worker/app/media/*`, `backend/src/fa26ai42_backend/*`, `frontend/src/*`, `config/storage.yaml` và [Dashboard API 4.2.0](contracts/dashboard-api-v4.2.md) (giữ nguyên toàn bộ lockfile/thư viện, image nền `fa26ai42-task04-policy:20261126` & `fa26ai42-individual-alerts-backend:20261129-bc969106db`, DB `g17e20261130`, và mount `/workspace/media:ro` của backend): CP7 run `c61ab2a2a52b400494f8b7cf9f6f0455` build `fa26ai42-detection-panel-backend:20261130-c61ab2a2a5` (`sha256:084a3e6d58de79d3fe17a0d40c4f06415e05c1b8949a60ed537d8b71ac42e7f3`), frontend `index.html` SHA256 `d5ea66a236b09456947043f2781eed4e2389a72a32fd4dee33b900509b4a1c3c` (`VITE_ENABLE_BEHAVIORS=1`, `VITE_LIVE_FRAME_POLL_MS=50`). Kiểm chứng thực tế sau chỉnh sửa cuối: `validate_contracts.mjs` `PASS`; `ai-worker` `tests/unit` `278 passed (32.62s)`; `backend` `tests/unit` + `test_storage_and_roi_api.py` `145 passed (12.46s)` cùng 6 suite tích hợp liên quan `36 passed (157.73s)`; `frontend` `tsc --noEmit` sạch + Vitest `46 files / 444 tests passed` (**100%** 4 chỉ số) + Playwright E2E `storage-and-roi-clip.pw.mjs` `1 passed (16.0s)` & 5 spec hồi quy `6 passed (29.1s)`; `desktop` `8 passed (100%)` và `FA26AI42-Desktop.exe --server http://127.0.0.1:18082 --windowed` mở sạch lỗi; `18082` `verify` `PASS` (`applied=6/8`, `ack_keys=6`, `rehearse` `dump_sha256=c5a8b8ca16965b196df50f3becf065b8dcffc224f38d4af98dc109179b31e1af`, `idle_sha256=7d3a2fc27567b0f1d64e8e57d26323e0004610836b68a00fbc98ab99d1e379a2`), ảnh hành vi & xuất clip ROI (`?annotated=roi`) hoạt động qua `ai-worker`, dọn thật `orphans` thu hồi `11,18 GB` (`11.539` thư mục / `29.339` tệp) trên kho `31,79 GB` mà không mất dữ liệu DB, và kiểm tra `Delete All` (`409` khi tắt / `401` khi sai mật khẩu). [Biên bản](testing/camera-detection-panel-18082.md)

## Cập nhật 10/12/2026 — Tự khớp đường dẫn video camera & mount `media/bussiness-test` (`afb71bb7273148d48bffa4c6b6cf6a49`)

Bổ sung [Dashboard API 4.3.0](contracts/dashboard-api-v4.3.md) (kế thừa `4.2.0`, giữ nguyên lockfile/dependency, base image `fa26ai42-task04-policy:20261126` & `fa26ai42-individual-alerts-backend:20261129-bc969106db`, DB `g17e20261130`, backend mount `/workspace/media:ro`) và chuyển mount `/workspace/media/bussiness-test` của `18082` sang `media/bussiness-test`: CP7 run `afb71bb7273148d48bffa4c6b6cf6a49` dựng `fa26ai42-detection-panel-backend:20261130-afb71bb727` (`sha256:08cd9c6b94429705d9d35d96ae548d019dd5d407e68d974a2085797eb0f53fd0`), frontend `index.html` SHA256 `96b648befbe995544f2845792d1a36c57b7d00bd4b8fc33792e0f028c138b1cd` (`VITE_ENABLE_BEHAVIORS=1`, `VITE_LIVE_FRAME_POLL_MS=50`). Kiểm chứng sau lần sửa cuối: `validate_contracts.mjs` `PASS`; `ai-worker` `tests/unit` `279 passed (38.74s)`; `backend` `tests/unit` + `test_camera_media_sources_api.py` + `test_openapi.py` `145 passed (12.38s)` & 8 suite integration `45 passed (296.02s)`; `frontend` `tsc` sạch + Vitest `47 files / 451 tests passed` (**100%** 4 chỉ số); Playwright E2E `6 passed (28.7s)` + `storage-and-roi-clip.pw.mjs` `1 passed (13.1s)`; `desktop` `8 passed (100%)` và `FA26AI42-Desktop.exe --server http://127.0.0.1:18082 --windowed` chạy sạch; live `18082` `verify` `PASS` (`applied=6/8`, `ack_keys=6`), `GET /api/v1/cameras/media-sources` trả 23 video (đủ 13 tệp `179687*` mới), `POST /cameras` thiếu tệp báo `422`, tạo/phát live-frame với tệp mới `1796874882080_...mp4` thành công và Chrome tự khớp đường dẫn Windows sạch lỗi. [Biên bản](testing/camera-detection-panel-18082.md)


## Cập nhật 11/12/2026 — Nâng cấp `person_near_moto`: Mặc định chờ 5s, Tùy chỉnh thời gian, Khung giờ & Bật suốt 24/7 (`1d01cbe0f5ad4e1fbd44e94e12e89e5a`)

Nâng cấp đồng bộ `config/behaviors.yaml` (`schema_version = 1.5.0`, `confirm_seconds = 5`, `always_on = false`), [Dashboard API 4.4.0](contracts/dashboard-api-v4.4.md), `ai-worker`, `backend` và `frontend` (giữ nguyên lockfile/dependency, model `yolov10n.pt`, base image `fa26ai42-task04-policy:20261126` & `fa26ai42-individual-alerts-backend:20261129-bc969106db`, và DB `g17e20261130`): CP7 run `1d01cbe0f5ad4e1fbd44e94e12e89e5a` dựng `fa26ai42-detection-panel-backend:20261130-1d01cbe0f5` (`sha256:b38392039aa58111b0d2809e6bb67683e0956fea24dc6ed98f6e33902b5f086e`), frontend `index.html` SHA256 `ea952dcf32dff8435994b2aee42ec73af2f9bce17f4a1eec473dd18276dc1212` (`VITE_ENABLE_BEHAVIORS=1`, `VITE_LIVE_FRAME_POLL_MS=50`). Kiểm chứng thực tế: `validate_contracts.mjs` `PASS`; `ai-worker` (`tests/unit` + `tests/integration`) `350 passed, 1 skipped (51.56s)`; `backend` (`tests/unit` + `tests/integration`) `347 passed (780.60s)`; `frontend` `tsc --noEmit` đạt + Vitest `46 files / 449 tests passed` (**100%** Statements/Branches/Functions/Lines); Playwright E2E Chrome 4 specs `PASS` (`camera-detection-panel.pw.mjs` `6.4s`, `stream-wall.pw.mjs` `3.1s`, `unified-color-sticky.pw.mjs` `1.3s`, `storage-and-roi-clip.pw.mjs` `12.8s`); live `18082` `verify` `PASS` (`applied=3/10`, `ack_keys=3`) và Chrome thật trên `Gần xe 03` xác nhận mặc định `5s`, lưu `7.5s + Bật suốt (24/7)` đạt `AI đã áp dụng` / `AI applied` trên VI & EN (`1280×720` và `375×667`, `0` overflow, `0` lỗi trang), khôi phục `5s` + giữ nguyên lịch `08:00–12:30`. [Biên bản](testing/camera-detection-panel-18082.md)

## Cập nhật 11/12/2026 — Chuyển đổi detector YOLOv10n từ `.pt` sang `.onnx` (ONNX Runtime GPU/CPU) (`fa16d82faf5e4f48b634a7b4951a265a`)

Xuất tĩnh FP32 (`imgsz=640`, `dynamic=False`, `simplify=True`) từ trọng số gốc `models/yolov10n.pt` (SHA-256 `a57ea97558a90704b173e9b3f67bc5df960d37257b0e25c3ec05ce90acd538bc` giữ nguyên không train lại) sang `models/yolov10n.onnx` (`9.418.573` byte, SHA-256 `ff583dec81356f85b9794b6e8f886a75518f27e263c801a8521506f2a2310e6e`, input `[1, 3, 640, 640]`, output `[1, 9, 8400]`, 5 class `0:moto, 1:truck, 2:bus, 3:person, 4:car`) qua `ai-worker/scripts/export_onnx.py`. Bổ sung khóa `onnx==1.19.1`, `onnxruntime-gpu==1.26.0`, `onnxslim==0.1.99` (kèm các gói phụ thuộc `colorama==0.4.6`, `flatbuffers==25.12.19`, `ml-dtypes==0.7.0`, `protobuf==7.37.0`) vào `ai-worker/pyproject.toml`, `ai-worker/uv.lock`, `requirement.txt`, cập nhật `load_yolo_model()` trong `ai-worker/app/detection/model_loader.py` + `config/ai.yaml` (`yolov10n.onnx` ưu tiên, `yolov10n.pt` fallback) và đóng gói AI image `fa26ai42-ai-onnx:20261211` (`sha256:bbacb3e0d3f66b8919a6e68c7844eb2f8864564e952a395cba0b0543d74c2041`) từ `fa26ai42-task04-policy:20261126` với `ldconfig` CUDA 12.8/cuDNN 9. Kiểm chứng thực tế: `pip install --dry-run --ignore-installed -r requirement.txt` exit `0`; `node tools/validate_contracts.mjs` `PASS`; `ai-worker/tests` **366 passed, 1 skipped** (`test_multi_camera.py`, gồm 6 ca mới trong `test_onnx_model_loader.py`); đối chứng `runtime.build_pipeline` trên `7.735` khung hình 4 video (`xamnhap03`, `xamnhap04`, `ganxemay03`, `ganxemay04`, `cuda:0`) cho độ tương đồng phát hiện/track/cảnh báo khớp hoàn toàn với `.pt` và độ trễ `12.89–16.54 ms/frame` (`p95: 16.50–21.73 ms`); `docker run --gpus all fa26ai42-ai-onnx:20261211` chạy `CUDAExecutionProvider`; CP7 run `fa16d82faf5e4f48b634a7b4951a265a` lên `18082` `verify` `PASS` (`applied=6/18`, `ack_keys=6`, DB `g17e20261130`), log AI ghi nhận `yolov10n.onnx` + `CUDAExecutionProvider` phát sinh sự kiện/hành vi thật ở `13.67–14.93 processed_fps`, và Chrome headless `1366×768` hiển thị `6/6` luồng Live & `/events` không lỗi (`0` consoleErrors/pageErrors). [Biên bản](testing/camera-detection-panel-18082.md)

## Cập nhật 11/12/2026 — Gỡ bỏ UI Kênh cảnh báo (`b30deea8d8f2484dae71be38ea45266f`)

Chỉ cập nhật mã nguồn và test của `frontend/` (giữ nguyên toàn bộ dependency/lockfile `package-lock.json`, backend API, AI worker `fa26ai42-ai-onnx:20261211`, DB `g17e20261130` và lịch sử gửi thông báo trong chi tiết sự kiện `Deliveries.tsx` / `IndividualAlertDetail.tsx`): gỡ `AlertAdminPage.tsx` (+ test), route `/admin/alerts` ở `App.tsx`, tab `Kênh cảnh báo` ở `SettingsLayout.tsx`, mục chọn kênh gửi trong `BehaviorSettings.tsx` (`Mức độ`), từ điển thừa (`messages.ts`, `settingsMessages.ts`) và 4 phương thức API kênh cảnh báo không còn dùng trong `client.ts`; cập nhật `App.test.tsx`, `ConfigAdminPage.test.tsx`, `behaviors.test.tsx`, `dashboard.pw.mjs` và `settings-localization.pw.mjs`. Kiểm chứng thực tế: `validate_contracts.mjs` & `validate_frontend_lock.mjs` `PASS`; `frontend` `tsc --noEmit` & `vite build` đạt (`frontend/.runtime/remove-alert-channel-20261211/index.html` SHA-256 `b236d2e60a76a6500565438ca8c0d7041b09f74750bf96b84eaa74f17a6ef21f`); Vitest **45 files / 438 tests passed** đạt **100%** cả 4 chỉ số (`Statements`, `Branches`, `Functions`, `Lines`); Playwright E2E Chrome đạt `7 passed (19.4s)` (`camera-management`, `dashboard` ca ẩn `/admin/alerts`, 2× `individual-alerts`, `settings-localization`, `stream-wall`, `unified-color-sticky` với `E2E_BEHAVIORS=1`), `storage-and-roi-clip.pw.mjs` `1 passed (11.0s)` trên DB sạch và `camera-detection-panel.pw.mjs` `1 passed (5.2s)` (cụ thể 3 ca legacy cũ trước Individual Events/Unified Colors trong `dashboard.pw.mjs` không còn khớp UI mới, `camera-detection-panel.pw.mjs` gặp race khi chạy chung `E2E_BEHAVIORS=1`). CP7 run `b30deea8d8f2484dae71be38ea45266f` (`rehearse` `dump_sha256=4e3047445c0db48152a5ffe389f6dcd9263028aab17536ed3af5cee0e1b09557`, `deploy` `idle_sha256=04110ab37a3a0d3246477f52c73d48cc06ae98e70ddf7318691f112d1ca70594`, `verify` `PASS` `applied=6/6`, `ack_keys=6`) và Chrome thật `1366×768` trên `http://127.0.0.1:18082` xác nhận Settings chỉ còn 3 tab (`Vùng giám sát`, `Cấu hình`, `Kho lưu video` / `Zones`, `Configuration`, `Video storage`), `Cấu hình hành vi` chỉ còn `Mức độ`, `/admin/alerts` trả `404 Page not found`, `0` request `/alert-channels`, `0` console/page error. [Biên bản](testing/camera-detection-panel-18082.md)
