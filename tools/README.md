# Công cụ nội bộ

- `validate_coordattn_model.ps1 -AllBusiness -BehaviorTracking`: dùng chế độ thử nối ID theo giây trong container video riêng và ghi log `frame_rates`. Kết quả trỏ riêng qua `behavior-tracking-video-current.txt`. Xem [cách kiểm tra](../docs/testing/behavior-tracking-step1.md).

- `validate_coordattn_model.ps1 -AllBusiness`: Docker/GPU riêng, không mạng/không production;7 video ×120 frame qua detector/tracker/ROI/event/media, giữ container/volume/report. Mặc định không có switch này chỉ chạy3 video. `frontend/tools/check_coordattn_preview.mjs` kiểm tra clip local phát/tua Chrome. `check_coordattn_live.py --watch-seconds 210` chỉ đọc bản18082 và kiểm tra model receipt/hash/5 JPEG/sequence/cấu hình/service; `frontend/tools/check_coordattn_live.mjs` kiểm tra UI thực và chặn ghi ngoài login. Hướng dẫn/lệnh tuyệt đối: `docs/testing/coordattn-model-20261128.md`. Không chạy `--before` sau triển khai vì sẽ thay baseline trước restart.

- `validate_legacy_yolov8.ps1`: thử YOLOv8 cũ đã copy trên hai video mẫu trong container riêng/GPU/no network; xuất H.264/frame/report, không đổi Live. `frontend/tools/check_legacy_yolov8_preview.mjs` kiểm tra phát/tua file local. Guide docs/testing/legacy-yolov8-20261127.md; raw19class khác canonical5, chưa đưa vào runtime.

Chứa công cụ kiểm tra contract, evaluation và các tiện ích phát triển không chạy trong production request path.

- `rehearse_behavior_release.py`: sao lưu chỉ đọc từ D5, restore và diễn tập migration e15 trong project Docker mới. Kiểm API D5 và luồng Hành vi bằng dữ liệu thử. [Cách chạy và đọc kết quả](../docs/testing/behavior-release-rehearsal-step6d.md)
- `deploy_behavior_release.py verify`: kiểm bản Hành vi đã triển khai tại 18082, bao gồm revision, image, bundle, model và JPEG v2. Các phase `prepare` và `cutover` dùng riêng trong bảo trì D5 → e15. [Cách chạy và đọc kết quả](../docs/testing/behavior-release-18082.md)
- `check_remaining_behaviors.py`: dùng Python của AI worker và FFmpeg để chạy hai luật Người ở gần xe và Tụ tập trên video kiểm soát trong Docker riêng. `frontend/tools/check_remaining_behaviors.mjs` kiểm ảnh và clip trên giao diện của cùng lần chạy. [Báo cáo bước 6F](../docs/testing/behavior-rule-check-step6f.md)
- `diagnose_business_videos.py` và `trace_business_conditions.py`: phát lại video thật theo snapshot 60381, đối chiếu nối ID, điều kiện hành vi và timestamp. `frontend/tools/check_business_live.mjs` kiểm Live, lịch sử xâm nhập và clip gần xe trên bản thử. [Cách chạy](../docs/testing/business-video-diagnosis-20261129.md)
- `check_cam01_identity.py --seconds 65`: đọc Live v2 trên 60381 qua nhiều vòng phát, xác nhận một ID người trong từng phiên đầy đủ. [Bản thử sáu camera và ngưỡng 5 giây](../docs/testing/business-quick-test-20261129.md)
- `validate_contracts.mjs`: kiểm tra hợp đồng Task 01.
- `validate_reuse_manifest.mjs`: kiểm tra hash và isolation của manifest Task 02.
- `validate_task_02.ps1`: chạy toàn bộ validation Task 02 từ bất kỳ working directory nào.
- `validate_group_delete.ps1 -FullValidation`: migration/backend xóa mềm nhóm, khóa target PostgreSQL test 55432, schema mới mỗi lần, Redis test56379/12; không đổi DB hoặc xóa nhóm trên 18082. Guide `docs/testing/group-delete-d2-20261126.md`.
- `validate_group_delete_d4.ps1`: backend đầy đủ, FE coverage/build/contracts và toàn bộ Chrome; bundle D4 riêng, log/ảnh theo run_id; `-BrowserOnly` chạy Chrome trên bundle đã build, không chạy backend/FE unit lại. Guide `docs/testing/group-delete-d4-20261126.md` ghi mốc trước D5; bundle sản phẩm D5 là bản sao riêng nên không bị build đè.
- `check_group_delete_release.py --frames`: kiểm tra chỉ đọc bản D5 đã lên18082, login/GET/hash bundle/groups/counts/năm JPEG; từ manifest group-delete-release/current.txt. `frontend/tools/check_group_delete_release.mjs live` mở-hủy xác nhận, desktop/mobile/Full1/4/8; mode `evidence` kiểm tra ảnh/bbox/ID/Range206/phát-tua clip. Browser chặn ghi ngoài login; không xóa nhóm thật. Guide docs/testing/group-delete-d5-20261127.md.
- `group_delete_release.py`: công cụ D5 theo phase/approval/fixed-target guard; đã thực thi. Không chạy lại prepare/quiesce/upgrade/activate/resume như smoke hằng ngày. `group_delete_release_guard.py` có33 test/100% trong tools/tests; archives/env/log được giữ, không cleanup.
- `start_group_delete_preview.ps1`: preview source D3 test15187/API18007, schema/Redis prefix browser_run_id mới; không dừng cổng đang dùng, không sửa18082. `frontend/tools/check_group_delete_preview.mjs` đăng nhập/mở/hủy xác nhận chỉ đọc từ frontend. Guide `docs/testing/group-delete-d3-20261126.md`.

## Nghiệm thu bản 18082 đã triển khai

- `check_alerts_live_release.py --frames`: đăng nhập/GET trên 18082, đối chiếu bundle, 13 camera/5 nguồn bật/một ROI, mức HIGH, JPEG và sequence. Không ghi handling/config.
- `check_alerts_release_evidence.py`: đăng nhập/GET, chọn sự kiện mới đã kết thúc theo manual policy, đọc full-frame và Range clip, lưu bản sao vào artifact private. Không đổi dữ liệu nghiệp vụ.
- `frontend/tools/check_alerts_production.mjs live`: Chrome chỉ đọc, kiểm tra nhóm/phím tắt/form mức/ảnh bbox/clip phát tua/Full/1/4/8/mobile. Chạy từ frontend.
- Các script trên khóa kỳ vọng của lần nghiệm thu 26/11/2026; cần xem lại kỳ vọng nếu chủ dự án đổi số nguồn/ROI/mức hợp lệ. Hướng dẫn: `docs/testing/alerts-18082-deployed.md`.
- `prepare_approved_cutover.py`, `snapshot_alerts_cutover.py`, `apply_alerts_source.py` là công cụ cutover đã thực thi, có guard/flag; không phải lệnh kiểm tra hằng ngày và không chạy lại khi writers đang hoạt động.
