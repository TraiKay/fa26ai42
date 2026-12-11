# Hợp đồng schema PostgreSQL version 1.7

## Bổ sung hiện hành 1.7 — 30/11/2026

Migration `g17e20261130` nối sau `f16e20261129`, mở rộng bảng `rois` phục vụ vùng hệ thống toàn khung cho chính sách phát hiện theo camera:

- Mở rộng `ck_rois_rule_type_allowed`: `rule_type IN ('intrusion', 'restricted', 'loitering', 'behavior_only')`. Security Event (`events.event_type`) vẫn giữ nguyên chỉ `'intrusion'`, `'restricted'`, `'loitering'`.
- Bổ sung cột `rois.system_rule` (`text`, nullable): `NULL` cho ROI do người dùng vẽ, hoặc một trong bốn giá trị `'intrusion'`, `'restricted'`, `'loitering'`, `'person_near_moto'` cho ROI toàn khung do backend quản lý.
- Partial unique index `uq_rois_camera_system_rule` trên `(camera_id, system_rule)` khi `system_rule IS NOT NULL AND deleted_at IS NULL`.
- Check `ck_rois_system_rule_allowed` và `ck_rois_system_rule_type_consistent`: `system_rule` an ninh phải khớp `rule_type`; `system_rule = 'person_near_moto'` bắt buộc `rule_type = 'behavior_only'`.
- Cập nhật `ck_rois_rule_groups_consistent`: cho phép `behavior_only` khi `system_rule = 'person_near_moto'` với `groups_watched = '[]'` và `groups_forbidden = '[]'`.
- Downgrade từ chối rollback khi tồn tại ROI có `rule_type = 'behavior_only'` hoặc `system_rule IS NOT NULL`, hoặc tồn tại `config_revisions` có `config_version = '3.1.0'` hoặc khóa `'detection'`.

## Bổ sung hiện hành 1.5 và 1.6 — 29/11/2026

Migration `e15e20261128` thêm behavior_occurrences, behavior_handling_transitions và FK behavior_occurrence_id trên alert_deliveries theo [hợp đồng hành vi](behavior-integration-v1.md). Group_id của Tụ tập là danh tính nhóm người thực tế, giữ nguyên.

Chủ dự án duyệt schema1.6, migration `f16e20261129` nối sau e15. Migration trước giữ nguyên. Thêm vào events:

| Cột | Ràng buộc |
| --- | --- |
| revision | bigint NOT NULL DEFAULT1, check >=1 |
| deleted_at | timestamptz nullable |
| deleted_by_user_id | bigint nullable FK users.id RESTRICT |

Check deletion_audit_complete yêu cầu hai trường xóa cùng null hoặc cùng có giá trị. Revision tăng khi lifecycle/risk/evidence/handling/deletion thay đổi có ý nghĩa, heartbeat chỉ thời gian không tăng. Dữ liệu cũ nhận revision1 và hai trường null, không ghi lại UUID/audit/media/config cũ.

Index keyset `ix_events_alert_feed(started_at DESC,event_id DESC)` và `ix_events_alert_camera_feed(camera_id,started_at DESC,event_id DESC)` đều partial deleted_at IS NULL. Behavior có `ix_behavior_occurrences_alert_feed(started_at DESC,occurrence_id DESC)` và index camera tương ứng. Unique event/channel và behavior/channel hiện có tiếp tục bảo vệ một logical delivery.

Delivery status constraint bổ sung uncertain, giữ toàn bộ trạng thái cũ. Đây là kết quả gửi ngoài chưa xác minh, không đồng nghĩa failed hoặc đã nhận. IA4 mới áp dụng chính sách worker, không tự gửi lại uncertain.

Giữ event_groups/aliases/operation receipts/membership/audit cũ. Event mới group_id null, nhóm cũ không nhận event mới. Tombstone nhóm tiếp tục ẩn các thành viên trong feed vận hành mới, nhưng detail/media/audit gốc vẫn đọc được theo quyền. Không backfill tạo nhóm và không sửa trạng thái xử lý cũ.

Downgrade f16 khóa events/alert_deliveries và từ chối nếu có tombstone event, revision khác1 hoặc uncertain. Không xóa các dấu vết mới để ép downgrade. Chỉ round-trip trên DB test có điều kiện phù hợp, triển khai thật cần forward recovery hoặc restore bản đồng bộ.

Các phần mô tả nhóm ở bên dưới là hợp đồng lịch sử1.3/1.4. API3 thay thao tác nhóm bằng bản ghi độc lập theo [hợp đồng hiện hành](dashboard-api-v3.md).

