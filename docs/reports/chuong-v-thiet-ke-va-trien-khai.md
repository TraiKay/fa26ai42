# CHƯƠNG V: THIẾT KẾ VÀ TRIỂN KHAI HỆ THỐNG

*SYSTEM DESIGN AND IMPLEMENTATION*

Chương này trình bày thiết kế và triển khai hệ thống FA26AI42 phục vụ giám sát an ninh khu dân cư. Hệ thống tích hợp mô hình phát hiện đối tượng được gọi là **YOLOv10-N-CD** trong báo cáo nghiên cứu với nền tảng Web quản lý camera, theo dõi đối tượng, xác định sự kiện bất thường và hỗ trợ nhân viên bảo vệ xử lý cảnh báo. Phần triển khai sử dụng bộ trọng số do thành viên phụ trách mô hình cung cấp, không thực hiện huấn luyện lại mô hình trong phân hệ ứng dụng.

Nội dung được đối chiếu với mã nguồn và hồ sơ triển khai ngày **29/11/2026**. Phiên bản cảnh báo độc lập đã được triển khai thử tại cổng **60381**, sử dụng Dashboard API 3.0.0, cấu hình sự kiện 3.0.0 và migration `f16e20261129`. Bản tại cổng **18082** tiếp tục giữ phiên bản trước và lịch sử hiện có trong thời gian chờ nghiệm thu bản thử. Các nội dung về tối ưu định dạng mô hình, CI/CD, monitoring tập trung và mở rộng tải được ghi rõ mức độ thực hiện, tránh đồng nhất phương án thiết kế với kết quả đã nghiệm thu.

## 1. Tích hợp Mô hình AI vào Hệ thống Web (AI Model Integration)

### 1.1. Kiến trúc Tổng thể Ứng dụng Web

FA26AI42 sử dụng kiến trúc gồm giao diện Web, Backend API, dịch vụ xử lý video và suy luận AI, cơ sở dữ liệu quan hệ, lớp trao đổi thông điệp và vùng lưu trữ bằng chứng. Phần xử lý AI được tổ chức dưới dạng worker hoạt động liên tục theo nguồn camera. Trình duyệt truy cập kết quả xử lý qua Backend API; quá trình giám sát không yêu cầu giữ một HTTP request chờ suy luận cho từng khung hình.

| Thành phần | Công nghệ triển khai | Vai trò và lý do lựa chọn |
|---|---|---|
| Web Dashboard | React, TypeScript, Vite | Tổ chức giao diện theo component; hiển thị nhiều camera, lớp phủ bbox/ROI và danh sách cảnh báo; kiểm tra kiểu dữ liệu ở frontend. |
| Web server và reverse proxy | Nginx | Phục vụ bundle giao diện, chuyển tiếp yêu cầu `/api/` tới FastAPI và hỗ trợ luồng cập nhật SSE. |
| Backend API | FastAPI, Pydantic | Cung cấp API xác thực, quản lý camera/ROI/cấu hình, truy vấn sự kiện, bằng chứng và xử lý cảnh báo; kiểm tra dữ liệu và phân quyền tại máy chủ. |
| AI Inference Service | Python, Ultralytics, PyTorch/CUDA, OpenCV | Đọc video, phát hiện đối tượng, theo dõi, đánh giá luật và tạo bằng chứng; tách công việc GPU khỏi luồng phục vụ giao diện. |
| Multi-object Tracking | ByteTrack | Liên kết các bbox qua những khung hình liên tiếp; được bổ sung lớp quản lý trạng thái track để ổn định nhãn và phục hồi mất dấu ngắn. |
| Database Module | PostgreSQL, SQLAlchemy, Alembic | Lưu dữ liệu nghiệp vụ có quan hệ; sử dụng giao dịch, khóa ngoại, ràng buộc và migration để kiểm soát tính nhất quán. |
| Trao đổi dữ liệu | Redis | Cung cấp cấu hình runtime, metadata Live và Redis Streams cho sự kiện; giảm phụ thuộc trực tiếp giữa tiến trình AI và API. |
| Lưu bằng chứng | Docker named volume, JPEG, H.264/MP4 | Giữ ảnh và clip qua lần khởi động lại container; API đọc bằng chứng theo quyền truy cập. |
| Theo dõi vận hành hiện tại | Healthcheck, heartbeat, nhật ký và script đo tải | Kiểm tra khả năng hoạt động của API/DB/Redis/worker; hỗ trợ chẩn đoán và đối chiếu hiệu năng. |

Các module nghiệp vụ tương ứng với kiến trúc đề tài gồm Video Acquisition, Image Preprocessing, Object Detection, Multi-object Tracking, Behavior Analysis, Event Detection, Alert Module, Database Module và Web Dashboard. Một số module cùng chạy trong AI worker, nhưng vẫn có trách nhiệm và interface riêng trong mã nguồn.

Hệ thống có hai nhóm người sử dụng chính. Quản trị viên quản lý camera, vùng giám sát, cấu hình và kênh cảnh báo theo quyền API. Người vận hành theo dõi Live, xem bằng chứng và cập nhật trạng thái xử lý sự kiện. Backend thực thi quyền truy cập, không chỉ dựa vào việc ẩn nút trên giao diện. Cơ chế đăng nhập dùng JWT; cơ sở dữ liệu lưu mật khẩu đã băm trong trường `password_hash`.

```mermaid
flowchart LR
    V[MP4 hoặc camera RTSP] --> A[Video Acquisition và AI worker]
    A --> T[Detection, Tracking, Behavior và Event Detection]
    T -->|Sự kiện và metadata Live| R[(Redis)]
    T -->|JPEG và MP4| M[(Volume media)]
    R --> C[Event consumer]
    C --> D[(PostgreSQL)]
    D --> B[FastAPI]
    R --> B
    M --> B
    U[React Web Dashboard] <-->|HTTP API và SSE qua Nginx| B
    D --> X[Config exporter]
    X -->|Cấu hình runtime| R
    R --> A
    D --> W[Alert worker]
    W --> K[Dashboard, Telegram, email theo cấu hình]
```

