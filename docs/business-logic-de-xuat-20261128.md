# Phân tích đề xuất business logic mới — chưa triển khai

Ngày28/11/2026. Người dùng muốn: ổn định thời gian theo FPS; hiện diện lâu trong toàn camera thì vàng/kèm thời lượng; người tiếp cận xe trong ROI theo lịch nhạy cảm thì highlight xe; từ3người gần nhau đủ lâu thì vàng/kèm thời lượng nhóm.

Đây là phân tích và hướng đề xuất. Không sửa code, DB, Event JSON, config, dependency hoặc restart. Các mốc gợi ý chưa là cấu hình đã duyệt. Không coi ví dụ “30 phút” là ngưỡng mặc định đã chốt.

## 1. Thời gian và FPS

Ý muốn đồng nhất giữa video FPS cao/thấp là đúng. Nhưng cần làm rõ đơn vị: số frame=FPS/10 tương đương0,1giây, FPS/5 tương đương0,2giây. Ví dụ30frame cố định ở30FPS là1giây, ở5FPS là6giây. Cửa sổ0,1–0,2giây có thể quá ngắn và còn ngắn hơn khoảng cách hai frame ở nguồn4FPS.

Đề xuất lưu ngưỡng theo giây, ưu tiên timestamp từng frame, không lấy FPS hiển thị trình duyệt để tính. Có thể thử cửa sổ nối lại1giây trước, điều chỉnh bằng video có nhãn; không hứa hết ID switch. FPS nguồn/đọc và FPS AI xử lý đo riêng để biết tải, không dùng FPS suy luận chậm để làm thời gian nghiệp vụ dài/ngắn đi. MP4 dùng thời gian nguồn; realtime dùng đồng hồ đo khoảng thời gian không nhảy lùi; lịch đêm dùng đồng hồ lịch có timezone riêng. Không cộng khoảng mất camera dài thành hiện diện được xác nhận.

Cần rà cả ByteTrack buffer, ID recovery, class voting15quan sát, ghép person_moto5frame và tách10frame; chỉ đổi một ngưỡng không đồng nhất toàn pipeline. Không sửa nội bộ tracker tùy tiện; kiểm tra nhịp update và clock ở seam/adapters bằng nhiều FPS.

Khoảng80pixel là vấn đề khác: đổi FPS không làm khoảng cách đồng nhất. Dùng tọa độ chuẩn hóa/độ lớn người-xe để khởi đầu và hiệu chỉnh theo từng camera; tỷ lệ theo kích thước ảnh chỉ khắc phục đổi độ phân giải, chưa giải quyết phối cảnh. Nếu cần đơn vị mét phải có hiệu chuẩn mặt đất; không gọi pixel là mét.

## 2. Hiện diện lâu trên toàn khung hình

Mô tả của người dùng là luật hiện diện lâu trong camera. Đề xuất tên UI “Hiện diện lâu”, giữ mã/tên mới ở mức dự thảo; loitering theo ROI hiện tại chưa tự thay cấu trúc hoặc đổi nghĩa lịch sử.

Theo từng canonical track/session: xác nhận có mặt → đếm từ lúc bắt đầu hiện diện → vượt ngưỡng admin đặt → bbox vàng và “Hiện diện lâu · 00:30:12” → tiếp tục đếm trong cùng episode, không tạo event mới mỗi giây. Thời lượng là tổng từ lúc có mặt, không chỉ phần vượt ngưỡng. Nếu muốn có thể thêm thời lượng vượt ngưỡng ở chi tiết.

Mất dấu ngắn: giữ episode trong grace, ghi rõ thời gian gián đoạn; không cộng khoảng chưa quan sát thành thời gian được xác nhận. Mất quá grace: kết thúc episode; không âm thầm cộng sang ID mới/camera khác/MP4 vòng mới/restart. ID switch chưa phục hồi đáng tin thì ghi hạn chế, không ghép chỉ để timer đẹp. Nhãn lúc mất dấu phải thể hiện mất dấu, không vẽ bbox cũ như đang đo mới.

Người/xemáy/ôtô đứng lâu có ý nghĩa khác nhau. Xe đỗ lâu trong bãi thường bình thường; đề xuất bắt đầu nhóm người, các nhóm khác bật riêng. Phải chốt đây có là theo dõi người đang làm việc bình thường hay có vùng loại trừ. Người dùng chưa chốt phạm vi đối tượng/ngưỡng.

## 3. Người tiếp cận xe trong giờ nhạy cảm

Khối điều kiện: ROI bãi xe bật + luật bật + đang trong lịch nhạy cảm + xe máy được quan sát đủ ổn định như xe đang đỗ + người vào vùng lân cận xe và giữ đủ khoảng xác nhận. Ngưỡng gần/ổn định/giữ/kết thúc đều cần cấu hình và hiệu chỉnh; chưa gán số mặc định.

