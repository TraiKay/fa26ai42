# Business logic hiện có — giải thích bằng lời dễ hiểu

Đối chiếu code và đọc cấu hình thực trên18082 ngày28/11/2026. Đây là mô tả hệ thống đang có, chưa phải bản yêu cầu bổ sung. Chỉ đọc và viết tài liệu; không sửa code, cấu hình, dữ liệu nghiệp vụ hoặc restart.

## 1. Hệ thống đang làm những việc gì?

Cứ hiểu là có nhiều người làm việc nối tiếp nhau. Model nhìn ảnh và nói “ở đây có người, ở kia có xe máy”. Tracker nối các lần nhìn thấy lại để nói “đây vẫn là chiếc xe lúc nãy”. Bộ luật kiểm tra người/xe đó có nằm trong vùng cần theo dõi không và đã ở đó đủ lâu chưa. Sau cùng mới lưu sự kiện, bằng chứng và đưa lên màn hình cho người vận hành xử lý.

Luồng hiện có:

`Video → nhận diện → theo dõi ID → ổn định loại/ID → ghép người–xe máy → xét ROI → xét luật/thời gian → sự kiện → bằng chứng/DB → nhóm cảnh báo/UI/kênh gửi`

Model không tự hiểu người lạ, chủ nhà, ý định xấu, người được phép hay giờ được phép. Code phía sau mới quyết định vi phạm theo những gì quản trị thiết lập.

## 2. Model nhận ra được những gì?

Model hiện tại là YOLOv10 do chủ dự án cung cấp, có2 lớp CoordAttn và5 class:

| ID model | Tên code | Tên dễ hiểu | Nhóm dùng cho luật |
|---|---|---|---|
|0|moto|Xe máy|Xe hai bánh|
|1|truck|Xe tải|Xe bốn bánh|
|2|bus|Xe buýt|Xe bốn bánh|
|3|person|Người|Người|
|4|car|Ô tô|Xe bốn bánh|

“Xe bốn bánh” là tên nhóm nghiệp vụ đang dùng chung cho car/truck/bus, không phải hệ thống đếm số bánh thực tế. Xe đạp, thú nuôi, té ngã, vũ khí, khuôn mặt, biển số không thuộc5 class này.

Mỗi lần nhìn một ảnh, model trả về loại đối tượng, khung bao bbox và điểm tin cậy. Ví dụ “person, khung ở vị trí này, confidence0.82”. Điểm đó không phải mức nguy hiểm82/100 và cũng không chứng minh model đúng82% ngoài đời.

Ngưỡng nhận diện hiện tại là0.25. Kết quả thấp hơn ngưỡng này bị lọc ở bước model. Tham số IoU truyền vào Ultralytics là0.45; không gọi đây là “độ chính xác45%” hoặc bảo đảm mọi bbox YOLOv10 đều qua cùng cách lọc trùng.

CoordAttn là phần kiến trúc nằm trong model đã huấn luyện. Code đăng ký class giúp khôi phục và chạy đúng checkpoint; nó không tự thêm luật xâm nhập hoặc tự làm model học thêm. Chưa có đánh giá có nhãn để khẳng định model mới chính xác hơn model cũ. YOLOv8 thử riêng chưa dùng trên Live; fallback YOLOv8/11 trong cấu hình hiện tại đang tắt.

## 3. Vì sao đối tượng có ID và giữ được ID?

Model nhìn từng ảnh. ByteTrack cố nối vị trí qua nhiều ảnh để giữ dấu cho cùng đối tượng. Sau đó TrackStateManager quản lý canonical ID riêng để giảm việc ID nhảy khi tracker mất dấu ngắn.

Hiện tại ByteTrack dùng ngưỡng high0.5, low0.1, tạo track mới0.6, buffer30frame, match0.8. Các số này là tham số ghép/theo dõi, không phải phần trăm chắc chắn cùng một người. Ngưỡng low0.1 không có nghĩa model gửi mọi bbox0.1 vào tracker: detector phía trước đã lọc ở0.25.