*Hình 5.1. Kiến trúc tổng thể nền tảng Web giám sát an ninh khu dân cư. Các thành phần trong sơ đồ phản ánh kiến trúc hiện có; hệ thống Prometheus/Grafana chưa nằm trong deployment đã kiểm chứng.*

### 1.2. Chuyển đổi và Tối ưu hóa Mô hình Suy luận trên Máy chủ Web

Ở phiên bản hiện tại, hệ thống nạp trực tiếp checkpoint PyTorch qua API `YOLO` của Ultralytics. File runtime được đặt tên `models/yolov10n.pt`, có kích thước **5.817.548 byte**, tương đương khoảng **5,82 MB** theo đơn vị thập phân. Tên file runtime được dùng để quản lý đường dẫn; việc đối chiếu đúng phiên bản trọng số dựa trên SHA-256. Thuật ngữ YOLOv10-N-CD được giữ theo tên mô hình trong báo cáo của nhóm, còn các đặc điểm triển khai được mô tả theo checkpoint thực tế.

Loader đăng ký lớp tùy biến `CoordAttn` trước khi nạp checkpoint nhằm khôi phục đúng cấu trúc đã được lưu cùng mô hình. Quy trình kiểm tra ghi nhận hai lớp `CoordAttn`. Loader từ chối checkpoint có lớp attention chưa được khởi tạo đầy đủ, đồng thời so sánh SHA-256 trước và sau khi nạp để phát hiện việc file trọng số bị thay đổi trong quá trình đọc. Tiến trình AI xuất nhật ký `model_loaded` chứa tên file, hash, ánh xạ lớp và số lớp attention, tạo căn cứ đối chiếu mô hình thực sự được sử dụng.

Môi trường suy luận đã được ghi nhận với **Ultralytics 8.4.189** và **PyTorch 2.7.1+cu128**. AI worker có khả năng sử dụng GPU NVIDIA qua Docker. Bộ ánh xạ năm lớp được cố định theo thứ tự sau.

| Class ID | Nhãn mô hình | Nhãn hiển thị |
|---|---|---|
| 0 | `moto` | Xe máy |
| 1 | `truck` | Xe tải |
| 2 | `bus` | Xe buýt |
| 3 | `person` | Người |
| 4 | `car` | Ô tô |

Tiền xử lý tensor được thực hiện trong predictor của Ultralytics. Adapter ứng dụng chuyển khung hình BGR và các tham số confidence, IoU, device, danh sách lớp tới mô hình; kết quả được chuẩn hóa về bbox `xyxy`, class và confidence để đưa vào bộ theo dõi. Adapter hiện chưa truyền tường minh `imgsz`, `rect` hoặc `half`. Vì vậy, chương này không khẳng định mọi tensor đầu vào đều có kích thước cố định 640 × 640 hoặc toàn bộ quá trình chạy FP16. Việc sử dụng Letterbox 640 × 640 như một cấu hình nghiệm thu cố định cần được xác minh bằng cấu hình predictor và log kích thước tensor thực tế.

Chưa có bằng chứng triển khai **ONNX Runtime, TensorRT FP16 hoặc INT8** trong nhánh ứng dụng được đối chiếu. Tương tự, adapter không bổ sung một bước NMS độc lập, nhưng việc kiểm chứng đường hậu xử lý NMS-Free của checkpoint cụ thể cần được thực hiện khi nghiệm thu engine suy luận hoặc export. Sự tồn tại của tên YOLOv10 không được dùng thay cho bằng chứng xác minh engine đã export.

Tối ưu đã áp dụng chủ yếu nằm ở cách cấp phát và xử lý luồng video. Với RTSP và chế độ MP4 mô phỏng được bật tương ứng, hệ thống ưu tiên khung hình mới nhằm hạn chế hàng đợi ảnh cũ tăng dần khi suy luận chậm hơn tốc độ nguồn. Cơ chế này giảm độ trễ tích lũy bằng cách cho phép bỏ qua khung chưa xử lý; FPS suy luận có thể thấp hơn FPS video. Đây là đánh đổi cần xem xét khi đánh giá hành vi ngắn và không phải kết quả tối ưu lượng tử hóa mô hình.

### 1.3. Logic Nghiệp vụ Giám sát Thông minh

#### a. Tiếp nhận nguồn video và thiết lập giám sát

Quản trị viên khai báo nguồn MP4 hoặc RTSP/RTSPS, đặt tên camera và bật/tắt nguồn cần theo dõi. Với video MP4, ứng dụng sử dụng đường dẫn tương đối trong thư mục video đã được mount vào container. Đường dẫn Windows tuyệt đối như `D:\...` không có ý nghĩa trực tiếp trong filesystem Linux của AI worker. Các video mô phỏng được sử dụng như nguồn camera để kiểm thử khi chưa có camera vật lý.

Giao diện cho phép vẽ ROI trên ảnh camera và gán luật phù hợp. Mỗi ROI có tên, đa giác, hệ tọa độ, danh sách nhóm được theo dõi hoặc bị cấm, tham số luật và trạng thái bật/tắt. Các ngưỡng được quản lý qua cấu hình; phiên bản cấu hình được lưu để đối chiếu và truy vết. Hệ thống hiện không cung cấp quy trình tải ảnh bất kỳ từ trình duyệt để suy luận ảnh đơn; việc khai báo video đã có trên máy chủ cũng cần phân biệt với một API upload file.

#### b. Phát hiện và theo dõi đa đối tượng

