# Hợp đồng Dashboard API 2.3.0

Chủ dự án duyệt ngày 25/11/2026. Prefix tiếp tục là /api/v1 theo phương án nâng đồng bộ frontend/backend của app nội bộ đã duyệt. Các interface 1.2.0 tiếp tục giữ URL và dữ liệu gốc; enum handling mở rộng thêm false_alarm là thay đổi yêu cầu cập nhật mọi client enum đóng. Không quy false_alarm thành dismissed.

## Trạng thái triển khai Task 1B

Đã có trong code và kiểm thử trên DB riêng:

| Method | Path | Quyền | Response |
|---|---|---|---|
| GET | /api/v1/events/groups | admin/user | GroupPage |
| GET | /api/v1/events/counts | admin/user | GroupCounts |
| GET | /api/v1/events/groups/{group_id} | admin/user | GroupDetail |
| GET | /api/v1/events/groups/{group_id}/events | admin/user | GroupOccurrencePage |
| PATCH | /api/v1/events/groups/{group_id} | admin/user | GroupHandlingResult |

Schema request/response đầy đủ được xuất trong backend/docs/openapi-v1.json. GroupHandlingUpdate chỉ nhận operation_id UUID, expected_revision >=1, expected_pending_count >0, handling_status resolved/false_alarm và note tùy chọn tối đa 2000 ký tự. Server tự gán actor và thời điểm. Extra fields bị từ chối.

## Danh sách và số đếm

- Scope: camera_id UUID, roi_id UUID, event_type intrusion/restricted/loitering, đều tùy chọn.
- Danh sách thêm chip pending/high/today/closed/all; mặc định pending. limit 50, tối đa 200. Cursor ký HMAC, có scope và chính sách grouping; hạn 15 phút. Không tái sử dụng cursor cho bộ lọc khác.
- pending = nhóm còn new/acknowledged; high = pending và mức nhóm HIGH/CRITICAL; today = có lần bắt đầu trong ngày Asia/Saigon; closed = không còn pending.
- Sort: pending trước, CRITICAL/HIGH/MEDIUM/LOW, last_started_at DESC, group UUID ASC.
- Mức nhóm là max của toàn bộ thành viên. Representative theo mức cao nhất, started_at mới nhất, rồi event UUID giảm dần.
- Row event_count là tổng số lần trong nhóm. Counts pending/high chỉ tính các lần chưa xử lý của nhóm đủ điều kiện; today chỉ tính lần bắt đầu trong ngày; closed tính tất cả lần trong nhóm đã xử lý; ongoing chỉ tính active còn mới.
- Ngày là khoảng [00:00, 00:00 ngày kế tiếp) Asia/Saigon (UTC+07). API trả today_start/today_end UTC.
- active_count và fresh_active_count khác nhau: stale không được nói còn trong vùng. top_ongoing_group_id chọn theo mức của thành viên fresh active, rồi last_observed_at mới nhất.
- Counts và nhóm ongoing ưu tiên được tính trong cùng SQL snapshot. Không lấy số từ danh sách giới hạn 100/200.
- Danh sách thay đổi theo thời gian, không phải snapshot cố định xuyên nhiều trang. Client đối soát trang đầu khi SSE làm đổi thứ tự, bỏ cursor cũ, deduplicate theo group UUID và giữ selection/scroll anchor.

## Gom nhóm và alias

Khóa camera + ROI + event_type; nối các started_at liên tiếp có gap <=600 giây, không giới hạn tổng chiều dài nhóm. start mới tăng số lần; update/end không tăng. Nhiều track hoặc phiên vẫn có thể nằm trong một nhóm; canonical ID không bị đổi.

Event đến muộn có thể nối nhóm. Giữ nhóm có internal id nhỏ nhất, nhóm khác thành alias. GET alias trả ID chuẩn và requested_group_id; PATCH alias trả 409 để xác nhận lại phạm vi. Alias không đếm vào totals. UUID gốc không bị xóa.

## Xử lý nguyên tử và idempotency

Ví dụ PATCH:

