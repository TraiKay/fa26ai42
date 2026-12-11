# Luồng xử lý AI và Logic nghiệp vụ giám sát an ninh (FA26AI42)

Tài liệu tổng hợp luồng xử lý trí tuệ nhân tạo dùng chung và 3 logic nghiệp vụ giám sát hiện hành của hệ thống **FA26AI42**, phục vụ viết báo cáo kỹ thuật / đồ án.

- **Bộ sơ đồ tương tác (Song ngữ Anh / Việt):** [docs/diagrams/index.html](../diagrams/index.html)
- **Bộ sơ đồ tương tác (English Only):** [docs/diagrams/en/index.html](../diagrams/en/index.html)

---

## 1. Tổng quan kiến trúc luồng xử lý AI dùng chung (`Shared AI Pipeline`)

![Sơ đồ luồng AI dùng chung (Song ngữ)](../diagrams/png/01-ai-pipeline.png)

> Bản tiếng Anh: [01-ai-pipeline.png (English)](../diagrams/en/png/01-ai-pipeline.png) · Bản HTML tương tác: [01-ai-pipeline.html](../diagrams/01-ai-pipeline.html)

Hệ thống xử lý video theo kiến trúc đường ống nối tiếp gồm 3 tầng: **Thu nhận & Nhận diện**, **Lọc nhiễu & Ổn định danh tính (ID)**, và **Đánh giá luật nghiệp vụ & Hiển thị trực quan**. Mọi camera dùng chung một luồng tiền xử lý trước khi rẽ nhánh vào từng bộ luật độc lập:

1. **Thu nhận khung hình (`Video Source`):**
   - Hỗ trợ hai loại nguồn đầu vào gồm tệp video lưu trữ (`MP4`) và luồng camera trực tiếp (`RTSP`).
   - Bộ đọc giải mã khung hình theo nhịp FPS nguồn và gắn dấu thời gian cho từng khung hình trước khi đưa vào mô hình AI.
2. **Nhận diện đối tượng (`YOLOv10n Detector`):**
   - Sử dụng mô hình `YOLOv10n` (vận hành chính qua định dạng tối ưu `ONNX Runtime`, có mô hình `.pt` gốc làm dự phòng) để phát hiện 5 lớp đối tượng gồm: **Người (`person`)**, **Xe máy (`moto`)**, **Ô tô (`car`)**, **Xe tải (`truck`)**, và **Xe buýt (`bus`)**.
   - Các lớp nhận diện được ánh xạ thành 3 nhóm nghiệp vụ phục vụ cấu hình luật: `Người` (`people`), `Xe hai bánh` (`two_wheelers`), và `Xe bốn bánh` (`four_wheelers`).
3. **Lọc chồng lấn khác lớp (`Cross-Class Filter`):**
   - Trong thực tế khu dân cư, người đi xe máy hoặc người đứng sát xe máy thường tạo ra các khung bao (`bounding box`) chồng lấn khiến detector có thể nhận diện nhầm một đối tượng thành cả Người và Xe máy.
   - Bộ lọc chồng lấn kết hợp thông tin lịch sử theo dõi để loại bỏ các khung bao trùng lặp nhiễu giữa Người và Xe máy, giữ lại kết quả sạch trước khi đưa vào bộ theo dõi.
4. **Theo dõi đa đối tượng theo từng lớp (`ByteTrack Tracker`):**
   - Áp dụng thuật toán `ByteTrack` được **tách pool theo dõi riêng cho từng lớp đối tượng** (`class-aware tracking`), ngăn chặn hiện tượng xe máy và người bị tráo đổi ID thô cho nhau khi di chuyển cắt ngang nhau.
5. **Ổn định ID và liên kết đối tượng (`TrackState & Recovery`):**
   - `TrackStateManager` chuyển đổi raw track ID của tracker thành **`canonical track ID`** ổn định gắn theo từng phiên chạy của camera (`camera session`).
   - Áp dụng cơ chế bầu chọn nhãn lớp theo chuỗi quan sát liên tiếp (giảm nhấp nháy nhãn giữa các loại phương tiện), khôi phục ID khi đối tượng bị che khuất tạm thời, và tổng hợp thực thể ghép **`person_moto`** (người điều khiển gắn liền với xe máy) cho bài toán phân loại phương tiện hai bánh.
