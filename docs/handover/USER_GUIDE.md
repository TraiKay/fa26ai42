# FA26AI42 — Hướng dẫn sử dụng

Ngày biên soạn: 29/11/2026. Áp dụng cho giao diện **cảnh báo từng sự kiện**, Dashboard API 3 và cấu hình sự kiện 3.

Tài liệu dành cho bảo vệ và quản trị viên. Mục tiêu là biết camera nào cần chú ý, mở đúng bằng chứng và ghi lại cách xử lý từng cảnh báo. Việc cài Docker, chuyển máy và khôi phục dữ liệu thuộc [hướng dẫn cài đặt](DEPLOYMENT_GUIDE.md).

**Địa chỉ trên máy đang triển khai:** bản chính `http://127.0.0.1:18082`, bản thử `http://127.0.0.1:60381`. Hai bản có dữ liệu và thiết lập riêng. Khi chuyển sang máy khác, dùng địa chỉ được người triển khai bàn giao; `127.0.0.1` luôn chỉ chính máy đang mở trình duyệt.

## 1. Bắt đầu một ca trực

1. Mở đúng địa chỉ bản cần sử dụng trên Chrome.
2. Nhập **Tên đăng nhập**, **Mật khẩu** do quản trị viên cấp, bấm **Đăng nhập**. Tài liệu không chứa tài khoản hoặc mật khẩu thật.
3. Trang **Giám sát trực tiếp** mở sau khi đăng nhập. Kiểm tra tên camera, hình ảnh và giờ **Khung hình lúc** dưới ảnh.
4. Chọn **Full · Tất cả camera** để kiểm tra tổng thể, rồi mở camera cần quan sát kỹ.
5. Mở **Sự kiện** để xem cảnh báo chưa xử lý. Nếu muốn nghe âm báo, tự bấm **Bật âm báo**; mặc định âm báo tắt.
6. Cuối ca, mở menu tên tài khoản ở góc trên bên phải, chọn **Đăng xuất**.

Sai thông tin đăng nhập thì nhập lại. Nếu báo không kết nối được, kiểm tra hệ thống với người triển khai. Khi phiên đăng nhập hết hạn, đăng nhập lại; không cần sửa camera hoặc cấu hình. Trang báo thiếu quyền có nghĩa là tài khoản không được phép thực hiện thao tác đó.

| Quyền | Bảo vệ (`user`) | Quản trị viên (`admin`) |
| --- | --- | --- |
| Xem Live, sự kiện, hành vi và bằng chứng | Có | Có |
| Xác nhận, xử lý, báo nhầm hoặc bỏ qua một cảnh báo | Có | Có |
| Quản lý camera, ROI, cấu hình và kênh cảnh báo | Không | Có |
| Ẩn một cảnh báo an ninh đã xử lý bằng **Xóa cảnh báo** | Không | Có, khi đủ điều kiện |

Giao diện hiện có hai khu vực vận hành **Giám sát trực tiếp**, **Sự kiện** và ba tab trong **Cài đặt**. Chưa có màn hình quản lý tài khoản trong giao diện đang bàn giao. Việc cấp tài khoản do người triển khai thực hiện bằng công cụ backend.

## 2. Giám sát trực tiếp

![Hình 1 — Camera wall trên bản thử 60381](images/live-full-trial.png)

*Hình 1 chụp bản thử lúc 21:58 ngày 29/11/2026, dùng sáu video giả lập. Đây là ảnh minh họa, không khẳng định bản chính có cùng camera, ROI hoặc ngưỡng thử.*

| Vị trí trong Hình 1 | Cách dùng |
| --- | --- |
| Hàng nút ngay trên camera | Chọn **Full**, **1 camera**, **4 camera**, **8 camera**; **Làm mới ảnh** yêu cầu tải lại ảnh và vùng giám sát |
| Tên ở đầu từng ô | Tên camera đã lưu; bấm tên hoặc vùng ảnh ở chế độ nhiều camera để mở chi tiết |
| Viền và nhãn trong ảnh | Loại đối tượng, ID tracking, ROI, hành vi và thời gian quan sát |
| Hai dòng dưới ảnh | Giờ chụp khung hình, số đối tượng và số vùng đang bật |
| Góc phải phía trên, chỉ admin | **Quản lý camera**, **+ Thêm camera** |

