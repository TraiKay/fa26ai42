# Quy tắc dự án FA26AI42

Các quy tắc dưới đây áp dụng cho toàn bộ monorepo. Nếu có xung đột, hãy dừng và hỏi người phụ trách thay vì tự ý bỏ qua.

1. **Ngôn ngữ:** UI và tài liệu viết bằng tiếng Việt; mã nguồn, tên biến, tên hàm, tên nhánh và commit viết bằng tiếng Anh.
2. **Phiên bản:** Ghim phiên bản mọi thư viện và image/container. Ghi các phiên bản đã chạy thành công vào `docs/versions.md`; không ghi là đã kiểm chứng nếu chưa chạy thực tế.
3. **Cấu hình:** Mọi ngưỡng, tham số luật, hệ số rủi ro, ánh xạ class và đường dẫn model phải nằm trong file cấu hình, không hard-code trong logic ứng dụng.
4. **Bí mật:** Mật khẩu, token Telegram và thông tin Gmail chỉ được cung cấp qua `.env` hoặc cơ chế bí mật tương đương ở môi trường triển khai; tuyệt đối không đưa giá trị thật vào mã nguồn, Git, tài liệu hoặc log. Chỉ commit `.env.example` với giá trị trống/giả và chú thích.
5. **Phân quyền:** Backend là nơi thực thi kiểm tra phân quyền, không chỉ ẩn chức năng ở frontend. Admin quản lý camera, ROI, ngưỡng, kênh cảnh báo và tài khoản. User được xem live và xử lý sự kiện.
6. **Model và đánh giá:** Không train lại model; chỉ sử dụng file `.pt` do chủ dự án cung cấp. Không dùng tập train để tính số liệu đánh giá. Nêu rõ cách chia tập và hạn chế của số liệu.
7. **Phạm vi và công nghệ:** Không làm ứng dụng di động, cloud lớn, tối ưu phần cứng, nhận diện khuôn mặt/biển số/giọng nói hoặc drone. Chỉ dùng FastAPI, PostgreSQL, React, Docker, Nginx, Ultralytics, ByteTrack và Redis.
8. **Hợp đồng:** Không sửa `docs/contracts/` nếu chưa được chủ dự án duyệt. Mọi thay đổi được duyệt phải tăng version hợp đồng và ghi lại thay đổi tương ứng.
9. **Báo cáo trung thực:** Nêu rõ hạn chế, giả định, lỗi chưa xử lý và kết quả chưa được kiểm chứng. Không tuyên bố thành công nếu chưa có bằng chứng kiểm tra.
10. **Inventory môi trường và dependency:** Mọi lần cài mới, gỡ, nâng cấp, hạ cấp thư viện/runtime/tool test hoặc đổi tag/digest image phải cập nhật `requirement.txt` trong cùng thay đổi. Đồng thời cập nhật file khóa tương ứng (`uv.lock`, `package-lock.json` hoặc image tag/digest) và chỉ ghi vào `docs/versions.md` sau khi đã chạy kiểm chứng thực tế. Thay đổi dependency chưa cập nhật đủ các file này được xem là chưa hoàn thành.

## Quy trình tối thiểu
- Đọc README của thư mục trước khi sửa.
- Không thêm thư viện hoặc dịch vụ ngoài phạm vi nếu chưa được duyệt.
- Cập nhật tài liệu phiên bản và kiểm thử khi có thay đổi phù hợp.
- Đối chiếu và cập nhật `requirement.txt` mỗi khi môi trường thực thi hoặc môi trường test thay đổi.

## Chia kế hoạch 
Chia kế hoạchthành 5–8 task. Mỗi task có: tên, làm gì, cần task nào
xong trước, và "Xong khi" mà tôi tự kiểm tra được trong vài phút.
Mỗi task phải làm xong được trong một phiên. Lưu vào docs-ai/viec/task.md.

## Bộ nhớ dự án
- Đọc docs-ai/tong-quan.md trước khi làm nếu file nội bộ này có trên máy; bản clone public dùng README.md và docs/handover/ làm đầu mối.
- Mỗi việc có file tiến độ trong docs-ai/viec/. Cập nhật khi kết thúc phiên.
- Khi chốt một lựa chọn quan trọng, ghi thêm một dòng vào docs-ai/quyet-dinh.md.