## Thông tin hợp đồng

- Contract version: `1.4.0`.
- Database: PostgreSQL.
- Migration implementation: Alembic, thực hiện ở Task 5.
- Frontend không kết nối trực tiếp PostgreSQL; mọi truy cập qua backend.
- Timestamp dùng `timestamptz` và lưu theo UTC.
- Khóa nội bộ dùng `bigint GENERATED ALWAYS AS IDENTITY`.
- Định danh xuất hiện trong event/API dùng `uuid` riêng và có unique constraint.
- Polygon, bbox, foot point và cấu hình linh hoạt dùng `jsonb` có validation ở backend.
- Không lưu token, mật khẩu SMTP, mật khẩu camera hoặc Telegram secret trong database.

## Quan hệ tổng quát

```text
users
  └── config_revisions.created_by_user_id

cameras
  ├── rois
  └── events

rois
  └── events

events
  ├── event_transitions
  ├── event_handling_transitions
  └── alert_deliveries

alert_channels
  └── alert_deliveries
```

## users

Tài khoản đăng nhập và vai trò hệ thống.

| Cột | Kiểu | Ràng buộc |
|---|---|---|
| `id` | `bigint` | Primary key, identity |
| `public_id` | `uuid` | Unique, not null |
| `username` | `text` | Unique, not null, normalized lowercase |
| `password_hash` | `text` | Not null; chỉ chứa password hash |
| `role` | `text` | Not null; check `admin` hoặc `user` |
| `is_active` | `boolean` | Not null, mặc định true |
| `created_at` | `timestamptz` | Not null |
| `updated_at` | `timestamptz` | Not null |
| `deleted_at` | `timestamptz` | Nullable; soft delete |

Index:

- Unique partial index trên `username` khi `deleted_at IS NULL`.
- Index trên `role, is_active`.

## cameras

Nguồn video được backend quản lý.

| Cột | Kiểu | Ràng buộc |
|---|---|---|
| `id` | `bigint` | Primary key, identity |
| `public_id` | `uuid` | Unique, not null |
| `name` | `text` | Not null |
| `source_type` | `text` | Check `rtsp` hoặc `file` |
| `source_uri` | `text` | Not null; không chứa credential thật |
| `secret_ref` | `text` | Nullable; tên biến môi trường hoặc secret reference |
| `enabled` | `boolean` | Not null, mặc định true |
| `health_status` | `text` | Check `unknown`, `online`, `offline`, `degraded` |
| `last_seen_at` | `timestamptz` | Nullable |
| `created_at` | `timestamptz` | Not null |
| `updated_at` | `timestamptz` | Not null |
| `deleted_at` | `timestamptz` | Nullable |

Index:

- Index trên `enabled, health_status`.
- Unique partial index trên `name` khi `deleted_at IS NULL`.

## rois

ROI và quy tắc sự kiện chính của ROI. Mỗi ROI có đúng một `rule_type`.

| Cột | Kiểu | Ràng buộc |
|---|---|---|
| `id` | `bigint` | Primary key, identity |
| `public_id` | `uuid` | Unique, not null |
| `camera_id` | `bigint` | Foreign key `cameras.id`, not null |
| `name` | `text` | Not null |
| `rule_type` | `text` | Check `intrusion`, `restricted`, `loitering` |
| `polygon` | `jsonb` | Not null; mảng tối thiểu ba điểm `[x, y]` |
| `coordinate_space` | `jsonb` | Not null; chứa width, height và mode `pixel` hoặc `normalized` |
| `groups_watched` | `jsonb` | Not null, mặc định `[]` |
| `groups_forbidden` | `jsonb` | Not null, mặc định `[]` |
| `rule_parameters` | `jsonb` | Not null, mặc định `{}` |
| `enabled` | `boolean` | Not null, mặc định true |
| `revision` | `bigint` | Not null, bắt đầu từ 1 |
| `created_at` | `timestamptz` | Not null |
| `updated_at` | `timestamptz` | Not null |
| `deleted_at` | `timestamptz` | Nullable |

Ràng buộc nghiệp vụ:

- `intrusion`: `groups_watched` không rỗng và `groups_forbidden` rỗng.
- `restricted`: `groups_forbidden` không rỗng.
- `loitering`: `groups_watched` không rỗng và `rule_parameters` có `dwell_seconds`.
- Polygon phải nằm trong coordinate space của camera.

Index:

