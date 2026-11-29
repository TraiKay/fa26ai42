# FA26AI42 — khởi động trên máy mới

Đọc ../docs/handover/DEPLOYMENT_GUIDE.md và USER_GUIDE.md. Chạy các lệnh từ chính thư mục portable:

```powershell
& '.\setup.ps1' -WebPort 18082 -Project fa26ai42-handover
& '.\start.ps1' -ImageManifest '..\..\imageparts\FA26AI42-20261129-images.tar.gz.manifest.json'
```

Copy tất cả part, kể cả part lưu trên ổ C của máy nguồn, cùng manifest vào một thư mục imageparts trên máy nhận. Script kiểm SHA rồi ghép/nạp archive trên máy nhận; dự phòng ít nhất 30 GB. Nếu đã có archive hoàn chỉnh, dùng -ImageArchive thay -ImageManifest. Không có part/manifest hoàn tất thì chưa có bộ image offline hoàn chỉnh. Cài mới có DB trống; thêm camera và vẽ ROI bằng giao diện. Không có mật khẩu, DB hoặc bằng chứng riêng của máy nguồn trong gói.
