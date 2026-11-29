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
