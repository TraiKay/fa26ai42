# Thiết kế theo dõi hành vi để duyệt

## Luật đã chốt

| Luật | Phạm vi | Khi nào hiển thị | Người quản trị chỉnh được gì |
|---|---|---|---|
| Nối lại ID | Từng camera, trong cùng phiên | Thử nối track vừa mất dấu trong khoảng 1–2 giây khi loại và vị trí phù hợp | Cửa sổ theo giây, đề xuất mặc định thử 1,5 giây |
| Hiện diện lâu | Toàn khung hình, class `person` | Đủ 60 giây thì viền vàng và nhãn `Hiện diện lâu · 00:01:00`, tiếp tục đếm | Bật/tắt và đổi thời gian theo camera. Đề xuất hiểu lời “mặc định bật lảng vảng” là bật sẵn luật toàn khung cho camera chưa đặt riêng. |
| Lảng vảng trong ROI | Vùng lảng vảng hiện có | Theo điều kiện ROI hiện có. Chạy song song với luật toàn khung. | Giữ cấu hình ROI. Thêm công tắc riêng theo camera để bật/tắt luật lảng vảng ROI, mặc định bật. |
| Người ở gần xe | ROI bãi xe, theo lịch của ROI | Trong giờ bật, một người ở gần xe máy đang đỗ đủ lâu thì highlight xe, kèm nhãn và thời gian | Bật/tắt, ngày và giờ áp dụng, ngưỡng khoảng cách, thời gian xác nhận. Bỏ yêu cầu nhận biết ngồi lên xe. |
| Tụ tập | Toàn khung hình | Từ 3 người ở gần nhau, lưu lại một chỗ đủ lâu thì viền vàng, kèm số người và thời gian | Bật/tắt và chỉnh ngưỡng từng camera. Nhóm đang di chuyển cùng nhau chưa đủ điều kiện. |

Ba luật mới đều hiển thị trên Live và lưu lịch sử. Kênh gửi là lựa chọn riêng theo luật, mặc định tắt. Màu vàng thể hiện tín hiệu quan sát. Mức lưu trong lịch sử lấy từ lựa chọn của quản trị theo loại, mặc định Cao theo quyết định trước. Viền sự kiện cũ vẫn được ưu tiên nếu trùng đối tượng. Các nhãn có chữ để người dùng phân biệt ngay cả khi khó nhận biết màu.

## Theo dõi và tính thời gian

- Dùng timestamp từng frame. File MP4 lấy theo thời gian của đoạn video. Luồng trực tiếp lấy thời gian đơn điệu kể từ lúc đọc frame để tính khoảng cách thời gian, còn lịch dùng giờ địa phương `Asia/Saigon`. Đo FPS nguồn và FPS AI xử lý riêng để biết camera có bị rớt frame hay không.
- Chạy đối chứng cửa sổ nối ID 1, 1,5 và 2 giây trên cùng video. Dùng 1,5 giây làm mốc thử ban đầu. Giữ điều kiện so khớp cùng loại, tránh lấy lại ID đã dùng trong frame và từ chối ghép khi có nhiều ứng viên khó phân biệt. Dùng khoảng cách có tỷ lệ theo kích thước ảnh làm bước đầu, hiệu chỉnh theo camera sau. Đo cả số lần đổi ID và số lần nối nhầm người.
- Kiểm tra riêng buffer của ByteTrack, độ ổn định class và ghép/tách `person_moto` qua nhiều FPS. Cửa sổ nối canonical ID là phần thay đổi đã nêu. Các ngưỡng khác cần nhìn kết quả thử trước khi đổi.
- Hiện diện lâu và tụ tập dùng track người gốc thực sự được quan sát trong frame. Một người đã ghép `person_moto` vẫn được xét một lần. Snapshot phục hồi dùng cho hiển thị hoặc grace của cặp không được tính như quan sát mới.
- Đồng hồ cộng khoảng giữa các quan sát hợp lệ liên tiếp. Nếu có frame xác nhận mất dấu hoặc ngắt ảnh dài hơn giới hạn tin cậy thì tạm dừng đếm, giữ lượt trong khoảng chờ. Nối lại chỉ khi xác nhận cùng đối tượng hoặc cùng nhóm trong cùng phiên. Hết khoảng chờ thì đóng lượt ở mốc cuối đủ điều kiện. Video lặp và phiên tracking mới bắt đầu đếm mới.
- Hai luật hiện diện trên toàn khung và lảng vảng trong ROI có công tắc và bộ đếm riêng. Khi cả hai cùng báo, Live có thể hiển thị cả hai nhãn gọn dưới cùng một bbox. Lịch sử ghi rõ luật và phạm vi để phân biệt.

## Người ở gần xe