**Full** hiển thị mọi camera đang được xử lý, tối đa tám nguồn đang bật. Nếu có nhiều hơn tám camera bật, giao diện thông báo camera đang chờ; không xem đó là bằng chứng AI đang xử lý tất cả các nguồn đã lưu. **4 camera** có bộ chọn nhóm khi cần xem các nguồn tiếp theo. **8 camera** hiển thị tối đa tám nguồn; ít nguồn hơn thì không tạo thêm camera giả.

Ở chế độ **1 camera**, chọn camera bằng danh sách và xem panel cảnh báo/lịch sử riêng bên cạnh. Bấm một hàng cảnh báo để mở đúng sự kiện tương ứng trên trang Sự kiện. Đổi bố cục chỉ đổi cách quan sát, không tạo ID tracking mới.

### Đọc ID và màu trên ảnh

| Nhãn | Nghĩa |
| --- | --- |
| Người · ID 8 | `person`, hậu tố của `canonical_track_id` là `8` |
| Xe máy, Ô tô, Xe tải, Xe buýt | `moto`, `car`, `truck`, `bus` |
| Người trên xe máy | `person_moto`, nhãn kết hợp khi chức năng gộp được bật; không phải một class thứ sáu của model năm class |
| Phiên tracking mới | Camera đã chuyển sang phiên tracking mới; số ID nhỏ có thể bắt đầu lại |
| Nhãn vàng kèm thời gian | Hành vi đã được worker đánh dấu; thời gian quan sát tiếp tục được cập nhật |
| Trong ROI · tên vùng | Điểm đại diện của đối tượng nằm trong vùng; riêng nhãn vị trí này chưa chứng minh đã lưu một cảnh báo qua debounce |

ID chỉ có ý nghĩa trong **cùng camera và cùng phiên**. Hai camera đều có ID 1 không có nghĩa là cùng người. Video phát lặp hoặc worker khởi động lại có thể tạo phiên mới. Một người ra ngoài khung hình lâu rồi quay lại có thể nhận ID khác; hệ thống không nhận dạng danh tính người đó ngoài hình ảnh tracking hiện tại.

**Dấu đỏ giữ theo track:** áp dụng riêng CAM 01 có public ID `d7c668ac-da24-4d21-815e-026e28f4e6f9` tại hai origin đã duyệt **http://127.0.0.1:60381** và **http://127.0.0.1:18082**, khi bản chính đã nhận cấu hình CAM 01 từ bản thử. Chỉ sau khi backend xác nhận xâm nhập qua debounce, bbox và vệt của chính track đó được giữ đỏ trong phiên, kể cả đã ra khỏi ROI hoặc sự kiện đã kết thúc/được xử lý. Mất dấu ngắn rồi nối lại cùng canonical ID vẫn giữ dấu. Phiên mới hoặc canonical ID khác không nhận dấu cũ. Không tự áp dụng cho camera UUID khác, origin khác hoặc cổng portable khác.

Ảnh Live là các JPEG mới nhất do AI xuất ra, không phải phát trực tiếp toàn bộ khung hình của video gốc. FPS ghi trong cấu hình hoặc FPS của file không phải FPS AI/UI đã đo. Chữ thời gian được ghi sẵn trong video mẫu có thể khác giờ **Khung hình lúc** của hệ thống.

### Khi ảnh hoặc kết nối bị lỗi

- **Đang hiển thị ảnh trước đó. Hệ thống sẽ tự thử lại.**: ảnh mới chưa tải được, ảnh cũ được giữ lại. Đọc giờ dưới ảnh trước khi kết luận về hiện diện hiện tại.
- **Camera chưa có khung hình**: chưa có ảnh dùng được; kiểm tra camera đang bật và nguồn video.
- **Không tải được vùng giám sát**: ảnh có thể còn chạy nhưng lớp ROI chưa tải xong. Bấm **Làm mới ảnh** hoặc chờ tự thử lại.
- Thông báo nằm trên vùng video đã dành sẵn kích thước; việc xuất hiện/mất thông báo không được đẩy các ô camera lên xuống.

## 3. Hiểu các luật nghiệp vụ

Model tìm bbox và loại đối tượng; tracker giữ ID; luật nghiệp vụ mới quyết định có cần cảnh báo. Không suy ra có tội, có ý định lấy xe hoặc chắc chắn nguy hiểm chỉ từ một nhãn AI.

