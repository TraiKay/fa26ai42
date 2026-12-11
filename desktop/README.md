# Desktop Client FA26AI42 (`desktop/`)

Ứng dụng desktop nhẹ trên Windows dùng **Microsoft Edge WebView2** (`pywebview`) kết nối ẩn tới máy chủ FA26AI42 hiện có mà không mở trình duyệt ngoài hay hiển thị thanh URL/cổng, đồng thời giữ nguyên toàn bộ schema DB, định dạng sự kiện, cấu trúc cấu hình và dịch vụ Backend/AI Docker.

## Môi trường & đóng gói

- Python `3.12.12` quản lý độc lập bằng `uv` (`desktop/pyproject.toml`, `desktop/uv.lock`), tách biệt hoàn toàn khỏi `backend/` và `ai-worker/` để không đưa thư viện GUI vào container server.
- Thư viện chính đã ghim: `pywebview==6.2.1` (dùng Edge WebView2 Runtime trên Windows 10/11) và `pyinstaller==6.22.3` (tạo tệp thực thi `.exe`).
- Cấu hình phía client lưu tại `%LOCALAPPDATA%\FA26AI42\client.json` (chỉ lưu `server_url`, không lưu mật khẩu hay token).

## Lệnh kiểm tra, đóng gói & vận hành

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\desktop'
uv sync --locked --offline --group dev
.\.venv\Scripts\python.exe -c "from importlib.metadata import version; import webview, PyInstaller; print(version('pywebview'), PyInstaller.__version__)"
.\.venv\Scripts\pytest.exe --cov=fa26ai42_desktop --cov-report=term-missing --cov-fail-under=100

# Đóng gói tệp thực thi Windows (.exe):
powershell -NoProfile -ExecutionPolicy Bypass -File .\build_exe.ps1

# Chạy trực tiếp:
.\dist\FA26AI42-Desktop.exe
# Hoặc mở màn hình đổi địa chỉ Server LAN:
.\dist\FA26AI42-Desktop.exe --setup
# Hoặc chỉ định địa chỉ tạm thời:
.\dist\FA26AI42-Desktop.exe --server http://192.168.1.50:18082
```

## Tùy chọn cấu hình client (`%LOCALAPPDATA%\FA26AI42\client.json`)

- `server_url` (mặc định `http://127.0.0.1:18082`): chỉ chấp nhận `http://` hoặc `https://`, không cho nhúng `user:pass@`, không lưu mật khẩu hay JWT token.
- Có thể ghi đè tạm qua biến môi trường `FA26AI42_SERVER_URL`, đổi thư mục lưu bằng `FA26AI42_DESKTOP_DATA_DIR`, hoặc đặt đường dẫn file JSON riêng qua `FA26AI42_DESKTOP_CONFIG`.
- Khi máy chủ chưa khởi động hoặc chưa kết nối được `/health` + `/api/v1/openapi.json`, cửa sổ ứng dụng tự mở giao diện cài đặt kết nối (`Kết nối máy chủ giám sát`) để người dùng nhập địa chỉ IP máy chủ mới và lưu lại.