- Index trên foreign key `camera_id`.
- Index trên `camera_id, enabled`.
- Unique partial index trên `camera_id, name` khi `deleted_at IS NULL`.
- GIN index trên `groups_watched` và `groups_forbidden` chỉ thêm khi truy vấn thực tế cần containment.

## events

Trạng thái hiện tại của một Security Event.

| Cột | Kiểu | Ràng buộc |
|---|---|---|
| `id` | `bigint` | Primary key, identity |
| `event_id` | `uuid` | Unique, not null; ID từ AI worker |
| `schema_version` | `text` | Not null; version event contract |
| `camera_id` | `bigint` | Foreign key `cameras.id`, not null |
| `roi_id` | `bigint` | Foreign key `rois.id`, not null |
| `canonical_track_id` | `text` | Not null; chỉ ổn định trong camera session |
| `event_type` | `text` | Check `intrusion`, `restricted`, `loitering` |
| `status` | `text` | Check `active`, `ended` |
| `handling_status` | `text` | Check `new`, `acknowledged`, `resolved`, `dismissed`, `false_alarm`; mặc định `new` |
| `handled_by_user_id` | `bigint` | Nullable; foreign key `users.id` |
| `handled_at` | `timestamptz` | Nullable; bắt buộc khi handling status khác `new` |
| `handling_note` | `text` | Nullable; tối đa 2000 ký tự ở API |
| `object_class` | `text` | Check `moto`, `truck`, `bus`, `person`, `car` |
| `object_group` | `text` | Check `people`, `two_wheelers`, `four_wheelers` |
| `confidence` | `numeric(5,4)` | Check từ 0 đến 1 |
| `bbox` | `jsonb` | Not null |
| `foot_point` | `jsonb` | Not null |
| `risk_score` | `smallint` | Check từ 0 đến 100 |
| `risk_level` | `text` | Check `LOW`, `MEDIUM`, `HIGH`, `CRITICAL` |
| `dedup_key` | `text` | Not null |
| `started_at` | `timestamptz` | Not null |
| `last_observed_at` | `timestamptz` | Not null |
| `ended_at` | `timestamptz` | Nullable; bắt buộc khi status `ended` |
| `snapshot_path` | `text` | Nullable; đường dẫn tương đối hoặc object key |
| `clip_path` | `text` | Nullable; đường dẫn tương đối hoặc object key |
| `metadata` | `jsonb` | Not null, mặc định `{}` |
| `created_at` | `timestamptz` | Not null |
| `updated_at` | `timestamptz` | Not null |

Index:

- Index trên mọi foreign key `camera_id`, `roi_id`.
- Composite index `camera_id, status, started_at DESC`.
- Composite index `event_type, started_at DESC`.
- Index `risk_level, started_at DESC`.
- Composite index `handling_status, updated_at DESC`.
- Partial unique index trên `dedup_key` khi `status = 'active'` để ngăn hai event active trùng nhau.
- BRIN index trên `started_at` chỉ thêm khi dữ liệu đủ lớn và benchmark chứng minh có lợi.

Không hard-delete event trong luồng thông thường.

`status` chỉ phản ánh lifecycle do AI worker quản lý. `handling_status` phản ánh thao tác nghiệp vụ của bảo vệ và không được thay đổi `status`.

## event_transitions

Lịch sử append-only của vòng đời event.

| Cột | Kiểu | Ràng buộc |
|---|---|---|
| `id` | `bigint` | Primary key, identity |
| `event_id` | `bigint` | Foreign key `events.id`, not null |
| `lifecycle` | `text` | Check `start`, `update`, `end` |
| `occurred_at` | `timestamptz` | Not null |
| `payload` | `jsonb` | Not null; event JSON đúng contract version |
| `created_at` | `timestamptz` | Not null |

Index:

- Index trên foreign key `event_id`.
- Unique index trên `event_id, lifecycle, occurred_at`.
- Composite index `event_id, occurred_at` phục vụ timeline.

## event_handling_transitions

Lịch sử append-only của thao tác xử lý event trên dashboard.

| Cột | Kiểu | Ràng buộc |
|---|---|---|
| `id` | `bigint` | Primary key, identity |
| `event_id` | `bigint` | Foreign key `events.id`, not null |
| `from_status` | `text` | Check `new`, `acknowledged`, `resolved`, `dismissed`, `false_alarm` |
| `to_status` | `text` | Check `acknowledged`, `resolved`, `dismissed`, `false_alarm` |
| `handled_by_user_id` | `bigint` | Foreign key `users.id`, not null |
| `note` | `text` | Nullable |
| `occurred_at` | `timestamptz` | Not null |