```json
{
  "operation_id": "44444444-4444-4444-8444-444444444444",
  "expected_revision": 103,
  "expected_pending_count": 100,
  "handling_status": "false_alarm",
  "note": "Đã kiểm tra camera"
}
```

Chỉ new/acknowledged được đổi; resolved/dismissed/false_alarm cũ giữ nguyên. Membership, handling, mức, representative và lifecycle làm đổi revision; heartbeat chỉ tăng last_observed_at không làm vô hiệu xác nhận. Một transaction cập nhật members, audit từng event, operation và group counters. Sai revision/số pending, nhóm merge hoặc bộ đếm không khớp thành viên đều trả 409 và không ghi một phần.

Replay operation_id của cùng actor và nội dung trả cùng kết quả, replayed=true. Payload khác cùng ID trả 409; actor khác trả 403. Sau commit phát SSE theo các event_id gốc. Redis lỗi không biến DB commit thành thất bại: trả 200 với stream_sync=pending; client refetch REST. Chưa có bảo đảm SSE bền vững xuyên Redis outage.

Response gồm operation_id, group_id, revision mới, updated_event_count, remaining_pending_count, handling_status, handled_at, replayed và stream_sync published/pending. Danh sách UUID audit nội bộ không nằm trong response.

PATCH từng event và handling-transitions hiện có cùng hỗ trợ false_alarm. Các trạng thái cuối không mở lại trong đợt này. SSE security-event giữ kiểu payload EventResponse và cursor cũ. Frontend đã biết hiển thị Báo nhầm là terminal; nút xử lý nhóm được xây ở Task 3.

## Lỗi

401 cần đăng nhập lại; 403 không đủ quyền và giữ phiên; 404 không tìm thấy; 409 xung đột/cursor cần tải lại; 422 validation; 503 dịch vụ không sẵn sàng. Giữ detail hiện có và validation dạng FastAPI; không dựa câu chữ tiếng Việt để điều khiển nghiệp vụ.

## Bổ sung Task 2 — bằng chứng và lịch sử gửi

Ba API sau đã triển khai, có Bearer JWT cho cả admin/user:

| Method | Path | Response |
|---|---|---|
| GET | /api/v1/events/{event_id}/full-snapshot | JPEG toàn khung, 200; thiếu/không an toàn trả 404 |
| GET | /api/v1/events/{event_id}/clip | video/mp4, 200; Range hợp lệ 206; sai Range 416; chưa có file hoàn chỉnh 404 |
| GET | /api/v1/events/{event_id}/deliveries | EventDeliveryPage, items và next_cursor; limit 50 mặc định, tối đa 200 |

Ảnh và clip có Cache-Control private,no-store. API ảnh lấy descriptor trong event_evidence; bbox tại metadata.attributes.evidence.bbox_at_capture, source_width/source_height và captured_at cùng frame start, không dùng EventResponse.bbox hiện tại. Crop API cũ giữ nguyên. Đường dẫn tương đối không phải URL công khai; API kiểm tra cả path và đường dẫn thật dưới MEDIA_ROOT.

Delivery item gồm delivery_ref, event_id, channel_type, channel_name, status, attempt_count, created_at, next_attempt_at, sent_at, last_error_code. Sort created_at DESC rồi delivery_ref DESC; cursor HMAC có scope event và hạn 15 phút. Không trả settings, secret_ref, địa chỉ người nhận hoặc raw lỗi gửi; mã lỗi ngoài allowlist được thay bằng delivery_error. Không có bản ghi trả items=[]; không suy diễn đã gửi. Không gọi sender khi đọc.

Clip mới dùng H.264 trong MP4 (yuv420p). Ghi clip.part.mp4 trước, chỉ đổi tên sang clip.mp4 sau khi encoder đóng thành công. API không phục vụ path file tạm. Producer có thể công bố clip_path dự kiến trước lúc file hoàn tất; 404 khi đó không khẳng định worker đang ghi. Client dùng “Clip chưa sẵn sàng · Thử lại”, phân biệt “Chưa có clip” khi path null.

