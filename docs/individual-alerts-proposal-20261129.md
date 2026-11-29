# Chuyển sang cảnh báo từng sự kiện

Ngày khảo sát: 29/11/2026. Trạng thái: **CHỦ DỰ ÁN ĐÃ DUYỆT CẢ BỐN PHƯƠNG ÁN** ngày 29/11/2026. Chính sách gửi được chọn là giữ uncertain khi chưa xác minh kết quả gửi ngoài. IA2 đã hoàn tất source/test, chờ nghiệm thu trước IA3.

Tài liệu này ghi phương án đã duyệt. Các URL, trường và phiên bản mới bên dưới chỉ được coi là đã triển khai khi checklist của task tương ứng hoàn tất. Bản chạy 60381/18082 chưa được thay theo phương án này.

## 1. Yêu cầu làm chuẩn

- An ninh dùng `event_id` làm đơn vị cảnh báo cho `intrusion`, `restricted`, `loitering`.
- Hành vi dùng `occurrence_id` cho `long_presence`, `person_near_moto`, `gathering`.
- Bản tin start/update/end của cùng định danh cập nhật cùng bản ghi.
- Mỗi lượt Tụ tập vẫn giữ `group_id` và danh sách canonical ID của nhóm người thực tế.
- Trạng thái xử lý, bằng chứng và thao tác luôn gắn với UUID đầy đủ của bản ghi đang chọn.
- Giữ debounce, end grace, cách tạo lượt mới và thời gian cấu hình hiện có. Đổi phạm vi cooldown để người này không chặn người khác.
- Giữ dấu đỏ CAM 01 trên 60381 theo đúng camera, phiên và canonical ID đã xác nhận.

## 2. Những phần đã đọc và kết quả

Đường dẫn trong bảng tính từ `reuse_project`.

| Phần | File đã đối chiếu | Hiện trạng và tác động |
| --- | --- | --- |
| Quy tắc và bộ nhớ | `AGENTS.md`, `docs-ai/tong-quan.md`, `CONTEXT.md`, README backend/frontend/config | Phải xin duyệt DB/API/config trước khi sửa. Một số đoạn tổng quan là lịch sử, phải đối chiếu source và migration mới nhất |
| AI an ninh | `ai-worker/app/events/security_event_engine.py`, `ai-worker/app/config/events_config.py`, `ai-worker/app/runtime.py` | Candidate và active phân biệt canonical track. Cooldown v2 chỉ theo camera + ROI + loại, có thể chặn track khác |
| Hành vi | `ai-worker/app/events/behavior_output.py`, `backend/src/fa26ai42_backend/behavior_ingestion.py`, `redis_behaviors.py` | Mỗi occurrence đã riêng. Tụ tập có nhóm người riêng. Consumer hành vi chưa phát vào SSE dashboard chung |
| Redis và lưu an ninh | `backend/src/fa26ai42_backend/redis_events.py`, `event_ingestion.py`, `event_realtime.py` | Lưu theo event UUID. Chống transition lặp và tạo delivery lúc start mới. Sau đó còn gọi `attach_event` để gom nhóm |
| DB | `backend/src/fa26ai42_backend/models.py`, `backend/migrations/versions/` | Head source là `e15e20261128` sau `d14e20261126`. Event và occurrence đã có trạng thái/audit riêng. Không cần tạo lại chúng |
| API an ninh | `backend/src/fa26ai42_backend/api/events.py`, `event_groups.py`, `event_media.py` | API từng event đã có detail, handling, ảnh, clip, audit, deliveries. List từng event chỉ tối đa 200, chưa có cursor hoặc chip/count tương ứng |
| API hành vi | `backend/src/fa26ai42_backend/api/behaviors.py` | List có cursor, detail/handling/media theo occurrence. Chưa có counts và lịch sử gửi theo occurrence |
| Hàng đợi và gửi | `backend/src/fa26ai42_backend/alert_deliveries.py`, `alert_dispatch.py`, `alert_transports.py` | Queue đã dùng từng event/occurrence. Có unique theo đối tượng cảnh báo + kênh, claim bằng row lock, lease, attempt fencing và retry |
| Lịch sử gửi kênh | `backend/src/fa26ai42_backend/api/alert_channels.py`, `schemas.py` | Response chưa có occurrence ID, nên delivery hành vi có thể bị UI nhận nhầm thành gửi thử |
| Live và Sự kiện | `frontend/src/pages/EventsPage.tsx`, `CameraActivity.tsx`, `frontend/src/alerts/` | Danh sách, counts, detail, xử lý, xóa và attention còn phụ thuộc nhóm cảnh báo |
| Đánh dấu CAM 01 | `frontend/src/alerts/useConfirmedIntrusions.ts`, `intrusionTrial.ts`, `frontend/src/pages/LivePage.tsx`, `LiveOverlay.tsx` | Khóa camera/phiên/canonical đúng. Khôi phục lịch sử hiện còn duyệt qua API nhóm nên phải đổi nguồn đọc |
| Hợp đồng | `docs/contracts/dashboard-api-v2.md`, `behavior-integration-v1.md`, `config-contract-v2.md` và các schema liên quan | Event JSON 1.0.0, behavior transition v1 và Live v2 đủ định danh cho thay đổi này. Config hiện khóa cooldown scope cũ |

