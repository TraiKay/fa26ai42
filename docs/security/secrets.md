# Quy tắc quản lý bí mật

## Nguồn bí mật

- Local/Docker Compose đọc secret từ `.env` không được commit.
- Production phải dùng secret manager hoặc cơ chế inject secret của nền tảng triển khai.
- PostgreSQL chỉ lưu cấu hình alert đã mã hóa hoặc tham chiếu tới secret; API không trả lại secret dạng rõ.

## Giá trị được xem là bí mật

- Mật khẩu PostgreSQL và Redis.
- JWT signing secret.
- Telegram bot token và chat identifier khi có tính riêng tư.
- Gmail SMTP App Password.
- RTSP URL nếu chứa user/password hoặc token.

## Quy tắc bắt buộc

- `.env.example` chỉ chứa tên biến, giá trị không nhạy cảm và secret để trống.
- Không ghi secret vào source, schema, tài liệu, fixture, ảnh chụp, log hoặc event JSON.
- Không truyền secret qua Redis event payload.
- Log phải che token, password, Authorization header và credential trong RTSP URL.
- Secret bị lộ phải được thu hồi/rotate; chỉ xóa khỏi file là chưa đủ.
- Test dùng secret giả hoặc service test tách biệt.

## File nhị phân và media

Model weight và evidence media là artifact runtime, không phải source code. Chúng được bỏ qua bởi `.gitignore`; model đã kiểm chứng vẫn giữ nguyên tại máy dự án.
