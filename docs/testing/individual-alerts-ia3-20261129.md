# IA3 — Cooldown riêng từng track và cấu hình 3.0

Ngày 29/11/2026. **Hoàn tất source và kiểm thử, chưa triển khai 60381/18082. Dừng trước IA4.** Chủ dự án đã cho tiếp tục sau IA2 và duyệt hợp đồng config3 trước khi sửa.

## 1. Đã làm

- Source `config/events.yaml` chuyển3.0.0, cooldown_scope thành camera_session_roi_event_type_track. Chỉ đổi hai trường này, các giá trị mặc định khác giữ nguyên.
- AI đọc được v1/v2/v3, giữ semantics cũ khi đọc file cũ. Config3 dùng cooldown 10 giây từ start được chấp nhận, tách theo camera/ROI/loại/toàn bộ canonical ID. Canonical chứa UUID phiên nên đã phân biệt session. Không đổi Event JSON1 hoặc dedup_key4phần.
- Hai track khác nhau có cửa sổ riêng. Cùng track active chỉ update cùng event. Ra rồi vào lại tuân thủ debounce/endgrace và cooldown tính từ start, không thêm cooldown từ end.
- Cache process dùng khóa đầy đủ và lock, dọn entry hết hạn theo timestamp của chính camera. Không dùng timeline của camera khác để xóa cửa sổ còn hiệu lực.
- Backend nhận revision3 với CAS và deep merge phần chỉnh sửa, giữ các giá trị ngoài form, kể cả behaviors khi lưu an ninh và ngược lại. GET effective báo version hiệu lực. API đọc Hành vi giữ hình dạng cũ.
- Scope đã lên3 từ chối ghi1.x/2.0/2.1 bằng409. Validation request theo đúng version giúp request cũ hợp lệ tới được guard409, không bị báo422 nhầm vì đối chiếu schema3 quá sớm.
- Export runtime đã giữ nguyên config_version/config từ trước. Đã kiểm xuất revision3, không cần thay implementation exporter.
- Thêm công cụ chuyển2.0/2.1→3 có dry-run/checksum/admin. Giữ override cụ thể và tạo revision mới. Chỉ đổi cooldown_scope cũ nếu được ghi rõ trong override, không chép defaults vào override hoặc đổi ngưỡng 5 giây đã lưu.
- Công cụ chuyển về 2 cũ bỏ qua revision2.1/3, không thể hạ scope3 ngược về2.
- Chặn cấu hình không chuyển được bằng blockers, không tự bỏ field lạ hoặc công thức risk1.x. Cấu hình 1.x cần quy trình rà soát riêng đã có trước khi chuyển tiếp.

Không đổi model, ByteTrack, phục hồi ID, association, ROI, nguồn video, DBschema hoặc UI. Không cài gói, đổi image/tag/digest hoặc lockfile.

## 2. Kết quả kiểm thử

| Kiểm tra | Kết quả |
| --- | --- |
| AI unit | 247 passed, gồm 18 ca mới cho config3/cooldown |
| Toàn AI | **283 passed, 1 skipped**,15,16 giây. Ca bỏ qua là smoke model nhiều camera opt-in RUN_MULTI_CAMERA_MODEL, không phải lỗi |
| Toàn backend sau gia cố cuối | **248 passed**,78,84 giây, không skip |
| AI 3 module sửa | **100% dòng/nhánh**,405 statements / 136 branches. events_config, security_event_engine, runtime_config |
| Backend 5 module sửa | **100% dòng/nhánh**,648 statements / 172 branches. schemas, configuration, api/config_revisions, config_conversion, config_conversion_v3 |
| Toàn backend | **96,5709507%** gộp dòng/nhánh. Phần chưa phủ nằm ở module ngoài thay đổi IA3 |
| Windows PowerShell 5.1 | Script mới chạy 22 ca backend và 57 ca AI liên quan đạt |
| Hợp đồng/compile/OpenAPI | Validator config3 vàconfig2 đạt. Pythoncompile và export OpenAPI đạt |
| Alembic check | Không có chênh lệch model/schema, DB vẫn f16 |

Coverage: `ai-worker/.runtime/ia3-ai-coverage.json` và `backend/.runtime/individual-alerts-ia3-coverage.json`. Môi trường hiện có: AIPython3.12.12, backendPython3.12.14, pytest8.4.2, Windows PowerShell 5.1.26100.9818.

### 2.1. Các bảo đảm đã kiểm

- Hai người vào cùng ROI cách 2 giây, mỗi người đủ debounce, nhận hai event_id.
- Hai track đủ debounce cùng frame được start độc lập cho intrusion/restricted/loitering.
- Start/update/end của cùng track giữ một event_id và mức độ đã chốt lúc start.
- Cooldown tính từ start, nên đã đủ 10 giây từ start thì có thể tạo lượt mới theo lifecycle dù chưa đủ 10 giây từ end.
- Camera khác, ROI khác, loại khác, phiên khác không chặn nhau. Đổi engine với cùng owner giữ cooldown đúng scope.
- Dọn cache không lấy timestamp nhanh hơn của camera khác làm mốc xóa.
- Revision3 concurrent CAS chỉ một bên thắng, request stale409. Client cũ không ghi đè scope3.
- Lưu form an ninh giữ behaviors và ngược lại. Cả0 vàfalse vẫn là giá trị cụ thể.
- Context của mọi active scope, kể cả scope đã3.0, nằm trong checksum dry-run. Ancestor đổi thì phải lập lại plan.
- Apply conversion dùng savepoint. Validation cuối sai vẫn rollback phần chuyển đổi ngay cả khi caller bắt lỗi rồi commit transaction ngoài.
- Behavior override được kiểm theo ancestors, tránh từ chối camera có ngưỡng hợp lệ khi ghép cấu hình global.

