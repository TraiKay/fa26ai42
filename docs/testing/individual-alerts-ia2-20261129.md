# IA2 — Hợp đồng, DB và lịch sử cảnh báo độc lập

Ngày kiểm chứng 29/11/2026. Chủ dự án đã duyệt cả bốn phương án. **IA2 hoàn tất trong source và môi trường kiểm thử. Chưa triển khai lên 60381/18082, chưa bắt đầu IA3.**

## 1. Đã thay đổi

- Khóa DB1.6, API3 và events config3 trong docs/contracts. Giữ schema/ví dụ v2 để đọc lịch sử. `config/events.yaml` runtime vẫn2.0 cho đến IA3.
- Migration mới `f16e20261129` sau e15. Event có revision và tombstone/actor, check/FK, hai index keyset. Hành vi thêm hai index. Delivery cho phép trạng thái uncertain. Chưa sửa worker gửi, chính sách uncertain thực thi ở IA4.
- Ingest mới và handling từng event không tạo/attach nhóm. Member cũ chỉ refresh nhóm đã có, giữ UUID/membership/audit/tombstone.
- PATCH nhóm mới trả410 với code group_mutation_retired, receipt thành công cũ vẫn replay đúng actor/body. DELETE nhóm mới trả410, vẫn thực thi auth/admin.
- Chặn apply backfill gom nhóm, giữ dry-run đọc. Không đưa các event mới trở lại nhóm bằng công cụ cũ.
- Revision tăng theo handling và thay đổi lifecycle/risk level/evidence descriptor, heartbeat thời gian đơn thuần không tăng. Replay cùng trạng thái không tạo audit mới.
- Tái cấu trúc test nhóm sang fixture lịch sử rõ ràng. Bản test2.x trước sửa được copy nguyên vào `check2delete/backend-tests/20261129-ia2/*.v2-history`. Không xóa file hoặc bằng chứng.
- Export lại OpenAPI từ source đang thực thi. OpenAPI lúc IA2 phản ánh endpoint nhóm deprecated/410, chưa có feed/count mới của IA4. Không dùng tài liệu API3 để khẳng định toàn bộ source đã triển khai.

## 2. Kiểm thử và bằng chứng

| Kiểm tra | Kết quả |
| --- | --- |
| RED trước triển khai | 5 ca thất bại đúng do thiếu cột/revision/uncertain, còn attach nhóm, chưa410 |
| GREEN đầu tiên | 5 ca đạt, Alembic check không có chênh lệch model/schema |
| Hồi quy toàn backend sau sửa | **224 passed, 74,52 giây**, không skip |
| Coverage năm module sửa | **100% dòng và nhánh**, tổng804 statements/142 branches. models, event_ingestion, event_groups, api/events, api/event_groups |
| Coverage toàn backend | **95,9072696%** gộp dòng/nhánh. Dòng97,2683%, nhánh89,3688%. Các phần chưa phủ thuộc module ngoài thay đổi IA2, không khẳng định toàn backend100% |
| Windows PowerShell5.1.26100.9818 | Script từ cwd reuse_project chạy11 ca IA2 và Alembic check đạt |
| Hợp đồng | Validator toàn bộ đạt, gồm config2/config3 và từ chối cooldown vùng trong schema3 |
| Cấu hình lịch sử | Test config2 vẫn hợp lệ, config3 chỉ nhận scope track/session mới và giữ wire dedup4phần |
| Compile/OpenAPI | Python compileall và export_openapi.py đạt |

File coverage đầy đủ: `backend/.runtime/individual-alerts-ia2-coverage.json`.

Một lượt hồi quy trung gian phát hiện bốn lỗi do thiếu import lock_event trong API đọc lịch sử. Đã sửa và lượt224 ca cuối xác nhận cả detail/alias/member pagination hoạt động.

### 2.1. DB clone từ dữ liệu thật của60381

Công cụ `tools/rehearse_individual_alerts_ia2.py` tạo backup chỉ đọc của PostgreSQL60381, restore vào database mới riêng trên container test, rồi chạy e15→f16→e15→f16 và hai lần Alembic check. Không downgrade/migrate DB nguồn.