### 2.1. Phép tái hiện điểm chặn cooldown

Hai track vào cùng ROI lúc 100, debounce 1 giây, cooldown 10 giây theo cấu hình hiện tại.

| Thời điểm | Kết quả engine hiện có |
| --- | --- |
| 100 | Hai track bắt đầu chờ debounce |
| 101 | Track thứ nhất tạo start |
| 105 | Track thứ hai vẫn bị cooldown vùng chặn |
| 111 | Track thứ hai mới tạo start nếu vẫn đủ điều kiện |

Vì vậy, chỉ đổi danh sách UI chưa đáp ứng yêu cầu hai người cách nhau dưới 10 giây đều được cảnh báo đúng lúc.

## 3. Đơn vị dữ liệu và luồng đề xuất

```text
AI xác nhận từng event_id / occurrence_id
  -> Redis giữ start/update/end của chính định danh đó
  -> PostgreSQL cập nhật bản ghi gốc và audit
  -> Một logical delivery / định danh / kênh
  -> SSE chung và REST phân trang
  -> Live / Sự kiện hiển thị từng bản ghi
```

UI dùng khóa gồm loại nguồn và UUID gốc, ví dụ `security_event:<event_id>` hoặc `behavior_occurrence:<occurrence_id>`. Đây là khóa render có nguồn gốc xác định. API mutation vẫn nhận UUID gốc ở endpoint từng loại. Không dùng vị trí mảng hoặc ID nhóm cảnh báo thay cho UUID sự kiện.

## 4. Phương án DB cần duyệt

Đề xuất schema bổ sung **1.6.0**, migration mới nối sau `e15e20261128`. Giữ nguyên các migration đã chạy.

| Thay đổi | Mục đích |
| --- | --- |
| `events.deleted_at`, nullable timestamptz | Giữ chức năng ẩn cảnh báo đã xử lý ở cấp một event |
| `events.deleted_by_user_id`, nullable FK users, RESTRICT | Audit người ẩn sự kiện |
| Check hai trường xóa cùng null hoặc cùng có giá trị | Không có tombstone thiếu audit |
| `events.revision`, bigint mặc định 1, check >=1 | Xác nhận thao tác ẩn bằng If-Match. Thay đổi handling/lifecycle/evidence/deletion làm tăng revision, heartbeat thời gian đơn thuần không làm tăng |
| Index keyset toàn nguồn và theo camera ở cả hai bảng | Đề xuất `events(started_at DESC, event_id DESC)` và `events(camera_id, started_at DESC, event_id DESC)`, đều partial `deleted_at IS NULL`. Hành vi có hai index tương ứng với `occurrence_id`. Kiểm EXPLAIN và chi phí ghi trên clone trước triển khai |
| Nếu duyệt chính sách gửi thận trọng ở mục 8, mở rộng trạng thái delivery thêm `uncertain` | Ghi kết quả gửi chưa xác minh, không tự gửi lại trường hợp có thể đã được nhà cung cấp nhận |

Không tạo thêm bảng cảnh báo trùng với `events` hoặc `behavior_occurrences`. Giữ ràng buộc unique event/kênh và occurrence/kênh hiện có. Chưa thêm chức năng xóa hành vi vì UI hiện chưa có chức năng đó.