Mô hình phát hiện năm lớp người và phương tiện. ByteTrack liên kết kết quả qua thời gian, sau đó lớp quản lý track tổng hợp nhãn và xử lý mất dấu ngắn. Định danh `canonical_track_id` gắn với phiên camera giúp các module dùng cùng một track thay vì suy ra đối tượng từ vị trí bbox hoặc thứ tự detection.

Trên Live, nhãn có dạng “Người · ID 8”, kèm bbox và vệt di chuyển. Số ID ngắn là cách trình bày của canonical ID, không tạo thành một định danh mới. Phạm vi của ID giới hạn trong camera và phiên tracking. Khi khởi động lại nguồn, phát lại tạo phiên mới hoặc xuất hiện mất dấu vượt khả năng nối track, hệ thống không có cơ sở để coi ID cũ và ID mới là cùng một người ngoài đời thực. Chưa triển khai nhận dạng danh tính người hoặc re-identification liên camera.

Ứng dụng có cơ chế ghép ngữ nghĩa người–xe máy tùy cấu hình, nhưng `person_moto` là kết quả hậu xử lý, không phải lớp thứ sáu của checkpoint năm lớp. Trong thiết lập thử theo yêu cầu chủ dự án, chức năng ghép này được tắt để tiếp tục quan sát riêng người và xe.

#### c. Phát hiện sự kiện theo ROI

Điểm chân bbox được dùng để kiểm tra vị trí đối tượng trong ROI. Ba luật chính gồm các điều kiện sau.

| Luật | Điều kiện xác định |
|---|---|
| Xâm nhập — `intrusion` | Đối tượng thuộc `groups_watched` hiện diện trong ROI và thỏa điều kiện xác nhận của luật. |
| Vi phạm vùng cấm — `restricted` | Đối tượng thuộc `groups_forbidden` của ROI đi vào vùng đó; các nhóm khác có thể hiện diện hợp lệ. |
| Lảng vảng trong ROI — `loitering` | Đối tượng thuộc nhóm theo dõi ở trong ROI quá ngưỡng thời gian; việc di chuyển bên trong không mặc nhiên xóa thời gian lưu lại. |

Debounce yêu cầu điều kiện tồn tại đủ lâu trước khi tạo sự kiện; end grace cho phép chịu mất quan sát ngắn trước khi kết thúc. Cooldown kiểm soát việc phát sinh lượt cảnh báo tiếp theo. Ở cấu hình sự kiện 3.0.0, phạm vi cooldown theo camera, phiên, ROI, loại sự kiện và canonical track; hai đối tượng khác nhau trong cùng vùng có thể có cảnh báo độc lập.

Các bản tin `start`, `update` và `end` mô tả vòng đời của cùng `event_id`. Chúng không được tính là ba cảnh báo riêng. Cơ chế ingestion có kiểm tra hợp đồng và tính lặp an toàn để hạn chế tạo trùng khi nhận lại thông điệp. Trạng thái AI và trạng thái xử lý của bảo vệ được quản lý riêng, vì sự kiện đã kết thúc vẫn có thể chưa được xử lý.

#### d. Các hành vi hỗ trợ quan sát

Hệ thống bổ sung ba loại hành vi có thể cấu hình theo camera và bật/tắt theo nhu cầu.

| Hành vi | Nguyên tắc và phạm vi |
|---|---|
| Hiện diện lâu — `long_presence` | Theo dõi thời gian người xuất hiện trong toàn camera. Mặc định source là 60 giây; khi đủ ngưỡng, hiển thị màu vàng và bộ đếm tiếp tục tăng. Đây là luật riêng với loitering trong ROI. |
| Người gần xe máy — `person_near_moto` | Kết hợp ROI, lịch thời gian, khoảng cách tương đối và điều kiện xe ít di chuyển để hỗ trợ bảo vệ chú ý. Không kết luận trộm cắp hoặc tự suy ra hành vi ngồi lên xe. |
| Tụ tập — `gathering` | Xét nhóm từ ba người trở lên ở gần nhau, ít di chuyển và tồn tại quá thời gian cấu hình trong toàn camera. Nhóm đang di chuyển không được xem tương đương nhóm đứng tụ tập. |

Các ngưỡng thử 5 giây trên một số camera dùng để quan sát nhanh chức năng cảnh báo, không phải kết luận về ngưỡng vận hành phù hợp cho mọi khu dân cư. Tính chính xác của các luật vẫn cần đánh giá bằng video có nhãn thời điểm bắt đầu/kết thúc.

#### e. Mức độ cảnh báo và phản hồi người vận hành

Mức độ được chia thành **Thấp, Trung bình, Cao và Nghiêm trọng**. Quản trị viên thiết lập mức theo từng loại sự kiện hoặc hành vi; mặc định là Cao. Với sự kiện an ninh, hệ thống còn lưu điểm tương thích lần lượt 20, 40, 70 và 90 theo cấu hình. Điểm này biểu diễn mức do quản trị viên chọn, không phải xác suất vi phạm hoặc confidence do mô hình suy ra. Confidence phát hiện đối tượng được lưu ở trường riêng.

Mỗi `event_id` hoặc `occurrence_id` được trình bày thành một cảnh báo độc lập. Người vận hành mở bằng chứng, xác nhận, đánh dấu đã xử lý, báo nhầm hoặc bỏ qua. Lịch sử ghi người thao tác, thời điểm và nội dung ghi chú theo hợp đồng tương ứng. Nhóm người của hành vi tụ tập vẫn giữ thông tin thành viên; nó khác với việc gom nhiều cảnh báo thành một hàng lịch sử.

Thao tác “Báo nhầm” là hình thức phản hồi có người tham gia trong phiên bản hiện tại. Chưa có giao diện sửa nhãn bbox, Thumbs Up/Down hoặc pipeline lấy phản hồi để tự huấn luyện mô hình. Đồng thời, số đối tượng đang hiện trên camera là số quan sát hiện thời; chưa có căn cứ coi đây là module đếm lưu lượng ra/vào theo đường cắt hoặc tổng số phương tiện duy nhất theo năm lớp.