Loại đối tượng được bỏ phiếu theo15quan sát gần nhất để giảm nhấp nháy “ô tô → xe tải → ô tô”. Khi hòa phiếu, ưu tiên giữ loại đang ổn định nếu loại đó còn nằm trong nhóm hòa. Vì vậy nhãn loại có thể đổi chậm hơn một kết quả nhận diện đơn lẻ; ID vẫn bám canonical track.

Nếu có raw ID mới, code thử nối với track cũ chưa được gán cho đối tượng khác trong lượt đó, với các điều kiện:

- Track cũ được thấy cách không quá30frame.
- Class hiện tại phải khớp class ổn định của track cũ.
- Bbox chồng lấn IoU ít nhất0.3 **hoặc** hai điểm chân cách không quá80pixel.
- Nếu nhiều ứng viên, ưu tiên IoU tốt hơn rồi khoảng cách gần hơn.

Không nối được thì tạo canonical ID mới. Đây là suy luận theo hình học và thời gian, không nhận diện danh tính thật; vẫn có thể đổi ID hoặc nối nhầm khi đông người, che khuất hoặc giao nhau.

UI lấy phần số của `camera_session_uuid:8` để hiện “ID8”. Cùng canonical ID thì giữ cùng số khi đổi Full/1/4/8 hoặc mở chi tiết. ID8 ở hai camera hoặc hai phiên khác nhau không chứng minh là cùng người. Restart, đổi cấu hình liên quan hoặc phát lại vòng MP4 tạo phiên mới; cần phân biệt reset phiên với ID switch trong cùng phiên.

## 4. Person_moto được tạo thế nào?

Đây là kết quả ghép bằng luật sau tracking, không phải class thứ6 mà YOLOv10 hiện tại trực tiếp trả về.

Code xét một người và một xe máy. Cặp phải đồng thời đáp ứng:

- Hai điểm chân cách không quá80pixel.
- Phần bbox chồng nhau chiếm ít nhất30% diện tích của bbox nhỏ hơn.
- Duy trì ghép đạt5frame liên tiếp để xác nhận.

Vì vậy chỉ đứng gần nhau chưa đủ. Mỗi người/xe chỉ thuộc một cặp tại một thời điểm; code ưu tiên cặp đã xác nhận rồi cặp chồng nhiều/gần hơn. Chưa có logic một xe ghép nhiều người ngồi trên xe.

Sau xác nhận, cặp được coi là một đối tượng nghiệp vụ `person_moto`, thuộc nhóm xe hai bánh, dùng canonical ID và điểm chân của xe máy. Khung hiển thị bao cả người và xe; không xét hai thành viên như hai entity riêng trong cùng bước luật, nhằm giảm đếm/cảnh báo đôi.

Khi tạm không ghép được, cặp đã xác nhận có khoảng chờ, đến10frame mất ghép liên tiếp thì tách. Nếu cả hai đều không được nhìn thấy thì không tạo entity hiện diện cho cặp chỉ vì còn trong khoảng chờ. Nếu chỉ thấy một thành viên, trong grace có thể dùng thông tin lần trước của thành viên còn lại; không nên hiểu bbox đó là phép đo mới hoàn toàn. Đã bổ sung snapshot base còn thiếu để publisher/event adapter không lỗi ở trường hợp che một phần.

Các mốc5/10/30frame không phải giây; video khác FPS cho thời gian thực khác nhau. Khoảng80pixel cũng phụ thuộc độ phân giải và góc camera.

Quan trọng: đây chỉ là cách đoán người gắn với xe qua khoảng cách/chồng bbox. Chưa chứng minh người đó thực sự đang ngồi, điều khiển, dắt xe hay sở hữu xe. Người đứng cạnh xe đỗ vẫn có thể bị ghép nhầm nếu đủ điều kiện.

## 5. Khi nào được coi là nằm trong ROI?

ROI là vùng đa giác quản trị vẽ trên ảnh của từng camera, có tên, bật/tắt, một loại luật và danh sách nhóm áp dụng. Tọa độ được đổi theo kích thước ảnh hiện tại.

Code lấy điểm giữa cạnh đáy bbox, gọi dễ hiểu là điểm chân. Điểm chân ở **bên trong** đa giác mới tính là trong vùng. Bbox mới chạm vùng hoặc nửa thân lọt vào chưa chắc được tính. Điểm nằm đúng trên đường biên hiện được tính là ngoài.

