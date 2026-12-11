# FA26AI42 — Residential Security & Behavior Surveillance System

**Language / Ngôn ngữ:** [English](#english) | [Tiếng Việt](#tieng-viet)

---

<a id="english"></a>

## English

**FA26AI42** is a residential security monitoring system powered by **YOLOv10 + ByteTrack**, **FastAPI**, **React + TypeScript**, **PostgreSQL 17**, **Redis 8.8**, **Nginx**, and an optional **Windows WebView2 Desktop Client** (`desktop/`).

It detects security rules (`intrusion`, `restricted`, `loitering`) and behavior rules (`long_presence`, `person_near_moto`), tracks canonical object IDs across live frames, records JPEG snapshots and H.264 MP4 evidence clips, dispatches real-time alerts (Dashboard SSE, Telegram, Gmail), and provides full runtime camera rule & overlay configuration without interrupting active tracking sessions.

### 1. Repository Structure

| Path | Role |
| --- | --- |
| `ai-worker/` | YOLOv10 + ByteTrack inference, cross-class suppression, security & behavior engines, live JPEG publisher, MP4 evidence & annotated ROI clip exporter |
| `backend/` | FastAPI REST API, SSE real-time stream, RBAC auth (`admin` / `user`), PostgreSQL Alembic migrations, Redis event consumer, config exporter, alert dispatcher |
| `frontend/` | React 19 + Vite 8 + TypeScript dashboard (`Live`, `/stream` fullscreen wall, `Events`, `Settings`, bilingual `VI`/`EN`) |
| `desktop/` | Windows native desktop wrapper built with `pywebview` (Microsoft Edge WebView2) & `pyinstaller` |
| `config/` | Default YAML/JSON configs (`ai.yaml`, `events.yaml`, `behaviors.yaml`, `postprocess.yaml`, `detection.yaml`, `storage.yaml`, `alerts.yaml`) |
| `infra/` | Docker Compose overrides, Dockerfiles (`backend`, `ai-worker`, `frontend`), Nginx reverse proxy, `initialize_environment.py`, Redis self-healing entrypoint |
| `docs/contracts/` | Versioned JSON schemas, event contracts, and API specs |
| `docs/diagrams/` | Architecture & business logic flow diagrams (HTML/PNG, bilingual VI/EN) |
| `tools/` | Contract & configuration validator (`validate_contracts.mjs`) and ROI calibration utilities |
| `requirement.txt` | Unified `pip install -r requirement.txt` Python dependency manifest (`Python 3.12`) |
| `docs/environment-inventory.txt` | Detailed environment, lockfile, and container image inventory |
| `docs/versions.md` | Verified library, model, and runtime versions |

---

### 2. Prerequisites & External Resources

#### For Docker Deployment (Recommended for Beginners)
- **Docker Engine & Docker Compose v2** (Windows: Docker Desktop with WSL 2 Linux containers; Linux: Docker + Compose plugin)
- **NVIDIA GPU + CUDA 12.8 runtime** ([Docker GPU support](https://docs.docker.com/desktop/features/gpu/) / [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/install-guide.html)) for `ai-worker`
- **Google Chrome** (verified for canvas overlays and H.264 MP4 playback)
- **~30 GB free disk space** recommended before a clean Docker image build (PyTorch + CUDA layers)

#### For Local / Native Development (`pip install -r requirement.txt`)
- **Python `3.12.x`** (`3.12.12` / `3.12.14` verified; on Windows ensure `python --version` is `3.12` rather than Windows Store `3.11`)
- **Node.js `24.x`** and **npm `11.x`** (for `frontend/`)
- **PostgreSQL `17.x`** and **Redis `8.8.x`**
- **FFmpeg** available in system `PATH` (required for browser-playable H.264 clip generation and ROI-annotated MP4 export)
- **Windows only (optional Desktop `.exe`):** Microsoft Edge WebView2 Runtime (pre-installed on Windows 10/11)

#### Required Model & Sample Media
Before starting `ai-worker`:
1. Place your YOLOv10n `.pt` checkpoint (5 detection classes matching `config/ai.yaml`: `person`, `moto`, `car`, `truck`, `bus`) at `models/yolov10n.pt`.
2. *(Recommended for ONNX Runtime GPU/CPU inference)* Export the static FP32 ONNX weights directly from the owner's checkpoint without retraining:
   ```powershell
   python ai-worker/scripts/export_onnx.py
   ```
   This generates `models/yolov10n.onnx` (`640x640`, static shape, `models/yolov10n.pt` untouched). `config/ai.yaml` loads `models/yolov10n.onnx` first and automatically falls back to `models/yolov10n.pt`.
3. Place local MP4 test videos inside `media/samples/` (or configure your mounted media directory) using relative paths such as `samples/demo.mp4`.

---

### 3. Installation & Quick Start

#### Method A — Docker Compose (Recommended)

1. **Clone the repository and create `.env`:**
   ```powershell
   # Default: auto-generate random DATABASE_PASSWORD, JWT_SECRET, BOOTSTRAP_ADMIN_PASSWORD, and WEB_PORT=8080:
   python infra/initialize_environment.py

   # Optional for local committee/evaluation demo (choose an easy-to-type password >= 8 chars without committing it to Git):
   python infra/initialize_environment.py --admin-password "<your-demo-password-min-8-chars>"
   ```
   *(Or run `Copy-Item .env.example .env` / `cp .env.example .env` and fill `DATABASE_PASSWORD`, `JWT_SECRET` (at least 32 characters), and `BOOTSTRAP_ADMIN_PASSWORD` manually.)*

2. **Enable behavior detection & UI tabs in `.env`** (add or verify these variables):
   ```dotenv
   VITE_ENABLE_BEHAVIORS=1
   ENABLE_BEHAVIOR_TRACKING=1
   ENABLE_BEHAVIOR_OUTPUT=1
   WEB_PORT=8080
   ```
   *(Optional: fill `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `GMAIL_SMTP_USER`, `GMAIL_SMTP_APP_PASSWORD`, `GMAIL_SMTP_RECIPIENT`, and `DASHBOARD_PUBLIC_BASE_URL` for external notifications.)*

3. **Build and launch all services:**
   ```powershell
   docker compose --env-file .env build
   docker compose --env-file .env up -d --wait
   docker compose --env-file .env ps
   ```
   The `migrate` container automatically runs `alembic -c alembic.ini upgrade head` and `python scripts/bootstrap_admin.py` to create the initial `admin` account.

4. **Open the web dashboard:**
   Navigate to `http://127.0.0.1:8080` (or your configured `WEB_PORT`) and log in with `BOOTSTRAP_ADMIN_USERNAME` and `BOOTSTRAP_ADMIN_PASSWORD` from `.env`.

---

#### Method B — Native Python Setup (`pip install -r requirement.txt`) + Frontend + Desktop

1. **Install all Python packages with a single command (Python `3.12` required):**
   ```powershell
   # Create & activate Python 3.12 virtual environment (Windows PowerShell)
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1

   # Upgrade pip and install all pinned Backend + AI Worker + Desktop + pytest dependencies
   pip install --upgrade pip
   pip install -r requirement.txt
   ```
   *(On Linux/WSL, activate via `source .venv/bin/activate`. `requirement.txt` automatically includes `--extra-index-url https://download.pytorch.org/whl/cu128` for PyTorch CUDA `2.7.1+cu128` and skips Windows-only `pywebview`/`pyinstaller` markers on non-Windows platforms. For isolated per-service environments, use `uv sync --frozen` inside `backend/`, `ai-worker/`, and `desktop/`.)*

2. **Install & build Frontend (`Node.js 24`):**
   ```powershell
   Set-Location frontend
   npm ci
   $env:VITE_API_BASE_URL="/api/v1"; $env:VITE_ENABLE_BEHAVIORS="1"; $env:VITE_LIVE_FRAME_POLL_MS="50"
   npm run build
   # Or run development server (proxies /api to 127.0.0.1:8000):
   # npm run dev
   ```

3. **Run database migrations, bootstrap admin, and start services:**
   Ensure PostgreSQL 17 and Redis 8.8 are running and `.env` (or terminal environment variables) sets `DATABASE_HOST`, `DATABASE_PORT`, `DATABASE_NAME`, `DATABASE_USER`, `DATABASE_PASSWORD`, `REDIS_HOST`, `REDIS_PORT`, `JWT_SECRET`, and `BOOTSTRAP_ADMIN_PASSWORD`.
   ```powershell
   # Terminal 1 — Migrate DB, create admin, start FastAPI backend
   Set-Location backend
   alembic -c alembic.ini upgrade head
   python scripts/bootstrap_admin.py
   uvicorn fa26ai42_backend.asgi:app --host 127.0.0.1 --port 8000

   # Terminal 2 — Config exporter (publishes DB camera/ROI state to Redis every 5s)
   Set-Location backend
   python scripts/export_worker_config.py

   # Terminal 3 — Redis event & behavior consumer
   Set-Location backend
   python scripts/run_event_consumer.py

   # Terminal 4 — Alert dispatcher (Dashboard / Telegram / Gmail)
   Set-Location backend
   python scripts/run_alert_worker.py

   # Terminal 5 — AI inference & tracking worker
   Set-Location ai-worker
   python -m app.runtime
   ```

4. **Windows Desktop Client `.exe` (Optional):**
   Build a standalone Windows WebView2 executable that connects directly to your running server without browser tabs/URL bars:
   ```powershell
   Set-Location desktop
   # Using desktop/.venv (uv) or build_exe.ps1:
   uv sync --locked --group dev
   powershell -NoProfile -ExecutionPolicy Bypass -File .\build_exe.ps1

   # Launch desktop app:
   .\dist\FA26AI42-Desktop.exe
   # Or change server address:
   .\dist\FA26AI42-Desktop.exe --server http://127.0.0.1:8080
   ```

---

### 4. User Guide (Beginner Walkthrough)

#### Accounts & Permissions (RBAC)
Backend strictly enforces permissions on every endpoint:
- **`user` (Guard / Operator):** View Live monitoring & Stream Wall, inspect alerts/behaviors/snapshots/clips, update alert handling (`Acknowledged`, `Resolved`, `False alarm`, `Dismissed`), and customize local browser overlay preferences (`Display` tab).
- **`admin` (Administrator):** Full `user` access plus Camera CRUD, Monitoring Zones (ROIs), Camera detection rules & schedules, Alert channels, Video Storage cleanup & `Delete All`, and system configuration.

#### Step-by-Step Workflow
1. **Log in & Switch Language:** Sign in at `/login`. Use the **`VI | EN`** switcher at the top-right corner at any time; unsaved modal drafts stay preserved.
2. **Add a Camera (`Live` -> `+ Camera`):**
   - Select **RTSP/RTSPS** (use `secret_ref` via `infra/.env.ai-worker`, never embed raw passwords in RTSP URLs) or **Video file (MP4)** (enter a relative path inside the mounted media directory such as `samples/video.mp4`, pick from the server dropdown, or paste a Windows path under `/media/...` to auto-match).
   - Recommended: keep **Enable camera** unchecked until you draw ROIs or configure rules.
3. **Draw Monitoring Zones (`Settings` -> `Monitoring zones`):**
   - Select the camera, choose a rule type (`Intrusion`, `Restricted`, or `Loitering`), configure target object groups (`People`, `Two-wheelers`, `Four-wheelers`) or dwell threshold, click polygon points directly on the live/sample canvas (`>= 3` vertices), and **Save**.
4. **Live Monitoring (`Live`) & Fullscreen Wall (`Stream`):**
   - Switch between **`Full`**, **`1 camera`**, **`4 cameras`**, and **`8 cameras`** layouts (max `8` concurrent active AI camera streams; extra cameras queue).
   - Click **`Stream`** to open the edge-to-edge monitoring wall (`/stream`) in a dedicated window (`8` slots with `X` on empty slots, custom `4`-slot selector, or `1`-slot mode with Prev/Next navigation; click any camera tile to jump to its Events).
5. **Configure Rules & Overlay per Camera (`1 camera` -> `Camera config`):**
   - **Detection rules tab:** Independently toggle all 5 rules (`Intrusion`, `Restricted area`, `Loitering in ROI`, `Long presence`, `Person near motorbike`), edit the camera-wide threshold (`Threshold (s)`) for `Long presence`, and click **Configure scope** on ROI rules to select **Full frame** or **Drawn ROIs**.
   - **Person near motorbike:** Adjust **Approach wait time before alert (s)** (default `5s`), check **Always on (24/7)**, or configure day/time schedules (supports overnight windows like `22:00`–`05:00`).
   - Click **Save camera config** (`Saved · rev N` -> `AI applied` when AI Worker ACKs via Redis without interrupting tracking of unchanged cameras).
   - **Display tab:** Independently toggle bounding boxes, object/ID labels, and label CSS font size (`Auto` or `>= 10 px`) locally in your browser.
   - **Track highlight colors:** **Green** = Normal, **Yellow** = Warning (`Loitering`, `Person near motorbike`, `Long presence`), **Red** = Violation (`Intrusion`, `Restricted`), latched per track within the active session.
6. **Review & Handle Events (`Events`):**
   - Filter by camera, event type, or status chips (`Unhandled`, `High+`, `Today`, `Handled`); use `J`/`K` (navigate), `Enter` (open), `A` (resolve), `F` (false alarm).
   - Inspect **Overview** snapshot, **Evidence clip** (with interactive SVG ROI overlay toggle and **Download video with ROI overlay**), and **History**.
   - **Video Storage & Cleanup (`Settings` -> `Video storage`, admin only):** Check disk usage, run orphan preview/cleanup, toggle visibility of the **Delete All** button, and reset history/evidence with admin password confirmation.
7. **Alert Notifications (`Settings` -> `Alert channels`, admin only):** Manage Dashboard notifications (active by default) or enable Telegram/Gmail channels backed by `.env` credentials.

---

### 5. Running Verification & Tests

```powershell
# 1. Validate JSON schemas, configs, and secret placeholders
node tools/validate_contracts.mjs

# 2. Frontend typecheck & unit tests (100% coverage threshold)
cd frontend
npm run typecheck
npm run test:coverage -- --maxWorkers=2

# 3. Backend unit tests (integration tests require PostgreSQL & Redis env vars)
cd ..\backend
pytest tests/unit -q

# 4. AI Worker tests (with Ultralytics config dir writable; 1 opt-in model smoke skipped by default)
cd ..\ai-worker
pytest tests -q

# 5. Desktop client tests
cd ..\desktop
pytest
```

---

### 6. Troubleshooting

- **`No matching distribution found for torch==2.7.1+cu128`:** Make sure `--extra-index-url https://download.pytorch.org/whl/cu128` stays at the top of `requirement.txt` when calling `pip install -r requirement.txt`.
- **Wrong Python version on Windows:** Microsoft Store aliases may point `python` to `3.11`. Verify `python --version` reports `Python 3.12.x`.
- **MP4 camera stops at end of video:** File sources play once to EOF and idle. Disable the camera, wait `>= 6s` (one config-exporter cycle), then re-enable to replay.
- **Clip or ROI export fails in local mode:** Verify `ffmpeg` is installed and accessible on `PATH`.
- **Camera stuck "waiting for capacity":** AI Worker caps active concurrent cameras at `8` by default. Disable unused cameras to free slots.

---
---

<a id="tieng-viet"></a>

## Tiếng Việt

**FA26AI42** là hệ thống giám sát an ninh và phát hiện hành vi khu dân cư sử dụng **YOLOv10 + ByteTrack**, **FastAPI**, **React + TypeScript**, **PostgreSQL 17**, **Redis 8.8**, **Nginx** và tùy chọn **Desktop Client trên Windows** (`desktop/` dùng Microsoft Edge WebView2).

Hệ thống phát hiện nhóm luật an ninh (`Xâm nhập`, `Vi phạm vùng cấm`, `Lảng vảng`) và nhóm hành vi (`Hiện diện lâu`, `Người ở gần xe máy`), theo dõi ID đối tượng xuyên khung hình, xuất ảnh/clip MP4 H.264 bằng chứng, gửi cảnh báo thời gian thực (Dashboard SSE, Telegram, Gmail) và cho phép cấu hình từng camera mà không ngắt phiên theo dõi.

### 1. Cấu trúc thư mục chính

| Thư mục / File | Vai trò |
| --- | --- |
| `ai-worker/` | Suy luận YOLOv10 + ByteTrack, khử trùng chéo class, engine luật an ninh & hành vi, phát khung hình Live JPEG, xuất clip MP4 & video có khung ROI |
| `backend/` | FastAPI REST API, luồng SSE real-time, xác thực phân quyền (`admin` / `user`), migration Alembic PostgreSQL, consumer Redis, exporter cấu hình, worker gửi cảnh báo |
| `frontend/` | Giao diện React 19 + Vite 8 + TypeScript (`Giám sát trực tiếp`, màn hình toàn khung `/stream`, `Sự kiện`, `Cài đặt`, song ngữ `VI`/`EN`) |
| `desktop/` | Ứng dụng Windows đóng gói `.exe` bằng `pywebview` (Edge WebView2) & `pyinstaller` |
| `config/` | File cấu hình mặc định (`ai.yaml`, `events.yaml`, `behaviors.yaml`, `postprocess.yaml`, `detection.yaml`, `storage.yaml`, `alerts.yaml`) |
| `infra/` | Docker Compose, Dockerfile (`backend`, `ai-worker`, `frontend`), Nginx, script khởi tạo `.env` (`initialize_environment.py`), Redis self-healing |
| `docs/contracts/` | Hợp đồng API và JSON Schema theo phiên bản |
| `docs/diagrams/` | Sơ đồ kiến trúc pipeline AI & luồng xử lý nghiệp vụ (HTML/PNG, VI/EN) |
| `tools/` | Công cụ kiểm tra hợp đồng & schema (`validate_contracts.mjs`) và hỗ trợ vẽ vùng ROI (`calibration/`) |
| `requirement.txt` | File cài đặt thư viện Python gộp chuẩn `pip install -r requirement.txt` (`Python 3.12`) |
| `docs/environment-inventory.txt` | Inventory chi tiết toàn bộ môi trường, lockfile và digest Docker image |
| `docs/versions.md` | Lịch sử các phiên bản thư viện, model và runtime đã kiểm chứng |

---

### 2. Yêu cầu hệ thống & Tài nguyên cần chuẩn bị

#### Khi chạy bằng Docker (Khuyên dùng cho người mới)
- **Docker Engine & Docker Compose v2** (Windows dùng Docker Desktop chế độ WSL 2 Linux containers; Linux dùng Docker + Compose plugin)
- **GPU NVIDIA + CUDA 12.8** ([Docker Desktop GPU](https://docs.docker.com/desktop/features/gpu/) hoặc [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/install-guide.html)) cho `ai-worker`
- **Trình duyệt Google Chrome** (đã kiểm chứng với canvas overlay và phát/tua video H.264 MP4)
- **Khuyến nghị trống ít nhất ~30 GB ổ đĩa** trước khi build sạch các image PyTorch/CUDA

#### Khi cài trực tiếp trên máy (`pip install -r requirement.txt`)
- **Python `3.12.x`** (đã kiểm chứng trên `3.12.12` / `3.12.14`; trên Windows cần chắc chắn `python --version` là `3.12`, tránh chạy nhầm bản `3.11` từ Windows Store)
- **Node.js `24.x`** và **npm `11.x`** (cho `frontend/`)
- **PostgreSQL `17.x`** và **Redis `8.8.x`**
- **FFmpeg** có trong `PATH` hệ thống (dùng để nén clip MP4 và xuất video có khung ROI)
- **Chỉ Windows (nếu dùng app `.exe`):** Microsoft Edge WebView2 Runtime (có sẵn trên Windows 10/11)

#### Model AI & Video nguồn
Trước khi khởi chạy AI worker:
1. Đặt file trọng số YOLOv10n (`.pt` hỗ trợ 5 lớp nhận diện khớp với ánh xạ trong `config/ai.yaml`: `person`, `moto`, `car`, `truck`, `bus`) tại `models/yolov10n.pt`.
2. *(Khuyên dùng để suy luận bằng ONNX Runtime GPU/CPU)* Xuất tĩnh bản FP32 ONNX trực tiếp từ `.pt` gốc (không train lại):
   ```powershell
   python ai-worker/scripts/export_onnx.py
   ```
   Lệnh tạo `models/yolov10n.onnx` (`640x640`, giữ nguyên `models/yolov10n.pt`). `config/ai.yaml` ưu tiên nạp `models/yolov10n.onnx` trước và tự động fallback về `models/yolov10n.pt`.
3. Đặt video MP4 mẫu trong `media/samples/` (hoặc thư mục media được mount), khi thêm trên UI chỉ dùng đường dẫn tương đối như `samples/demo.mp4`.

---

### 3. Cài đặt & Khởi chạy

#### Cách 1 — Dùng Docker Compose (Khuyên dùng cho người mới)

1. **Tạo file `.env` từ mẫu:**
   ```powershell
   # Cách mặc định: tự sinh ngẫu nhiên mọi bí mật vào .env
   python infra/initialize_environment.py

   # Dành cho máy demo / chấm bài local (tự chọn mật khẩu admin tối thiểu 8 ký tự, không đưa vào Git):
   python infra/initialize_environment.py --admin-password "<mat-khau-demo-toi-thieu-8-ky-tu>"
   ```
   *(Hoặc copy thủ công `Copy-Item .env.example .env` rồi tự điền `DATABASE_PASSWORD`, `JWT_SECRET` dài tối thiểu 32 ký tự và `BOOTSTRAP_ADMIN_PASSWORD`.)*

2. **Bật tính năng Hành vi & Cấu hình trong `.env`:**
   ```dotenv
   VITE_ENABLE_BEHAVIORS=1
   ENABLE_BEHAVIOR_TRACKING=1
   ENABLE_BEHAVIOR_OUTPUT=1
   WEB_PORT=8080
   ```
   *(Tùy chọn: điền thêm `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `GMAIL_SMTP_USER`, `GMAIL_SMTP_APP_PASSWORD`, `GMAIL_SMTP_RECIPIENT`, `DASHBOARD_PUBLIC_BASE_URL` nếu muốn gửi cảnh báo ra ngoài.)*

3. **Build và khởi động toàn bộ hệ thống:**
   ```powershell
   docker compose --env-file .env build
   docker compose --env-file .env up -d --wait
   docker compose --env-file .env ps
   ```
   Dịch vụ `migrate` sẽ tự động chạy `alembic -c alembic.ini upgrade head` và `python scripts/bootstrap_admin.py` để tạo tài khoản `admin` ban đầu.

4. **Truy cập giao diện:**
   Mở Chrome tại `http://127.0.0.1:8080` (hoặc cổng `WEB_PORT` bạn đặt) và đăng nhập bằng `BOOTSTRAP_ADMIN_USERNAME` / `BOOTSTRAP_ADMIN_PASSWORD` trong `.env`.

---

#### Cách 2 — Cài thư viện trực tiếp trên máy (`pip install -r requirement.txt`)

1. **Cài toàn bộ thư viện Python chỉ bằng 1 lệnh (yêu cầu Python `3.12`):**
   ```powershell
   # Tạo & kích hoạt môi trường ảo Python 3.12 (Windows PowerShell)
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1

   # Cập nhật pip và cài toàn bộ thư viện Backend + AI Worker + Desktop + pytest
   pip install --upgrade pip
   pip install -r requirement.txt
   ```
   *(Trên Linux/WSL dùng `source .venv/bin/activate`. File `requirement.txt` đã gắn sẵn `--extra-index-url https://download.pytorch.org/whl/cu128` cho `torch==2.7.1+cu128` / `torchvision==0.22.1+cu128` và tự bỏ qua gói Windows `pywebview`/`pyinstaller` nếu bạn chạy trên Linux. Nếu cần cô lập đúng lockfile từng dịch vụ, dùng `uv sync --frozen` trong từng thư mục `backend/`, `ai-worker/`, `desktop/`.)*

2. **Cài & build Frontend (`Node.js 24`):**
   ```powershell
   Set-Location frontend
   npm ci
   $env:VITE_API_BASE_URL="/api/v1"; $env:VITE_ENABLE_BEHAVIORS="1"; $env:VITE_LIVE_FRAME_POLL_MS="50"
   npm run build
   # Hoặc chạy dev server (tự proxy /api về 127.0.0.1:8000):
   # npm run dev
   ```

3. **Chạy migration DB & khởi động từng service Backend / AI Worker:**
   Đảm bảo PostgreSQL 17 và Redis 8.8 đang chạy, đồng thời cấu hình biến môi trường (`DATABASE_HOST`, `DATABASE_PORT`, `DATABASE_NAME`, `DATABASE_USER`, `DATABASE_PASSWORD`, `REDIS_HOST`, `REDIS_PORT`, `JWT_SECRET`, `BOOTSTRAP_ADMIN_PASSWORD`):
   ```powershell
   # Terminal 1 — Migration DB, tạo admin & chạy FastAPI Backend
   Set-Location backend
   alembic -c alembic.ini upgrade head
   python scripts/bootstrap_admin.py
   uvicorn fa26ai42_backend.asgi:app --host 127.0.0.1 --port 8000

   # Terminal 2 — Đồng bộ cấu hình camera/ROI từ DB sang Redis mỗi 5 giây
   Set-Location backend
   python scripts/export_worker_config.py

   # Terminal 3 — Consumer nhận sự kiện & hành vi từ Redis
   Set-Location backend
   python scripts/run_event_consumer.py

   # Terminal 4 — Worker gửi thông báo Dashboard / Telegram / Gmail
   Set-Location backend
   python scripts/run_alert_worker.py

   # Terminal 5 — AI Worker nhận diện & tracking
   Set-Location ai-worker
   python -m app.runtime
   ```

4. **Đóng gói Desktop Client `.exe` trên Windows (Tùy chọn):**
   Mở giao diện giám sát dưới dạng phần mềm Windows độc lập (không lộ thanh URL/trình duyệt):
   ```powershell
   Set-Location desktop
   uv sync --locked --group dev
   powershell -NoProfile -ExecutionPolicy Bypass -File .\build_exe.ps1

   # Chạy ứng dụng:
   .\dist\FA26AI42-Desktop.exe
   # Hoặc mở lại màn hình cấu hình IP máy chủ:
   .\dist\FA26AI42-Desktop.exe --setup
   ```

---

### 4. Hướng dẫn sử dụng cho người mới

#### Phân quyền tài khoản (RBAC)
Backend kiểm tra quyền trên mọi API:
- **Bảo vệ (`user`):** Xem Giám sát trực tiếp & Stream Wall, xem Sự kiện/Hành vi/Ảnh/Clip, xử lý cảnh báo (`Đã xác nhận`, `Đã xử lý`, `Báo nhầm`, `Bỏ qua`), và chỉnh tùy chọn hiển thị cục bộ trên trình duyệt.
- **Quản trị viên (`admin`):** Toàn bộ quyền của `user` cộng thêm Quản lý camera, Vẽ vùng giám sát (ROI), Cấu hình luật/ngưỡng/khung giờ, Kênh cảnh báo, Kho lưu video & `Delete All`.

#### Quy trình thao tác từng bước
1. **Đăng nhập & Đổi ngôn ngữ:** Đăng nhập tại `/login`. Có thể bấm nút **`VI | EN`** ở góc trên bên phải bất kỳ lúc nào (giữ nguyên dữ liệu nháp đang mở).
2. **Thêm Camera (`Giám sát trực tiếp` -> `+ Camera`):**
   - Chọn **RTSP/RTSPS** (khai báo thông tin đăng nhập qua `secret_ref` trong `infra/.env.ai-worker`, không nhập mật khẩu trực tiếp vào URL RTSP) hoặc **File video (MP4)** (nhập đường dẫn tương đối như `samples/video.mp4`, chọn nhanh từ danh sách có sẵn hoặc dán đường dẫn dưới `/media/...` để hệ thống tự khớp).
   - Khuyến nghị tạo camera ở trạng thái tắt trước để vẽ ROI rồi mới bật.
3. **Vẽ vùng giám sát (`Cài đặt` -> `Vùng giám sát`):**
   - Chọn camera, chọn loại luật (`Xâm nhập`, `Vi phạm vùng cấm`, `Lảng vảng`), chọn nhóm đối tượng theo dõi/cấm hoặc thời gian đứng yên, click tạo đa giác (`>= 3` đỉnh) trên khung hình và bấm **Lưu**.
4. **Giám sát trực tiếp & Stream Wall (`Stream`):**
   - Chuyển nhanh chế độ **`Toàn bộ` / `1` / `4` / `8` camera** (hệ thống xử lý AI tối đa `8` camera bật cùng lúc; camera vượt suất sẽ ở trạng thái chờ).
   - Bấm nút **`Stream`** để mở màn hình giám sát tràn viền (`/stream`) trong cửa sổ mới: hỗ trợ `8` màn hình (ô trống hiện dấu `X`), chọn nhanh `4` màn tùy ý, hoặc `1` màn có nút chuyển `Trước / Sau`. Click vào từng ô camera để đi thẳng tới lịch sử cảnh báo của camera đó.
5. **Cấu hình phát hiện & hiển thị theo camera (`1 camera` -> nút Cấu hình):**
   - **Tab Luật phát hiện:** Bật/tắt độc lập 5 luật (`Xâm nhập`, `Vi phạm vùng cấm`, `Lảng vảng trong ROI`, `Hiện diện lâu`, `Người ở gần xe máy`); chỉnh trực tiếp ngưỡng giây cho `Hiện diện lâu`; bấm **Thiết lập phạm vi** để chọn **Toàn khung hình** hoặc **ROI đã vẽ**.
   - **Luật Người ở gần xe máy:** Tùy chỉnh **Thời gian tiếp cận trước khi bắt (giây)** (mặc định `5s`), tick **Bật suốt (24/7)** hoặc thiết lập lịch khung giờ (hỗ trợ khung qua đêm `22:00`–`05:00`).
   - Bấm **Lưu cấu hình camera** và theo dõi nhãn trạng thái ở đầu popup (`Đã lưu · rev N` -> `AI đã áp dụng` khi AI Worker xác nhận qua Redis).
   - **Tab Hiển thị:** Bật/tắt bounding box, nhãn đối tượng/ID và cỡ chữ (`Tự động` hoặc cố định `>= 10 CSS px`) cục bộ theo từng trình duyệt/camera với khung xem trước.
   - **Quy ước màu khung đối tượng:** **Xanh lá** = Bình thường, **Vàng** = Cảnh báo (`Lảng vảng`, `Người ở gần xe`, `Hiện diện lâu`), **Đỏ** = Vi phạm (`Xâm nhập`, `Vùng cấm`) — giữ sticky highlight suốt phiên của track cho tới khi kết thúc phiên.
6. **Xử lý sự kiện & Kho lưu video (`Sự kiện`):**
   - Lọc theo camera, loại sự kiện hoặc chip (`Chưa xử lý`, `Cao trở lên`, `Hôm nay`, `Đã xử lý`); hỗ trợ phím tắt (`J`/`K` chọn dòng, `Enter` mở chi tiết, `A` xử lý, `F` báo nhầm).
   - Xem ảnh toàn khung, **Clip bằng chứng** (có nút bật/tắt khung ROI và **Tải video có khung ROI**) và lịch sử xử lý.
   - **Kho lưu video (`Cài đặt` -> `Kho lưu video`, chỉ admin):** Xem dung lượng, dọn file mồ côi, bật/tắt công tắc **Delete All** và xóa sạch dữ liệu/video test (có xác nhận lại mật khẩu admin).
7. **Kênh cảnh báo (`Cài đặt` -> `Kênh cảnh báo`, chỉ admin):** Dùng thông báo Dashboard SSE mặc định hoặc kích hoạt Telegram/Gmail từ thông tin cấu hình trong `.env`.

---

### 5. Chạy kiểm thử mã nguồn

```powershell
# 1. Kiểm tra hợp đồng JSON Schema, YAML và mẫu .env
node tools/validate_contracts.mjs

# 2. Typecheck & test Frontend (yêu cầu 100% coverage)
cd frontend
npm run typecheck
npm run test:coverage -- --maxWorkers=2

# 3. Unit test Backend (integration test cần PostgreSQL & Redis test)
cd ..\backend
pytest tests/unit -q

# 4. Test AI Worker (1 smoke test model nhiều cam mặc định bỏ qua trừ khi opt-in)
cd ..\ai-worker
pytest tests -q

# 5. Test Desktop Client
cd ..\desktop
pytest
```

---

### 6. Xử lý sự cố thường gặp

- **Lỗi `No matching distribution found for torch==2.7.1+cu128`:** Cần giữ nguyên dòng `--extra-index-url https://download.pytorch.org/whl/cu128` ở đầu `requirement.txt` khi chạy `pip install -r requirement.txt`.
- **Lỗi sai phiên bản Python trên Windows:** Lệnh `python` mặc định từ Windows Store có thể trỏ vào `3.11`; hãy kiểm tra `python --version` đạt `3.12.x` trước khi tạo `.venv`.
- **Video MP4 phát hết vòng không tự lặp:** Nguồn file MP4 chạy một lượt tới cuối file rồi chờ; hãy tắt camera, chờ qua 1 chu kỳ đồng bộ (`>= 6s`), rồi bật lại.
- **Không xuất được clip / video khung ROI khi chạy native:** Đảm bảo `ffmpeg` đã cài và nằm trong `PATH`.
- **Camera báo đang chờ suất xử lý:** AI Worker giới hạn tối đa `8` camera bật cùng lúc theo cấu hình mặc định; hãy tắt bớt camera không dùng.

---

### Related Documentation / Tài liệu liên quan
- [API & Schema Contracts](docs/contracts/README.md)
- [AI & Business Logic Diagrams](docs/diagrams/index.html) | [AI & Business Logic Report (VI)](docs/reports/luong-ai-va-logic-nghiep-vu-20261211.md)
- [Infrastructure & Compose Guide](infra/README.md) | [Configuration Reference](config/README.md)
- [Environment Inventory](docs/environment-inventory.txt) | [Verified Versions History](docs/versions.md)