### 1.4. Thiết kế Cơ sở Dữ liệu (Database Schema)

Cơ sở dữ liệu PostgreSQL sử dụng khóa chính số nguyên cho quan hệ nội bộ và UUID công khai cho tài nguyên giao tiếp qua API khi được định nghĩa. JSONB được dùng cho đa giác ROI, bbox, metadata, chi tiết hành vi và cấu hình có phiên bản. Thời gian nghiệp vụ dùng kiểu có múi giờ để hỗ trợ truy vết nhất quán.

**Bảng 5.1. Các bảng nghiệp vụ trong schema hiện hành.** Các trường dưới đây là trường tiêu biểu, không thay thế toàn bộ DDL hoặc migration.

| Bảng | Trường tiêu biểu | Chức năng và liên kết |
|---|---|---|
| `users` | `id`, `public_id`, `username`, `password_hash`, `role`, `is_active` | Tài khoản, phân quyền và tham chiếu tác nhân xử lý. |
| `cameras` | `id`, `public_id`, `name`, `source_type`, `source_uri`, `secret_ref`, `enabled`, `health_status` | Nguồn video và trạng thái quan sát; một camera có nhiều ROI, event và occurrence. |
| `rois` | `id`, `public_id`, `camera_id`, `name`, `rule_type`, `polygon`, `coordinate_space`, `rule_parameters`, `revision` | Vùng giám sát; tham chiếu `cameras.id`, lưu nhóm theo dõi/cấm và trạng thái bật. |
| `events` | `id`, `event_id`, `camera_id`, `roi_id`, `canonical_track_id`, `event_type`, `status`, `handling_status`, `confidence`, `bbox`, `risk_level` | Sự kiện an ninh; lưu mốc thời gian, evidence path, metadata, revision và thông tin xóa mềm. `group_id` tùy chọn giữ tương thích lịch sử. |
| `event_transitions` | `id`, `event_id`, `lifecycle`, `occurred_at`, `payload` | Lịch sử bản tin vòng đời của event; FK trỏ khóa số nguyên `events.id`. |
| `event_handling_transitions` | `id`, `event_id`, `from_status`, `to_status`, `handled_by_user_id`, `note`, `batch_operation_id` | Nhật ký xử lý sự kiện; liên kết tác nhân và thao tác nhóm cũ khi có. |
| `event_evidence` | `event_id`, `full_snapshot_path`, `bbox_at_capture`, `source_width`, `source_height`, `captured_at` | Bằng chứng toàn khung tại thời điểm chụp; khóa chính đồng thời là FK tới `events.id`. |
| `behavior_occurrences` | `id`, `occurrence_id`, `camera_id`, `roi_id`, `camera_session_id`, `kind`, `subject_key`, `observed_duration_ms`, `details` | Lượt hành vi; ROI có thể rỗng đối với luật toàn camera; lưu vòng đời, mức độ và trạng thái xử lý. |
| `behavior_handling_transitions` | `id`, `occurrence_id`, `actor_user_id`, `from_status`, `to_status`, `note` | Nhật ký xử lý hành vi; FK `occurrence_id` trỏ khóa nội bộ `behavior_occurrences.id`. |
| `alert_channels` | `id`, `public_id`, `name`, `channel_type`, `enabled`, `settings`, `secret_ref` | Kênh dashboard/Telegram/email, tham chiếu bí mật cấp ngoài mã nguồn. |
| `alert_deliveries` | `id`, `event_id`, `behavior_occurrence_id`, `channel_id`, `status`, `attempt_count`, `next_attempt_at`, `last_error_code` | Theo dõi gửi cảnh báo theo kênh, trạng thái thử lại và kết quả chưa xác minh. |
| `config_revisions` | `id`, `scope`, `scope_public_id`, `revision`, `config_version`, `config`, `checksum`, `is_active`, `created_by_user_id` | Cấu hình toàn hệ thống/camera/ROI có phiên bản, checksum và tác giả. |
| `event_groups` | `id`, `public_id`, `camera_id`, `roi_id`, `event_type`, `representative_event_id`, `merged_into_id` | Giữ dữ liệu và liên kết nhóm cảnh báo cũ; không phải đơn vị cảnh báo mới trong API 3. |
| `event_group_handling_operations` | `operation_id`, `requested_group_id`, `actor_user_id`, `expected_revision`, `request_checksum`, `result` | Bằng chứng thao tác nhóm cũ và tính lặp an toàn của lịch sử tương ứng. |

Schema có **14 bảng nghiệp vụ** nêu trên, ngoài bảng quản lý revision của Alembic. Hiện không có bảng `feedback` độc lập. Phản hồi báo nhầm được biểu diễn bằng trạng thái và nhật ký xử lý. `config_revisions.scope_public_id` là UUID đích theo scope, không phải khóa ngoại vật lý trực tiếp đến đồng thời cả hai bảng camera và ROI.

```mermaid
erDiagram
    users o|--o{ events : handled_by
    users o|--o{ events : deleted_by
    users ||--o{ event_handling_transitions : handles
    users o|--o{ behavior_occurrences : handles
    users ||--o{ behavior_handling_transitions : handles
    users ||--o{ config_revisions : creates
    users ||--o{ event_group_handling_operations : acts
    users o|--o{ event_groups : deleted_by
    cameras ||--o{ rois : contains
    cameras ||--o{ events : observes
    cameras ||--o{ behavior_occurrences : observes
    cameras ||--o{ event_groups : historical_groups
    rois ||--o{ events : detects
    rois o|--o{ behavior_occurrences : optional_zone
    rois ||--o{ event_groups : historical_groups
    events ||--o{ event_transitions : lifecycle
    events ||--o{ event_handling_transitions : handling_audit
    events ||--o| event_evidence : full_frame
    events o|--o{ alert_deliveries : security_delivery
    events o|--o{ event_groups : representative
    event_groups o|--o{ events : legacy_membership
    event_groups o|--o{ event_groups : merged_into
    event_groups ||--o{ event_group_handling_operations : requested_group
    event_group_handling_operations o|--o{ event_handling_transitions : legacy_batch
    behavior_occurrences ||--o{ behavior_handling_transitions : handling_audit
    behavior_occurrences o|--o{ alert_deliveries : behavior_delivery
    alert_channels ||--o{ alert_deliveries : routes
```