Với person_moto, dùng chân bbox xe máy. ROI tắt thì không xét. Một ROI chỉ có một loại luật chính; tuy nhiên các ROI khác nhau chồng lên nhau vẫn có thể cùng phát sinh sự kiện cho một đối tượng. Chưa có luật ưu tiên để gộp mọi vùng chồng lấn thành một cảnh báo.

## 6. Ba luật sự kiện

### Xâm nhập — intrusion

“Ở vùng này, nhóm tôi chọn mà xuất hiện thì là bất thường.” Mặc định theo dõi người và xe hai bánh; từng ROI có thể chọn nhóm riêng.

Ví dụ chọn người cho vùng sân sau: người có điểm chân trong vùng đủ thời gian xác nhận thì phát sinh sự kiện. Không cần camera nhìn thấy người bước từ ngoài vào: người đã đứng trong ROI khi video bắt đầu cũng có thể bị báo.

Chưa có phân biệt chủ nhà/khách/người lạ, whitelist hoặc lịch cho phép ban ngày/ban đêm. Intrusion hiện là luật hiện diện trong ROI, không phải luật vượt đường ranh theo hướng.

### Vi phạm vùng cấm — restricted

“Vùng này cho một số nhóm vào, nhưng cấm những nhóm tôi chọn.” Chỉ nhóm thuộc danh sách cấm của ROI mới vi phạm. Ví dụ cấm xe bốn bánh ở lối đi bộ: người đi vào không bị luật này báo, car/truck/bus đi vào thì có thể bị báo.

Danh sách cấm mặc định trống; nếu không chọn nhóm cấm thì không tự hiểu là cấm tất cả. Intrusion và restricted dùng cùng cách xét điểm chân và thời gian xác nhận, khác ý nghĩa nhóm được chọn.

### Lảng vảng — loitering

“Đối tượng thuộc nhóm theo dõi ở trong vùng liên tục quá lâu.” Mặc định theo dõi người, thời gian30giây; ROI có thể đặt dwell_seconds riêng.

Không bắt buộc đứng yên hoặc đi chậm. Người đi qua đi lại mà chân vẫn ở trong vùng thì vẫn tính thời gian. Code hiện chưa dùng tốc độ/quãng đường/hành vi quay lại nhiều lần để hiểu ý định lảng vảng.

Sau khi đạt30giây mới bắt đầu bước debounce1giây, nên cấu hình mặc định thường báo khoảng31giây nếu điều kiện liên tục, không bị cooldown và tùy thời điểm lấy frame. Trước khi sự kiện bắt đầu, một frame không còn hiện diện phù hợp có thể làm mất thời gian đã tích lũy và đếm lại. Chưa có cộng dồn nhiều lượt vào/ra thành tổng thời gian trong ngày.

## 7. Chống báo chớp, chống lặp và vòng đời

Debounce hiện là1giây: điều kiện vi phạm phải giữ đủ khoảng này mới tạo start. Thấy thoáng qua rồi mất trước đó thì không tạo sự kiện.

Khi đã start, hệ thống giữ cùng event cho cùng camera + ROI + loại luật + canonical track. Còn thỏa điều kiện thì update theo khoảng5giây, không tạo event mới mỗi frame.

Khi điều kiện biến mất, đợi end_grace2giây rồi end. Nếu thấy lại phù hợp trước lúc đóng thì tiếp tục event cũ. Khoảng chờ2giây này áp dụng cho event đã hoạt động, không phải lời bảo đảm mọi lần loitering chưa đủ ngưỡng đều giữ bộ đếm qua mất dấu.

Cooldown hiện là10giây **tính từ start**, theo camera + ROI + loại luật, không chỉ theo từng ID. Ví dụ ID8 start lúc10:00:00; ID9 ở cùng ROI/cùng loại lúc10:00:03 có thể phải chờ cửa sổ này, đến10:00:10 mới được start nếu còn đủ điều kiện. Một đối tượng đi qua rồi rời trước khi hết cooldown có thể không có event riêng. Sau10giây, người mới có thể start dù event người trước chưa end.

