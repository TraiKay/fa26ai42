# Nghiệm thu Task 1B — nhóm cảnh báo

Ngày: 25/11/2026. Nguồn yêu cầu: bản vẽ alerts-review-20261125 và ba nhóm hợp đồng đã được chủ dự án duyệt.

## Phạm vi đã triển khai

- Migration a13e20261125 sau 76ad87b294e0: groups, liên kết events, batch operations, audit, bảng evidence và false_alarm.
- GET groups/counts/detail/occurrences; PATCH nhóm nguyên tử, revision, số pending và operation_id chống xử lý trùng.
- Ingest start tự gán nhóm; update/end giữ số lần; xử lý từng event đồng bộ lại nhóm. Nhóm late-arrival có alias UUID.
- Công cụ backfill mặc định dry-run, có --apply và batch/resume. Không sửa điểm/lifecycle/handling/media gốc hoặc gửi cảnh báo ngoài.
- Frontend hiện tại nhận false_alarm là Báo nhầm/terminal. Thiết kế list nhóm mới và nút thao tác nhóm thuộc Task 3.
- Hợp đồng DB 1.3.0, Dashboard 2.0.0, events config 2.0.0 và attributes profile 1.1.0. Config runtime vẫn 1.0.0 đến Task 4.

## Cách chạy từ bất kỳ thư mục PowerShell nào

```powershell
& 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\tools\validate_alert_groups.ps1' -FullValidation
```

Script dùng Python đã có tại backend/.venv và Node/npm trên PATH. Không cài dependency. Tự bật hai container test fa26ai42-task65a-postgres/redis, đọc mật khẩu DB test vào biến không in ra, dùng schema alerts_task1b_20261125. E2E tạo browser_<run_id> riêng. Không truy cập DB/volume của bản preview 18082. Container test giữ trạng thái đang chạy để chủ dự án có thể kiểm tra tiếp.

FullValidation gồm compile, xuất OpenAPI, contract validator, Alembic upgrade/check, toàn backend với coverage yêu cầu 100%, downgrade về 76ad87b294e0 rồi upgrade/check trên schema test trống, frontend coverage 100%, build/typecheck và Chrome E2E. Frontend build ghi dist như quy trình sẵn có; bản preview có mount dist sẽ đọc bundle mới tương thích. Backend preview và dữ liệu của nó chưa được nâng.

Chạy nhanh riêng các tình huống nhóm:

```powershell
& 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\tools\validate_alert_groups.ps1'
```

Chạy chỉ validator hợp đồng:

```powershell
node 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\tools\validate_contracts.mjs'
```

## Bằng chứng RED → GREEN

- RED backend: sáu test thực sự được chạy trước code, thất bại vì chưa có groups/counts và false_alarm.
- GREEN đầu: sáu test đạt; sau đó bổ sung boundary, scope, concurrency, rollback, backfill và cursor.
- RED frontend: false_alarm làm EventDetail lỗi vì bảng transitions chưa có giá trị mới. Sau bổ sung enum/nhãn/terminal, test đạt.
- Hồi quy trung gian: 163 test backend đạt nhưng coverage 99,50%. Bổ sung tình huống cursor hết hạn, alias cycle, override và bộ đếm lệch; không hạ threshold hoặc loại code khỏi coverage.
- Kết quả nghiệm thu cuối ghi tại docs-ai/viec/task-alerts-review-20261125.md.

## Những bảo đảm đã đặt kiểm thử

100 start cùng khóa tạo một nhóm; update/replay không tăng count; gap đúng 600 nối, hơn 600 tách; late event nối nhóm và alias vẫn mở đúng; khác camera/ROI/loại không gom chung. Counts vượt giới hạn 200, qua nửa đêm UTC+07 và lọc đúng scope.

Batch giữ các lần đã xử lý; audit từng lần; retry cùng operation không ghi audit trùng; request khác dùng cùng operation bị từ chối; user khác không đọc kết quả operation. Ingest song song và retry đồng thời vẫn nhất quán. Lỗi giữa transaction rollback toàn bộ; Redis lỗi sau commit trả pending sync; group nhận lần mới trở lại pending.

Downgrade có dữ liệu nhóm bị chặn để bảo toàn dữ liệu. Descriptor evidence không được lưu nửa chừng. Schema/profile từ chối đường dẫn unsafe và cấu hình policy không hợp lệ. Các kiểm thử Chrome hồi quy bảo vệ login/RBAC, live layout/ROI/bbox/tracking ID, SSE, xử lý sự kiện, cấu hình ROI và delivery test.

## Backfill khi triển khai sau này

Chỉ dùng sau khi chủ dự án chọn môi trường triển khai và đã upgrade DB. Không sao chép DSN/mật khẩu thật vào tài liệu hay command line. Script bắt buộc DATABASE_URL đã được cấp qua môi trường; không tự chọn DB.

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\backend'
& '.\.venv\Scripts\python.exe' '.\scripts\backfill_event_groups.py'
# Xem dry-run trước; chỉ áp dụng trên đúng DB đã chọn:
& '.\.venv\Scripts\python.exe' '.\scripts\backfill_event_groups.py' --apply --batch-size 500
```

Không chạy downgrade base hay xóa bảng trên DB đang sử dụng. Migration expand dùng DDL transaction và có thể chờ lock trên DB lớn; chưa nghiệm thu zero-downtime hoặc benchmark production. Schema test giữ lại; file không bị xóa/chuyển.

## Chưa triển khai trong bước này

Ảnh toàn khung thật/clip/browser codec/API media mới; UI list nhóm và form mức độ; worker chấm mức cố định/cooldown vùng; tín hiệu chú ý toàn ứng dụng. Mức độ hiện đang chạy ở preview vẫn theo công thức cũ cho đến bước runtime đã được lập kế hoạch.