Xe máy phải được quan sát đủ ổn định như xe đỗ, có điểm chân trong ROI bãi xe. Người và xe dùng điểm chân để đo gần, có thời gian xác nhận để bỏ qua người đi lướt ngang. Một người đã ở cạnh xe lúc khung giờ bắt đầu vẫn được xét từ lúc lịch mở. Nếu có nhiều xe cùng gần và thiếu căn cứ phân biệt thì chờ đủ dữ liệu trước khi đánh dấu một xe cụ thể.

Mỗi xe đang được quan sát có tối đa một lượt đang chạy cho cùng ROI. Nhiều người cùng đứng cạnh một xe được đưa vào danh sách người liên quan của lượt đó. Khi người cuối cùng rời đi hoặc hết lịch thì đóng lượt. Khi tắt luật, tắt ROI hay tắt camera, các lượt liên quan cũng đóng. Lịch qua nửa đêm như `23:00–05:00` lấy ngày theo giờ bắt đầu, gồm mốc đầu và dừng ở mốc cuối. Ví dụ lịch Thứ Hai chạy đến 05:00 Thứ Ba.

Khi kiểm tra lịch bằng video, công cụ test truyền mốc giờ mô phỏng. Giao diện sản phẩm dùng giờ thực của nguồn theo quy ước trên. Tên nhãn là `Người ở gần xe`, người vận hành xem cảnh thực tế để đánh giá.

## Tụ tập tại chỗ

Một nhóm đủ điều kiện khi có ít nhất ba canonical ID người, vùng bao quanh các điểm chân đủ gọn và nhóm lưu lại quanh cùng khu vực. Kiểm tra cả độ trải rộng và mức di chuyển của từng thành viên trong cửa sổ thời gian. Ba người đi cùng nhau hoặc dòng người luân phiên đi qua một điểm không tích lũy thời gian. Khi nhóm dừng, thời gian bắt đầu từ mốc nhóm đủ điều kiện đứng tại chỗ. Cử động nhỏ và bước ngắn vẫn được phép theo ngưỡng cấu hình.

Đề xuất giữ thời gian của nhóm nếu còn ít nhất ba người thuộc nhóm ban đầu cùng đủ điều kiện. Ví dụ nhóm bốn người mất một người thì ba người còn lại vẫn giữ thời gian. Nếu chỉ còn hai người ban đầu, người mới có thể tạo nhóm mới khi đủ điều kiện. Hết khoảng chờ mà nhóm cũ không còn lõi thì đóng lượt. Một người được tính trong tối đa một nhóm cùng thời điểm. Nhãn nhóm có số người và thời gian nhóm, nhãn cá nhân vẫn có thời gian riêng.

## Đề xuất hợp đồng để duyệt

### 1. PostgreSQL

Đề xuất migration cộng thêm các bảng sau. `events` hiện yêu cầu ROI và giới hạn ba loại sự kiện, nên lịch sử luật mới có bảng riêng, hiển thị trong tab **Hành vi** của trang Sự kiện. Lịch sử cũ tiếp tục mở ở tab hiện có. Trong Live, chọn một tín hiệu mở chi tiết theo ID lượt.

| Bảng | Cột chính và ràng buộc đề xuất |
|---|---|
| `behavior_occurrences` | `id bigint` PK, `occurrence_id uuid` duy nhất, `camera_id bigint` FK, `roi_id bigint` FK nullable, `camera_session_id uuid`, `kind text`, `subject_key text`, `status text` (`active`, `ended`), `present_since`, `started_at`, `last_observed_at`, `ended_at` (`timestamptz`, cuối cùng nullable), `observed_duration_ms bigint` không âm, `risk_level text`, `handling_status text` theo các trạng thái hiện có, `handled_by_user_id bigint` FK nullable, `handled_at timestamptz` nullable, `sequence bigint`, `config_checksum text`, `snapshot_path text` nullable, `clip_path text` nullable, `details jsonb`. Index theo `(camera_id, kind, started_at DESC)` và một lượt active duy nhất cho `(camera_id, camera_session_id, kind, subject_key)`. `roi_id` bắt buộc cho gần xe và phải thuộc đúng camera. Hai luật toàn khung lưu `NULL`. |
| `behavior_handling_transitions` | `id bigint` PK, `occurrence_id bigint` FK, `actor_user_id bigint` FK, `from_status`, `to_status`, `note text` nullable, `created_at timestamptz`. Ghi trong cùng giao dịch với cập nhật trạng thái. Dùng luồng xác nhận, xử lý, bỏ qua và báo nhầm từng lượt tương tự sự kiện hiện tại. |
| `alert_deliveries` | Thêm `behavior_occurrence_id bigint` FK nullable. Tối đa một trong hai FK `event_id` và `behavior_occurrence_id` có giá trị. Hai FK null tiếp tục dùng cho gửi thử. Unique theo `(behavior_occurrence_id, channel_id)` cho lượt hành vi. Enqueue vào lúc start cùng giao dịch với bản ghi lịch sử. |

