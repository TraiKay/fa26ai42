# Hợp đồng Dashboard API 3.0.0

Chủ dự án duyệt cả bốn phương án ngày 29/11/2026. Prefix giữ `/api/v1`, nâng backend/frontend đồng bộ. Hợp đồng này thay cách quản lý nhóm cảnh báo của API 2.3, giữ UUID và nhóm người của hành vi Tụ tập.

**Trạng thái source IA4:** migration, feed/count, SSE hành vi, xóa từng event và delivery DTO mới đã được kiểm thử. UI IA5 đang kiểm nghiệm thu. Triển khai đồng bộ theo biên bản riêng; không dùng tài liệu này để suy ra endpoint mới đã chạy trên cổng sản phẩm.

## 1. Đơn vị và định danh

- `security_event`: subject_id và event_id là event UUID gốc, occurrence_id null.
- `behavior_occurrence`: subject_id và occurrence_id là occurrence UUID gốc, event_id null.
- Start/update/end cùng subject chỉ cập nhật một hàng. Hai UUID khác nhau luôn là hai hàng.
- Rendering, cache, attention, selection khóa bằng subject_type + subject_id. Mutation sử dụng UUID đầy đủ tại endpoint riêng, không dùng mã hiển thị rút gọn.
- `group_id` trên hành vi Tụ tập tiếp tục là nhóm người thực tế, không phải alert group.

## 2. GET /alerts

GET `/api/v1/alerts` yêu cầu admin/user đã đăng nhập. Response `{items, next_cursor, as_of}`.

| Query | Giá trị |
| --- | --- |
| source | all mặc định, security_event, behavior_occurrence |
| camera_id, roi_id | UUID tùy chọn |
| kind | intrusion, restricted, loitering, long_presence, person_near_moto, gathering |
| status | active, ended |
| handling_status | new, acknowledged, resolved, dismissed, false_alarm |
| risk_level | LOW, MEDIUM, HIGH, CRITICAL |
| from_time, to_time | Timestamp có timezone. Khoảng `[from_time,to_time)`, mốc đầu phải nhỏ hơn mốc cuối |
| chip | pending mặc định, high, today, closed, all |
| camera_session_id | UUID tùy chọn |
| include_hidden | boolean mặc định false. true đọc cả sự kiện bị ẩn theo quyền đọc lịch sử hiện có |
| limit | 1–100, mặc định 50 |
| cursor | Chuỗi ký HMAC, tối đa 4096 ký tự, hạn 15 phút, gắn đủ scope/bộ lọc |

Loại không phù hợp với source trả 422. Sắp xếp `started_at DESC, subject_type ASC, subject_id DESC`. Cursor chứa đủ ba khóa cuối, source discriminator tránh đụng UUID giữa hai miền. Thay bộ lọc phải bỏ cursor. Cursor hỏng/khác scope/hết hạn trả 409. Đây là danh sách biến động, không hứa snapshot xuyên trang. Client đối soát trang đầu, deduplicate và giữ anchor khi SSE đổi dữ liệu.

Các trường item luôn hiện diện, null khi không áp dụng.

| Trường | Kiểu và nguồn |
| --- | --- |
| subject_type, subject_id | Enum nguồn ở mục 1 và UUID gốc |
| event_id, occurrence_id | UUID hoặc null, đúng một trường có giá trị |
| camera_id, camera_name | UUID và tên tra từ Camera |
| roi_id, roi_name | UUID/tên hoặc null cho luật toàn camera |
| camera_session_id | UUID. Security lịch sử không xác minh được session từ canonical thì null |
| canonical_track_id | Toàn bộ canonical ID của an ninh, null khi không áp dụng |
| kind, object_class | Loại trong bảng query, class an ninh hoặc null |
| person_track_ids, vehicle_track_id, group_id | Members array, vehicle canonical hoặc null, UUID nhóm Tụ tập hoặc null |
| started_at, last_observed_at, ended_at | Timestamp có timezone, ended_at null khi active |
| present_since, observed_duration_ms | Timestamp và số nguyên không âm cho hành vi, null khi không áp dụng |
| status, handling_status, handled_at | Lifecycle và handling độc lập. handled_at nullable |
| risk_level | Mức riêng đã lưu của chính lượt, không dùng max nhóm cũ |
| has_snapshot, has_clip | boolean về descriptor đã có, không bảo đảm file đang tải được |
| revision | Revision event, null với behavior chưa dùng revision |
| hidden | boolean tombstone event hoặc nhóm lịch sử chuẩn |