### 4.1. Bảo toàn lịch sử

- Giữ `events.group_id`, bảng `event_groups`, alias, `event_group_handling_operations` và audit cũ.
- Trạng thái từng event từng được xử lý cả nhóm đã lưu sẵn. Đọc trực tiếp, không gán lại `new` và không tạo audit thay thế.
- Nhóm đã xóa mềm tiếp tục ẩn khỏi feed/counts vận hành mới. Thực hiện bằng điều kiện tombstone nhóm chuẩn hoặc tombstone event. Event mới `group_id=NULL` vẫn hiển thị bình thường.
- Detail theo UUID, ảnh, clip và audit cũ tiếp tục đọc được theo quyền hiện có, kể cả bản ghi đã ẩn.
- Không copy ảnh/clip sang UUID mới và không đổi đường dẫn bằng chứng.
- Không suy diễn các cảnh báo AI đã bị cooldown cũ chặn thành dữ liệu lịch sử mới. Những event chưa từng được tạo không thể khôi phục từ DB.

### 4.2. Chuyển nhóm cảnh báo thành dữ liệu tương thích

- Event mới không được gắn vào nhóm cảnh báo.
- Event đã có group chỉ làm mới số liệu nhóm cũ khi lifecycle/handling thay đổi. Không nối thêm thành viên hoặc merge nhóm sau thời điểm chuyển đổi.
- Giữ GET nhóm/alias phục vụ lịch sử và liên kết cũ.
- PATCH cả nhóm mới và DELETE nhóm mới trả **410 Gone** với mã lỗi máy đọc được. Receipt của một PATCH thành công trước đó vẫn replay theo actor/payload checks hiện có, không thực hiện lại.
- Liên kết cũ `?group=...` mở thông báo tương thích cùng danh sách từng event thành viên để chọn đúng bản ghi. Không tự gán chi tiết của một event đại diện cho mọi thành viên.
- Nhóm đã xóa tiếp tục có trạng thái không còn khả dụng trong giao diện vận hành theo chính sách đã có.

## 5. Phương án API và SSE cần duyệt

Đề xuất **Dashboard API contract 3.0.0**, prefix vẫn `/api/v1` theo cách nâng đồng bộ nội bộ hiện có. Đây là thay đổi major vì dừng mutation cấp nhóm. Backend/frontend phải được nâng cùng bộ, không thay riêng UI trên backend cũ.

### 5.1. Feed và số đếm mới

| Endpoint đề xuất | Chức năng |
| --- | --- |
| `GET /api/v1/alerts` | Feed từng event/occurrence, không gộp. Response `{items, next_cursor, as_of}` |
| `GET /api/v1/alerts/counts` | Counts từng lượt trong cùng scope bộ lọc, cùng mốc server |

Bộ lọc đề xuất là `source` (`all`, `security_event`, `behavior_occurrence`), `camera_id`, `roi_id`, `kind`, `status`, `handling_status`, `risk_level`, `from_time`, `to_time`, `chip`, `camera_session_id`, `include_hidden`. `cursor` và `limit` dành cho danh sách. `include_hidden` mặc định false, dùng cho lịch sử kỹ thuật/khôi phục track theo quyền đọc hiện có.

- `kind` gồm ba loại an ninh và ba loại hành vi. Trường nào không phù hợp với nguồn được chọn trả 422.
- `chip`: pending = new/acknowledged, high = pending HIGH/CRITICAL, today = started trong ngày Việt Nam, closed = resolved/dismissed/false_alarm, all = toàn bộ scope được phép đọc.
- Counts trả `pending`, `high`, `today`, `closed`, `all`, `ongoing`, `top_ongoing_alert`, `as_of`, `today_start`, `today_end`. Mỗi số là số bản ghi, không có số nhóm hoặc tổng số lần của nhóm. Các chip là phép chiếu từ scope camera/ROI/loại/thời gian hiện tại, không chồng điều kiện chip đang chọn lên tất cả các chip.
- ongoing chỉ gồm active còn fresh theo thời gian server. Không dùng lifecycle active cũ để khẳng định vẫn đang trong vùng.
- `top_ongoing_alert` chọn trong các lượt fresh active theo mức CRITICAL/HIGH/MEDIUM/LOW, rồi `last_observed_at DESC`, `subject_type ASC`, `subject_id DESC`. Banner hiển thị mức riêng của lượt này. Số `+N` là các lượt fresh active còn lại trong scope, không phải số nhóm.
- Xếp mới nhất theo `(started_at DESC, subject_type ASC, subject_id DESC)`. Cursor ký HMAC mang scope, khóa cuối và hạn dùng. Phân trang bằng keyset, không lấy danh sách giới hạn rồi đếm ở frontend.
- Mỗi subject chỉ xuất hiện một lần. Khi SSE thay đổi thứ tự/bộ lọc, refetch trang đầu, bỏ cursor cũ và deduplicate theo loại nguồn + UUID, giữ selection/scroll/focus.
- Có thể lấy toàn bộ intrusion của camera/phiên qua cursor, kể cả event đã ẩn, để phục hồi dấu đỏ CAM 01. Việc này không đưa event đã ẩn trở lại danh sách vận hành.