Dùng `occurrence_id` đầy đủ ở API và thao tác cập nhật. Phạm vi dùng `camera_session_id`. ID nhóm do bộ luật tạo, độc lập với ID người. Backend lưu trạng thái mới nhất theo số thứ tự và bỏ qua bản tin trùng/cũ, giữ lần đóng đã ghi. Nếu worker mất đột ngột, dùng chính sách hết hạn theo tín hiệu camera và mốc quan sát cuối để đóng lượt treo. Migrations và retry thử trên DB riêng trước khi triển khai.

### 2. Định dạng dữ liệu

Đề xuất luồng Redis riêng `behavior-transition` phiên bản `1.0.0` cho start/update/end. Message gửi trạng thái đầy đủ từng lượt. Trong mẫu, `present_since` là lúc bắt đầu tính, `started_at` là lúc vượt ngưỡng. `sequence` tăng theo bản tin của lượt và `observed_duration_ms` có thể nhỏ hơn chênh lệch đồng hồ khi mất dấu.

```json
{
  "schema_version": "1.0.0",
  "occurrence_id": "11111111-1111-4111-8111-111111111111",
  "camera_id": "22222222-2222-4222-8222-222222222222",
  "camera_session_id": "33333333-3333-4333-8333-333333333333",
  "roi_id": null,
  "kind": "long_presence",
  "lifecycle": "start",
  "sequence": 1,
  "subject_key": "33333333-3333-4333-8333-333333333333:8",
  "person_track_ids": ["33333333-3333-4333-8333-333333333333:8"],
  "vehicle_track_id": null,
  "group_id": null,
  "present_since": "2026-11-28T15:00:00Z",
  "started_at": "2026-11-28T15:01:00Z",
  "last_observed_at": "2026-11-28T15:01:00Z",
  "ended_at": null,
  "end_reason": null,
  "observed_duration_ms": 60000,
  "risk_level": "HIGH",
  "media": {"snapshot_path": null, "clip_path": null},
  "config_checksum": "44640ceb77d3a44b6f274f2efb6230087b3ec4b18b270d5d8fe534313897fa66"
}
```

`long_presence` có đúng một ID người. `person_near_moto` có ROI, ID xe và danh sách người liên quan, dùng khóa chủ thể theo ROI và xe. `gathering` có `group_id`, danh sách người và dùng ID nhóm làm khóa. Nội dung thành viên có thể đổi trong một lượt. `end` có `ended_at` và lý do, ví dụ mất dấu, nhóm tản, hết lịch hoặc camera dừng. Giai đoạn đầu đề xuất dùng ảnh tại ngưỡng và clip ngắn, tối đa 15 giây quanh mốc đó. Nếu lượt kết thúc trước khi đủ đoạn sau ngưỡng, chốt clip với phần đã có rồi đóng lượt. Media lỗi thì gửi lượt với đường dẫn tương ứng để trống. Clip sẵn sàng trong lúc lượt vẫn hoạt động thì đi cùng update và số thứ tự mới. Thời gian quan sát tiếp tục ghi bằng metadata.

Đề xuất endpoint metadata Live phiên bản mới `GET /api/v1/cameras/{camera_id}/live-frame-v2`, gồm các trường frame hiện có và mảng `behaviors` chứa ID lượt, loại, thời lượng, số người và bbox gắn với ID chuẩn. Phiên và số frame đi chung trong một phản hồi. Ảnh dùng định danh phiên + số frame để ghép đúng, giữ ảnh đã hiển thị khi tải lỗi. Khả năng tương thích được kiểm bằng endpoint Live v1 và Security Event JSON v1 hiện có. API lịch sử đề xuất `GET /api/v1/behavior-occurrences` với lọc camera, loại, thời gian và phân trang, `GET /api/v1/behavior-occurrences/{occurrence_id}` và `PATCH /api/v1/behavior-occurrences/{occurrence_id}/handling`. Dùng kiểm tra quyền đọc và xử lý hiện có. Một lần bắt đầu tạo một lịch sử; cập nhật đề xuất mỗi 5 giây trong DB, Live lấy thời lượng theo frame, kênh chỉ gửi một lần lúc start nếu đã bật.

### 3. Cấu trúc cấu hình

Đề xuất thêm `config/behaviors.yaml` và nhận root `behaviors` trong cấu hình quản trị version `2.1.0`. Dùng `config_revisions` hiện có để lưu và theo dõi phiên bản. Áp quyết định mặc định → global → camera → ROI theo phạm vi từng trường. Khi chỉnh trong UI hiện giá trị cụ thể và chỉ lưu trường người dùng sửa.