| Loại | Nói dễ hiểu | Phạm vi và điều kiện chính |
| --- | --- | --- |
| Xâm nhập (`intrusion`) | Đối tượng thuộc nhóm đang theo dõi xuất hiện ở nơi không được phép | ROI, dùng điểm chân bbox và qua thời gian chống nhiễu |
| Vi phạm vùng cấm (`restricted`) | Một loại đối tượng bị cấm đi vào vùng này | ROI, chỉ các nhóm bị cấm của chính vùng đó |
| Lảng vảng trong ROI (`loitering`) | Đối tượng ở trong vùng quá lâu, vẫn tính khi đang di chuyển trong vùng | ROI, đủ thời gian hiện diện; có công tắc bật/tắt luật ROI trong cấu hình Hành vi |
| Hiện diện lâu (`long_presence`) | Một người xuất hiện trong camera quá thời gian đặt trước | Toàn camera, hiện áp dụng cho class người; không cần ROI |
| Người ở gần xe (`person_near_moto`) | Có người ở gần một xe máy đang đứng trong vùng bãi xe, vào giờ đã bật | ROI phải được bật luật gần xe và có lịch; đủ thời gian xe đứng/người ở gần |
| Tụ tập tại chỗ (`gathering`) | Từ ba người trở lên đứng gần nhau đủ lâu và mức dịch chuyển đủ nhỏ | Toàn camera; nhóm đang di chuyển không tính như nhóm đứng tụ tập |

Các luật có thể chạy song song khi được bật. Mỗi ROI chỉ có một luật an ninh chính, còn luật gần xe là phần cấu hình Hành vi gắn với ROI. Hiện diện lâu và tụ tập có công tắc riêng theo camera. Một luật không tạo cảnh báo khi bị tắt, thiếu ROI cần thiết hoặc ngoài lịch hoạt động.

**Debounce** là chờ điều kiện tồn tại đủ lâu để tránh vừa chạm vùng đã báo. **Khoảng chờ kết thúc** cho phép mất điều kiện ngắn trước khi đóng lượt. **Cooldown** chống tạo lượt trùng của cùng track. Với config 3, hai người có canonical ID khác nhau đi vào cùng ROI cách nhau dưới 10 giây vẫn có thể tạo hai cảnh báo riêng khi đều đủ điều kiện; thời gian chờ của người trước không chặn người sau.

Trong cùng lượt, các bản tin bắt đầu/cập nhật/kết thúc cùng ID cập nhật một bản ghi. Quy tắc tạo lượt mới sau khi đi ra rồi quay lại tiếp tục theo vòng đời AI; không tự coi mỗi khung hình là một cảnh báo.

## 4. Xem và xử lý từng cảnh báo

![Hình 2 — Danh sách sự kiện độc lập và chi tiết xâm nhập trên 60381](images/security-event-trial.png)

*Hình 2: bộ lọc/chip ở bên trái; mỗi hàng là một sự kiện; phần bên phải là chi tiết của hàng đang chọn. Các dòng cùng camera, ROI, loại và ID hiển thị ngắn vẫn có thể là các lượt khác nhau. Đối chiếu mã cảnh báo và Thông tin kỹ thuật khi cần kiểm tra phiên.*

1. Mở **Sự kiện**. Chọn tab **Cảnh báo** để xem an ninh; chọn **Hành vi** để xem lịch sử hiện diện lâu, gần xe và tụ tập khi tính năng Hành vi được bật trong bản triển khai.
2. Chọn **Camera**, **Loại sự kiện** nếu cần. Chọn chip phù hợp:

   | Chip | Cách tính |
   | --- | --- |
   | Chưa xử lý | `new` và `acknowledged` |
   | Cao trở lên | Chưa xử lý, mức Cao hoặc Nghiêm trọng |
   | Hôm nay | Bắt đầu trong ngày hiện tại theo giờ Việt Nam |
   | Đã xử lý | Đã xử lý, Bỏ qua hoặc Báo nhầm |