Index:

- Index trên `event_id` và `handled_by_user_id`.
- Composite index `event_id, occurred_at` phục vụ audit timeline.

Ràng buộc nghiệp vụ:

- `new` chuyển sang `acknowledged`, `resolved`, `dismissed` hoặc `false_alarm`.
- `acknowledged` chuyển sang `resolved`, `dismissed` hoặc `false_alarm`.
- `resolved`, `dismissed` và `false_alarm` là trạng thái cuối.
- Request lặp lại đúng trạng thái hiện tại không tạo transition mới.

## alert_channels

Kênh cảnh báo và cấu hình không bí mật.

| Cột | Kiểu | Ràng buộc |
|---|---|---|
| `id` | `bigint` | Primary key, identity |
| `public_id` | `uuid` | Unique, not null |
| `name` | `text` | Not null |
| `channel_type` | `text` | Check `dashboard`, `telegram`, `email` |
| `enabled` | `boolean` | Not null |
| `settings` | `jsonb` | Not null; không chứa secret |
| `secret_ref` | `text` | Nullable; tham chiếu biến môi trường |
| `created_at` | `timestamptz` | Not null |
| `updated_at` | `timestamptz` | Not null |

Index:

- Index trên `enabled, channel_type`.
- Unique index trên `name`.

## alert_deliveries

Một delivery cho một sự kiện và một kênh, hoặc một delivery độc lập cho mỗi lần gửi thử.

| Cột | Kiểu | Ràng buộc |
|---|---|---|
| `id` | `bigint` | Primary key, identity |
| `event_id` | `bigint` | Foreign key `events.id`. Null dành cho lần gửi thử |
| `channel_id` | `bigint` | Foreign key `alert_channels.id`, not null |
| `status` | `text` | Check `pending`, `sending`, `sent`, `failed`, `rate_limited` |
| `attempt_count` | `smallint` | Not null, mặc định 0 |
| `next_attempt_at` | `timestamptz` | Nullable. Là lịch thử tiếp theo khi chờ gửi, hoặc thời điểm hết hạn giữ việc khi `sending` |
| `sent_at` | `timestamptz` | Nullable |
| `last_error_code` | `text` | Nullable; không chứa secret hoặc payload nhạy cảm |
| `created_at` | `timestamptz` | Not null |
| `updated_at` | `timestamptz` | Not null |

Index:

- Index trên mọi foreign key.
- Composite index `status, next_attempt_at` cho worker retry.
- Unique index trên `event_id, channel_id` cho lần gửi chính. PostgreSQL cho phép nhiều delivery có `event_id = NULL` trong cùng kênh.

## config_revisions

Lịch sử override runtime được admin thay đổi.

| Cột | Kiểu | Ràng buộc |
|---|---|---|
| `id` | `bigint` | Primary key, identity |
| `scope` | `text` | Check `global`, `camera`, `roi` |
| `scope_public_id` | `uuid` | Nullable cho global, bắt buộc cho camera/roi |
| `revision` | `bigint` | Not null |
| `config_version` | `text` | Not null |
| `config` | `jsonb` | Not null; chỉ chứa field override được whitelist |
| `checksum` | `text` | Not null |
| `is_active` | `boolean` | Not null |
| `created_by_user_id` | `bigint` | Foreign key `users.id`, not null |
| `created_at` | `timestamptz` | Not null |

Index:

- Index trên foreign key `created_by_user_id`.
- Unique index `scope, scope_public_id, revision` với xử lý riêng cho global scope.
- Partial unique index bảo đảm chỉ một revision active cho mỗi scope target.

## Chính sách foreign key

- Camera/ROI đã có event không được hard-delete; dùng `deleted_at`.
- `event_transitions` và `alert_deliveries` dùng `ON DELETE RESTRICT` đối với event.
- `event_handling_transitions` dùng `ON DELETE RESTRICT` đối với event và user xử lý.
- ROI dùng `ON DELETE RESTRICT` đối với camera.
- Config revision dùng `ON DELETE RESTRICT` đối với user tạo revision.

## Phân quyền dữ liệu

- `admin`: quản lý users, cameras, rois, config revisions và alert channels; xem và xử lý events.
- `user`: xem camera/live, xem events và cập nhật trạng thái xử lý event ở interface được backend cho phép.
- Database không được expose trực tiếp cho frontend.
- Backend phải kiểm tra role cho mọi thao tác quản trị; ẩn nút frontend không được xem là kiểm soát phân quyền.

