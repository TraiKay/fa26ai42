# Kiểm thử bước 6.5b — Ảnh tự cập nhật và lớp hiển thị

Theo kế hoạch `docs-ai/viec/task-06-react-dashboard-roi.md`, người dùng chọn camera và xem ảnh tự cập nhật cùng bbox, mã track và các ROI đang bật. Canvas dùng kích thước nguồn. Trình duyệt co ảnh và canvas cùng kích thước khi bố cục thay đổi. ROI pixel quy đổi theo kích thước vùng cấu hình và ROI chuẩn hóa quy đổi trực tiếp theo kích thước nguồn.

## RED → GREEN

- Chạy `npm test -- src/pages/LivePage.test.tsx` từ frontend. RED ban đầu có 2 test thất bại vì chưa có canvas và ảnh chưa đổi sau khi đổi session.
- Sau triển khai, 36 test đạt. Bổ sung ca tải chậm, lỗi tạm thời và phục hồi, 204 sau ảnh thành công, lỗi ROI, canvas 2D không khả dụng, hủy tải khi rời trang và cấu hình nhịp tải.
- `tools/validate_task_06_4.ps1` chạy toàn bộ frontend. Kết quả 43 test, coverage 100% gồm 258 statements, 118 branches, 65 functions, 236 lines. Typecheck và production build đạt.

## Demo localhost

FastAPI và Vite preview trả HTTP 200. Camera demo trong DB test riêng có ROI tổng hợp và metadata track `demo-track-01`. Endpoint ảnh trả JPEG 200 cho sequence đã cập nhật. Kiểm tra canvas trực quan còn chờ người dùng vì công cụ trình duyệt lỗi khởi tạo.

Tại `http://127.0.0.1:5173/live`, chọn **Camera demo** rồi thu hẹp cửa sổ. Đường ROI màu vàng và bbox xanh phải giữ cùng vị trí tương đối trên ảnh. Demo dùng ảnh tĩnh với dữ liệu tổng hợp. Polling khi sequence thay đổi được xác minh bằng test.