3. Số trên chip đếm **từng bản ghi theo bộ lọc**, không đếm nhóm và không chỉ đếm số hàng đã tải. Cuộn và **Tải thêm** khi có trang tiếp theo.
4. Bấm một hàng. Kiểm tra loại, camera, vùng, đối tượng/ID hoặc thành viên tụ tập, thời gian và mức độ. Mã `SK-…` dành cho an ninh, `HV-…` dành cho Hành vi; mã hiển thị được kéo dài khi cần phân biệt các tiền tố trùng nhau đang được UI biết.
5. Mở **Tổng quan**, **Clip bằng chứng**, **Lịch sử** để xem ảnh, phát/tua clip và đọc lịch sử xử lý/gửi thông báo. **Thông tin kỹ thuật** chứa định danh đầy đủ và nút sao chép.
6. Chọn hành động cho **chính cảnh báo đang xem**, kiểm tra hộp xác nhận rồi xác nhận.

| Hành động | Dùng khi |
| --- | --- |
| Đã xác nhận | Bảo vệ đã thấy và tiếp nhận; cảnh báo vẫn thuộc Chưa xử lý |
| Đã xử lý / Xử lý | Đã hoàn thành xử lý ngoài thực tế |
| Báo nhầm | Đã kiểm tra và kết luận cảnh báo không đúng |
| Bỏ qua | Quyết định không xử lý lượt này; khác với kết luận AI báo nhầm |

Ghi chú hiện có cho thao tác xử lý sự kiện an ninh; nhập nếu cần. Form Hành vi hiện chưa có ô ghi chú riêng. Trạng thái xử lý cuối không có nút mở lại trong đợt bàn giao này.

**Trạng thái AI và trạng thái xử lý độc lập:** AI báo **Đã kết thúc** nghĩa là lượt quan sát đã đóng, không có nghĩa bảo vệ đã xử lý. Bảo vệ xử lý xong cũng không có nghĩa người/xe đã rời khỏi camera. Xử lý hoặc báo nhầm một hàng không thay đổi các sự kiện khác, kể cả cùng người, camera hoặc ROI.

Một cảnh báo an ninh được nhận diện bằng `event_id`; một lượt Hành vi bằng `occurrence_id`. **Tụ tập vẫn là một nhóm người thực tế** với các thành viên và `group_id` của lượt đó; việc bỏ gom cảnh báo không tách nhóm tụ tập thành một hàng cho từng người.

Nếu thao tác báo chưa xác nhận được kết quả, dùng **Kiểm tra trạng thái** hoặc tải lại chi tiết trước khi gửi lại. Không bấm lặp để cố tạo thêm lần xử lý. Nếu có xung đột, tải dữ liệu mới và kiểm tra quyết định đã lưu.

Các phím **J/K** chọn hàng, **Enter** mở, **A** mở xác nhận xử lý, **F** mở xác nhận báo nhầm chỉ hoạt động khi focus trong danh sách. A/F không lưu ngay. Khi đang nhập văn bản hoặc chọn ô lọc, tiếp tục dùng bàn phím bình thường.

### Ảnh, clip và liên kết

- Ảnh toàn khung có thể kèm bbox tại lúc chụp. Bản ghi chỉ có ảnh cắt sẽ ghi rõ ảnh cắt, không dùng tọa độ toàn khung để diễn giải ảnh cắt.
- Clip có thể chưa sẵn sàng khi sự kiện vừa bắt đầu. Chờ, dùng nút thử lại hoặc tải lại chi tiết; không xem thiếu clip là bằng chứng cảnh báo không tồn tại.
- Clip có controls để phát, dừng và tua. Luồng hiện tại ưu tiên clip bằng chứng; chưa có chức năng tua toàn bộ video nguồn tới mọi thời điểm.
- Liên kết cảnh báo mở đúng UUID gốc. Liên kết nhóm lịch sử cũ yêu cầu chọn từng sự kiện, không tự mở sự kiện đại diện hay xử lý cả nhóm. Sau đợt dọn lịch sử đã được chủ dự án duyệt, liên kết tới bản ghi cũ đã dọn có thể không còn đọc được trong hệ thống đang chạy.

### Xóa cảnh báo đã xử lý — chỉ admin

1. Vào tab **Cảnh báo**, chọn **Đã xử lý** và mở đúng sự kiện.
2. Nên chờ AI hiển thị **Đã kết thúc**; backend còn kiểm tra và chặn khi đối tượng vẫn có hiện diện hoạt động còn mới.
3. Bấm **Xóa cảnh báo**, đọc hộp xác nhận, chọn **Hủy** nếu chưa chắc, hoặc **Xác nhận xóa**.
4. Nếu dữ liệu đã thay đổi hoặc chưa rõ kết quả, đối soát trạng thái theo thông báo rồi kiểm tra lại.