*Hình 5.2. ERD các bảng và khóa ngoại nghiệp vụ theo `models.py`. Tên cạnh diễn giải trường FK; các FK trỏ user xử lý có thể rỗng trước khi có thao tác. Chi tiết nullability, unique constraint và check constraint được quy định trong ORM/migration.*

Các ràng buộc cơ sở dữ liệu kiểm soát giá trị trạng thái, khóa sự kiện duy nhất, liên kết bằng chứng và quan hệ giữa lần gửi với chủ thể cảnh báo. Ví dụ, một bản ghi delivery không được đồng thời gắn cả event an ninh và occurrence hành vi. Những giới hạn này kết hợp với kiểm tra API để giảm sai lệch dữ liệu khi có bản tin lặp hoặc nhiều thao tác đồng thời.

## 2. Luồng Dữ liệu và Xử lý (Data Flow and Processing)

Luồng xử lý được chia thành luồng cấu hình, luồng suy luận liên tục, luồng lưu trữ cảnh báo và luồng hiển thị. Cách tổ chức này cho phép API tiếp tục phục vụ lịch sử trong khi AI xử lý nguồn video, đồng thời giảm việc truyền khung hình qua nhiều tầng HTTP.

1. **Thiết lập nguồn.** Người dùng đăng nhập. Quản trị viên khai báo camera, tạo ROI, chọn tham số và bật nguồn. Backend xác thực quyền, kiểm dữ liệu và lưu PostgreSQL.
2. **Xuất cấu hình.** Config exporter đọc dữ liệu quản trị và cấu hình hiệu lực, xuất snapshot runtime sang Redis. AI worker đọc bản cấu hình tương ứng để tạo hoặc cập nhật phiên xử lý.
3. **Thu nhận và suy luận.** Video Acquisition đọc khung hình MP4/RTSP. Predictor tiền xử lý và suy luận checkpoint; adapter trả bbox, class, confidence. ByteTrack và lớp quản lý trạng thái bổ sung canonical ID, điểm chân và lịch sử chuyển động.
4. **Đánh giá luật.** Event Detection và Behavior Analysis kết hợp ROI, thời gian, chuyển động và cấu hình để xác định start/update/end hoặc lượt hành vi. Các bộ đếm dùng mốc thời gian của luồng theo cơ chế hiện có, tránh coi mọi nguồn có cùng FPS.
5. **Ghi bằng chứng và phát thông điệp.** AI worker ghi JPEG, clip và metadata cần thiết vào volume media; xuất bản tin qua Redis. Dữ liệu Live mang định danh camera, phiên và sequence để ghép đúng ảnh với bbox/ROI.
6. **Lưu lịch sử và phân phối cảnh báo.** Event consumer kiểm bản tin và cập nhật PostgreSQL theo định danh gốc. Alert worker xử lý các lượt gửi theo cấu hình; dashboard realtime công bố cập nhật cho trình duyệt.
7. **Hiển thị và xử lý.** Frontend nhận thông báo SSE và đọc API để đối soát danh sách/chi tiết. Live tải JPEG và metadata, vẽ overlay trên canvas. Người vận hành xem ảnh/clip và cập nhật trạng thái; Backend lưu nhật ký thao tác tương ứng.

```mermaid
sequenceDiagram
    actor Admin as Quản trị viên
    participant UI as React và Nginx
    participant API as FastAPI
    participant DB as PostgreSQL
    participant CFG as Config exporter
    participant R as Redis
    participant AI as AI worker
    participant M as Volume media
    participant C as Event consumer
    Admin->>UI: Khai báo camera, ROI và cấu hình
    UI->>API: Gửi yêu cầu quản trị có xác thực
    API->>DB: Lưu dữ liệu hợp lệ
    API-->>UI: Kết quả thao tác
    CFG->>DB: Đọc cấu hình hiệu lực
    CFG->>R: Xuất runtime snapshot
    AI->>R: Đọc cấu hình camera
    loop Khung hình của nguồn được xử lý
        AI->>AI: Detection → ByteTrack → ROI và hành vi
        AI->>R: Cập nhật Live metadata
        AI->>M: Ghi ảnh Live và bằng chứng khi cần
        opt Đủ điều kiện cảnh báo
            AI->>R: Phát bản tin sự kiện/hành vi
            R->>C: Đọc Redis Stream
            C->>DB: Lưu hoặc cập nhật theo UUID
            C->>R: Công bố cập nhật dashboard
            R-->>API: Luồng cập nhật
            API-->>UI: SSE thông báo thay đổi
        end
    end
    UI->>API: Đọc metadata, ảnh, feed hoặc chi tiết
    API->>DB: Truy vấn lịch sử khi cần
    API->>M: Đọc ảnh/clip khi cần
    API-->>UI: JSON hoặc dữ liệu media
    Admin->>UI: Xác nhận, xử lý hoặc báo nhầm
    UI->>API: Cập nhật bằng UUID gốc
    API->>DB: Ghi trạng thái và audit
```

*Hình 5.3. Biểu đồ tuần tự luồng giám sát và xử lý cảnh báo. Sơ đồ diễn tả luồng logic, không biểu thị một transaction xuyên Redis, PostgreSQL và filesystem.*

