# Bằng chứng TDD Task 6.4 - Frontend auth và app shell RBAC

## Nguồn yêu cầu

- `docs-ai/viec/task-06-react-dashboard-roi.md`, mục 6.4.
- Backend interface: `POST /api/v1/auth/token` và `GET /api/v1/auth/me` trong OpenAPI Task 6.2.
- Không thay đổi contract trong `docs/contracts/`.

## User journeys

1. Nhân viên bảo vệ đăng nhập, dùng dashboard và đăng xuất mà mật khẩu không bị lưu trong browser storage.
2. Người dùng tải lại trang và frontend phục hồi phiên bằng JWT trong `sessionStorage` cùng `/auth/me`.
3. Khi API trả 401, frontend xóa phiên và đưa người dùng về đăng nhập; 403 không xóa phiên.
4. `user` không thấy hoặc mở được route quản trị; `admin` thấy đúng navigation và mở được route.
5. App shell hoạt động ở desktop/mobile và các trang chưa thuộc 6.4 được ghi rõ là placeholder.

## RED → GREEN

### RED - Chưa có frontend implementation

Lệnh:

```powershell
Set-Location 'reuse_project\frontend'
npm test
```

Kết quả đã quan sát:

```text
Test Files  3 failed (3)
Tests       no tests
Failed to resolve import "./client"
Failed to resolve import "./storage"
Failed to resolve import "./App"
```

Đây là compile-time RED: test tham chiếu trực tiếp các module chưa tồn tại, dependency và test runner đã khởi động đúng.

### GREEN ban đầu

Sau implementation tối thiểu:

```text
Test Files  3 passed (3)
Tests       13 passed (13)
```

### Coverage completion

Lần đo đầu xác định các nhánh cleanup, lỗi không phải JSON/Error và 404 chưa được phủ:

```text
Statements 93.84%
Branches   86.79%
Functions  83.78%
Lines      94.53%
```

Sau khi bổ sung test cho các hành vi còn thiếu, validator cuối đạt:

```text
Test Files  5 passed (5)
Tests       25 passed (25)
Statements 100% (131/131)
Branches   100% (53/53)
Functions  100% (38/38)
Lines      100% (129/129)
Task 6.4 validation passed.
```

## Test specification

| # | Bảo đảm | Test/validator | Loại | Kết quả |
|---|---|---|---|---|
| 1 | Login gửi JSON đúng endpoint, không gửi Authorization và chỉ lưu JWT trong sessionStorage | `src/api/client.test.ts`, `src/App.test.tsx` | Unit/component integration | PASS |
| 2 | Logout và mọi 401 xóa phiên; 403 giữ phiên và không gọi unauthorized handler | `src/api/client.test.ts`, `src/App.test.tsx` | Unit/component integration | PASS |
| 3 | Reload có token gọi `/auth/me`; lỗi phục hồi xóa token an toàn | `src/App.test.tsx` | Component integration | PASS |
| 4 | User không thấy navigation admin và direct admin route trả trang 403 | `src/App.test.tsx` | Component integration | PASS |
| 5 | Admin thấy Tài khoản, Camera, Vùng giám sát, Cấu hình và mở được route | `src/App.test.tsx` | Component integration | PASS |
| 6 | Public errors không lộ body lỗi upstream hoặc object nội bộ | `src/api/client.test.ts`, `src/App.test.tsx` | Unit/component integration | PASS |
| 7 | Auth async cleanup không cập nhật state hoặc logout sau unmount | `src/auth/AuthContext.test.tsx` | Unit | PASS |
| 8 | Dependency lock, strict typecheck, 100% coverage và production build cùng đạt | `tools/validate_task_06_4.ps1` | Validation | PASS |
| 9 | Vite dev/preview proxy `/api` sang FastAPI mà không đưa cross-origin vào browser code | `vite.config.test.ts` | Config integration | PASS |
| 10 | Browser thật đăng nhập/logout được với backend/PostgreSQL; user nhận trang 403 còn admin thấy và mở route quản trị | Browser smoke ngày 2026-11-05 | Browser integration | PASS |

## Lệnh xác minh cuối

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector'
& '.\reuse_project\tools\validate_task_06_4.ps1'
```

## Browser integration bổ sung ngày 2026-11-05

- RED 1: Vite config không có `server.proxy["/api"]`, nên frontend local không thể login vào FastAPI cùng-origin.
- GREEN 1: dev proxy được cấu hình qua `DEV_API_PROXY_TARGET`.
- RED 2: Vite dev server trên máy hiện tại khởi động rồi lỗi native Rolldown `memory allocation ... failed`; preview ban đầu chưa có proxy.
- GREEN 2: production preview có cùng proxy, backend health và frontend HTTP đều trả 200.
- Browser smoke với backend/PostgreSQL/Redis test thật xác nhận: operator login, direct admin route chuyển `/forbidden` nhưng giữ phiên, logout, admin login, đủ bốn menu quản trị và route Tài khoản.
- Visual check phát hiện horizontal overflow ở viewport hẹp; CSS đã bỏ `body min-width: 320px`, giới hạn grid item và cho navigation wrap. Production build sau sửa đạt.

## Phạm vi chưa kiểm tra

- Chưa cài Playwright vào project hoặc chạy E2E suite độc lập; việc này vẫn thuộc Task 6.7.
- Chưa thực hiện accessibility audit đầy đủ; browser smoke chỉ xác nhận accessibility tree có label/role cần thiết cho luồng 6.4.
- Live dashboard, event realtime và overlay thuộc Task 6.5; CRUD camera/ROI/config/user thuộc Task 6.6.

## Regression validator trên Windows PowerShell 5.1

Lần bàn giao đầu dùng `ConvertFrom-Json -AsHashtable`, tham số chỉ có trên PowerShell mới. Lệnh người dùng chạy bằng Windows PowerShell 5.1 tạo RED đúng lỗi:

```text
ConvertFrom-Json : A parameter cannot be found that matches parameter name 'AsHashtable'.
```

Validator lockfile sau đó được chuyển sang Node JSON parser vì Node đã là dependency bắt buộc của frontend và xử lý đúng khóa rỗng `packages[""]` của npm lockfile v3. Regression gate là chạy toàn bộ `validate_task_06_4.ps1` bằng cả `powershell.exe` 5.1 và PowerShell 7.