| Phạm vi | Trường đề xuất | Giá trị và ràng buộc |
|---|---|---|
| Global / camera | `tracking.recovery_seconds`, `presence.enabled`, `presence.threshold_seconds`, `roi_loitering.enabled` | Giá trị đề xuất lần lượt `1.5`, `true`, `60`, `true`. Cửa sổ thử 1–2 giây. `presence.classes=["person"]` ở global với danh sách class được kiểm tra. |
| Global / camera | `gathering.enabled`, `gathering.threshold_seconds`, `gathering.max_group_span_ratio`, `gathering.max_motion_ratio`, `gathering.motion_window_seconds` | Tối thiểu 3 người ở đợt đầu. Đề xuất mặc định tắt để hiệu chỉnh. Ngưỡng thử 30 giây, 0,12 đường chéo ảnh cho độ trải rộng và 0,015 đường chéo ảnh trong cửa sổ 3 giây cho mức dịch chuyển. Các trị số này cần thử theo góc camera. |
| Global / ROI | `near_moto.enabled`, `near_moto.schedules`, `near_moto.distance_ratio`, `near_moto.confirm_seconds`, `near_moto.parked_seconds`, `near_moto.max_motion_ratio` | Mặc định tắt. ROI phải được bật và có lịch hợp lệ để kích hoạt, ví dụ `[{"days":[1,2,3,4,5,6,7],"start":"23:00","end":"05:00"}]` với thứ Hai = 1. Ngưỡng thử gần 0,04 đường chéo, giữ gần 2 giây, xe đứng 3 giây và cho phép dịch 0,015 đường chéo trong thời gian xét đứng. Thiết lập bổ sung trên ROI hiện có qua override, độc lập với `roi.rule_type`. |
| Global / camera | `timing.max_observation_gap_seconds`, `timing.missing_grace_seconds` | Đề xuất thử `1` và `2`. Khoảng vượt 1 giây tạm ngắt tích lũy, quá 2 giây đóng lượt. Test ở nguồn FPS thấp trước khi chốt. |
| Global | `levels_by_kind`, `channels_by_kind`, `history_update_seconds`, `evidence.max_clip_seconds`, `evidence.pre_trigger_seconds`, `evidence.post_trigger_seconds` | Mức mặc định `HIGH` theo từng loại. Danh sách UUID kênh mặc định `[]`, chỉ gửi tới kênh được chọn và đang bật. Đề xuất 5 giây giữa cập nhật lịch sử và clip 5 giây trước + 10 giây sau ngưỡng, tổng tối đa 15 giây. |

Mọi tỷ lệ khoảng cách dùng cùng hệ tọa độ ảnh nguồn. Đổi độ phân giải cùng góc giữ được tỷ lệ, đổi phối cảnh cần hiệu chỉnh. UI quản trị nhóm trường theo mục Camera, Vùng giám sát, Cấu hình mức và Kênh. Lịch được kiểm tra khi lưu, từ chối giờ sai định dạng và `start == end` để tránh hiểu nhầm bật cả ngày.

## Thứ tự thực hiện sau khi duyệt

| Bước | Phụ thuộc | Kiểm tra trước khi chuyển bước |
|---|---|---|
| 1. Thời gian tracking | Duyệt thiết kế | So sánh cùng cảnh ở 4/5/15/30 FPS và frame bị bỏ. Kiểm tra mất dấu, hai người giao nhau và qua phiên mới. |
| 2. Hiện diện lâu | Bước 1 | Người đủ 60 giây vàng và tiếp tục đếm, xe trống không đổi, tắt theo camera, luật ROI chạy song song. |
| 3. Người ở gần xe | Bước 1 | Xe đỗ đúng giờ được đánh dấu, xe đang chạy và người đi lướt qua theo các ví dụ kiểm thử không bị đánh dấu. Chạy ca qua nửa đêm và hai xe cạnh nhau. |
| 4. Tụ tập | Bước 1 | Hai người chưa báo, ba người ở gần đứng đủ lâu báo, nhóm đi cùng không báo. Kiểm tra người thêm/rời và độ ổn định đồng hồ. |
| 5. Live, lịch sử, cấu hình và gửi | Bước 2–4 | Chrome kiểm tra Live và tab Hành vi. DB test xác nhận chống bản tin trùng, xử lý trạng thái, rollback thử. Gửi thử qua kênh test được bật và đếm số lượt gửi. |
| 6. Nghiệm thu trước triển khai | Bước 5 | Clip có giới hạn, theo dõi 30–60 phút đo RAM, độ trễ và frame. Đối chiếu video có nhãn để thấy báo dư/bỏ sót. Kiểm tra hợp đồng cũ và trình các kết quả cho chủ dự án. |

Pha này ghi thiết kế để duyệt theo yêu cầu trước của chủ dự án về schema DB, định dạng sự kiện và cấu trúc cấu hình. Các con số thử và lựa chọn ID lõi nhóm là đề xuất kỹ thuật.