Các ca RED đã tái hiện lỗi trước sửa: loader/API từ chối3, converter2 có thể lập plan hạ3, thiếu moduleconverter3 và ba lỗi rollback/checksum/ancestor. Sau sửa, toàn bộ lượt cuối nêu trên đạt.

### 2.2. Smoke engine AI → Redis → DB

`backend/tests/integration/test_individual_alerts_ai_smoke.py` gọi engine thật trong AIvenv bằng đầu vào track xác định. Đây là kiểm liên kết và luật, **không dùng detection video để đo độ chính xác**.

Hai canonical ID cùng UUID phiên đi vào ROI cách 2 giây. Engine phát 2 start / 2 update / 2 end. Mỗi bản tin gửi hai lần qua Redis test để mô phỏng replay. Consumer ACK đủ 12 bản tin, DB giữ 2 events, 6 transitions và 2 logical deliveries cho một kênh dashboard. Các event không có group, đã ended, UUID và canonical gốc giữ nguyên. Không gọi Telegram/email hoặc worker gửi ngoài.

### 2.3. Chuyển cấu hình thật trên clone

Dùng dữ liệu thật 60381 đã sao lưu và kiểm ở IA2 làm nguồn chỉ đọc. Tạo clone mới `fa26ai42_ia3_clone_f4ffcb76e4f44bcfbba7477092ff195f` trên container test.

- Dry-run không thay dữ liệu.
- Tạo 16 revision 3 mới từ các scope đang active, giữ 21 revision cũ về nội dung/checksum/actor/thời gian. Chỉ đổi is_active của các revision được thay thế theo quy trình revision hiện có.
- Ngưỡng, công tắc, lịch và toàn bộ behaviors giữ nguyên trong bản mới. Không tự thay 5 giây thành defaults 60/30 giây.
- Mọi bảng ngoài config_revisions khớp fingerprint, gồm 512 events, 620 occurrences, 428 audit và toàn bộ đường dẫn bằng chứng.
- Runtime snapshot xuất đúng3.0 cho toàn bộ active overrides.
- 15 container dịch vụ ở60381/18082 có cùng tên/ID/image/StartedAt trước/sau. Không sửa DB ứng dụng.

Receipt `backend/.runtime/individual-alerts-ia3/f4ffcb76e4f44bcfbba7477092ff195f/result.json`. Runtime snapshot/backup có dữ liệu riêng được giữ cục bộ với tên private, không đưa nội dung vào tài liệu/log.

## 3. Lệnh kiểm tra

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project'

# Nhanh:22ca backend,57ca AI và contracts, schema mới riêng
& '.\tools\validate_individual_alerts_ia3.ps1'

# Toàn backend và AI trong môi trường hiện có
& '.\tools\validate_individual_alerts_ia3.ps1' -Full

# Tách hai bộ nếu muốn xem kết quả riêng
& '.\tools\validate_individual_alerts_ia3.ps1' -Full -BackendOnly
& '.\tools\validate_individual_alerts_ia3.ps1' -Full -AIOnly

# Windows PowerShell 5.1
powershell.exe -NoProfile -File '.\tools\validate_individual_alerts_ia3.ps1'

# Chuyển cấu hình trên clone mới từ cloneIA2 đã xác minh, không phải DB ứng dụng
& '.\backend\.venv\Scripts\python.exe' '.\tools\rehearse_individual_alerts_ia3.py'

node '.\tools\validate_contracts.mjs'
```

Schema backend cuối là `individual_alerts_ia3_1bb7c14e52854f17a1cd8056764a1684`. LượtPS5.1 dùng `individual_alerts_ia3_8f4a14a627484281b03700e5e6092e95`. Giữ schema/clone/artifact, không xóa file.

CLI `backend/scripts/convert_config_v3.py` mặc định dry-run và cần DATABASE_URL được chọn rõ. Apply cần admin và checksum đúng plan. Đợt này chỉ apply trên clone test. Không chạy apply vào DB60381/18082 trước bước triển khai đồng bộ được duyệt.

## 4. Hạn chế và bước tiếp theo

- Chưa triển khai source/config3 lên60381/18082, các môi trường đó còn dùng bộ cũ. Chưa nghiệm thu thay đổi trên video thật ở CAM 01 hoặc Docker image mới.
- Một ca model nhiều camera opt-in chưa chạy trong lượt này. Không thay model/tracker nên không suy kết quả unit thành accuracy hoặc giảm IDswitch.
- Cache hết hạn của camera đang tắt được dọn khi camera có frame/accept tiếp theo hoặc khi process restart. Không thêm TTL theo wall clock hoặc lưu bền qua restart.
- UI và các kênh cảnh báo vẫn chờ IA4/IA5. Chưa có feed/count/SSE Hành vi/worker uncertain mới hoặc frontend tương ứng.
- Không nâng riêng sourcebackend/config3 lên bundle nhóm cũ. Nâng bộ đồng bộ sau IA6/IA7.

**IA3 hoàn tất source/test. Dừng chờ nghiệm thu trước IA4.**