Cooldown này giảm spam nhưng cũng có thể làm thiếu số lượt; số event không phải tổng số người vi phạm thật. Cache cooldown giữ qua đổi phiên trong cùng process, nhưng reset khi restart process.

Thời gian xét luật lấy theo timestamp nguồn. MP4 chạy theo tiến độ video gắn với mốc bắt đầu xử lý; ngày/giờ lưu event không được OCR từ đồng hồ in sẵn trên ảnh. Video lặp là lượt mô phỏng mới, không chứng minh cùng một sự kiện ngoài đời tái diễn.

## 8. Mức độ và điểm số

Theo yêu cầu đã chốt, quản trị tự chọn mức cho **từng loại sự kiện trên toàn hệ thống**, hiện không phải mỗi ROI có mức riêng.

| Quản trị chọn | Giá trị nội bộ | Điểm tương thích |
|---|---|---|
|Thấp|LOW|20|
|Trung bình|MEDIUM|40|
|Cao|HIGH|70|
|Nghiêm trọng|CRITICAL|90|

Cả intrusion/restricted/loitering hiện mặc định Cao. Số70/100 là giá trị đi kèm mức Cao để tương thích dữ liệu/API, không có nghĩa70% khả năng nguy hiểm.

Mức được chốt lúc start và lưu cùng chính sách áp dụng. Không tự tăng vì ở lâu, vì nhiều người, vì ban đêm hoặc vì confidence cao. Đổi cấu hình chỉ tác động sự kiện mới; sự kiện/lịch sử cũ giữ mức đã lưu. Nhóm cảnh báo hiển thị mức cao nhất trong các lần của nhóm, nên vẫn có thể hiện Cao dù lần mới sau này được đặt Thấp.

Code còn hỗ trợ cách chấm cộng điểm cũ để đọc hồ sơ/config cũ; cách đó không phải chế độ đang áp dụng trên18082.

## 9. Lưu bằng chứng

Khi event start, hệ thống cố lưu một ảnh cắt đối tượng và một ảnh toàn khung, kèm bbox/kích thước ảnh/thời điểm chụp đúng frame start. Ảnh này không tự chạy theo đối tượng sau đó; Live mới là phần bbox cập nhật theo frame.

Clip lấy tối đa5giây có sẵn trước start, toàn bộ thời gian event diễn ra và5giây sau end nếu nguồn còn cung cấp đủ. Không mặc định clip chỉ dài10giây. Mới mở video hoặc cuối video thì có thể thiếu đoạn trước/sau. Clip hoàn thiện dạng H.264/MP4 để trình duyệt phát/tua; đường dẫn ở event end không bảo đảm file đã sẵn sàng ngay, vì còn chờ post-roll/ghi hoàn chỉnh.

Lỗi lưu ảnh/clip không có nghĩa không tồn tại event. UI có thể báo bằng chứng chưa sẵn sàng/không khả dụng; không dùng ảnh hiện tại thay cho ảnh đúng lúc sự kiện rồi coi là bằng chứng lịch sử. Clip hiện dùng bằng chứng riêng; chưa có tua đúng thời điểm trên video gốc theo phiên.

## 10. Vì sao có nhóm và số lần?

Backend gom theo cùng camera + ROI + loại sự kiện. Không cần cùng track/người/nhóm đối tượng. Các lần có thời điểm **bắt đầu** liên tiếp cách nhau không quá600giây thì nối nhóm; nhóm có thể kéo dài nhiều giờ nếu liên tục có lần mới trong cửa sổ này.

Ví dụ bắt đầu10:00,10:08,10:16 vẫn chung nhóm, không cắt cứng ở10:10. Đó là ba lần đã được hệ thống ghi nhận, không tự chứng minh ba người khác nhau. Gom nhóm chỉ tổ chức những event đã có; khác cooldown là có thể chặn tạo event ngay từ AI.

Chip đếm nhóm và kèm tổng số lần tương ứng: Chưa xử lý gồm new/acknowledged; Cao trở lên là nhóm còn lần chưa xử lý và mức cao nhất HIGH/CRITICAL; Hôm nay theo ngày Việt Nam; Đã xử lý là nhóm không còn lần pending. Các chip có thể chồng nhau, không cộng chúng thành tổng duy nhất.

