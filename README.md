# FA26AI42 — Source bàn giao

Hệ thống giám sát an ninh khu dân cư: React, FastAPI, PostgreSQL, Redis và YOLOv10/ByteTrack. Bản hiện hành quản lý từng event/occurrence độc lập; DB f16, Dashboard API 3, cấu hình sự kiện 3.

- [Hướng dẫn sử dụng](docs/handover/USER_GUIDE.md)
- [Triển khai trên máy khác](docs/handover/DEPLOYMENT_GUIDE.md)
- [Thông tin bàn giao và giới hạn](docs/handover/RELEASE_STATUS.md)
- [Inventory môi trường](requirement.txt)

Repository chứa source, lockfiles, cấu hình mẫu và công cụ. Mật khẩu thực, backup DB, ảnh/clip giám sát, weights và video không được đưa vào Git. Gói bàn giao cục bộ có model và tám video đã được chủ dự án cung cấp; cần mang các tài nguyên này riêng khi triển khai máy mới. Image Docker offline chưa xuất hoàn chỉnh do giới hạn dung lượng; không dùng các phần archive chưa có manifest thành công.

## Dựng source bằng Docker có Internet

Từ thư mục repository, cung cấp `models/yolov10n.pt` của chủ dự án trước khi chạy AI. Không tự tải hoặc thay weights khác. Tạo `.env` từ `.env.example`, nhập bí mật mới và đặt `VITE_ENABLE_BEHAVIORS=1`, `ENABLE_BEHAVIOR_TRACKING=1`, `ENABLE_BEHAVIOR_OUTPUT=1`.

```powershell
Copy-Item '.env.example' '.env'
# Điền DATABASE_PASSWORD, JWT_SECRET (ít nhất 32 ký tự), BOOTSTRAP_ADMIN_PASSWORD.
# Dùng project/cổng riêng; không chạy lệnh này vào project 18082 đang vận hành.
docker compose --env-file .env -p fa26ai42-new build
docker compose --env-file .env -p fa26ai42-new up -d --wait
```

Sau cài mới, DB chưa có camera/ROI. Thêm nguồn video tương đối trong thư mục media được mount, rồi vẽ ROI trên giao diện. Yêu cầu GPU NVIDIA/WSL và các bước cụ thể nằm trong hướng dẫn triển khai. Dựng từ Internet trên máy vật lý khác chưa được nghiệm thu; kiểm thử cài mới đã dùng project/volume riêng trên máy dự án.

## Kiểm tra source

```powershell
node .\tools\validate_contracts.mjs
# Sau khi cài dependencies đúng lockfile:
Set-Location frontend
npm test
npm run build
```

383 ca frontend đạt với coverage 100% bốn chỉ số ở lượt cuối; 325 backend và 283 AI đạt (một AI smoke opt-in bỏ qua). Đây là kiểm chức năng, không phải số đo accuracy trên tập có nhãn.

<details><summary>Hồ sơ phát triển cũ — không dùng thay hướng dẫn hiện hành</summary>

# FA26AI42

Monorepo cho hệ thống giám sát an ninh thông minh khu dân cư.

Model YOLOv10 mới có **2 CoordAttn** đã chạy trên AI worker18082, nghiệm thu28/11/2026. Đã thử7 video/840 frame,5 clip phát/tua và5 camera Live; giữ image, backend/UI và cấu hình. [Kết quả và lệnh kiểm tra model](docs/testing/coordattn-model-20261128.md).

## Khu vực chính

- `ai-worker`: xử lý video, AI, tracking, ROI và phát hiện sự kiện.
- `backend`: FastAPI, PostgreSQL, Redis, xác thực và cảnh báo.
- `frontend`: dashboard React.
- `config`: cấu hình AI và sự kiện không chứa bí mật.
- `infra`: Docker Compose, Dockerfiles và Nginx.
- `tests`: kiểm thử xuyên module và end-to-end.
- `docs/contracts`: hợp đồng versioned; chỉ thay đổi sau khi chủ dự án duyệt.
- `docs-ai`: ghi chú làm việc nội bộ, chỉ lưu trên máy và không phát hành trong repository public.
- `check2delete`: khu vực cách ly; chỉ chủ dự án được xóa file.

