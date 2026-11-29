# Hợp đồng cấu hình version 1

## Phạm vi

- `config/ai.yaml` giữ model chain, class mapping, detector, tracker, semantic association và chính sách reconnect video.
- `config/events.yaml` giữ nhóm đối tượng, mặc định rule, lifecycle timing, dedup, risk và media.
- `config/alerts.yaml` giữ timeout gửi, thời hạn giữ việc, tổng số lần thử, lịch retry và cấu hình giới hạn gửi theo loại kênh.
- `.env` giữ bí mật và giá trị phụ thuộc môi trường.
- PostgreSQL giữ camera, ROI và runtime override có revision.

Các file `.yaml` này dùng cú pháp JSON-compatible YAML. Đây vẫn là YAML hợp lệ, đồng thời có thể kiểm tra bằng JSON parser mà không cần dependency ngoài.

## Thứ tự áp dụng

1. Giá trị mặc định trong file cấu hình.
2. Runtime override đang active trong PostgreSQL.
3. Biến môi trường chỉ cho địa chỉ dịch vụ, bí mật và bootstrap; không ghi đè rule nghiệp vụ tùy ý.

Mỗi lần hợp nhất cấu hình phải tạo một snapshot có revision để event có thể truy vết cấu hình đã dùng.

## Bất biến

- Class mapping cố định: `0:moto`, `1:truck`, `2:bus`, `3:person`, `4:car`.
- `person_moto` chỉ là semantic association từ hai track gốc; không được thêm vào class mapping của model.
- Chỉ một model có `enabled: true` cho đến khi fallback đã có file model và được kiểm chứng.
- `verified: true` chỉ dùng cho model đã chạy kiểm tra thực tế.
- Restricted mặc định để danh sách cấm rỗng; mỗi ROI phải khai báo `groups_forbidden` riêng.
- Dedup có đúng bốn phần theo thứ tự đã khóa.
- Risk level phủ liên tục 0-100, không chồng lấn.
- Media chỉ dùng đường dẫn tương đối, không nhúng binary hoặc đường dẫn tuyệt đối.
- Cấu hình cảnh báo có `lease_seconds > timeout_seconds` và đúng `max_attempts - 1` khoảng chờ retry.

## Versioning

Thay đổi tương thích ngược tăng minor/patch. Đổi tên, xóa field, đổi kiểu hoặc đổi ý nghĩa field bắt buộc tăng major version và cần migration rõ ràng.

## File schema

- `ai-config-schema-v1.json` cho cấu hình `1.0.0` đã khóa trước đây.
- `ai-config-schema-v1.1.json` cho cấu hình AI hiện tại `1.1.0`.
- `events-config-schema-v1.json`
- `alerts-config-schema-v1.json`

## Changelog

- `1.0.0`: hợp đồng cấu hình đầu tiên.
- `1.1.0`: thêm ngưỡng ID recovery và association dẫn xuất `person_moto`; không đổi năm class của model.
- `1.2.0`: thêm cấu hình cảnh báo độc lập phiên bản `1.0.0`.
