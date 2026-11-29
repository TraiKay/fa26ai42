# Từ điển miền FA26AI42

Tài liệu này định nghĩa các thuật ngữ nghiệp vụ chính thức của dự án. Tài liệu không mô tả cách cài đặt.

## Camera

Nguồn video giám sát của một vị trí. Mỗi camera có danh tính riêng và có thể có nhiều ROI.

## Region of Interest

Vùng đa giác trên hình ảnh camera, viết tắt là ROI. Mỗi ROI có đúng một loại quy tắc sự kiện chính để tránh phát hai sự kiện trùng nhau cho cùng một đối tượng.

## Object Class

Loại đối tượng do model nhận diện. Dự án sử dụng đúng năm loại: `moto`, `truck`, `bus`, `person`, `car`.

## Object Group

Nhóm nghiệp vụ gom một hoặc nhiều Object Class. Các nhóm chuẩn là `people`, `two_wheelers` và `four_wheelers`.

## Track

Chuỗi quan sát được xem là cùng một đối tượng qua nhiều frame. Track có danh tính ổn định trong phạm vi một camera session.

## Security Event

Sự kiện an ninh gắn với một Camera, một ROI, một Track và một loại quy tắc. Security Event có vòng đời `start`, `update`, `end`.

## Event Handling Status

Trạng thái nghiệp vụ do bảo vệ cập nhật cho Security Event: `new`, `acknowledged`, `resolved` hoặc `dismissed`. Trạng thái này độc lập với vòng đời AI `start`, `update`, `end`.

## Live Frame

Ảnh camera mới nhất cùng metadata bbox, Track và coordinate space dùng để hiển thị live trên dashboard. Live Frame không phải Security Event.

## Intrusion

Security Event xảy ra khi một đối tượng thuộc `groups_watched` hiện diện trong ROI. Bất kỳ đối tượng nào thuộc nhóm được theo dõi đều bất thường trong ROI đó.

## Restricted Area Violation

Security Event xảy ra khi một đối tượng thuộc `groups_forbidden` hiện diện trong ROI. Các nhóm không nằm trong danh sách cấm được phép hiện diện.

## Loitering

Security Event xảy ra khi một đối tượng thuộc nhóm được theo dõi ở trong ROI lâu hơn ngưỡng cho phép. Đối tượng vẫn có thể di chuyển bên trong ROI; không bắt buộc phải đứng yên.

## Debounce

Khoảng thời gian điều kiện bất thường phải tồn tại liên tục trước khi Security Event được xác nhận.

## Grace Period

Khoảng chờ ngắn khi điều kiện tạm thời biến mất trước khi kết thúc Security Event. Điều kiện trở lại trong khoảng này tiếp tục cùng một sự kiện.

## Cooldown

Khoảng thời gian sau khi Security Event kết thúc mà cùng một Track và cùng một quy tắc trong cùng ROI không tạo sự kiện mới.

## Risk Score

Điểm rủi ro từ 0 đến 100 của Security Event. Điểm được ánh xạ thành một trong bốn mức `LOW`, `MEDIUM`, `HIGH`, `CRITICAL`.

## Alert

Thông báo được tạo từ Security Event để gửi tới dashboard, Telegram hoặc email. Một Security Event có thể có nhiều lần gửi Alert.
