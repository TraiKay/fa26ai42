# Xóa mềm nhóm — D1/D2 backend và migration, 26/11/2026

## Phạm vi đã được duyệt

Chủ dự án duyệt xóa mềm từng nhóm ở Đã xử lý, chỉ admin, có xác nhận số lần và giữ event/audit/ảnh/clip. Hợp đồng source: DB1.4.0 và Dashboard API2.3.0, Event JSON/config runtime giữ nguyên. Bước D2 chỉ làm backend/migration và test trên PostgreSQL test, chưa làm nút UI D3 hoặc nâng ứng dụng 18082.

## Hành vi backend

- `DELETE /api/v1/events/groups/{group_id}`, Bearer admin, `If-Match: "7"` với revision đã đọc. Không có body yêu cầu/thành công.
- 204 khi xóa mềm hoặc gọi lại UUID đã xóa; lần gọi lại không thay actor/time/revision hoặc phát audit handling mới. 428 thiếu header; 422 header/UUID sai; 401/403 thiếu đăng nhập/sai quyền; 404 nhóm không có; 409 alias/revision mới/pending/fresh active/counter sai.
- Khóa advisory theo camera+ROI+loại, sau đó khóa group row và đọc trạng thái mới nhất. Kiểm tra lại count/pending/freshness của thành viên thật; heartbeat vẫn có thể chặn xóa dù không tăng revision. Cùng thứ tự khóa với ingest/handling.
- Ghi `deleted_at`, `deleted_by_user_id` và tăng revision, không sửa event/media/handling audit. Sau commit cố gắng phát một event_id thành viên qua dashboard stream hiện có; lỗi broker giữ kết quả DB và dùng REST đối soát.
- List/counts nhóm loại tombstone, chi tiết/các lần qua canonical hoặc alias đều 404 nếu canonical đã xóa. UUID alias không được DELETE tự động theo canonical.
- Start mới không gom vào nhóm đã xóa; update/end/replay của event cũ giữ membership/tombstone. API đọc event/media, audit handling cũ và thống kê lịch sử vẫn giữ dữ liệu.

## Migration

`backend/migrations/versions/d14e20261126_group_soft_delete_v1_4.py`, sau a13e20261125. Hai cột audit nullable, FK RESTRICT/check cặp cột, partial index cho nhóm hiển thị. Không sửa migration cũ hoặc backfill trạng thái xóa. Downgrade khóa bảng và từ chối nếu có audit xóa; không bypass guard hoặc xóa audit để downgrade.

## Chạy kiểm tra từ bất kỳ thư mục nào

Yêu cầu Docker Desktop và hai container test đã có `fa26ai42-task65a-postgres` / `fa26ai42-task65a-redis`; backend venv hiện có. Không cần tự nhập mật khẩu hoặc đặt URL DB nguồn.

```powershell
& 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\tools\validate_group_delete.ps1' -FullValidation
```

Validator khóa target test `127.0.0.1:55432/fa26ai42_migration_test` với user test; tạo schema **mới** `group_delete_<timestamp>_<nonce>`, đặt search_path cho process test và khôi phục environment khi xong. Mỗi lần giữ schema/log/artifact, không chạy DROP schema hoặc gọi endpoint 18082. FullValidation chạy backend coverage100% và migration xuống a13/lên head/check sau khi fixture đã dọn dữ liệu test. Script tương thích cú pháp PS5, không dùng ConvertFrom-Json -AsHashtable.

Các test DELETE trong `backend/tests/integration/test_event_group_delete.py` gồm quyền/header, retry, pending/fresh heartbeat, counter sai, alias, cursor/counts, broker failure, rollback audit, delete đồng thời, start thắng trong lúc DELETE chờ scope lock, giữ media và guard downgrade. Media fixture chỉ kiểm tra giữ byte/API; không phải phép đánh giá codec/video/độ chính xác model.

## Trạng thái triển khai và bước tiếp

**D1/D2 đã hoàn tất:** 236 tests backend (26 test xóa mềm mới), không skip; coverage statements2457/2457 và branches466/466, 33 source files hoàn toàn được phủ. Alembic upgrade/check/empty round-trip đạt; test round-trip có sẵn ba event/nhóm/audit đối chiếu nguyên trạng các bảng trước/sau. Guard downgrade có audit, cạnh tranh delete/delete và start đang giữ scope lock, heartbeat fresh không đổi revision, rollback audit/broker failure và media preservation đều đạt. Contracts/OpenAPI/15 frozen FE_SPEC sources đạt; parser native Windows PowerShell5.1.26100.9818 đã chạy (full validator chạy bằng PowerShell hiện tại, không tuyên bố full suite đã chạy PS5).

Log cuối `backend/.runtime/group-delete-final.log`; schema test `group_delete_20261126145027_452b4a7e`, artifact pointer `backend/.runtime/group-delete-current.txt`. Source không skip. Báo cáo sanitized `docs-ai/designs/group-delete-d2-20261126-results.json`; các test schema/log được giữ lại.

Chưa có nút Xóa trên 18082 vì D3 chưa được thực hiện. DB ứng dụng vẫn a13e20261125 và backend image cũ; migration này mới kiểm tra trên schema test. Không xóa thử nhóm thật hoặc file media. Source backend mới chỉ được ghép vào môi trường ứng dụng khi thực hiện migration/release đồng bộ ở D5; không restart riêng backend source với DB nguồn chưa nâng.

Lượt kiểm tra chỉ đọc cuối xác nhận revision nguồn a13e20261125, chưa có hai cột deleted_at/deleted_by_user_id trên nguồn, tám dịch vụ healthy. Không gửi cảnh báo ngoài, cài thư viện, đổi image/lock hoặc sửa AI/model/tracking trong D2.

D3 sẽ thêm nút đúng tab/quyền, hộp xác nhận và đối soát khi chưa rõ kết quả. D4 kiểm tra FE/Chrome; D5 cần backup DB mới/restore kiểm chứng trước nâng, giữ volume theo lựa chọn đã duyệt. Task8.1 vẫn chờ nguồn/nhãn.