Đọc `AGENTS.md` trước khi làm việc. `docs-ai/tong-quan.md` chỉ dành cho bản làm việc nội bộ; bản public sử dụng tài liệu trong `docs/handover`.

## Trạng thái panel Live/Sự kiện mới

Tính năng **Xóa nhóm đã xử lý** đã xong D1–D5 và triển khai trên **18082** ngày27/11/2026. Admin vào Sự kiện → Đã xử lý → chọn nhóm → Xóa nhóm; có xác nhận, giữ event/audit/media. Backup mới5372 sự kiện đã restore kiểm chứng; tám service healthy/năm video/ảnh-clip/Chrome mở-hủy xác nhận đạt. [Cách thử và lệnh kiểm tra D5](docs/testing/group-delete-d5-20261127.md). D4 source/bundle giữ bằng chứng236 backend/303 FE đều100%,20 Chrome/no retry; preview15187 vẫn D3. Không xóa thử nhóm thật để nghiệm thu.

Form Cấu hình trên 18082 hiện hiển thị số hiệu lực cụ thể và Bật/Tắt, chỉ lưu mục sửa; bản cập nhật này đã đạt 272 FE tests/100% coverage và 19 Chrome. [Kiểm tra form và kết quả](docs/testing/config-values-20261126.md).

Task 1–6 đã triển khai lên bản năm video **18082** ngày 26/11/2026 sau phê duyệt, backup DB mới/restore kiểm chứng và giữ nguyên volume media. Xem [kết quả, kiểm tra và lệnh dừng/mở lại](docs/testing/alerts-18082-deployed.md). Luôn dùng thêm **infra/alerts-release.yaml** khi chạy Compose project này; bản thao tác test 15186 vẫn riêng. Không dùng npm build mặc định ghi đè bundle đang mount hoặc ghép một dịch vụ cũ vào schema/API mới.

## Kiểm tra hợp đồng Task 01

Nếu PowerShell đang ở thư mục gốc `traffic-violation-detector`:

```powershell
& 'C:\Users\LECOO\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\bin\node.exe' '.\reuse_project\tools\validate_contracts.mjs'
```

Nếu PowerShell đang ở thư mục `reuse_project`:

```powershell
& 'C:\Users\LECOO\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\bin\node.exe' '.\tools\validate_contracts.mjs'
```

Không thêm `reuse_project\` lần nữa khi prompt hiện tại đã kết thúc bằng `\reuse_project>`.

## Chạy Docker và nghiệm thu Task 7

Hướng dẫn lần đầu nằm trong [infra/README.md](infra/README.md). Deployment nghiệm thu hiện tại mở tại `http://127.0.0.1:18081`, với thông tin admin trong `infra/.runtime/task76.env`.

Khi đang ở reuse_project, chạy `./tools/validate_task_07.ps1` để kiểm tra project test đã dựng. Script dùng dữ liệu test, giữ lịch sử và lưu artifact riêng từng lần. Kết quả, lệnh Task 6 và giới hạn được ghi trong [báo cáo nghiệm thu](docs/testing/task-07-6-acceptance.md).

## Kiểm tra Task 02

Script Task 02 tự xác định đường dẫn từ vị trí của chính nó, sau đó kiểm tra hợp đồng, manifest, compile và bộ regression Task 02 hiện có.

Nếu PowerShell đang ở thư mục `reuse_project`:

```powershell
& '.\tools\validate_task_02.ps1'
```

Nếu PowerShell đang ở thư mục gốc `traffic-violation-detector`:

```powershell
& '.\reuse_project\tools\validate_task_02.ps1'
```

## Kiểm tra Task 03 và Task 04

Các script tự xác định đường dẫn, khóa môi trường và chạy cả regression của task trước.

Nếu PowerShell đang ở `reuse_project`:

```powershell
& '.\tools\validate_task_03.ps1'
& '.\tools\validate_task_04.ps1'
```

Nếu PowerShell đang ở thư mục gốc `traffic-violation-detector`:

```powershell
& '.\reuse_project\tools\validate_task_03.ps1'
& '.\reuse_project\tools\validate_task_04.ps1'
```

</details>