Đề xuất highlight bbox xe và nhãn “Người tiếp cận xe · 00:00:08”, có ID người/xe để bảo vệ xem. Giai đoạn1 hỗ trợ quan sát bằng bbox/quỹ đạo; không kết luận trộm, không nhận chủ xe. Tín hiệu mạnh hơn nếu từ xa tiến tới, dừng cạnh xe, sau đó người–xe di chuyển cùng; vẫn chỉ là gợi ý, không chứng minh ý định.

YOLOv10 hiện xuất bbox/class, không có pose/tư thế đã kiểm chứng. person_moto là association theo hình học, không là ground truth ngồi lên xe. Muốn tách “ngồi/dắt/đứng cạnh” đáng tin hơn cần mở nhánh đánh giá model/tư thế hoặc dữ liệu hành vi, có phê duyệt; không tự cài/thêm model/train.

Không để ghép person_moto làm người biến mất khỏi luật tiếp cận/tụ tập. Giữ base person/moto để phân tích và chỉ gộp ở nơi cần thiết; cùng người không đếm hai lần. Nhiều xe sát nhau cần xử lý mơ hồ, không ép ghép một xe bất kỳ. Bbox chồng do góc quay không chứng minh người chạm vào xe.

Lịch hỗ trợ bật/tắt, từng ROI, nhiều khoảng nếu cần; ví dụ23:00–05:00 phải qua nửa đêm, timezoneAsia/Saigon, quy ước ngày áp dụng rõ. Thử video ban ngày cần đồng hồ mô phỏng được chỉ định; không tự đọc giờ in trên ảnh hoặc sửa giờ máy. Ngoài lịch thì không sinh episode mới của luật này; hành vi episode đang active khi hết lịch cần chốt kết thúc theo lý do lịch, không tiếp tục vô hạn.

Chủ xe lấy xe đêm, bảo vệ đi tuần, người đi ngang và góc che khuất là các trường hợp dễ báo dư. Cho phép chấp nhận/ghi báo nhầm sau kiểm tra, không coi người hợp lệ chỉ từ quần áo hoặc model tự đoán.

## 4. Tụ tập từ3người

Điều kiện cơ bản: ít nhất3người khác nhau, gần nhau, ở cùng khu vực đủ thời gian. Đếm canonical person ở lớp nền, không đếm bbox/semantic lặp hoặc xe thành người.

Đề xuất vẽ viền vùng nhóm và bbox người màu vàng; nhãn “Tụ tập · 4 người · 00:30:12”. Thời gian nhóm và thời gian riêng mỗi người là hai số khác nhau; người vừa gia nhập không được gán30phút chỉ vì nhóm tồn tại30phút.

Chỉ kiểm tra camera luôn có3người là chưa đủ: ba người ở ba góc khác nhau không là nhóm, người ra/vào liên tục không tự chứng minh cùng nhóm tụ tập. Tránh chuỗi A gầnB, B gầnC nhưng A cách xaC: nhóm cần giới hạn độ trải rộng/khoảng cách trong nhóm, không chỉ nối mọi cặp gần.

Đề xuất ID nhóm ổn định khi ít người vào/ra; khi dưới3 thì qua grace trước khi đóng; khi phần lớn thành viên bị thay thì không nối timer nhóm cũ một cách vô hạn. Cần chốt cách giữ nhóm trước khi hiện thực: cùng3người tối thiểu, nhóm có lõi ổn định, hay chỉ mật độ trong một vùng. Đây là các luật khác nhau.

Cần chốt nhóm di chuyển cùng nhau có tính không. Nếu mục tiêu là tụ tập đứng tại một khu, nên có điều kiện lưu lại quanh khu vực; nếu tính mọi nhóm gần nhau đủ lâu, gia đình đi cùng/đám người xếp hàng cũng có thể vàng. Không mặc định tụ tập là hành vi xấu hoặc suy đoán nội dung giao tiếp từ khoảng cách.

## 5. Highlight, mức độ, sự kiện và tài nguyên

Màu vàng ở các luật này là chỉ dẫn quan sát theo yêu cầu, không tự gán risk MEDIUM hoặc thay4mức manual hiện có. Nếu nhiều luật cùng đúng, giữ đầy đủ nhãn; quy tắc ưu tiên màu cần rõ để viền vàng không che cảnh báo mức cao hơn. Highlight xe, người và nhóm là các đích hiển thị khác nhau.

