# Kiểm thử bước 6.5c — Xem và xử lý sự kiện

Theo kế hoạch `docs-ai/viec/task-06-react-dashboard-roi.md`, người dùng mở một sự kiện từ danh sách, xem rủi ro và cập nhật trạng thái xử lý kèm ghi chú tùy chọn. UI hiển thị vòng đời AI riêng với trạng thái xử lý.

- RED. `npm test -- src/pages/EventsPage.test.tsx` thất bại vì module trang sự kiện chưa tồn tại.
- GREEN. Các ca mở chi tiết, gửi Bearer JWT, xác nhận có ghi chú, nhận 409 và tải lại, trạng thái cuối, thử lại khi tải lỗi và đổi sự kiện đều đạt. Bổ sung ca yêu cầu bị hủy và phản hồi 503 sau thao tác lưu.
- `tools/validate_task_06_4.ps1` đạt 54 test, coverage 100% gồm 338 statements, 165 branches, 91 functions và 304 lines. Typecheck, production build và `tools/validate_contracts.mjs` đạt.
- Smoke API qua Vite preview trên DB demo riêng. Hai sự kiện tổng hợp đã xuất hiện trong danh sách. PATCH trên bản ghi smoke trả `handling_status=acknowledged` và giữ `status=active`.

## Ảnh bằng chứng

- RED. Pytest có 5 ca thất bại khi route snapshot chưa tồn tại. Test frontend tải JPEG thất bại vì chưa có ảnh hiển thị.
- GREEN. Endpoint yêu cầu Bearer JWT cho cả hai vai trò. JPEG hợp lệ trả 200, còn event không tồn tại, thiếu file hoặc đường dẫn bị từ chối đều trả 404. Frontend kiểm tra trạng thái thiếu ảnh, hủy request và thu hồi URL khi đóng chi tiết, cùng lỗi giải mã ảnh.
- Backend đạt 81 test với coverage 100% gồm 1403 statements và 216 branches trên DB `fa26ai42_snapshot_test` riêng và Redis DB 11. Xuất OpenAPI thành công. Alembic báo không có schema drift.
- Validator frontend đạt 58 test với coverage 100% gồm 362 statements, 175 branches, 98 functions và 322 lines. Typecheck và production build đạt.
- Smoke qua Vite preview trả JPEG thật với JWT và HTTP 401 khi thiếu JWT. Demo dùng ảnh tổng hợp của `demo-event-track`.
- Trình duyệt thật mở chi tiết `demo-event-track` và giải mã thành công JPEG 640 × 360. Tab được giữ ở phần chi tiết để người dùng kiểm tra.
