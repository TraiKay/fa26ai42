# Bước 6D — Diễn tập nâng cấp Hành vi trên bản sao D5

## Phạm vi

Nguồn D5 trên cổng 18082 đang ở revision `d14e20261126`. Công cụ chỉ đọc revision, trạng thái container và tạo PostgreSQL custom dump nhất quán từ nguồn. Mỗi lần chạy dựng một project Docker mới với PostgreSQL, Redis, media volume và tài khoản thử riêng. API thử qua Nginx trên một cổng localhost do hệ điều hành cấp. Bản frontend dùng đúng bundle đã kiểm ở bước 6C.

Các thao tác migration, ghi Redis và xử lý lượt chỉ chạy trên bản sao. Stack diễn tập bỏ AI worker và worker gửi cảnh báo. Video thật, overlay và phát clip đã được kiểm riêng ở cổng 18110. [Kết quả bước 6C](live-overlay-labels-step6c.md)

## Kết quả ngày 29/11/2026

| Hạng mục | Kết quả lần chạy `9e8b8b1c56` |
| --- | --- |
| Bản sao D5 | 3.313.803 byte, 9.680 sự kiện, 7 nhóm, 13 camera (5 bật) và 5.038 bản ghi bằng chứng |
| D5 → e15 → D5 → e15 | 12 bảng cũ trùng số hàng, cột và dấu kiểm qua từng chặng. `alembic check` báo không cần thêm thao tác nâng schema |
| Phản hồi API D5 | 7 truy vấn camera, sự kiện, nhóm, số đếm và cấu hình cho cùng dữ liệu trước và sau ghi hành vi. Cursor tải đúng trang kế tiếp |
| Luồng Hành vi | Redis gửi lại bản tin mở nhưng chỉ tạo 1 lượt, đóng ở 61 giây, lưu 1 lần xử lý Báo nhầm. API trả 401 khi thiếu đăng nhập |
| Hạ phiên bản khi đã có lịch sử | e15 chặn downgrade. Revision, các bảng và lượt đã xử lý còn nguyên |
| Nguồn 18082 | Revision vẫn ở D5. ID container, image, thời điểm khởi động và tình trạng healthy của 8 dịch vụ khớp trước và sau |
| Hợp đồng | Validator Task 01 và FE_SPEC đạt |

Hai lượt đầu báo sai khác trên API vì phép kiểm so cả thời điểm phản hồi và cursor ký theo thời gian. Đã sửa cách kiểm để bỏ timestamp từng lần gọi, dùng cursor thực để tải tiếp và so bản ghi. Cả ba lượt đều giữ artifact riêng. Kết quả cuối nằm ở `infra/.runtime/behavior-rehearsal/9e8b8b1c56/result.json`.

## Cách chạy

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project'
& '.\backend\.venv\Scripts\python.exe' '.\tools\rehearse_behavior_release.py'
node '.\tools\validate_contracts.mjs'
```

Cần Docker Desktop, nguồn D5 đang chạy và bundle 6C có sẵn. Mỗi lần kiểm tra thành công kết thúc bằng `PASS rehearsal complete` và in đường dẫn `result.json`. Đọc báo cáo bằng `Get-Content -LiteralPath '<đường dẫn result.json>'`. Công cụ dừng stack thử sau khi kiểm xong và giữ container, dump, log và volume. Nếu lỗi giữa chừng, xem log trong thư mục của lần chạy và xác định đúng project diễn tập trước khi dừng riêng các container của project đó.

So sánh dữ liệu dùng số hàng, danh sách cột và dấu kiểm từng bảng, giữ toàn bộ cột D5 trong phép so sánh. Khi đối chiếu phản hồi API, bỏ timestamp `as_of` do server tạo cho từng lần đọc. Cursor ký có hạn dùng mới ở mỗi lần gọi. Công cụ dùng cursor để tải trang kế tiếp và so sánh bản ghi trả về. Dump và thông tin đăng nhập thử nằm dưới `infra/.runtime/behavior-rehearsal`. Giữ các artifact này trong máy.

## Trình tự áp dụng lên 18082 sau khi duyệt

1. Chốt cửa sổ bảo trì và phương án sao lưu media. Khóa image backend/worker, bundle frontend, SHA256 model và cấu hình triển khai. Chạy lại migration, API và luồng video với đúng các artifact này trên bản thử.
2. Ghi lại revision, cấu hình và trạng thái dịch vụ. Ngừng nguồn sinh sự kiện, đợi consumer xử lý hết hàng đợi, rồi dừng các dịch vụ ghi trước khi tạo backup DB mới. Kiểm SHA256, restore backup vào DB riêng và đối chiếu trước khi chạm DB 18082.
3. Nâng nguồn lên `e15e20261128` khi nguồn ghi đang dừng. Chạy `alembic check`, đối chiếu các bảng D5 và khởi động API/frontend trước. Kiểm đăng nhập cũ, camera, ROI, nhóm và bằng chứng cũ. Sau đó chạy consumer/exporter và bật worker khi đã kiểm điều kiện đầu vào.
4. Kiểm JPEG Live v2 tăng sequence trên các nguồn đang bật, ROI/bbox/vệt đúng ảnh, mở đúng lượt Hành vi, đọc ảnh và phát/tua clip. Kiểm nguồn gửi thông báo và hàng đợi trước khi khởi động sender. Restart AI sẽ tạo phiên tracking mới.
5. Nếu cần ngừng phát hiện sau cutover, tắt `ENABLE_BEHAVIOR_OUTPUT` và `ENABLE_BEHAVIOR_TRACKING` trên worker thích hợp và giữ backend hiểu e15 để đọc lịch sử. Nếu lịch sử Hành vi còn rỗng, migration e15 cho phép hạ xuống D5 khi writer đã dừng. Khi có lịch sử, migration chủ động chặn downgrade. Trường hợp phải khôi phục D5, restore tách biệt từ backup, giữ DB e15 làm bản đối chiếu và quyết định cách xử lý dữ liệu phát sinh sau backup trước khi chuyển dịch vụ.

Backup DB chứa các tham chiếu media. Phục hồi file ảnh/video cần bản sao media riêng. Độ chính xác phát hiện hành vi vẫn chờ video có nhãn.
