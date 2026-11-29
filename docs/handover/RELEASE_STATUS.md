# Trạng thái bàn giao 29/11/2026

- 18082 và 60381 đã có cùng camera, ROI, alert_channels và config_revisions; đã đối chiếu toàn bộ hàng của bốn bảng. Có tám camera hiển thị, sáu camera bật, tám ROI; CAM 02–03 tiếp tục tắt như bản thử.
- Tài khoản/mật khẩu 18082 được giữ riêng, lịch sử bắt đầu mới theo xác nhận của chủ dự án. Backup trước thay dữ liệu đã restore kiểm chứng; không đưa backup lên Git.
- Tám video nguồn được chép và đối chiếu SHA256; bốn video cũ riêng của bản chính đã xóa theo duyệt. Một video cũ còn được bản thử tham chiếu được giữ. UUID camera/ROI và cấu hình được giữ đúng bản thử.
- Bundle frontend giống nhau, SHA256 index: 101c21c56dbd97760c5703eca8ed259c603e8343542110ee9851007cb9e9188d. Backend image ID: 07403045bfe8f7799302b2f4ffbfae0b9442dcd59f372e7eda70e1caa2a01c5b.
- Kiểm Chrome chỉ đọc trên bản chính đạt bố cục Full/1/4/8, video/overlay, định danh, ảnh/clip và mobile sau chuyển thiết lập. Bài kiểm sticky tự động theo đúng frame cố định chưa đạt trong lượt cuối; chưa dùng kết quả đó để tuyên bố kiểm video dấu đỏ trên main đã hoàn tất. Các ca unit cho phạm vi CAM01 hai origin đã đạt.
- Bộ cài portable đã khởi động tám service healthy trên project/volume/cổng mới; import preset tám camera thành công. Lượt kiểm bổ sung sau import bị gián đoạn khi đĩa đầy; chưa nghiệm thu trên máy vật lý khác.
- Source/model/video/tài liệu đã đóng gói local. Archive Docker offline chưa hoàn tất vì cả C/D thiếu dung lượng. Không bàn giao file phần chưa có manifest thành công; dùng hướng dẫn dựng từ source có Internet hoặc xuất lại image vào ổ đủ chỗ.
- Không công bố accuracy/ID-switch/false-alarm rate khi chưa có nhãn nghiệm thu; chưa gửi Telegram/email thật trong đợt kiểm này.

Ảnh minh họa riêng và dữ liệu model/video có trong gói local, được loại khỏi GitHub source để tránh đăng dữ liệu giám sát.