## Changelog

- `1.0.0`: định nghĩa ban đầu đã được chủ dự án duyệt về hướng schema.
- `1.1.0`: tách handling status khỏi lifecycle AI và thêm audit transition cho thao tác xử lý event.
- `1.2.0`: cho phép delivery gửi thử không gắn event. Migration `76ad87b294e0` từ chối downgrade nếu còn delivery gửi thử.

- `1.3.0`: chủ dự án duyệt groups, batch operations, evidence và false_alarm ngày 25/11/2026; migration a13e20261125.

## Bổ sung schema 1.3.0

### event_groups

| Field | Kiểu / ràng buộc |
|---|---|
| id | bigint identity PK |
| public_id | uuid UNIQUE NOT NULL, bất biến |
| camera_id, roi_id | bigint FK RESTRICT NOT NULL |
| event_type | text NOT NULL; intrusion/restricted/loitering |
| first_started_at, last_started_at | timestamptz NOT NULL; first <= last |
| event_count, pending_count | bigint NOT NULL; event_count > 0, 0 <= pending_count <= event_count |
| max_risk_level | text NOT NULL; bốn enum mức hiện có |
| representative_event_id | bigint FK events.id RESTRICT; nullable trong lúc tạo nhóm |
| revision | bigint NOT NULL, >= 1 |
| grouping_window_seconds | integer NOT NULL, > 0; lưu cửa sổ khi nhóm được tạo |
| merged_into_id | bigint FK event_groups.id RESTRICT, nullable; khác id |
| created_at, updated_at | timestamptz NOT NULL |

Index: (camera_id, roi_id, event_type, last_started_at); (pending_count > 0, max_risk_level, last_started_at DESC, public_id); merged_into_id. Sort severity dùng thứ tự enum nghiệp vụ qua biểu thức rank, không sort chữ. Alias không tham gia danh sách/counts.

Không lưu một trạng thái xử lý duy nhất cho nhóm vì thành viên có thể có nhiều kết quả. Trả breakdown từng trạng thái trong API. active_count/fresh_active_count được tính từ event và server time, không cache một số “đang diễn ra” đã hết hạn.

### 4.2. Thay đổi events và audit

- Thêm events.group_id bigint FK event_groups.id RESTRICT, nullable trong giai đoạn expand/backfill, có index.
- Mở CHECK handling_status và audit from_status/to_status để nhận false_alarm. Giữ ràng buộc người xử lý/thời điểm hiện tại.
- new → acknowledged/resolved/dismissed/false_alarm; acknowledged → resolved/dismissed/false_alarm. Các trạng thái kết thúc không mở lại trong đợt này. Gửi lại cùng trạng thái là no-op, không thêm audit.
- Thêm nullable event_handling_transitions.batch_operation_id FK bảng operation bên dưới. Xử lý từng event cũ vẫn có audit với field này null.

### 4.3. event_group_handling_operations

| Field | Kiểu / ràng buộc |
|---|---|
| operation_id | uuid PK do client tạo cho một lần xác nhận |
| requested_group_id | bigint FK event_groups.id RESTRICT |
| actor_user_id | bigint FK users.id RESTRICT |
| expected_revision | bigint NOT NULL |
| request_checksum | text NOT NULL, SHA-256 của request chuẩn hóa |
| target_status | resolved hoặc false_alarm |
| note | text nullable, tối đa 2000 ký tự |
| result | jsonb NOT NULL; group_id, revision trước/sau, event_id đã đổi, số lượng, thời điểm |
| created_at | timestamptz NOT NULL |

Một operation và audit từng thành viên cùng commit. Replay cùng operation_id/người/request trả lại kết quả cũ. Cùng ID nhưng payload khác trả 409; tài khoản khác không được đọc kết quả operation. Không dùng operation_id cho định danh track.

### 4.4. event_evidence

Một hàng mỗi event, khóa event_id bigint PK/FK events.id RESTRICT. full_snapshot_path text nullable; bbox_at_capture jsonb nullable; source_width/source_height integer nullable; captured_at timestamptz nullable; created_at/updated_at timestamptz.

CHECK: descriptor ảnh hoặc toàn bộ null, hoặc đầy đủ path+bbox+kích thước+thời điểm; kích thước dương; đường dẫn tương đối. Validator ứng dụng kiểm tra 0 <= x1 < x2 <= width và 0 <= y1 < y2 <= height. Việc mở file còn phải kiểm tra đường dẫn thực bên trong MEDIA_ROOT để chặn traversal/symlink escape.