Đề xuất tách trạng thái highlight Live khỏi chính sách lưu event/gửi Telegram-email. Một episode phát start một lần, update có giới hạn tần suất và end khi hết điều kiện; không mỗi giây mộtevent/notification. Luật phát hiện từng đối tượng không nên kế thừa cooldown vùng10giây làm mất người/cặp/nhóm thứhai. Hạn chế gửi kênh nên ở tầng delivery, còn nhóm UI tổ chức các lần đã lưu.

Code hiện EvidenceManager giữ frame trong `_ActiveClip.frames` suốt episode. Nối sự kiện30phút vào đây có thể tăng RAM lớn và tạo clip dài/đợi mãi chưa đóng. Cần chốt clip ngắn quanh thời điểm vượt ngưỡng, giới hạn độ dài hoặc ghi chia đoạn ra đĩa; thời lượng metadata vẫn tiếp tục. Luật mới chưa được phép ghép ngay vào cơ chế cũ như thể đã an toàn cho episode dài.

Cũng cần rà TTL/prune track/association/group và lịch sử vệt; không giữ lịch sử vô hạn trongRAM chỉ để hiển thị timer. Restart hiện bắt đầu phiên mới; giữ timer qua restart nếu muốn là yêu cầu riêng về persist/khôi phục.

## 6. Kiểm thử nên có trước khi chốt

- Cùng nội dung/thời gian ở4/5/15/30FPS và khi bỏ frame: mốc hiện diện/đếm thời gian phải nhất quán trong độ phân giải lấy mẫu, không hứa số frame thấp cho kết quả giống hệt số frame cao.
- Đổi640×360/1920×1080, người xa/gần: kiểm tra ngưỡng khoảng cách và lỗi ghép ID/ghép xe.
- Người rời/che ngắn/che dài/đổiID/cameraoffline/MP4EOF-loop/restart: timer kết thúc/gián đoạn có căn cứ.
- Lảng vảng threshold±1frame, người đi qua/ởlâu, xe đỗ lâu, hai người thay nhau đứng chỗ: không chuyển thời gian cho sai đối tượng.
- Bãi xe trước/đúng/sau giờ; lịch qua nửa đêm; chủ xe lấy xe, người đi ngang, người đứng cạnh nhiều xe, xe đang di chuyển.
- Tụ tập2/3/4người; ba góc xa nhau; chuỗi gần; nhóm đi ngang/đứng yên; người vào/ra/đổi phần lớn thành viên.
- Video30–60phút: đoRAM/GPU/độtrễ/timer, không suy smoke120frame thành đạt theo dõi30phút.
- Đánh dấu nhãn người/cặp/nhóm và khoảng thời gian để đo báo dư/bỏ sót/độtrễ/sai số thời lượng; chưa có nhãn thì không tuyên bố accuracy.

## 7. Phạm vi và câu hỏi còn mở

Trước triển khai phải trình cụ thể schemaDB (nếu cần), eventtypes/payload/version và cấu trúcconfig mới rồi xin duyệt, đúng yêu cầu trước của chủ dự án. Chưa đặt tên kỹ thuật như thể đã chốt. Giữ bản giải thích hiện có làm lịch sử, không sửa thành luật mới đã chạy.

Cần chốt: cửa sổ nốiID bằng giây; hiện diện lâu áp dụng đối tượng nào/ngưỡng và thay hay song song ROI; lịch bãi xe/đích tín hiệu; tụ tập phạm vi/nhóm di chuyển/thành viên; có lưu/gửi kênh cho các luật này không. Không yêu cầu quyết định con số khoảng cách trước khi xem video; có thể duyệt cơ chế hiệu chỉnh trước.

## 8. Căn cứ

Code dự án: ai-worker/app/tracking/track_state_manager.py (`_recover`,classvote,person_moto); video/source.py (frame_number/source_time_seconds,POS_MSEC,FPS,latest-frame RTSP); runtime.py (clock/loop/session); media/evidence_manager.py (`frames.append` suốt activeclip); config hiện có và docs/business-logic-hien-tai.md.

- OpenCV mô tả FPS và vị trí video theo millisecond là hai thuộc tính khác nhau: https://docs.opencv.org/4.x/d4/d15/group__videoio__flags__base.html . Đây là tham khảo API, không phải đã nâng phiên bản dự án.
- ByteTrack là phương pháp nối detection/tracklet; không xem việc nối bbox là nhận diện danh tính hoặc hiểu ý định: https://www.ecva.net/papers/eccv_2022/papers_ECCV/html/315_ECCV_2022_paper.php .
- Pose estimation trả keypoints; model detect hiện tại của dự án chưa cung cấp tín hiệu tư thế đã được kiểm chứng: https://docs.ultralytics.com/tasks/pose/ . Không đề xuất cài model từ trang này ngay.