Đây là **xóa mềm**: ẩn sự kiện khỏi danh sách mặc định, giữ dữ liệu audit và media. Không có nút xóa hàng loạt hay xóa Hành vi trong giao diện hiện tại. Việc dọn toàn bộ lịch sử theo yêu cầu chủ dự án là thao tác bảo trì có sao lưu riêng, không phải nút vận hành hằng ngày.

![Hình 3 — Mỗi occurrence là một hàng trong lịch sử Hành vi](images/behavior-occurrence-trial.png)

*Hình 3: bên trái có các lượt Hiện diện lâu và Người ở gần xe riêng biệt; bên phải là một occurrence với thời gian quan sát và trạng thái riêng. Nguồn ảnh là 60381, không phải thiết lập mặc định của mọi camera.*

## 5. Quản lý camera — admin

1. Tại Live chọn **+ Thêm camera** hoặc **Quản lý camera → Thêm camera**.
2. Đặt tên dễ phân biệt, ví dụ `CAM 01 · Cổng chính`.
3. Chọn nguồn **RTSP** hoặc **Video file (MP4)**, nhập nguồn, chọn **Bật camera**, bấm **Lưu camera**.
4. Quay lại Live, kiểm tra ảnh và giờ mới nhất. Sau đó mới vẽ ROI.

**Nguồn file phải là đường dẫn tương đối trong thư mục video đã mount vào worker**, ví dụ:

```text
bussiness-test/lang-vang/1795954871252_181015681728680741_8205407839574998137.mp4
```

Ví dụ trên dùng khi file thật đã có dưới thư mục media của máy triển khai và mount hiện tại cung cấp cùng đường dẫn cho worker. Không dán `D:\...`, UNC `\\wsl.localhost\...` hoặc `/home/...` vào ô này: Docker Linux không tự hiểu đường dẫn Windows/WSL của máy chủ. Cần đưa file vào thư mục video đã được người triển khai cấu hình, rồi nhập phần đường dẫn tương đối. Một video sao chép sang máy khác phải được bàn giao cùng cây thư mục tương ứng.

RTSP dùng `rtsp://...` hoặc `rtsps://...`. Không nhúng mật khẩu/token vào địa chỉ. Phần **Tùy chọn nâng cao** nhận tên biến môi trường làm tham chiếu bí mật; người triển khai phải thiết lập biến đó ở backend/worker.

Khi sửa camera, để trống nguồn và tham chiếu bí mật để giữ giá trị đang lưu. Đổi loại nguồn thì phải nhập nguồn mới. **Bỏ tham chiếu bí mật hiện tại** dùng để bỏ liên kết đã lưu. Có thể tắt camera để tạm dừng; **Gỡ** yêu cầu xác nhận và tắt/ẩn camera, giữ lịch sử. Không dùng Gỡ để thay cho dọn file video.

## 6. Vẽ ROI — admin

1. Vào **Cài đặt → Vùng giám sát**, chọn camera.
2. Bấm **Thêm vùng**, nhập tên rõ nghĩa như `Vùng cổng`, `Lối đi bộ`, `Bãi xe`.
3. Chọn một luật chính: Xâm nhập, Vi phạm vùng cấm hoặc Lảng vảng/hiện diện quá lâu trong ROI.
4. Chọn **Nhóm theo dõi** cho Xâm nhập/Lảng vảng, hoặc **Nhóm bị cấm** cho vùng cấm. Ba nhóm là người, xe hai bánh và xe bốn bánh.
5. Bấm lần lượt quanh biên vùng để thêm ít nhất ba đỉnh khác nhau có diện tích; hoặc nhập tọa độ X/Y theo phần trăm. Góc trái trên là 0%/0%. Dùng **Hoàn tác đỉnh cuối** hoặc **Xóa các đỉnh trong bản vẽ** khi cần vẽ lại.
6. Với luật Lảng vảng, nhập thời gian hiện diện lớn hơn 0 giây. Chọn **Bật vùng**, bấm **Lưu vùng**.
7. Mở lại form sửa để kiểm tra vùng đã lưu, rồi quay về Live và kiểm tra lớp ROI bám đúng ảnh.