Trang Giám sát trực tiếp hỗ trợ Full, 1, 4 và 8 camera, đồng thời cho phép mở camera riêng để quan sát chi tiết. Bbox, ROI và vệt được vẽ theo hệ tọa độ ảnh. Thông báo tải lại hoặc mất kết nối hiển thị trên vùng video đã dành sẵn kích thước; ảnh cũ được giữ trong thời gian thử tải lại nhằm hạn chế dịch chuyển bố cục.

Trong phạm vi thử CAM 01 tại 60381, sau khi có intrusion được backend xác nhận, bbox và vệt của track được giữ đỏ theo camera, phiên và toàn bộ canonical ID. Việc đối tượng rời ROI, sự kiện kết thúc hoặc được xử lý không tự xóa dấu đỏ của track còn tồn tại. Quy tắc hiển thị thử này không được mặc nhiên coi là đã áp dụng cho mọi camera ở bản 18082.

![Giao diện Live của bản thử 60381](assets/hinh-5-4-live.png)

*Hình 5.4. Giao diện Giám sát trực tiếp trên bản thử 60381: nhiều nguồn video, ROI, bbox, nhãn ID và bộ đếm hiện diện lâu. Ảnh lấy từ lượt kiểm thử trình duyệt có video thật; số camera được bật phản ánh thiết lập thử tại thời điểm chụp.*

![Chi tiết cảnh báo độc lập trên bản thử 60381](assets/hinh-5-5-event-detail.png)

*Hình 5.5. Danh sách và chi tiết cảnh báo trên bản thử 60381: bằng chứng, camera/ROI, định danh track, mức độ, trạng thái AI và các thao tác xác nhận, xử lý, báo nhầm, bỏ qua.*

Ảnh toàn khung đi kèm bbox tại thời điểm chụp giúp đối chiếu vị trí đối tượng với bằng chứng. Clip H.264/MP4 được API phục vụ để phát và tua trên trình duyệt. Bản ghi cũ có thể thiếu ảnh toàn khung hoặc media khả dụng; giao diện phải thể hiện trạng thái này thay vì tạo nội dung thay thế có thể gây hiểu nhầm.

## 3. Chiến lược Triển khai (Deployment Strategy — DevOps & MLOps)

### 3.1. Đóng gói Microservices với Docker & Docker Compose

Hệ thống sử dụng Docker Compose để khai báo các tiến trình ứng dụng, thành phần lưu trữ, mạng và volume. File Compose chính là `compose.yaml`; bộ bàn giao có Compose riêng trong `portable/compose.yaml`. Các chức năng ứng dụng được tách thành tiến trình/container vận hành riêng, dùng chung một số hợp đồng dữ liệu và PostgreSQL. Vì vậy, đây là kiến trúc nhiều dịch vụ được điều phối bằng Compose, chưa khẳng định các dịch vụ có khả năng mở rộng độc lập hoàn toàn như một nền tảng phân tán quy mô lớn.

| Service | Nhiệm vụ |
|---|---|
| `frontend` | Nginx phục vụ React và chuyển tiếp API/SSE. |
| `backend` | FastAPI cung cấp API xác thực, quản trị, lịch sử, media và realtime. |
| `ai-worker` | Đọc nguồn, suy luận GPU, tracking, đánh giá luật và ghi bằng chứng. |
| `event-consumer` | Tiếp nhận thông điệp AI và lưu/cập nhật dữ liệu nghiệp vụ. |
| `config-exporter` | Đồng bộ camera, ROI và cấu hình hiệu lực sang Redis. |
| `alert-worker` | Thực hiện lượt gửi dashboard/Telegram/email theo kênh đã cấu hình. |
| `postgres` | Lưu dữ liệu quan hệ và lịch sử. |
| `redis` | Cấu hình runtime, dữ liệu Live và stream thông điệp. |
| `migrate` | Chạy migration/bootstrap theo quy trình cài mới; là tác vụ hoàn tất rồi thoát. |

Các container trao đổi qua tên service trong mạng Compose. Trình duyệt chỉ cần truy cập cổng Web được cấu hình; PostgreSQL và Redis nằm trong mạng nội bộ của bộ triển khai. API và Nginx giao tiếp HTTP, ứng dụng và Redis dùng giao thức Redis, ứng dụng và PostgreSQL dùng kết nối cơ sở dữ liệu. Các named volume tách dữ liệu lâu dài khỏi vòng đời container; volume media được AI ghi và các dịch vụ đọc theo nhu cầu.

```mermaid
flowchart TB
    Browser[Trình duyệt] --> F
    subgraph NET[Mạng Docker Compose của một môi trường]
        F[frontend / Nginx] --> B[backend / FastAPI]
        B --> P[postgres]
        B --> R[redis]
        C[event-consumer] --> P
        C --> R
        X[config-exporter] --> P
        X --> R
        A[ai-worker / GPU] --> R
        W[alert-worker] --> P
        G[migrate / tác vụ một lần] --> P
    end
    P --- PV[(postgres-data)]
    R --- RV[(redis-data)]
    A --- MV[(media)]
    B --- MV
    W --- MV
    WT[Weights và video được cấp ngoài Git] --> A
```

*Hình 5.6. Sơ đồ triển khai container và các volume lưu trữ của FA26AI42.*

Các biện pháp đóng gói gồm khóa dependency bằng `uv.lock` và `package-lock.json`, ghi nhận version/image ID, healthcheck và heartbeat, chạy tiến trình ứng dụng bằng người dùng không có quyền root và hạn chế capability tại các service đã khai báo. Secrets được cấp qua môi trường riêng; gói source không chứa mật khẩu vận hành. `requirement.txt` là inventory môi trường, không phải file dùng trực tiếp cho `pip install -r`.

