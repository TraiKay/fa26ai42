# Cấu hình

Source đã chuyển `events.yaml` sang 3.0.0 ở IA3, cooldown riêng từng track/session tính từ start. Các ngưỡng khác giữ nguyên. Có công cụ dry-run tạo revision 3 mới mà không mất override Hành vi. [Kết quả và lệnh kiểm](../docs/testing/individual-alerts-ia3-20261129.md). Chưa áp dụng vào DB/dịch vụ 60381/18082. Những dòng kích hoạt 2.0 bên dưới là lịch sử.

- `ai.yaml`: model chain, class mapping, detector, tracker và video source.
- `events.yaml`: object group, event timing, risk scoring, dedup và media.
- `behaviors.yaml`: thông số thử nối canonical ID theo giây, hiện diện lâu, công tắc lảng vảng ROI và người ở gần xe theo lịch của ROI. AI worker đọc file khi đặt `ENABLE_BEHAVIOR_TRACKING=1`. Xem [kiểm tra hiện diện lâu](../docs/testing/behavior-presence-step2.md) và [kiểm tra gần xe](../docs/testing/behavior-near-moto-step3.md).
- Phiên bản `1.3.0` của `behaviors.yaml` thêm công tắc và ngưỡng tụ tập toàn khung hình theo camera. Xem [kiểm tra tụ tập](../docs/testing/behavior-gathering-step4.md).
- Bí mật không được đặt trong thư mục này; dùng `.env` ở môi trường chạy.

Các file `.yaml` trong giai đoạn hợp đồng được viết bằng cú pháp JSON-compatible YAML để có thể kiểm tra không cần dependency ngoài.

Ngày 25/11/2026 đã khóa events config 2.0.0 trong docs/contracts/config-contract-v2.md và mẫu đầy đủ docs/contracts/examples/events-config-v2.json. Task 1B chưa thay events.yaml đang chạy; parser/export/worker sẽ chuyển đồng bộ ở Task 4. Không gửi override cấu trúc mới cho worker cũ.

Task 4 (26/11/2026): source/test đã có effective/CAS config 2.0.0, mức cố định global theo loại mặc định HIGH, cooldown vùng tính từ start giữ qua phiên trong process và form/banner. Những ghi chú chờ Task 4 phía trên là lịch sử. Hướng dẫn: docs/testing/alerts-task-04-policy.md (tính từ reuse_project). Deployment 18082 chưa nâng; không gửi cấu hình mới cho worker cũ chưa nâng đồng bộ.