- Backup mới393.899 byte, SHA256 `03a5d74d88b0aa4e96a2185eab326d48ac4a877bcb113687a1d62332ae730159`.
- Clone `fa26ai42_ia2_clone_b5055c043117491895a7a4a58663f7c5` được giữ lại.
- Fingerprint mọi cột/hàng gốc trong14 bảng trùng qua nâng/hạ/nâng lại.
- Giữ512 events,620 behavior_occurrences,512 event_evidence,1024 event_transitions,428 event_handling_transitions,5 group operations,5 event_groups,14 cameras,8 rois,21 config_revisions và1 user.
- Nguồn không có alert_channels/deliveries lúc backup. Quota/retry/queue dùng bộ test riêng hiện có, không suy rằng clone đã kiểm gửi ngoài.
- Các event cũ nhận revision1 và hai trường tombstone null. Tombstone nhóm/audit/đường dẫn bằng chứng gốc giữ nguyên.
- So sánh tên/ID/image/StartedAt của15 container dịch vụ ở60381 và18082 trước/sau trùng nhau.

Receipt: `backend/.runtime/individual-alerts-ia2/b5055c043117491895a7a4a58663f7c5/result.json`. Backup có dữ liệu riêng của dự án, file source-private.dump chỉ được giữ cục bộ, không xuất nội dung hoặc bí mật ra log/tài liệu.

### 2.2. Các kiểm tra DB bổ sung

- Constraint cặp tombstone, revision dương và FK actor được PostgreSQL thực thi.
- Downgrade f16 từ chối khi event có tombstone, revision>1 hoặc delivery uncertain. Test dùng savepoint, không xóa dấu vết để ép downgrade.
- Nhóm tombstone vẫn biến mất khỏi API nhóm/count và alias. UUID detail/audit của từng event vẫn đọc được.
- Replay receipt đã xử lý nhóm, kể cả nhóm đã ẩn, không đổi trạng thái hay audit thành viên. Body khác409, actor khác403, operation mới410.
- Hai event lưu riêng, xử lý/Báo nhầm một event không đổi event còn lại. Đây là kiểm ingestion/DB, chưa là phép thử AI hai người dưới10giây, phần đó thuộcIA3.

## 3. Lệnh kiểm tra cụ thể

Chạy từ đúng thư mục dưới đây. Script tự tìm project root theo vị trí file, không thêm lặp reuse_project vào đường dẫn.

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project'

# Nhanh, schema mới riêng và 11 ca nền tảng IA2
& '.\tools\validate_individual_alerts_ia2.ps1'

# Toàn bộ backend + coverage, không gửi Telegram/email thật
& '.\tools\validate_individual_alerts_ia2.ps1' -Full

# Kiểm rõ bằng Windows PowerShell 5.1
powershell.exe -NoProfile -File '.\tools\validate_individual_alerts_ia2.ps1'

# Kiểm hợp đồng cũ và mới
node '.\tools\validate_contracts.mjs'

# Rehearsal trên clone mới từ DB60381, giữ nguồn và mọi clone/artifact
& '.\backend\.venv\Scripts\python.exe' '.\tools\rehearse_individual_alerts_ia2.py'
```

Hai container test là fa26ai42-task65a-postgres/redis. Runner xác minh host127.0.0.1,port55432,DBfa26ai42_migration_test,userfa26ai42_test và tạo schema `individual_alerts_ia2_<UUID>` trước khi fixture TRUNCATE. Redis chỉ dùng DB13 trên port56379. Không chạy pytest integration bằng URL ứng dụng.

Schema đã kiểm cuối Full là `individual_alerts_ia2_c22a3f07abf1411cb1711c55b056a35d`. LượtPS5.1 là `individual_alerts_ia2_0cce875740854620900d21b4bd12192e`. Các schema/clone được giữ lại, chỉ chủ dự án quyết định xóa.

## 4. Phần chưa làm và giới hạn

- IA3 chưa đổi cooldown AI. Hai người cùng ROI vẫn có thể bị bản runtime2.0 đang chạy chặn trong10giây.
- IA4 chưa triển khai alerts feed/count, behavior SSE/delivery DTO, xóa từng event hoặc worker uncertain/deep link. IA2 mới chuẩn bị dữ liệu và hợp đồng cho các phần đó.
- IA5 chưa đổi UI. Full/1/4/8 và dấu đỏ CAM01 vẫn dùng bundle đã chạy trước đó. Chưa nghiệm thu lại video thật cho toàn bộ thay đổi cảnh báo độc lập.
- Không cài dependency hoặc đổi image/lock/model/tracker/video/ROI. Chưa đo EXPLAIN cho UNION feed vì query đó thuộcIA4.
- Không nâng riêng backend này lên bundle nhóm cũ. Source hiện đang trong quá trình chuyển đổi, chỉ triển khai bộ đồng bộ sau IA6/IA7 được duyệt.
- Chưa có thông báo ngoài được gửi. Chưa có public URL được xác minh từ thiết bị ngoài máy.

**Điểm dừng:** IA2 hoàn tất, chờ chủ dự án nghiệm thu trước khi bắt đầu IA3.