Ví dụ security item theo [mẫu đã duyệt](../individual-alerts-proposal-20261129.md#51-feed-và-số-đếm-mới), bổ sung present_since/observed_duration_ms/handled_at null khi không áp dụng. Không đưa token, bí mật kênh hoặc đường dẫn tuyệt đối vào DTO.

## 3. GET /alerts/counts

Nhận cùng query scope của feed trừ cursor/limit. Các chip được tính trên scope camera/ROI/kind/status/handling/risk/time/source/session/visibility, không áp chip đang chọn lên tất cả số đếm.

Response chứa các số nguyên `pending`, `high`, `today`, `closed`, `all`, `ongoing`, nullable `top_ongoing_alert` dùng item ở mục 2 và `as_of`, `today_start`, `today_end`, `timezone: "Asia/Saigon"`.

- pending là new/acknowledged.
- high là pending với mức riêng HIGH/CRITICAL.
- today là started trong ngày Việt Nam `[00:00,00:00 ngày sau)`.
- closed là resolved/dismissed/false_alarm.
- all là tổng trong scope.
- ongoing là active có last_observed_at không ở tương lai và còn trong active_freshness_seconds tại as_of.
- top_ongoing_alert chọn CRITICAL/HIGH/MEDIUM/LOW, last_observed_at DESC, subject_type ASC, subject_id DESC. `+N` bằng ongoing trừ lượt đang chọn khi có.
- Các số đếm và top item dùng cùng SQL snapshot/mốc thời gian. Không đếm từ trang đã tải hoặc tính số nhóm.

## 4. Detail, xử lý, audit và bằng chứng

Giữ các endpoint `/events/{event_id}`, `/handling`, `/snapshot`, `/full-snapshot`, `/clip`, `/transitions`, `/handling-transitions`, `/deliveries`. EventResponse bổ sung `revision` và `hidden`, không đổi Event JSON AI.

Giữ `/behavior-occurrences/{occurrence_id}`, `/handling`, `/media/{snapshot|clip}`. Thêm GET `/behavior-occurrences/{occurrence_id}/handling-transitions` đọc audit đã lưu và GET `/behavior-occurrences/{occurrence_id}/deliveries` dạng trang cursor.

PATCH handling giữ `{handling_status,note?}` và response bản ghi hiện có. Mỗi thao tác khóa đúng row và chỉ tác động UUID đó. Cùng trạng thái replay không thêm audit. Trạng thái cuối không mở lại, quyết định xung đột trả 409. Giữ đầy đủ audit thao tác nhóm trước chuyển đổi.

DELETE `/events/{event_id}` chỉ admin. Bắt buộc If-Match dạng `"<revision nguyên dương>"`, thiếu 428, sai định dạng 422. Dưới cùng scope lock rồi row lock, kiểm handling terminal, revision và không fresh active. Ghi deleted_at/by phía server, tăng revision. Thành công 204, gọi lại UUID đã ẩn với header hợp lệ vẫn 204 và không sửa audit. Điều kiện đổi trả 409, UUID không tồn tại 404. Chưa có xóa behavior.

Feed/counts mặc định ẩn event tombstone và thành viên nhóm lịch sử tombstone. Detail/media/audit theo UUID vẫn đọc được theo quyền cũ. Chỉ ẩn trong DB, không xóa ảnh/clip/file. SSE thông báo để refetch visibility, không tự bỏ xác nhận intrusion trên track đang tồn tại.

JPEG/MP4 giữ Bearer JWT và private/no-store. Clip giữ Range 206/416, chưa sẵn sàng 404. Các trường has_clip/has_snapshot không được dùng để khẳng định đã gửi kênh.

## 5. Tương thích nhóm cảnh báo

- GET groups/detail/alias/counts/member cursor cũ tiếp tục đọc dữ liệu lịch sử.
- Event mới group_id null. Update/end/handling của member cũ chỉ refresh chính nhóm đã có, không attach mới hoặc merge thêm.
- PATCH nhóm với operation_id mới trả 410 `{detail:{code:"group_mutation_retired",message:...}}`.
- PATCH có receipt thành công cũ giữ bảo vệ actor/checksum. Cùng actor/body trả receipt replayed=true và không tạo audit. Actor khác 403, payload khác cùng operation_id 409.
- DELETE nhóm mới trả 410 với code tương tự, giữ auth/admin guard. Header revision không còn là điều kiện để chạy thao tác nhóm đã dừng.
- Liên kết `?group=...` hiển thị thông báo tương thích và từng member đúng UUID. Không tự chuyển tới representative event. Nhóm tombstone vẫn unavailable như chính sách cũ.
- Công cụ backfill chỉ được dry-run trên schema mới. Apply gom lịch sử bị từ chối để không đưa event độc lập trở lại nhóm.

## 6. SSE và attention

Giữ GET `/events/stream`, Last-Event-ID và security-event payload security hiện có cùng các trường API bổ sung. Thêm event `behavior-occurrence` trả BehaviorItem gốc. Dashboard Redis reference có discriminator nguồn và UUID. Publish sau commit, lỗi Redis không đảo ngược DB commit.

Frontend dùng một kết nối chung. Subscriber security chỉ nhận security, behavior chỉ nhận behavior. Lifecycle update/end và replay không làm tăng số hàng hoặc phát âm như một start mới. REST reconcile 3 giây theo attention config hiện có, first-load hydrate không phát âm hàng loạt. Không bảo đảm publish Redis bền vững cùng PostgreSQL.

CAM 01 dùng GET alerts source security_event, camera/session hiện tại, kind intrusion, chip all, include_hidden true và đọc hết cursor. Định danh dấu đỏ vẫn đầy đủ camera/session/canonical. Ended/handled/hidden không xóa dấu đỏ của track. Phiên mới reset, phản hồi phiên cũ bị bỏ.

## 7. Delivery và liên kết

Giữ một delivery_ref mỗi event/channel hoặc occurrence/channel. Response lịch sử gửi bổ sung `subject_type` (`security_event`, `behavior_occurrence`, `test`) và `occurrence_id` UUID public nullable, giữ event_id. Test nghĩa là cả hai UUID đều null. Giữ các trường attempt_count, next_attempt_at, sent_at và error code đã lọc, không trả bí mật hoặc người nhận.

Thêm trạng thái `uncertain`. Lỗi xác định chưa gửi tiếp tục retry trong cùng delivery. Timeout/crash sau khi bắt đầu gửi ngoài mà kết quả chưa rõ không tự gửi lại, lưu uncertain/next_attempt_at null để kiểm tra. Lease gửi ngoài hết hạn chưa xác minh đi theo chính sách này. Không thêm nút tự gửi lại trong đợt này. Dashboard nội bộ không gọi provider ngoài nên có thể đối soát và hoàn tất lại an toàn.

Quota nội bộ giữ delivery và lịch thử lại, không tiêu tốn attempt nếu chưa gọi provider. Replay/worker đồng thời không tạo logical delivery mới. Không enqueue lại lịch sử sau migration.

Backend dùng `DASHBOARD_PUBLIC_BASE_URL`, public origin không chứa credentials, để tạo `/events?event=<event_id>` và `/events?view=behaviors&occurrence=<occurrence_id>`. Thiếu URL hợp lệ khi cần gửi ngoài phải báo cấu hình thiếu, không bịa public origin. Local test không chứng minh người nhận ngoài máy truy cập được.

## 8. Lỗi và changelog

Giữ 401 cần login, 403 giữ phiên nhưng thiếu quyền, 404 không có bản ghi/media, 409 xung đột cần refetch, 422 validation, 503 dịch vụ không sẵn sàng. Bổ sung 410 retired group mutation và 428 thiếu precondition xóa event.

3.0.0, 29/11/2026: quản lý từng event/occurrence, feed/count/SSE thống nhất, mutation độc lập, nhóm cũ chỉ đọc/replay receipt, delivery behavior identity và uncertain. Đối chiếu checklist triển khai để biết phần nào đã chạy.