Dạng item minh họa, đây là DTO đề xuất chứ chưa phải response đang chạy.

```json
{
  "subject_type": "security_event",
  "subject_id": "11111111-1111-4111-8111-111111111111",
  "event_id": "11111111-1111-4111-8111-111111111111",
  "occurrence_id": null,
  "camera_id": "22222222-2222-4222-8222-222222222222",
  "camera_name": "CAM 01 · Cổng",
  "roi_id": "33333333-3333-4333-8333-333333333333",
  "roi_name": "Vùng cổng",
  "camera_session_id": "44444444-4444-4444-8444-444444444444",
  "canonical_track_id": "44444444-4444-4444-8444-444444444444:8",
  "kind": "intrusion",
  "object_class": "person",
  "person_track_ids": [],
  "vehicle_track_id": null,
  "group_id": null,
  "started_at": "2026-11-29T12:00:00Z",
  "last_observed_at": "2026-11-29T12:00:03Z",
  "ended_at": null,
  "status": "active",
  "handling_status": "new",
  "risk_level": "HIGH",
  "has_snapshot": true,
  "has_clip": true,
  "revision": 1,
  "hidden": false
}
```

Với hành vi, `subject_type=behavior_occurrence`, `subject_id=occurrence_id`, `event_id=null`, lấy members/vehicle/group từ bản ghi gốc. `revision` có thể null vì xử lý hành vi hiện dùng row lock và terminal-state conflict. Với an ninh cũ không xác minh được tiền tố session UUID, `camera_session_id=null`, không phát minh phiên hoặc sửa canonical ID. Chỉ điền tên camera/ROI khi tra được đúng bản ghi, thiếu tên dùng nhãn dự phòng ổn định.

### 5.2. Giữ và bổ sung các thao tác từng bản ghi

| Endpoint | Hướng xử lý |
| --- | --- |
| GET/PATCH handling, media, transitions, deliveries dưới `/events/{event_id}` | Tái sử dụng UUID gốc và quyền hiện có. EventResponse bổ sung revision phục vụ xác nhận xóa |
| GET/PATCH handling/media dưới `/behavior-occurrences/{occurrence_id}` | Giữ định dạng hiện có và đúng occurrence. Khóa row, cùng trạng thái replay không thêm audit |
| `DELETE /events/{event_id}` mới | Admin trong Đã xử lý, If-Match revision. Chỉ ẩn một event đã terminal về handling và không có fresh active. 204 idempotent, 409 nếu điều kiện đổi, 428 thiếu precondition |
| `GET /behavior-occurrences/{occurrence_id}/deliveries` mới | Lịch sử gửi đúng lượt, cursor như security deliveries |
| `GET /behavior-occurrences/{occurrence_id}/handling-transitions` mới | Đọc audit hành vi đang có trong DB, không tạo audit mới |
| Lịch sử gửi của kênh và từng sự kiện | Thêm `subject_type`, `occurrence_id` để phân biệt an ninh, hành vi, gửi thử. Giữ event_id và delivery_ref hiện có |

401 xóa phiên đăng nhập theo client hiện có. 403 giữ phiên và báo thiếu quyền. 404 đúng bản ghi/bằng chứng. 409 tải lại trạng thái trước khi thao tác. 422 không hợp lệ. 410 thông báo chức năng nhóm cũ đã dừng và hướng sang bản ghi riêng. Mutation từng bản ghi phải khóa và kiểm tra ở backend, không chỉ ẩn nút.