Bộ portable chuẩn bị các image được ghim, source AI/bundle/config tương ứng và weights riêng. Script setup tạo secrets mới ở máy nhận. Khi đã có đủ gói, image, Docker/GPU và model đúng hash, thao tác triển khai sử dụng các script của bộ bàn giao. Ví dụ, chạy tại thư mục `portable`:

```powershell
.\setup.ps1
.\start.ps1 -ImageArchive '<duong-dan-goi-images.tar.gz>'
```

Các lệnh trên yêu cầu archive và thành phần bàn giao thực sự tồn tại. Với image và `.env` đã chuẩn bị, lệnh Compose vận hành theo hướng dẫn bàn giao được dùng để khởi động dịch vụ. Chỉ một lệnh `docker compose up` không tự cung cấp weights riêng, video, secret hoặc GPU runtime còn thiếu. Gói di chuyển máy cũng không tự chứng minh đã được nghiệm thu trên một máy vật lý khác.

### 3.2. Tự động hóa Quy trình CI/CD

Repository được chủ dự án cung cấp là `TraiKay/fa26ai42`. Trong trạng thái source được đối chiếu, Git local đã được khởi tạo và cấu hình remote; chưa có commit ở nhánh `main`, chưa có thư mục workflow GitHub Actions trong source và chưa có lịch sử pipeline tự động được xác minh. Các script validation và quá trình triển khai local là nền tảng cho CI/CD, nhưng chưa đáp ứng đầy đủ bằng chứng một chu trình commit–test–build–push–deploy tự động.

Quy trình CI/CD dự kiến được tổ chức theo các giai đoạn sau.

1. **Kiểm tra source:** kiểm tra style/lint, TypeScript và hợp đồng dữ liệu.
2. **Kiểm thử:** chạy unit test, kiểm thử API/data và integration PostgreSQL/Redis trên môi trường riêng; GPU/model smoke được tách với điều kiện chạy rõ ràng.
3. **Đóng gói:** build image frontend, backend và AI; gắn tag theo commit và lưu digest.
4. **Registry:** đẩy image đã kiểm lên GHCR theo quyền được cấu hình.
5. **Triển khai:** runner trên máy Docker/GPU nhận commit tin cậy, triển khai project thử và chạy healthcheck/smoke.
6. **Lưu bằng chứng:** giữ run URL, log, báo cáo test, image digest và receipt triển khai để đối chiếu khi nghiệm thu.

Máy Docker/GPU hiện tại đã được chọn làm đích CD trình diễn. Việc đăng ký runner, quyền registry, workflow và chính sách rollback vẫn cần hoàn thiện. Phiên bản pipeline đầu tiên cần tránh tự triển khai mã chưa được nghiệm thu vào môi trường có dữ liệu đang sử dụng.

*Hình 5.7 chưa có dữ liệu thực tế để đưa vào bản này: lịch sử GitHub Actions thành công chỉ được bổ sung sau khi workflow của repository chạy thật. Không sử dụng ảnh mô phỏng hoặc lịch sử test local thay cho bằng chứng CI/CD.*

## 4. Khả năng Mở rộng và Bảo trì (Scalability and Maintenance)

### 4.1. Hệ thống Giám sát Vận hành và Ghi nhận Nhật ký (Monitoring & Logging)

Hệ thống hiện giám sát tình trạng hoạt động bằng Docker healthcheck và heartbeat của worker. API healthcheck kiểm kết nối PostgreSQL, Redis và endpoint HTTP; worker healthcheck kiểm thời gian kể từ heartbeat gần nhất. Nginx ghi access/error log, còn AI runtime xuất các bản ghi đo tốc độ xử lý và thông tin nạp mô hình. Các nhật ký này hỗ trợ phát hiện dịch vụ ngừng hoạt động, camera chậm, nguồn mất kết nối hoặc model không nạp đúng phiên bản.

Trong quá trình kiểm thử, các script đo tải sử dụng thông tin container và GPU để tổng hợp RAM, CPU, GPU/VRAM và FPS. Ở một đợt đo MP4 mô phỏng đã lưu, cấu hình 4 camera được theo dõi trong 30 phút và 8 camera trong 2 phút sau warm-up 30 giây. Sau khi ưu tiên khung mới, độ trễ tích lũy cao nhất theo timeline giảm từ 35,26 xuống 0,19 giây ở 4 camera và từ 90,18 xuống 0,73 giây ở 8 camera. Đây là số đo của đợt thử cụ thể với nguồn, phần cứng và tải đi kèm; chưa phải độ trễ từ camera tới màn hình trình duyệt hoặc số đo cho release mới nhất.

Không có bằng chứng dashboard Prometheus/Grafana đã vận hành trong deployment được đối chiếu. Hướng bổ sung hai công cụ này cùng exporter đã được chủ dự án duyệt, nhưng phần triển khai và nghiệm thu còn mở. Bộ chỉ số dự kiến bao gồm:

| Nhóm chỉ số | Nội dung và cách diễn giải |
|---|---|
| API | Số request, request/giây, tỷ lệ lỗi và phân bố latency theo route; xem p50/p95/p99 theo cửa sổ đo. |
| Container | CPU, RAM, số lần restart và trạng thái health theo service/project. |
| GPU | Mức sử dụng GPU, VRAM và tình trạng truy cập thiết bị trên đúng nền tảng Docker/WSL được triển khai. |
| AI/video | FPS nguồn và FPS xử lý, số khung bỏ qua, độ mới của frame/heartbeat và độ trễ theo timeline có định nghĩa rõ. |
| Sự kiện/cảnh báo | Backlog/pending, lỗi ingestion, trạng thái delivery và lỗi kênh gửi. |
| Lưu trữ | Dung lượng volume DB/Redis/media và tăng trưởng ảnh/clip theo thời gian. |

Đối với SSE, thời gian tồn tại của một kết nối dài phải được phân biệt với latency của một request REST thông thường. Tương tự, GPU utilization và FPS không đủ để suy ra độ chính xác phát hiện, còn coverage kiểm thử không thay thế precision/recall trên video có nhãn.