Không nhân đôi crop/clip path hiện có vào bảng này. events.snapshot_path và events.clip_path vẫn giữ vai trò cũ. Lịch sử chưa có ảnh toàn khung không được suy diễn bbox từ crop hoặc từ frame Live mới.

### 4.5. Thuật toán nhóm và cạnh tranh

1. Mỗi start mới insert đúng một event theo event_id. update/end không tăng event_count.
2. Khóa transaction theo camera_id + roi_id + event_type; khi có nhiều khóa, lấy theo thứ tự ổn định. Dùng cùng quy ước khóa cho ingest, xử lý nhóm và xử lý từng event.
3. Theo started_at UTC, tìm hai láng giềng thời gian của lần mới cùng khóa. Khoảng cách <= window_seconds nối nhóm. Đúng 600 giây được nối; lớn hơn thì tách. Không lấy thời gian nhận Redis làm thời gian nhóm.
4. Ví dụ 10:00, 10:09, 10:18 tạo một nhóm; 10:29 tách nhóm. Event tới muộn lúc 10:20 nối hai nhóm trên vì cách 10:18 và 10:29 đều trong 600 giây.
5. Khi nối nhiều nhóm, giữ nhóm đã tạo sớm nhất (id nhỏ nhất); chuyển membership về nhóm đó, nhóm còn lại thành alias merged_into_id. Không xóa hàng hay UUID alias. GET alias trả group_id chuẩn và requested_group_id; PATCH alias trả 409 để người dùng xem lại phạm vi mới.
6. Tính lại totals, pending, mức max và representative trong transaction. Representative là lần có mức cao nhất, sau đó started_at mới nhất, event_id làm tie-break. Báo rõ nếu lần đại diện thiếu ảnh/clip, không lấy bằng chứng của đối tượng khác mà không đổi nhãn.
7. revision tăng khi membership, handling, mức, representative, AI active/ended hoặc descriptor bằng chứng đổi. Chỉ heartbeat cập nhật last_observed_at không làm vô hiệu hộp xác nhận; freshness vẫn tính bằng giờ server. revision là phiên bản thao tác nhóm, không phải ETag cho toàn response theo thời gian.
8. Một nhóm resolved nhận start mới đủ điều kiện sẽ có pending_count > 0 trở lại. Audit lần cũ giữ nguyên.


Migration expand giữ events.group_id nullable để backfill riêng. Downgrade từ chối khi có group/evidence/operation/false_alarm; không tự xóa dữ liệu.

## Bổ sung schema 1.4.0 — chủ dự án duyệt 26/11/2026

Migration mới `d14e20261126`, sau `a13e20261125`; không sửa migration đã chạy. Thêm vào `event_groups`:

| Cột | Kiểu | Ràng buộc |
|---|---|---|
| deleted_at | timestamptz nullable | Server ghi UTC lúc xóa mềm |
| deleted_by_user_id | bigint nullable | FK users.id, ON DELETE RESTRICT; admin thực hiện |

Check `deletion_audit_complete`: hai cột cùng NULL hoặc cùng có giá trị. Partial index `ix_event_groups_visible_scope_time` trên camera_id/roi_id/event_type/last_started_at khi deleted_at IS NULL và merged_into_id IS NULL. Mọi hàng cũ giữ hai cột NULL; không backfill hoặc xóa event/audit/evidence/media. revision tăng một khi xóa, updated_at theo ORM hiện có.

Xóa mềm chỉ cho nhóm canonical có pending_count=0, đúng revision và không có fresh active tại lúc khóa. Server cũng kiểm tra thành viên thật để chặn counter sai. Dùng cùng advisory scope lock trước group/event row lock như ingest/handling. Nhóm xóa không còn ở truy vấn danh sách/counts hoặc ứng viên gom nhóm; event mới tạo/ghép nhóm khác. Update/end/replay của thành viên cũ giữ nguyên membership và không bỏ dấu xóa.

Alias trỏ vào nhóm đã xóa không mở lại chi tiết/các lần; DELETE alias trả 409, không tự xóa canonical khác. Thống kê lịch sử và event/media/audit gốc giữ nguyên. Chưa có restore UI hoặc xóa vĩnh viễn. Downgrade khóa bảng và từ chối nếu đã có dấu xóa, để không làm mất audit; chỉ round-trip trên schema test không có dấu xóa.