### 5.3. SSE

- Giữ `GET /events/stream`, cursor và event `security-event` cùng payload security gốc. Các trường bổ sung phải được version hóa trong API contract.
- Thêm event `behavior-occurrence` mang DTO occurrence đã lưu. Consumer hành vi và handling publish sau commit vào dashboard stream chung bằng discriminator nguồn + UUID.
- Event bus frontend dùng chung một kết nối, đọc lại bản ghi gốc, deduplicate theo nguồn + UUID. Update/end chỉ thay bản ghi đã có.
- SSE bị gián đoạn vẫn đối soát REST mỗi 3 giây theo attention config hiện có. Không coi publish Redis là giao dịch bền vững cùng PostgreSQL.
- Khi ẩn event, gửi cập nhật để client đối soát. Feed/counts vận hành loại tombstone, detail và hook intrusion vẫn được đọc lịch sử theo quyền.

## 6. Bản tin và cấu hình cần duyệt

### 6.1. Giữ bản tin

- Giữ Event JSON `1.0.0`, `dedup_key` bốn phần hiện có và UUID các bản tin cũ.
- Giữ behavior transition v1, occurrence_id, sequence, group_id, members và Live v2.
- Session của security event hiện đã nằm trong canonical ID dạng `session_uuid:số`. Khóa runtime mới vẫn phải kiểm đủ camera + session + ROI + loại + toàn bộ canonical ID.
- Không thêm trường bắt buộc vào AI wire payload chỉ để đổi cách trình bày.

### 6.2. Cấu hình events 3.0.0

Đề xuất config schema mới, giữ toàn bộ giá trị ngưỡng đã lưu. Minh họa phần thay đổi mặc định toàn cục.

```json
{
  "schema_version": "3.0.0",
  "timing": {
    "debounce_seconds": 1,
    "end_grace_seconds": 2,
    "cooldown_seconds": 10,
    "update_interval_seconds": 5,
    "cooldown_scope": "camera_session_roi_event_type_track"
  }
}
```

- Đây là đoạn minh họa, không phải toàn bộ file và không ghi đè override camera. CAM 01 vẫn giữ debounce đã chỉnh trên bản thử. Các luật hành vi đang dùng 5 giây để test tiếp tục giữ giá trị đó.
- Cooldown vẫn tính từ start được chấp nhận như v2, chỉ thay phạm vi sang từng track. Không tự đổi sang tính từ end vì điều đó thay cách tạo lượt khi cùng đối tượng rời rồi quay lại.
- Track đang active tiếp tục update cùng event. Track khác cùng ROI có cửa sổ riêng. Phiên mới có scope mới.
- Cache cấp process dọn entry hết hạn để số session/track không tăng vô hạn. Không tuyên bố cooldown bền qua restart khi chưa có cơ chế lưu bền.
- `grouping.window_seconds` giữ để đọc cấu hình/lịch sử cũ, không dùng gom event mới và không xuất thành ô chỉnh gom cảnh báo trong UI mới. `grouping.active_freshness_seconds` tiếp tục dùng xác định active còn mới, không đổi số đã lưu.
- Tiếp tục đọc cấu hình cũ để chuyển đổi có dry-run. Chỉ ghi revision 3.0 mới sau khi owner duyệt. Không sửa ngược revision cũ.
- Cập nhật đồng bộ JSON Schema mới, validator, parser AI, runtime exporter/loader, effective/CAS API và frontend. ConfigRevision hỗ trợ 3.0 và giữ các trường `behaviors` đã lưu qua merge hiện có. Các API hành vi 2.1 cũ tiếp tục đọc được, không làm mất cấu hình khi lưu form an ninh.
- Khi scope đã chuyển sang 3.0, request ghi 2.0/2.1 vào scope đó trả 409 yêu cầu client mới, không hạ version hoặc tự ghi đè. Cả form an ninh và hành vi mới gửi revision 3.0 với CAS và giữ các override ngoài phần đang chỉnh. GET effective báo đúng version hiệu lực. GET hành vi tiếp tục trả cấu hình hành vi theo hình dạng đọc hiện có.
- Risk mặc định Cao và mức do admin chọn giữ nguyên, không chấm lại lịch sử.