6. **Phân giải chính sách & Đối chiếu vùng giám sát (`Policy & ZoneMatcher`):**
   - Quản trị viên cấu hình bật/tắt và phạm vi cho từng camera qua giao diện Cấu hình camera.
   - Cơ chế nạp chính sách động (`PolicyMailbox`) cho phép cập nhật phạm vi vùng giám sát theo từng luật ngay trong lúc camera đang chạy mà **không làm gián đoạn luồng video hay reset ID của các luật khác**.
   - Mỗi luật hỗ trợ 2 chế độ phạm vi: **ROI đã vẽ** (đa giác do quản trị viên thiết lập) hoặc **Toàn khung hình (`Full frame`)**. Vị trí đối tượng được xác định thông qua **điểm chân** (trung điểm cạnh đáy khung bao) để kiểm tra sự hiện diện trong vùng giám sát.
7. **Xuất sự kiện, bằng chứng & Hiển thị thời gian thực (`Redis & UI LiveOverlay`):**
   - Các bộ luật phát sinh sự kiện theo chu kỳ trạng thái (`start`, `update`, `end`), tự động trích xuất ảnh chụp và video bằng chứng, đẩy thông báo qua `Redis` tới `Backend` lưu trữ và đồng bộ lên màn hình Live/Stream.

---

## 2. Logic nghiệp vụ 1: Phát hiện Xâm nhập (`Intrusion`)

![Sơ đồ trạng thái luật Xâm nhập (Song ngữ)](../diagrams/png/02-intrusion-logic.png)

> Bản tiếng Anh: [02-intrusion-logic.png (English)](../diagrams/en/png/02-intrusion-logic.png) · Bản HTML tương tác: [02-intrusion-logic.html](../diagrams/02-intrusion-logic.html)

### 2.1. Mục đích và phạm vi áp dụng
Phát hiện ngay lập tức khi có **Người** hoặc **Xe hai bánh** đi vào khu vực cấm xâm nhập (cổng, sân riêng, hành lang kỹ thuật) hoặc toàn khung hình camera ngoài khu vực cho phép.

### 2.2. Chuỗi trạng thái xử lý
1. **Cổng kiểm tra phạm vi & nhóm (`Scope & Group Match`):** Chỉ xét các đối tượng thuộc nhóm được cấu hình giám sát (`people`, `two_wheelers`) trên các ROI Xâm nhập hoặc chế độ Toàn khung hình đang bật.
2. **Phát hiện vào vùng (`ROI Entry Detected`):** Ngay khi điểm chân đối tượng đi vào vùng giám sát, đối tượng đủ điều kiện xét xâm nhập tức thì mà **không cần thời gian tích lũy chờ (`dwell = 0s`)**.
3. **Xác thực đầu vào (`Entry Verification`):** Đối tượng cần duy trì sự hiện diện liên tục qua bước lọc nhiễu đầu vào (`1s`) nhằm loại bỏ các trường hợp nhận diện sai trong khoảnh khắc. Nếu thoát khỏi vùng trước thời điểm xác thực, ứng viên bị loại bỏ (`Ignored Candidate`) và không tạo sự kiện.
4. **Kiểm tra chống lặp (`Cooldown Check`):** Trước khi phát cảnh báo, hệ thống kiểm tra bộ đếm thời gian chống lặp (`10s`) gắn theo từng đối tượng tại vùng tương ứng; nếu vừa mới kết thúc cảnh báo trước đó chưa hết thời gian hồi, cảnh báo mới sẽ tạm bỏ qua để tránh làm loãng danh sách sự kiện.
5. **Kích hoạt cảnh báo (`Active Intrusion`):** Khi đạt đủ điều kiện, hệ thống:
   - Phát sự kiện bắt đầu (`start`) ở mức độ **Cao**, lưu ảnh chụp và video bằng chứng kèm khung ROI.
   - Liên tục gửi gói tin cập nhật trạng thái trong suốt thời gian đối tượng còn nằm trong vùng.
   - Đổi khung bao và nhãn nhận diện của đối tượng trên giao diện trực tiếp sang màu **Đỏ vi phạm (`#c62839`)**.