Khi thiếu ảnh tham chiếu vẫn có thể vẽ trên lưới tọa độ. Tránh chọn đường biên quá sát vật cản hoặc nơi bbox thường bị cắt nếu đang thử luật bằng điểm chân. Tên ROI không được trùng trong cùng camera. Gỡ vùng sẽ tắt và ẩn vùng, giữ lịch sử.

## 7. Cấu hình ngưỡng và mức độ — admin

Mở **Cài đặt → Cấu hình**. Chọn **Toàn hệ thống**, **Camera** hoặc **Vùng giám sát**, rồi chọn đúng camera/ROI. Các ô hiển thị **số hiệu lực cụ thể** và **Bật/Tắt**; chỉ phần đã sửa được lưu thành revision. Không cần chép toàn bộ số mặc định vào mỗi camera.

1. Đọc đúng tên ô và đơn vị: giây, tỷ lệ hoặc ngưỡng.
2. Sửa một nhóm tham số nhỏ, bấm **Lưu revision** và chờ xác nhận.
3. Mở lại để kiểm tra giá trị đã lưu, rồi thử trên video. Việc lưu được cấu hình chưa tự chứng minh model phát hiện đúng.
4. Nếu có revision mới do người khác lưu, tải lại và đối chiếu trước khi ghi. Không ghi đè bằng bản nháp cũ.

### Bốn mức độ được đặt bằng tay

| Mức trên UI | Giá trị kỹ thuật | Ý nghĩa vận hành |
| --- | --- | --- |
| Thấp | `LOW` | Ít ưu tiên hơn theo quy định của đơn vị |
| Trung bình | `MEDIUM` | Cần quan sát theo quy định của đơn vị |
| Cao | `HIGH` | Ưu tiên kiểm tra; mặc định của các loại khi chưa đổi |
| Nghiêm trọng | `CRITICAL` | Ưu tiên cao nhất theo lựa chọn của quản trị viên |

Ở phạm vi toàn hệ thống, phần **Mức độ** có lựa chọn riêng cho Xâm nhập, Vùng cấm và Lảng vảng; bấm **Lưu mức độ**. Mức Hành vi được đặt trong **Cấu hình hành vi → Mức độ và kênh gửi**.

Mức đã lưu được chốt cho lượt mới; đổi cấu hình không đổi ngược mức của lịch sử. Điểm tương thích kỹ thuật 20/40/70/90 tương ứng bốn mức không phải phần trăm chắc chắn của model và không phải điểm tự suy luận ý định. Quyết định ưu tiên là do quản trị viên đặt theo loại sự kiện/hành vi.

### Cấu hình Hành vi

Mở mục thu gọn **Cấu hình hành vi**; bấm **Lưu cấu hình hành vi** cho phần này, không nhầm với nút Lưu revision của form tham số chung.

| Phạm vi | Mục hiện có |
| --- | --- |
| Toàn hệ thống | Defaults nối lại ID, hiện diện lâu, lảng vảng ROI, tụ tập, gần xe, lịch, bằng chứng, mức và kênh Hành vi |
| Camera | Nối lại ID, bật/ngưỡng hiện diện lâu, bật lảng vảng ROI, bật/ngưỡng tụ tập, khoảng mất dấu |
| ROI | Bật luật gần xe, tỷ lệ khoảng cách, thời gian xác nhận, thời gian xe đứng, mức xe dịch chuyển, lịch hoạt động |

**Thử hiện diện lâu:** chọn camera, bật **Hiện diện lâu**, đặt thời gian thử, lưu và để một người ở trong khung hình đủ lâu. Mặc định nguồn hiện tại là 60 giây; camera đã có override có thể khác. CAM 04 trên bản thử đã dùng 5 giây để dễ thử; không tự áp giá trị đó cho camera thật.

**Thử gần xe:** cần một ROI bao vùng bãi xe; chọn phạm vi ROI, bật **Luật gần xe**, thêm ít nhất một khung giờ và ngày hoạt động, lưu. Chỉ bật mặc định toàn hệ thống chưa tự biến mọi ROI thành bãi xe: ROI cần bật rõ ràng. Người chỉ đi ngang quá nhanh hoặc xe còn đang di chuyển có thể không đủ điều kiện. Luật này kiểm người ở gần xe, không nhận biết hành động ngồi lên xe, phá khóa hoặc quyền sở hữu xe.