### 6.3. Liên kết trong thông báo

Đề xuất bổ sung biến public không chứa bí mật `DASHBOARD_PUBLIC_BASE_URL` ở backend và `.env.example`.

- An ninh dẫn tới `/events?event=<event_id>`.
- Hành vi dẫn tới `/events?view=behaviors&occurrence=<occurrence_id>`.
- Mỗi môi trường dùng origin riêng, không hard-code cổng thử vào sender sản phẩm.
- Chưa có địa chỉ truy cập ngoài máy được chủ dự án cung cấp. Khả năng người nhận Telegram/email truy cập dashboard từ thiết bị khác là **UNKNOWN**. Bản thử kiểm liên kết tại origin local, không tuyên bố hoạt động từ Internet.

## 7. Thay đổi UI dự kiến

Giữ khung trang, màu, camera wall Full/1/4/8, bố cục hai cột, bộ lọc và công tắc âm hiện có.

```text
LIVE — camera đang chọn
┌────────────────────────────┬─────────────────────────────────┐
│ Video + ROI + bbox + vệt    │ Cảnh báo camera                 │
│ Ảnh lỗi vẫn giữ ảnh cũ      │ [Chưa xử lý 2] [Cao trở lên 2]  │
│ Status overlay ổn định     │ [Hôm nay ...] [Đã xử lý ...]    │
│                            │ Xâm nhập · Người · ID 8         │
│                            │ CAM 01 · Vùng cổng · 19:00:00   │
│                            │ Cao · Chưa xử lý · SK-11111111  │
│                            │────────────────────────────────│
│                            │ Xâm nhập · Người · ID 9         │
│                            │ CAM 01 · Vùng cổng · 19:00:02   │
│                            │ Cao · Chưa xử lý · SK-55555555  │
└────────────────────────────┴─────────────────────────────────┘

SỰ KIỆN — giữ hai tab Cảnh báo / Hành vi
┌────────────────────────────┬─────────────────────────────────┐
│ Chips đếm từng bản ghi     │ Xâm nhập · SK-11111111          │
│ Danh sách từng event       │ Người · ID 8 · CAM 01 · Cổng    │
│ hoặc từng occurrence      │ [Xử lý] [Báo nhầm] [Xem camera] │
│ Có Tải thêm theo cursor   │ [Tổng quan] [Clip] [Audit/Gửi]  │
│ Không còn hàng nhóm × N   │ Ảnh/bbox đúng event đang chọn   │
└────────────────────────────┴─────────────────────────────────┘
```

- Live lấy cả an ninh và hành vi của camera. Trang Sự kiện giữ hai tab hiện có, cùng nguồn feed nhưng lọc loại nguồn tương ứng. Chuyển tab không đánh đồng hai miền định danh.
- Mỗi hàng hiện loại, tên camera/ROI nếu có, object class + ID hoặc nhóm người, started time, mức, handling. Tụ tập có thể hiện “3 người” cùng thành viên trong chi tiết, không hiện “3 cảnh báo”.
- Lấy mức độ riêng đã lưu của mỗi event/occurrence, không dùng mức cao nhất của nhóm lịch sử để gán cho từng thành viên.
- Tái sử dụng EventDetail, ảnh toàn khung/bbox, clip và delivery theo UUID. Loại tab “Các lần” của nhóm cảnh báo, thay bằng audit/trạng thái từng bản ghi.
- Xử lý/Báo nhầm chỉ gọi endpoint của bản ghi chọn. Sau lỗi chưa rõ kết quả, đọc lại trước retry. Không gọi PATCH nhóm.
- Giữ keyboard J/K/Enter/A/F, focus, scroll anchor, trạng thái tải/lỗi/rỗng, VI/EN và responsive.
- Attention, âm và viền camera xác nhận mỗi định danh mới đúng một lần trong phiên UI. Những update/end, replay hoặc REST hydrate không được coi là cảnh báo mới.
- Hook CAM 01 khôi phục bằng feed từng event, lọc camera/phiên/intrusion và đọc đủ cursor, kể cả lịch sử đã ẩn. Không xóa dấu đỏ khi ended/handled/ẩn bản ghi. Reset khi session đổi.