Đang diễn ra cần event active và last_observed còn tươi trong15giây. Mất cập nhật thì không tiếp tục khẳng định đang có người ở đó chỉ vì bản ghi DB chưa nhận end. Con số lịch sử không phải số người hiện đang đứng trong ROI.

## 11. AI kết thúc và con người xử lý là hai chuyện

AI có trạng thái active/ended: điều kiện còn được quan sát hay đã kết thúc. Người vận hành có trạng thái new, acknowledged, resolved, dismissed, false_alarm: chưa xử lý, đã xác nhận, đã xử lý, bỏ qua, báo nhầm.

AI end không tự nghĩa bảo vệ đã xử lý. Bảo vệ đánh dấu resolved cũng không làm người trong ảnh biến mất hoặc dừng detector. Bấm Báo nhầm chỉ lưu nhận xét xử lý, không tự train model hoặc sửa ngưỡng.

Có xử lý từng lần và xử lý/báo nhầm cả nhóm cho các lần còn pending. Những lần mới xuất hiện sau thao tác vẫn có thể làm nhóm trở lại Chưa xử lý. Các lần đã resolved/dismissed/false_alarm không có luồng mở lại trạng thái trong API hiện tại.

Admin mới được xóa nhóm, và chỉ khi không còn pending/hiện diện active tươi; có xác nhận/kiểm tra revision để tránh xóa nhầm nhóm vừa thay đổi. Đây là xóa mềm: ẩn nhóm, giữ event/audit/media. Không phải xóa file bằng chứng hoặc xóa mọi cảnh báo tương lai của ROI đó.

## 12. Cảnh báo được đưa tới đâu?

Event đi qua Redis, backend lưu PostgreSQL và đẩy cập nhật cho dashboard bằng SSE; UI còn đối soát khoảng3giây để không chỉ dựa vào một lần nhận luồng.

Trên Live/Sự kiện, lần mới Cao/Nghiêm trọng còn pending có tín hiệu nháy/viền; Nghiêm trọng có chỉ dẫn nổi bật. Âm báo người dùng phải bật; mặc định tắt, chống lặp âm theo cùng nhóm tối thiểu5giây. Mở trang không phát lại tất cả lịch sử cũ thành cảnh báo mới.

Backend có kênh dashboard/Telegram/email. Mỗi event mới tạo delivery một lần cho mỗi kênh đang bật, có chống enqueue trùng. Gửi lỗi tạm thời có retry tối đa4lần, lịch chờ5/30/120giây và hạn mức từng kênh; retry không bảo đảm người nhận đã xem.

Hiện enqueue lấy mọi kênh đang bật, chưa có luật route “Thấp chỉ dashboard, Nghiêm trọng mới email/Telegram” theo mức. Lọc HIGH/CRITICAL ở tín hiệu UI là logic khác với gửi kênh backend. API đọc thực tế ngày28/11 cho danh sách kênh rỗng, nên chưa có kênh Telegram/email được cấu hình gửi trong bản này.

## 13. Camera và cấu hình

Worker hỗ trợ tối đa8camera đang bật theo thứ tự tạo. Nhiều camera dùng chung weights, nhưng giữ tracker/ID/ROI/event/session riêng. Lời gọi model dùng khóa để bảo vệ shared predictor, không phải8model inference GPU độc lập cùng một lúc. Full/1/4/8 là bố cục xem, không phải công tắc bật/tắt xử lý AI.

RTSP cố nối lại với backoff1→2→4…tối đa30giây; lấy frame mới nhất để giảm xếp hàng ảnh cũ. Camera job lỗi có cơ chế thử lại. Đây là cơ chế phục hồi kết nối, không tự khôi phục danh tính người qua mọi phiên mất kết nối.

Cấu hình có mặc định file, ghi đè global, camera rồi ROI trong phạm vi cho phép. Risk/grouping config2.0 chỉ global; ROI có luật/nhóm/tham số riêng. Form quản trị hiện hiển thị số hiệu lực cụ thể. Thay đổi liên quan khiến phiên camera được tạo lại để dùng cấu hình mới, không đổi ID lịch sử thành ID phiên mới.