6. **Kết thúc & Giữ màu theo phiên (`Exit Grace Hold -> Ended · Sticky Red`):**
   - Khi đối tượng rời khỏi vùng giám sát, hệ thống trải qua bước xác nhận rời vùng ngắn để tránh tách một vụ việc thành nhiều cảnh báo rời rạc nếu đối tượng vừa lùi/quay lại vùng ngay sau đó.
   - Sau khi xác nhận rời vùng hoàn toàn, trạng thái sự kiện chuyển sang kết thúc (`end`), tuy nhiên **viền Đỏ `#c62839` vẫn tiếp tục bám theo đối tượng trong suốt phần còn lại của phiên** để bảo vệ dễ nhận biết đối tượng từng vi phạm.

---

## 3. Logic nghiệp vụ 2: Phát hiện Lảng vảng trong ROI (`Loitering in ROI`)

![Sơ đồ trạng thái luật Lảng vảng (Song ngữ)](../diagrams/png/03-loitering-logic.png)

> Bản tiếng Anh: [03-loitering-logic.png (English)](../diagrams/en/png/03-loitering-logic.png) · Bản HTML tương tác: [03-loitering-logic.html](../diagrams/03-loitering-logic.html)

### 3.1. Mục đích và phạm vi áp dụng
Nhận diện các trường hợp **Người** nán lại quá lâu bất thường trong khu vực nhạy cảm (cửa ra vào, bãi đỗ xe, khu vực quan sát hành lang) dù có thể vẫn đang đi lại trong khu vực đó.

### 3.2. Chuỗi trạng thái xử lý
1. **Cổng kiểm tra luật & nhóm (`Rule & People Gate`):** Luật chỉ kích hoạt khi được bật trên camera và mặc định chỉ theo dõi nhóm **Người (`people`)**; các phương tiện giao thông không kích hoạt luật này.
2. **Tích lũy thời gian hiện diện (`Dwell Accumulating`):**
   - Khi người bước vào vùng ROI, hệ thống bắt đầu cộng dồn thời gian hiện diện tính từ thời điểm vào vùng.
   - **Cho phép di chuyển bên trong vùng:** Khác với trạng thái đứng yên, người đi lại, đi vòng hoặc quan sát xung quanh bên trong đa giác ROI vẫn được tính tiếp thời gian tích lũy lảng vảng.
3. **Đặt lại bộ đếm khi rời vùng sớm (`Dwell Timer Reset`):** Nếu đối tượng đi ra khỏi vùng giám sát trước khi đạt ngưỡng thời gian (mặc định `30s`, quản trị viên có thể hiệu chỉnh riêng theo từng ROI), bộ đếm thời gian sẽ được xóa về `0` ngay lập tức để không cộng dồn nhầm cho lần đi qua sau.
4. **Xác thực & Chống lặp (`Entry Verification` & `Cooldown Check`):** Khi thời gian ở trong vùng vượt ngưỡng cho phép, đối tượng qua bước kiểm tra ổn định (`1s`) và kiểm tra chống lặp (`10s`) tương tự luật Xâm nhập.
5. **Kích hoạt cảnh báo (`Active Loitering`):** Phát sự kiện lảng vảng, lưu bằng chứng và chuyển khung bao đối tượng sang màu **Vàng cảnh báo (`#ffd34f`)**.
6. **Kết thúc & Giữ màu (`Exit Grace Hold -> Ended · Sticky Yellow`):** Khi đối tượng rời khỏi vùng và sự kiện đóng lại, **viền Vàng `#ffd34f` tiếp tục được giữ theo đối tượng trong suốt phiên quan sát** (chỉ bị ghi đè lên màu Đỏ `#c62839` nếu đối tượng đó đồng thời kích hoạt luật Xâm nhập).

---

## 4. Logic nghiệp vụ 3: Phát hiện Người ở gần xe máy (`Person Near Motorbike`)

![Sơ đồ trạng thái luật Gần xe máy (Song ngữ)](../diagrams/png/04-person-near-moto-logic.png)

> Bản tiếng Anh: [04-person-near-moto-logic.png (English)](../diagrams/en/png/04-person-near-moto-logic.png) · Bản HTML tương tác: [04-person-near-moto-logic.html](../diagrams/04-person-near-moto-logic.html)

### 4.1. Mục đích và phạm vi áp dụng
Giám sát tình huống **xe máy đang đỗ** bị người lạ lại gần tiếp cận và đứng nán lại lâu hơn mức bình thường (phục vụ phát hiện hành vi dò xét, trộm cắp hoặc tác động vào xe đỗ trong bãi/hẻm).