## 8. Kênh gửi, chống trùng và điểm cần chọn

Đã có ràng buộc một logical delivery cho mỗi event/kênh hoặc occurrence/kênh. Giữ và kiểm thử replay start, update/end, ingest đồng thời, hai worker claim và quota Redis.

- Giới hạn tốc độ nội bộ giữ delivery chờ, `next_attempt_at` và lý do. Khi quota nội bộ đầy không tăng số lần gọi nhà cung cấp.
- Retry dùng cùng delivery_ref và subject UUID, không gộp các đối tượng khác vào một tin.
- Không enqueue lại toàn bộ lịch sử sau chuyển đổi. Không tự gửi thử Telegram/email thật trong kiểm thử.
- Source an ninh hiện enqueue mọi kênh đang bật. Behavior dùng `channels_by_kind` đã chọn. Chưa thấy quy tắc routing theo mức độ cho security trong sender. Giữ lựa chọn đang có, không phát minh bộ lọc mức độ mới.

**Giới hạn cần quyết định:** sender hiện có thể gọi Telegram/SMTP thành công rồi mất phản hồi hoặc crash trước khi commit `sent`. Unique DB ngăn tạo delivery thứ hai nhưng chưa ngăn lần gọi ngoài thứ hai sau lease timeout. Vì vậy chưa thể xác nhận tiêu chí không gửi ngoài trùng tuyệt đối bằng cơ chế hiện tại.

Hai hướng để chủ dự án chọn trước khi sửa.

1. **Đề xuất thận trọng:** trường hợp biết chắc chưa gửi/đã bị từ chối thì retry như chính sách hiện có. Trường hợp timeout/crash sau khi bắt đầu gửi mà chưa xác minh kết quả thì giữ `uncertain`, không tự gửi lại, hiển thị để kiểm tra. Lease hết hạn của lượt gửi ngoài chưa rõ cũng đi theo hướng này. Không thêm nút gửi lại ngoài phạm vi duyệt. Cách này ưu tiên tránh tự gửi trùng, có thể để một cảnh báo chưa được người nhận nhận thực tế.
2. **Giữ retry hiện tại:** ưu tiên tiếp tục thử giao tin sau lỗi, công khai khả năng một tin ngoài có thể trùng khi kết quả lần gửi trước không rõ. Một logical delivery trong DB vẫn duy nhất. Khi chọn hướng này, tiêu chí nghiệm thu phải ghi rõ giới hạn.

Chủ dự án đã chọn hướng 1. Constraint trạng thái thuộc IA2, chính sách worker gửi thuộc IA4. Chưa tuyên bố cơ chế này đã chạy trên dịch vụ.

## 9. Bảy task triển khai tuần tự

Chi tiết checklist và trạng thái tại [file tiến độ](../docs-ai/viec/task-individual-alerts-20261129.md). Mỗi task kết thúc bằng test và báo cáo, dừng chờ duyệt trước task tiếp theo.

| Task | Phụ thuộc | Nội dung | Xong khi chủ dự án tự kiểm trong vài phút |
| --- | --- | --- | --- |
| IA1 Khảo sát và phương án | Yêu cầu | Đọc luồng, ghi điểm chặn, draft DB/API/config và gom câu hỏi | Đọc tài liệu này và các lựa chọn cần duyệt. Phần khảo sát xong, chốt hợp đồng còn chờ |
| IA2 Hợp đồng, DB và tương thích | IA1 được duyệt | Version hợp đồng, migration bổ sung, giữ trạng thái/audit/media/nhóm cũ, dừng mutation nhóm mới | Trên DB clone, so fingerprint dữ liệu gốc, migration/check và các ca tương thích đạt |
| IA3 AI tạo từng sự kiện | IA2 nghiệm thu | Cooldown đúng track/session, không chặn người khác, giữ debounce/lifecycle | Test hai người cách 2 giây và cùng frame tạo hai UUID. Một track đang active vẫn một UUID |
| IA4 API, SSE và hàng đợi | IA3 nghiệm thu | Feed/count cursor, handling từng bản ghi, behavior realtime/delivery, retry theo lựa chọn mục 8 | API test list/count/UUID/audit, replay và worker đồng thời đạt |
| IA5 Live và trang Sự kiện | IA4 nghiệm thu | Hàng từng sự kiện, chi tiết, handling, chips, deeplink, attention, lịch sử và xóa từng event | Trên preview riêng, xử lý một hàng không đổi hàng khác. Full/1/4/8 và dấu đỏ CAM 01 đạt |
| IA6 Hồi quy và tình huống thật | IA5 nghiệm thu | Chrome + DB/Redis thật test riêng, video CAM 01, nhiều trang dữ liệu và mất kếtnnới  | Build/test đạt, có JSON/ảnh chứng minh từng tiêu chí, bảo toàn dữ liệu clone |
| IA7 Đưa lên bản thử và bàn giao | IA6 nghiệm thu + duyệt tác động dịch vụ | Backup/restore thử, triển khai đồng bộ lên 60381, kiểm sau triển khai và rollback | UUID/media/audit còn nguyên, hai alert độc lập đúng, các dịch vụ khỏe. 18082 chỉ làm trong bước được duyệt riêng |