## 14. Bản18082 đang có gì ngay lúc đọc?

- 13 camera lưu trong hệ thống; 5 camera bật, đều dùng file video giả lập.
- Chỉ CAM 05 có một ROI bật tên “ROI”, loại intrusion, chỉ groups_watched=[people].
- CAM 01–04 vẫn nhận diện/theo dõi/hiện Live, nhưng không có ROI nên không sinh ba loại sự kiện vùng này.
- Global không có override; không có camera/ROI override active. Các ngưỡng trong mô tả là giá trị mặc định thực sự đang có hiệu lực.
- Cả ba loại mức HIGH; chưa cấu hình kênh cảnh báo.

Điểm cần chú ý ở CAM05: người đi bộ trong ROI có thể báo intrusion; xe máy một mình không thuộc groups_watched hiện tại. Người đã ghép thành person_moto cũng thuộc two_wheelers, nên không còn được luật hiện tại xét như entity people riêng. Chưa đủ điều kiện ghép thì người/xe vẫn xét riêng. Đây là hệ quả logic hiện có, chưa thay theo hướng nào trong lượt giải thích này.

## 15. Những điểm cần chốt để hoàn thiện nghiệp vụ

Đây là hướng đề xuất để bàn tiếp, chưa thực hiện:

1. Chốt người đang dắt/đứng cạnh/ngồi trên xe phải được coi là người, xe hay cặp; chốt có kiểm tra người riêng sau khi ghép hay không. Hiện ghép theo hình học có thể làm bỏ cảnh báo ROI chỉ chọn people.
2. Chốt “xâm nhập” chỉ là hiện diện như hiện tại hay cần ngoài giờ, whitelist, bước qua ranh theo hướng. Các phần bổ sung này chưa có trong pipeline hiện tại.
3. Chốt lảng vảng là hiện diện liên tục30giây, có dung sai mất dấu trước khi báo, hay cộng dồn quay lại nhiều lượt. Không tự coi “đi chậm” là điều kiện đang có.
4. Chốt ưu tiên chống spam hay ghi đủ từng người trong cùng10giây. Cooldown vùng hiện tại có thể bỏ một số lượt; nhóm UI không sửa được các lượt chưa sinh event.
5. Chốt luật cho các ROI chồng nhau và routing kênh theo mức. Hiện chưa có ưu tiên chồng vùng hoặc rule gửi kênh theo mức.
6. Dùng video có tình huống thật/nhãn để chỉnh ngưỡng rồi nghiệm thu riêng. Test chạy đúng code và coverage không chứng minh phát hiện đúng ngoài đời.

Đề xuất bắt đầu từ mục1 và4 vì chúng ảnh hưởng trực tiếp “có bỏ sót người không” ở cấu hình đang chạy, sau đó đặt ROI/tình huống thử cho đủ ba loại. Chưa thay schema DB/Event/config structure hoặc triển khai tính năng mới.

## 16. Những chỗ đã đọc để đối chiếu

Trong reuse_project: config/ai.yaml, events.yaml, alerts.yaml; ai-worker/app/detection/{detector,model_loader,coord_attention}.py; tracking/{tracker,track_state_manager}.py; pipeline.py; geometry/geometry.py; zones/zone_manager.py; events/{pipeline_adapter,security_event_engine}.py; media/evidence_manager.py; runtime.py/runtime_config.py/camera_fleet.py/live/live_frame_publisher.py; backend/src/fa26ai42_backend/{runtime_export,event_groups,event_ingestion,alert_deliveries,alert_dispatch}.py và API events/event_groups/config_revisions; frontend/src/alerts/{attentionMonitor,useAlertAttention,alertSound,attentionConfig,types}.ts.

Đã đăng nhập và GET /api/v1/config-revisions/effective?scope=global, /cameras, /cameras/{id}/rois, /config-revisions, /alert-channels. Không in credentials/token hoặc URI bí mật. Không chạy test/build vì không đổi mã sản phẩm.