### 4.2. Chuỗi trạng thái xử lý
1. **Cổng bật luật & Khung giờ hoạt động (`Rule & Schedule`):**
   - Hỗ trợ cấu hình phạm vi theo từng ROI hoặc Toàn khung hình.
   - Cho phép thiết lập **khung giờ giám sát theo ngày trong tuần** (múi giờ địa phương, hỗ trợ cả khung giờ qua đêm) hoặc chế độ **Bật suốt (`Always on`)**. Ngoài khung giờ đã thiết lập, mọi theo dõi đang mở được đóng lại tự động.
2. **Kiểm tra xe máy trong vùng (`Vehicle in Scope`):** Xác định các xe máy đang có điểm chân nằm trong vùng giám sát.
3. **Xác nhận xe máy đỗ yên (`Parked Hold`):** Xe máy phải đứng yên ổn định tại vị trí đủ thời gian tối thiểu (`3s`) trước khi được xếp vào nhóm xe đang đỗ. Các xe đang chạy lướt qua vùng sẽ không kích hoạt bước tiếp cận.
4. **Phát hiện tiếp cận xe máy đỗ (`Moto Proximity`):** Theo dõi khi có đối tượng Người bước vào phạm vi gần xung quanh xe máy đang đỗ.
5. **Đếm ngược xác nhận (`Dwell Countdown`):**
   - Khi người duy trì trạng thái đứng gần xe máy đỗ, bộ đếm ngược bắt đầu chạy tới ngưỡng xác nhận (mặc định **`5s`**, cho phép quản trị viên **tùy chỉnh linh hoạt** trong phần Cấu hình camera).
   - Cơ chế này giúp loại bỏ người chỉ đi bộ lướt qua cạnh xe đỗ. Nếu người rời khỏi vùng lân cận hoặc xe máy bắt đầu di chuyển/ra khỏi vùng, bộ đếm chuyển về trạng thái đặt lại (`Reset Tracking State`).
6. **Cảnh báo & Tô màu đồng thời Xe + Người (`Active Near Moto -> Ended · Sticky Person`):**
   - Ngay khi hết thời gian đếm ngược, hệ thống phát cảnh báo hành vi `Người ở gần xe máy`, cập nhật bằng chứng định kỳ và chuyển màu **Vàng cảnh báo (`#ffd34f`) cho cả chiếc xe máy lẫn người tiếp cận** trên giao diện trực tiếp.
   - Khi người bước ra xa khỏi xe, sự kiện kết thúc: chiếc xe máy trở lại trạng thái màu bình thường, còn **người tiếp cận vẫn giữ viền Vàng `#ffd34f` theo suốt phiên** để hỗ trợ theo dõi hành vi tiếp theo. (Cảnh báo đang bật cũng tự đóng nếu xe rời đi, tắt luật hoặc hết khung giờ).

---

## 5. Quy tắc thống nhất màu sắc & Giữ dấu vi phạm trên giao diện (`LiveOverlay`)

Để bảo vệ quan sát trực quan trên cả màn hình **Giám sát trực tiếp (`Live`)** lẫn màn hình **Stream toàn khung (`/stream`)**, hệ thống áp dụng bảng màu phân cấp nghiêm ngặt và cơ chế giữ màu bám theo đối tượng (`Sticky Track Highlight`):

| Cấp độ | Mã màu | Trạng thái áp dụng | Quy tắc duy trì theo phiên |
|---|---|---|---|
| **Mức 1 — Vi phạm** | `#c62839` (Đỏ) | Luật **Xâm nhập** | Khi đã kích hoạt, màu Đỏ bám theo đối tượng suốt phiên ngay cả khi đã rời khỏi ROI; **không bị hạ cấp** về Vàng hay Xanh. |
| **Mức 2 — Cảnh báo** | `#ffd34f` (Vàng) | Luật **Lảng vảng** và **Người ở gần xe máy** | Với Lảng vảng: giữ Vàng theo người suốt phiên. Với Gần xe máy: tô Vàng cả xe máy + người khi đang tiếp cận, và giữ Vàng theo người sau khi tách ra. |
| **Mức 3 — Bình thường** | `#67f5c2` (Xanh ngọc) | Đối tượng chưa kích hoạt cảnh báo/vi phạm | Hiển thị mặc định trước khi đạt ngưỡng xác thực hoặc khi không thuộc luồng cảnh báo. |

**Thứ tự ưu tiên hiển thị:** `Vi phạm (#c62839)` > `Cảnh báo (#ffd34f)` > `Bình thường (#67f5c2)`.