**Lịch gần xe** tính theo giờ Việt Nam, không lấy chữ thời gian được in sẵn trong file video. Ví dụ chọn thứ Hai, 23:00–05:00 nghĩa là từ 23:00 thứ Hai đến trước 05:00 thứ Ba. Bắt đầu và kết thúc phải khác nhau. Để thử đủ cả ngày, có thể tạo hai khung phủ nhau cho tất cả các ngày: **00:00–12:00** và **12:00–00:00**. Khung sau đi qua nửa đêm; không dùng 00:00–00:00 vì cấu hình này bị từ chối.

**Thử tụ tập:** chọn camera, bật **Tụ tập**, đặt ngưỡng và giữ ít nhất ba người ở gần nhau, dịch chuyển nhỏ đủ lâu. CAM 07–08 bản thử dùng 5 giây; tham số thử này không thay thế việc hiệu chỉnh cho camera thật. Đám đông đang đi qua không đạt điều kiện nhóm đứng tại chỗ.

**Nối lại ID:** thời gian tìm lại tính bằng giây, khoảng cách theo tỷ lệ kích thước ảnh, giúp giảm phụ thuộc FPS/độ phân giải. Tăng ngưỡng quá rộng có thể nối nhầm hai người gần nhau. Đổi loại nhãn không được dùng để che hiện tượng ID switch; cần xem canonical ID và phiên trong Thông tin kỹ thuật khi đánh giá.

## 8. Kênh cảnh báo và âm thanh

Âm báo trên trình duyệt và Telegram/email là hai cơ chế khác nhau. Bấm **Bật âm báo** chỉ cấp phép phát âm trên Live/Sự kiện của trình duyệt đang dùng. Sau tải lại hoặc chuyển trang có thể cần kích hoạt lại để trình duyệt cho phép; lựa chọn đã nhớ không bảo đảm âm thanh đang phát.

Admin vào **Cài đặt → Kênh cảnh báo** để thêm tên kênh, loại Dashboard/Telegram/Gmail SMTP, bật/tắt, sửa và xem lịch sử. Người nhận, token và mật khẩu được người triển khai cấu hình ở backend bằng bí mật môi trường; form này không phải nơi nhập công khai bí mật.

1. Chỉ khi đã cấu hình người nhận thật và muốn gửi thật, chọn **Gửi thử** ở đúng kênh.
2. Đọc xác nhận, bấm **Xác nhận gửi thử**.
3. **Đã đưa vào hàng đợi** chưa có nghĩa người nhận đã nhận. Mở **Lịch sử**, bấm **Tải lịch sử mới nhất** để kiểm tra.
4. Lịch sử kênh phân biệt sự kiện an ninh, occurrence Hành vi và gửi thử; liên kết sự kiện/Hành vi mở đúng bản ghi. Chi tiết từng cảnh báo cũng có tab Lịch sử để xem giao nhận của chính nó.

| Trạng thái gửi | Cần hiểu |
| --- | --- |
| Chờ gửi | Đã có hàng đợi, chưa xác nhận gửi xong |
| Đang gửi | Worker đang xử lý một lần gửi |
| Đã gửi | Đã nhận kết quả thành công từ cơ chế gửi; không chứng minh người nhận đã đọc |
| Giới hạn tần suất | Giữ trong hàng đợi để thử sau, không tự coi là đã gửi |
| Thất bại | Xem mã kết quả và nhờ người triển khai kiểm tra cấu hình/kết nối |
| Chưa xác minh kết quả gửi (`uncertain`) | Đã bắt đầu gửi nhưng chưa rõ bên ngoài nhận hay chưa; hệ thống không tự gửi lại để tránh trùng |

Mỗi event/occurrence mới đủ điều kiện có lượt gửi riêng theo cấu hình kênh/mức độ. Replay hoặc update/end cùng ID không được tạo thêm một cảnh báo logic mới. Có trạng thái uncertain thì cần đối chiếu với kênh bên ngoài; giao diện chưa có nút tự gửi lại trường hợp này.

Đợt nghiệm thu được dẫn trong tài liệu này không gửi Telegram/email thật. Việc thấy Dashboard hoạt động không chứng minh SMTP, Telegram hoặc URL nhận từ máy bên ngoài đã được cấu hình và kiểm thành công.