Frontend tải qua client có Bearer rồi tạo Blob object URL cho video controls và tua trong clip; revoke khi đổi/rời chi tiết. Không đưa token vào query. Range hỗ trợ client gửi được xác thực, không coi native video src tự gửi Authorization.

Đã kiểm tra JPEG và phát/tua clip Linux qua API thật bằng Chrome, cả 401 và 206. Đây là kiểm chứng clip tổng hợp; chưa chuyển đổi các clip mp4v cũ. Blob tải toàn clip nên clip dài cần đo bộ nhớ khi nghiệm thu tải lớn. Không có API tua video gốc theo phiên trong đợt này.

## Những phần đã duyệt nhưng chưa triển khai sau Task 2

- Task 3: list/detail/chip mới trên hai màn; màn Quản trị ba ô mức độ.
- Task 4: kích hoạt config 2.0.0, mức cố định, cooldown vùng 10 giây và freshness/banner trên UI. GET config-revisions/effective và ghi override config_version 2.0.0 chưa có trong API chạy ở Task 1B.
- Task 5: realtime/âm báo/badge mới theo phạm vi được duyệt.

Không tuyên bố các API dự kiến là đã chạy. Bản triển khai Docker preview hiện có chưa được migrate/đưa backend Task 1B–2 hoặc image AI media mới vào sử dụng.

## Changelog

- 2.0.0: groups/counts/occurrences/batch operation, false_alarm và audit; giữ prefix theo phương án triển khai đồng bộ đã duyệt.
- 2.1.0: full-snapshot/clip/deliveries theo event và triển khai profile metadata đã duyệt; không đổi DB 1.3.0 hoặc Event JSON top-level 1.0.0.
- 2.2.0 (26/11/2026): config effective và revision 2.0.0/CAS theo hợp đồng đã duyệt; không đổi schema DB/Event hoặc prefix.

## Task 4 — Cấu hình 2.0.0 đã triển khai trong source/test

GET `/api/v1/config-revisions/effective?scope=global` chỉ dành admin. Response gồm current_revision (0 nếu chưa có), config_version=2.0.0, active_override, effective_config và checksum. effective_config hợp nhất defaults AI/events với global override; không phải xác nhận worker/camera đã áp dụng. checksum SHA-256 JSON canonical của cấu hình global hiệu lực. Cấu hình cũ không ghép được trả 409 và cần chuyển đổi có dry-run. User nhận 403; GET scope khác global trả 422.

POST `/api/v1/config-revisions` giữ ConfigRevisionResponse/201. config_version 2.0.0 bắt buộc expected_revision nguyên >=0. Body là toàn bộ override thay thế của scope, không phải JSON Patch. FE giữ các mục chưa chỉnh từ active_override. Server serialize các scope bằng advisory transaction lock và so revision trong transaction; hai request đầu tiên cạnh tranh chỉ một request 201, còn lại 409. Client 1.x không được ghi đè scope đã dùng 2.0.0 (409).

Scope v2: global nhận detector/tracker/association/video/rules/timing/risk/media/grouping; camera trừ risk/grouping; ROI chỉ rules/timing/media vì detector/tracker chạy ở camera. risk chỉ nhận levels_by_event_type; mode, compatibility_scores và boundaries là constants trong schema đã khóa. Từ chối field lạ, NaN/Infinity, giá trị sai schema và cấu hình hiệu lực mâu thuẫn global/camera/ROI (422), không lưu một phần.

Ví dụ request, giả định không có override khác cần giữ:

```json
{"scope":"global","scope_public_id":null,"config_version":"2.0.0","expected_revision":0,"config":{"risk":{"levels_by_event_type":{"intrusion":"HIGH","restricted":"MEDIUM","loitering":"LOW"}}}}
```

Mức theo loại giữ cố định cho từng event; lịch sử không đổi. risk_policy dùng profile 1.1 đã khóa. configuration_checksum của runtime trỏ cùng digest config-snapshots lúc start và có thể khác checksum global vì camera/ROI cùng snapshot đầy đủ. Form không tuyên bố worker đã áp dụng chỉ vì POST trả 201.