## 10. Kiểm thử bắt buộc sau duyệt

- [ ] Hai người cùng ROI trong dưới 10 giây, cả hai đạt debounce, tạo hai event_id và hai hàng.
- [ ] Hai track đạt debounce cùng frame không chặn nhau.
- [ ] Cùng event start/update/end/replay chỉ một hàng và một delivery mỗi kênh.
- [ ] Cùng số track ở hai phiên không nhận cooldown hoặc dấu đỏ của nhau.
- [ ] Xử lý/Báo nhầm một event hoặc occurrence không đổi bản ghi khác.
- [ ] Counts đúng toàn bộ bộ lọc qua nhiều trang và ranh giới ngày Việt Nam.
- [ ] Trạng thái/audit từ bulk handling cũ giữ nguyên, nhóm đã ẩn không tự xuất hiện lại.
- [ ] Ảnh toàn khung/bbox, clip, deliveries và deeplink đúng UUID.
- [ ] Tụ tập giữ group_id và members thực tế, mỗi occurrence một hàng.
- [ ] SSE lặp, đứt/nối, REST reconcile và chuyển chip không tạo hàng hoặc âm trùng.
- [ ] Quota đầy giữ hàng chờ. Worker đồng thời không tạo delivery trùng. Kịch bản timeout/crash theo chính sách mục 8 được duyệt.
- [ ] CAM 01 xanh trước xác nhận, đỏ sau xác nhận, giữ đỏ khi ra ROI/ended/handled/mất dấu ngắn, bố cục và remount không đổi trạng thái, phiên mới reset.
- [ ] Typecheck, build, test AI/backend/FE liên quan đạt. Các module đổi giữ chuẩn coverage của bộ kiểm thử dự án.
- [ ] Không sửa model, thuật toán tracker, nguồn video hoặc ROI của chủ dự án để làm test đạt.
- [ ] Không xóa file/media/DB gốc, không cài dependency mới ngoài phê duyệt.

## 11. Kết quả bước khảo sát và giới hạn

Đã chạy validator hợp đồng hiện tại: **PASS all Task 01 contract checks**. Đây là baseline trước khi thay đổi, không phải chứng nhận hệ thống từng sự kiện đã triển khai.

IA2 đã kiểm migration trên clone DB thật,224backend test và100% dòng/nhánh của năm module sửa. [Biên bản IA2](testing/individual-alerts-ia2-20261129.md) ghi đủ bằng chứng. Chưa build UI mới, test AI theo cooldown mới hoặc gửi thông báo thật. Chưa restart hoặc thay dịch vụ60381/18082. Hiệu năng feed UNION cần đo khi query được thực hiện ởIA4. Địa chỉ dashboard để người nhận truy cập ngoài máy còn UNKNOWN.

Lệnh xem và kiểm lại từ đúng thư mục.

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project'
Get-Content '.\docs\individual-alerts-proposal-20261129.md'
Get-Content '.\docs-ai\viec\task-individual-alerts-20261129.md'
& 'C:\Users\LECOO\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\bin\node.exe' '.\tools\validate_contracts.mjs'
```

**Điểm dừng tiếp theo:** hoàn tất và báo cáo IA2, chờ nghiệm thu trước IA3. Việc triển khai 60381/18082 thuộc bước riêng.
