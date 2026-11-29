# Kiểm thử bước 5 — Tích hợp theo dõi hành vi

## Phạm vi

Bản thử dùng PostgreSQL và Redis cục bộ, schema PostgreSQL riêng theo từng lần chạy và thư mục media thử nghiệm. Preview Chrome dùng camera, tài khoản và clip mẫu. Bản chính ở cổng 18082 tiếp tục phục vụ.

| Hạng mục | Kết quả |
| --- | --- |
| Worker | 260 ca đạt. Kiểm thử bản tin bắt đầu, cập nhật và kết thúc, ảnh toàn khung, giới hạn clip và gắn JPEG đúng phiên và số khung. |
| Backend | 238 ca đạt. Redis thật gửi trùng và gửi bản tin lỗi. Chỉ một lượt và một bản ghi gửi Dashboard được tạo. Bản tin lỗi được ghi nhận riêng và hàng đợi tiếp tục. Lịch sử, quyền quản trị, ghi đè cấu hình, xử lý và byte range được kiểm tra. |
| Migration | PostgreSQL lên `e15e20261128`, lùi `d14e20261126` trên schema sạch rồi lên lại. Hai lần `alembic check` đều không phát hiện lệch schema. |
| Frontend | 355 ca Vitest đạt. Coverage 100% cho statements, branches, functions và lines theo ngưỡng hiện có. TypeScript và build đạt. |
| Chrome | Preview ở cổng 15193. Mở JPEG v2, bấm tín hiệu vàng tới chi tiết, xem ảnh, phát và tua clip, xác nhận trạng thái và lưu số giây ở quản trị. Không có lỗi JavaScript trong trang. |
| Hợp đồng | Validator cũ và 15 khối mã nền trong FE_SPEC đạt. Docker Compose xác nhận cấu hình hợp lệ. [Hợp đồng hành vi](../contracts/behavior-integration-v1.md) |

## Kiểm tra lại local

Chạy từ thư mục gốc dự án làm việc. Preview dùng cổng trống do script chọn.

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project'
& '.\tools\validate_behavior_backend.ps1' -Full
node '.\tools\validate_contracts.mjs'
node '.\tools\validate_fe_spec.mjs'
Push-Location '.\frontend'
npm run test:coverage -- --coverage.reportsDirectory .runtime/behavior-step5-coverage-local
Pop-Location
& '.\tools\start_behavior_preview.ps1'
node '.\frontend\tools\check_behavior_preview.mjs'
```

Để tự mở preview, lấy địa chỉ và thông tin tài khoản thử từ manifest. Nút “Đã xử lý” tác động lên chính lượt mẫu. Nếu cần về trạng thái mẫu mới, chạy lại script tạo preview.

```powershell
$previewFolder = Get-Content -Raw '.\frontend\.runtime\behavior-preview-current.txt'
$preview = Get-Content -Raw -LiteralPath (Join-Path $previewFolder.Trim() 'preview.json') | ConvertFrom-Json
$preview.url
"e2e-admin"
"e2e-$($preview.run)"
```

Xem trên trình duyệt theo thứ tự **Giám sát trực tiếp → Hiện diện lâu → Lịch sử hành vi → Xem ảnh / Xem clip**. Mở **Cấu hình → Cấu hình hành vi** để xem ngưỡng theo phạm vi. Danh sách kênh gửi ở bản thử mặc định để trống.

Kiểm tra worker với GPU từ cùng thư mục gốc.

```powershell
Push-Location '.\ai-worker'
$env:RUN_MULTI_CAMERA_MODEL = '1'
& '.\.venv\Scripts\python.exe' -m pytest -q tests
Pop-Location
```

## Giới hạn

- Chrome dùng khung mẫu của một lượt hiện diện lâu. Các ca vẽ lớp phủ kiểm tra riêng từng loại. Bước 6 cần chạy liên tục trên nguồn video và đo độ trễ, RAM, FPS, báo dư và bỏ sót.
- Đã thử ghi nhận gửi Dashboard qua dispatcher. Telegram và email chưa gửi thử.
- Cấu hình hành vi đang hiển thị tiếng Việt. Nhãn Live và lịch sử hành vi có bản VI/EN.
- Bằng chứng ghi đồng bộ trong worker với bộ nhớ và số lượt chờ giới hạn. Cần đo ảnh hưởng khi nhiều camera kết thúc clip đồng thời.