Banner đọc counts.top_ongoing_group_id và detail ngay cả khi nhóm nằm ngoài chip/trang hiện tại. Dùng ongoing_risk_level/fresh_active_count, không dùng max lịch sử. Khi tải/lỗi transport/không xác minh được detail ưu tiên, không khẳng định còn trong vùng. +N lấy từ counts ongoing toàn scope; thời điểm cập nhật theo snapshot server được ghi rõ.

Task 3 đã ghép list/detail/media; Task 4 đã ghép form/banner. Những mục “chưa triển khai sau Task 2” phía trên là lịch sử. Deployment ứng dụng 18082 chưa nâng đồng bộ; Task 5 chưa bắt đầu.

Validation cuối Task 4: request 1.x trước khi scope chuyển v2 chỉ được ghi các trường phi-risk mà runtime mới hỗ trợ; không cho đưa công thức risk cũ hoặc field không biết vào worker 2.0.0. Request có NaN/Infinity bị từ chối 422 với nội dung JSON an toàn, không serialize lại input không hữu hạn. Không đổi response validation thông thường.

## Xóa mềm nhóm đã xử lý — API 2.3.0, duyệt 26/11/2026

`DELETE /api/v1/events/groups/{group_id}` chỉ admin. Không có request body. Header `If-Match` bắt buộc là revision đã đọc, dạng chuỗi số nguyên dương trong dấu ngoặc kép, ví dụ `If-Match: "7"` (tối đa 19 chữ số). Không nhận wildcard, weak/multiple tags, 0 hoặc số không có ngoặc kép. Đây là precondition revision thao tác nhóm hiện có; không coi revision là ETag của toàn bộ response có dữ liệu freshness thay đổi theo thời gian.

| Status | Ý nghĩa |
|---|---|
| 204 | Xóa mềm thành công; body rỗng. Gọi lại đúng UUID đã xóa, header hợp lệ, quyền admin vẫn trả 204, không đổi audit/revision lần nữa |
| 401/403 | Chưa đăng nhập / không phải admin |
| 404 | Không có UUID nhóm |
| 409 | Alias đã merge, revision đổi, nhóm còn lần chưa xử lý/counter không khớp hoặc có fresh active |
| 422 | UUID/header không hợp lệ |
| 428 | Thiếu If-Match |

Server khóa cùng scope với ingest/handling, kiểm tra row mới nhất và số thành viên; chỉ khi toàn nhóm đã xử lý và không có fresh active mới ghi deleted_at/deleted_by_user_id phía server rồi tăng revision. Kết quả fresh dùng cùng active_freshness_seconds và giờ server như API counts; heartbeat có thể không tăng revision nhưng vẫn chặn xóa khi trở nên fresh.

Group list/counts của mọi chip/scope bỏ nhóm đã xóa; group detail/occurrences trả 404 cả qua alias trỏ tới nhóm đã xóa. PATCH mới vào nhóm đã xóa trả 404. Replay của operation handling thành công trước đó vẫn có thể trả kết quả audit cũ như hiện hành, không thực hiện lại hoặc hiện nhóm trở lại. Event read/media/audit và thống kê lịch sử vẫn giữ dữ liệu gốc.

Ingest start mới không nối vào nhóm bị xóa. Update/end/replay của event cũ không tạo nhóm mới hoặc bỏ deleted_at. Sau commit server cố gắng publish event_id thành viên qua dashboard stream hiện có để client đối soát; lỗi publish không hoàn tác DB và REST fallback vẫn dùng được. Không thêm loại SSE/Event JSON hoặc config runtime.

UI D3: chỉ admin ở chip Đã xử lý có nút Xóa nhóm; hộp xác nhận tên camera/ROI/loại/số lần, Hủy là lựa chọn ban đầu. Chỉ bỏ hàng khi xác nhận thành công; 409 phải tải lại, lỗi mạng phải đối soát trước retry. Chưa chọn nhiều hoặc xóa tất cả, chưa xóa file bằng chứng.