## 9. Bài thử nhanh bằng bản ghi mới

Sau khi người triển khai đã dọn lịch sử có sao lưu và khởi động phiên AI mới, thực hiện trên camera/video thử:

- [ ] Live có ảnh mới, tên camera đúng, ROI bám ảnh; Full/1/4/8 và mở chi tiết đều dùng được.
- [ ] Hai người vào cùng ROI cách nhau dưới 10 giây, mỗi người đủ debounce: có hai `event_id`, hai hàng độc lập.
- [ ] Một người tiếp tục trong cùng lượt: update/end vẫn là một hàng.
- [ ] Mở hai hàng để đối chiếu ID, thời gian và clip; xử lý một hàng giữ nguyên trạng thái hàng kia.
- [ ] Hiện diện lâu đủ thời gian cho phép: nhãn vàng và thời gian tiếp tục đếm, có occurrence tương ứng.
- [ ] Gần xe: đúng ROI, lịch đang mở, xe đứng đủ lâu, người ở gần đủ thời gian.
- [ ] Tụ tập: ít nhất ba người ở gần và đứng tương đối yên đủ thời gian; có occurrence của nhóm thực tế.
- [ ] CAM 01 tại hai origin đã duyệt 60381/18082: sau intrusion đã lưu, ra ROI vẫn đỏ trong cùng track/phiên; phiên mới không nhận dấu cũ.
- [ ] Thử mất kết nối ảnh ngắn rồi phục hồi: ảnh cũ được giữ và layout ổn định.
- [ ] Admin có thể ẩn đúng một sự kiện đã xử lý, không làm mất sự kiện khác; bảo vệ không có nút xóa.

Không dọn lại dữ liệu, sửa ngưỡng trên toàn bộ camera hoặc gửi kênh thật chỉ để hoàn tất checklist. Ghi camera, giờ hệ thống, ID đầy đủ, thao tác đã làm và kết quả quan sát để người triển khai tái hiện.

## 10. Giới hạn cần biết khi đánh giá

- Chưa có video gắn nhãn nghiệm thu cho cả ba Hành vi; chưa có cơ sở công bố precision/recall, tỷ lệ báo nhầm hoặc ID-switch của video thật.
- Ảnh chụp và kiểm thử trình duyệt chứng minh luồng hoạt động, không chứng minh mọi trường hợp ngoài thực tế được nhận đúng.
- Mất hình, che khuất, bbox sai hoặc phân loại lẫn người/xe có thể làm ID đổi, ngắt thời gian hiện diện hoặc thiếu cảnh báo. Mất dấu quá cửa sổ nối lại không được bảo đảm cùng ID.
- Không có nhận diện khuôn mặt, biển số, danh tính chủ xe, hành vi phá khóa hoặc ngồi lên xe.
- Ngưỡng 5 giây và lịch cả ngày ở bản thử dùng để phát triển. Mỗi camera thật cần chọn ngưỡng và lịch phù hợp trước vận hành.
- Ảnh/clip cũ đã được giữ theo chính sách lưu trữ; giao diện không có trình duyệt kho media rời hoặc nút phục hồi lịch sử đã dọn. Cần người triển khai dùng bản sao lưu khi có yêu cầu khôi phục.

### Nguồn kiểm chứng của hướng dẫn

Ảnh trong tài liệu được copy nguyên bản từ lượt Chrome chỉ đọc trên 60381, thư mục `infra/.runtime/individual-alerts-browser/trial-1795964286411`. Lượt đó kiểm sáu nguồn JPEG, các bố cục, ảnh/clip an ninh và Hành vi phát/tua được, đổi VI/EN và màn hình rộng 390 px, không có page error. Hướng dẫn mô tả source UI đã kiểm; trạng thái cuối của bản chính và gói bàn giao xem biên bản triển khai đi kèm.

Tham chiếu kỹ thuật trong bộ bàn giao: [Dashboard API 3](../../source/docs/contracts/dashboard-api-v3.md), [hợp đồng cấu hình sự kiện](../../source/docs/contracts). Biên bản kiểm dấu đỏ riêng được lưu trong hồ sơ dự án, không tự coi là kết quả nghiệm thu trên máy nhận. Không dùng các đoạn hướng dẫn nhóm cảnh báo trong hồ sơ phát triển cũ cho giao diện cảnh báo độc lập này.
