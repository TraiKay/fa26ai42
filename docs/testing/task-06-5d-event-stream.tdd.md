# Kiểm thử bước 6.5d — Sự kiện realtime và phục hồi kết nối

Người dùng mở trang **Sự kiện**. Bản ghi mới xuất hiện trong danh sách qua SSE. Sau khi mất kết nối, trang nối lại bằng cursor và tải danh sách để bù khoảng trống.

- RED. `npm test -- src/pages/EventsPage.test.tsx -t 'thêm sự kiện'` thất bại vì thông báo SSE chưa thêm sự kiện vào danh sách.
- GREEN. Test trang xác nhận sự kiện đến không cần tải lại trang, `Last-Event-ID` và Bearer JWT gửi trên request nối lại, REST được gọi lại và dữ liệu trùng được gộp theo `event_id`. Test khác xác nhận bản tin đến trong lúc GET danh sách đang chạy được giữ lại.
- Test vận chuyển kiểm tra CRLF, heartbeat, chunk UTF-8 bị cắt giữa ký tự, JSON nhiều dòng, dữ liệu sai, service-error, MIME sai, HTTP 401/403, lỗi reader và hủy kết nối khi rời trang.
- `tools/validate_task_06_4.ps1` đạt 70 test. Coverage 100% gồm 445 statements, 212 branches, 111 functions và 389 lines. Typecheck, build và `tools/validate_contracts.mjs` đạt.
- Sau khi Docker Desktop phục hồi, HTTP trực tiếp và qua Vite cùng trả `service-error` khoảng 5 giây sau khi mở stream. Redis trả PONG, nhưng socket timeout ngắn hơn thời gian chờ `XREAD` 15 giây.
- RED backend. Test heartbeat với Redis thật và `XREAD` chờ 5500 ms thất bại do `EventUpdateReadError`. GREEN. FastAPI dùng Redis client riêng cho thao tác đọc stream với timeout bằng thời gian block cộng 5 giây. Toàn bộ backend đạt 82 test, coverage 100% gồm 1406 statements và 216 branches.
- Demo sau sửa trả HTTP 200 và `: heartbeat` qua Vite khi không có sự kiện. Browser nhận bản ghi tổng hợp 79/100 ngay sau Redis XADD. Bản ghi 80/100 được chèn vào PostgreSQL demo mà không phát thông báo. Sau khi ngắt đúng một XREAD demo bằng `CLIENT UNBLOCK ... ERROR`, trình duyệt tự nối lại, gọi lại GET danh sách và hiển thị cả hai bản ghi. Có thể cần chờ heartbeat đầu tiên để proxy chuyển dữ liệu SSE khi luồng đang rỗi.
