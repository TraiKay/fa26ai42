# Hợp đồng cấu hình 3.1.0 — Chính sách phát hiện theo camera

Ngày khóa: 30/11/2026. Kế thừa toàn bộ hợp đồng [config-contract-v3.md](config-contract-v3.md) và [config/detection.yaml](../../config/detection.yaml).

## 1. Phạm vi và cấu trúc `detection`

- `config_version`: `3.1.0` bổ sung root `detection` trong `config_revisions.config`.
- Scope `global` chỉ chấp nhận `detection.status`:
  - `publish_interval_seconds`: số dương (mặc định `3`), phải nhỏ hơn `ttl_seconds`.
  - `ttl_seconds`: số dương (mặc định `30`). Backend đọc độ mới trạng thái worker từ TTL này, không hard-code ngưỡng khác.
- Scope `camera` chỉ chấp nhận `detection` với bốn khóa luật cần vùng:
  - `intrusion`: `{ enabled: boolean, mode: "full_frame" | "selected_rois", roi_ids: uuid[] }`
  - `restricted`: `{ enabled: boolean, mode: "full_frame" | "selected_rois", roi_ids: uuid[] }`
  - `loitering`: `{ mode: "full_frame" | "selected_rois", roi_ids: uuid[] }` (công tắc bật/tắt dùng duy nhất `behaviors.roi_loitering.enabled`)
  - `person_near_moto`: `{ enabled: boolean, mode: "full_frame" | "selected_rois", roi_ids: uuid[] }` (master gate của camera; điều kiện bật/lịch của từng vùng tiếp tục ở `behaviors.near_moto` cấp ROI)
- Scope `roi` không nhận `detection`.
- Hai luật toàn camera giữ nguyên một nguồn lưu duy nhất trong `behaviors`:
  - `long_presence` -> `behaviors.presence.enabled`
  - `gathering` -> `behaviors.gathering.enabled`

## 2. Ràng buộc phạm vi và toàn khung

- `mode = "full_frame"` bắt buộc `roi_ids = []`; vùng hệ thống (`rois.system_rule`) do server quản lý và không đưa vào `roi_ids`.
- `mode = "selected_rois"` không cho phép đưa ROI có `system_rule IS NOT NULL` vào `roi_ids`. Mọi UUID trong `roi_ids` phải thuộc đúng camera, chưa xóa (`deleted_at IS NULL`), đang bật (`enabled = true`) và có `rule_type` khớp luật (`behavior_only` không được dùng cho `selected_rois`, `person_near_moto` sử dụng các ROI người dùng hợp lệ đang có trong camera).
- Toàn khung và `selected_rois` của cùng một luật không chạy đồng thời.

## 3. Tương thích và chống hạ phiên bản

- Camera chưa có khóa `detection.<rule>` giữ hành vi legacy (bật và chạy các ROI người dùng phù hợp đang bật; riêng `person_near_moto` chạy các ROI người dùng có `behaviors.near_moto.enabled = true`).
- Scope đã có revision `3.1.0` từ chối mọi request ghi version `<= 3.0.0` bằng HTTP `409`.
- Form quản trị (`detector`, `tracker`, `timing`, `behaviors`, ...) khi ghi vào scope `3.1.0` phải dùng `config_version: "3.1.0"` và giữ nguyên `detection` cùng các nhánh chưa sửa.
- Thay đổi tùy chọn hiển thị cục bộ (nhãn/ID, bounding box, cỡ chữ) không ghi `config_revisions` và không đổi policy checksum AI.

## 4. Runtime áp dụng chọn lọc

- Khi policy luật thay đổi mà nguồn, model, tracker và recovery không đổi, AI worker giữ nguyên phiên camera (`camera_session_id`), canonical ID và lịch sử của các luật không bị tắt.
- Luật bị tắt hoặc đổi sang tập vùng mới kết thúc các event/occurrence bị loại bằng `end_reason = "rule_disabled"`, dùng source timestamp thực tế, bảo toàn `config_snapshot_sha256` / `risk_policy` / `config_checksum` lúc `start` của từng lượt đang tồn tại.
- Validate toàn bộ policy trước khi áp dụng tại ranh giới frame; nếu lỗi thì giữ nguyên toàn bộ policy đang chạy.