*Hình 5.8 chưa được chèn: dashboard monitoring tập trung chưa có bằng chứng triển khai. Sau khi hoàn tất, hình cần thể hiện dữ liệu thật, khoảng thời gian đo, đơn vị và đúng môi trường dịch vụ.*

Việc bảo trì bao gồm đối chiếu log/health khi có lỗi, kiểm soát tăng trưởng bằng chứng, sao lưu DB và xác minh khôi phục trước nâng cấp. Giữ nguyên volume media không tương đương với có một bản sao media độc lập. Các thử nghiệm dừng Redis, PostgreSQL hoặc AI cần chạy trên project cô lập để đánh giá backlog, tính lặp an toàn và khả năng phục hồi mà không gây tác động ngoài phạm vi thử.

### 4.2. Chiến lược Mở rộng Tải và Cập nhật Phiên bản Mô hình

#### a. Mở rộng số luồng camera và người dùng

Worker hiện hỗ trợ tối đa tám camera đang bật theo cơ chế phân bổ của runtime. Khả năng phục vụ thực tế phụ thuộc độ phân giải, FPS nguồn, độ phức tạp cảnh, khả năng GPU và các tác vụ ghi bằng chứng. Kết quả đo trước đây cho thấy ở tám nguồn gần 19 FPS, worker xử lý khoảng 7,5–8,1 FPS để ưu tiên độ mới. Vì vậy, việc hỗ trợ tám camera trên giao diện không đồng nghĩa suy luận đủ FPS nguồn trên mọi camera.

Khi tăng tải, hướng mở rộng gồm phân vùng camera cho nhiều AI worker, tách trách nhiệm ghi bằng chứng và tăng năng lực API theo kết quả đo. Nginx có thể được xem xét làm lớp cân bằng các API replica trong thiết kế mở rộng. Tuy nhiên, API/worker hiện chia sẻ trạng thái Redis, PostgreSQL, cấu hình và media; cần giải quyết phân công camera, consumer group, heartbeat và định danh trước khi nhân bản.

Đặc biệt, không thể chỉ tăng số replica AI rồi để tất cả cùng đọc toàn bộ camera. Mỗi camera cần có quyền sở hữu xử lý rõ ràng để tránh mở trùng nguồn, tạo phiên/ID và cảnh báo trùng. Media phải được truy cập nhất quán giữa các node nếu triển khai nhiều máy. Đây là hướng thiết kế tiếp theo, chưa phải khả năng scale-out đã nghiệm thu.

#### b. Quản lý và cập nhật trọng số

Phiên bản mô hình được nhận diện bằng artifact, SHA-256 và thông tin loader/runtime. Quy trình cập nhật đã áp dụng với checkpoint CoordAttn gồm kiểm tra file do chủ dự án cung cấp, đăng ký đúng custom layer, nạp và suy luận video trong môi trường thử, kiểm kết quả năm lớp, sau đó khởi động lại worker được chỉ định và đối chiếu nhật ký `model_loaded`. Trọng số cũ được giữ để phục vụ khôi phục theo quy trình.

Quá trình cập nhật cần triển khai đồng bộ weights, loader, class mapping, cấu hình và dependency tương thích. Khi cần thay schema DB, hợp đồng bản tin hoặc cấu trúc cấu hình, thay đổi phải được duyệt và version hóa trước áp dụng. Phiên camera mới sau restart là ranh giới của tracking; không nối ID giữa hai phiên chỉ để tạo cảm giác liên tục trên giao diện.

Phản hồi báo nhầm từ người vận hành có thể làm đầu vào cho việc rà luật, chọn cảnh cần gán nhãn và xây dựng tập đánh giá trong tương lai. Phiên bản hiện tại chưa tự động sửa nhãn hoặc huấn luyện lại từ phản hồi. Đánh giá một mô hình mới phải tách kiểm thử tích hợp, hiệu năng hệ thống và độ chính xác AI; chỉ thay model sau khi có bằng chứng phù hợp với mục tiêu triển khai.

## Nguồn đối chiếu của bản thảo

Các tài liệu dưới đây dùng truy vết nội bộ khi ghép chương vào báo cáo, có thể chuyển thành phụ lục hoặc danh mục tài liệu kỹ thuật theo quy định trình bày của nhóm.

1. [Mã ORM và khóa ngoại](../../backend/src/fa26ai42_backend/models.py); [loader](../../ai-worker/app/detection/model_loader.py); [detector](../../ai-worker/app/detection/detector.py); [ByteTrack adapter](../../ai-worker/app/tracking/tracker.py).
2. [Cấu hình AI](../../config/ai.yaml), [sự kiện](../../config/events.yaml), [hành vi](../../config/behaviors.yaml).
3. [Compose](../../compose.yaml), [Compose portable](../../portable/compose.yaml), [hướng dẫn bàn giao](../../README/DEPLOYMENT_GUIDE.md), [image pins](../../portable/image-pins.json).
4. [Hồ sơ triển khai cảnh báo độc lập và trạng thái dừng review](../../docs-ai/viec/task-individual-alerts-20261129.md); [IA4](../testing/individual-alerts-ia4-20261129.md); [bằng chứng thử model](../testing/coordattn-model-20261128.md).
5. [Kết quả đo tải và giới hạn phép đo](../testing/behavior-latest-frame-step6a.md); [kế hoạch MLOps/DevOps](../mlops-devops-stage2-20261129.md).
6. Hình 5.4 và 5.5 được sao chép nguyên ảnh từ lượt Chrome `infra/.runtime/individual-alerts-browser/trial-1795964286411`, lần lượt `live-full.png` và `security_event-detail.png`. Không tạo ảnh giao diện hoặc dữ liệu giả để thay bằng chứng thực tế.
