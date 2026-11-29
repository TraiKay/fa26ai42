# Xóa nhóm — D4 hồi quy đầy đủ, 26/11/2026

**Cập nhật sau D4:** D5 đã triển khai lên18082 ngày27/11/2026; xem [hướng dẫn D5](group-delete-d5-20261127.md). Các trạng thái “chưa triển khai/nguồn a13” bên dưới mô tả đúng mốc kết thúc D4, trước D5.

## Phạm vi

Chủ dự án cho continue sau D3. D4 đã chạy lại backend/migration và toàn bộ frontend/Chrome trên DB/Redis test riêng. Không nâng DB/image/UI của18082 và không tạo/xóa nhóm thật. Không thêm schema/API/config runtime hoặc dependency. Có sửa hồi quy chiều cao danh sách do thông báo D3 và sửa test chọn fixture/đo ảnh như phần kết quả bên dưới.

Bundle D4 riêng `frontend/.runtime/group-delete-d4-dist-20261126`; preview15187 tiếp tục dùng D3, còn18082 tiếp tục bundle cấu hình cụ thể trước đó. Ảnh test D4 nằm tại `docs-ai/designs/group-delete-d4-20261126/<run_id>/` để giữ nguyên bằng chứng D3/các task cũ.

## Lệnh tái lập

Chạy từ bất kỳ working directory nào trong PowerShell7.6.9, dùng dependency/test containers đã có:

```powershell
& 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\tools\validate_group_delete_d4.ps1'
```

Nếu đang ở Windows PowerShell5, gọi trực tiếp PowerShell7 đã có thay vì suy diễn parser5 đã bảo đảm thực thi toàn bộ:

```powershell
& 'C:\Users\LECOO\.cache\codex-runtimes\codex-primary-runtime\dependencies\native\powershell\pwsh.exe' -NoProfile -File 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\tools\validate_group_delete_d4.ps1'
```

Runner gọi backend FullValidation (schema group_delete mới, testPG55432/Redis56379/12), rồi FE coverage/typecheck/build/contracts/15 frozen sources và toàn bộ Chrome (schema/Redis prefix browser_<run_id> mới, cổng15173/API18000). Không dùng dữ liệu của preview15187 hoặc DB ứng dụng18082 để test. Các test cleanup chỉ xóa mềm UUID fixture của chính lượt đó; giữ media/history.

Khi cần chạy lại đúng Chrome sau khi sửa lỗi test, dùng bundle D4 đã build:

```powershell
& 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\tools\validate_group_delete_d4.ps1' -BrowserOnly
```

Có thể thêm `-BrowserArguments @('group-delete.pw.mjs')` để chạy case được chọn; lượt đó không được gọi là full regression. `-SkipBackend` chỉ chạy FE/build/Chrome. Runner kiểm tra manifest release hiện tại và từ chối build nếu D4 đang là bundle sản phẩm. D5 cần đóng gói bản triển khai riêng từ artifact đã kiểm chứng, không ghép dịch vụ đơn lẻ với DB cũ.

## Artifact và điều kiện đạt

- Pointer `frontend/.runtime/group-delete-d4-current.txt` trỏ tới thư mục lượt chạy, có result.json, backend.log, frontend.log và browser-results.json. Kết quả từng bước được ghi cả khi lỗi; không xóa schema/log để che lỗi.
- Native backend:236 tests, không skip, source coverage100%, Alembic check/empty+populated round-trip/audit guard/concurrency/media preservation.
- Frontend:303 tests, bốn chỉ số coverage100%, typecheck/build/contracts/FE_SPEC.
- Chrome:20 tests, không retry, gồm cấu hình số cụ thể, login/phân quyền, Full/1/4/8 và hình học khi lỗi, grouped alerts/media/identifiers, policy/AI engine, attention/SSE, keyboard/cursor và xóa nhóm có đối soát mất response.
- JSON reporter dùng cơ chế Playwright đã cài; không thêm package. Phải đọc đúng số pass/fail/skip/retry từ kết quả, không chỉ dựa dòng PASS wrapper.
- Đối chiếu hash source ứng dụng với D2/D3, kiểm tra D3 bundle không bị ghi đè và đọc trạng thái18082. Preview đã được chủ dự án thao tác có thể khác fixture ban đầu, nên D4 không ép khôi phục hoặc xóa lại dữ liệu preview.

## Kết quả đã kiểm chứng

| Phần | Kết quả | Bằng chứng dưới frontend/.runtime/group-delete-d4-validation/ |
|---|---|---|
| Backend/migration |236 passed, không skip, coverage100%; statements2457/2457, branches466/466;33 source files; round-trip/check đạt |effdad9d946a4693ad3bed6807aafc44/backend.log; schema group_delete_20261126154157_1d476a72 |
| FE sau sửa |303 passed/30 test files/43 source files; coverage100%: statements2063/2063, branches1499/1499, functions557/557, lines1548/1548; typecheck/build/contracts/15 frozen sources đạt |08795cd9f4dc470eadb2c5e78adcdd84/frontend.log |
| Chrome liên quan |5/5, không retry |08795cd9f4dc470eadb2c5e78adcdd84/browser-results.json |
| Chrome toàn bộ cuối |20/20, skipped0, unexpected0, flaky0, retry0; JSON reporter có20 kết quả |6295ba5530784f9a8fc36f1b97f9cacf/browser-results.json |
| OpenAPI |Sinh trong bộ nhớ khớp nguyên file backend/docs/openapi-v1.json; DELETE có If-Match,204, không requestBody |Kiểm tra trực tiếp create_app().openapi(), không ghi file |

Backend đã đạt ở lượt đầu; sau đó chỉ sửa frontend/test. Hai lượt sau dùng SkipBackend/BrowserOnly nên backend_passed=false trong result.json của chúng có nghĩa **không chạy backend trong lượt đó**, không phải backend test thất bại. Báo cáo tổng hợp liên kết ba nguồn bằng chứng riêng, không coi lượt chọn5 case là full regression.

### Các lỗi phát hiện và sửa

1. Lượt đầy đủ đầu đạt17/20, giữ nguyên log/ảnh. Test grouped-alerts và identifiers chọn event chỉ theo risk_score70, lấy nhầm event không có media của fixture xóa mới. Chọn đúng fixture có evidence.full_snapshot_path và kiểm tra tồn tại; không đổi dữ liệu sản phẩm.
2. Chạy riêng4 case xác nhận danh sách chỉ thấy trọn7 hàng ở1600×1080. Vùng thông báo xóa D3 bên trên workspace chiếm thêm28px. Chuyển thông báo sang vùng alert-panel-status36px đã có, aria-live polite và overflow auto; GroupList thêm prop optional notice. Khôi phục ít nhất8 hàng mà không giảm yêu cầu test, không thêm vùng cao thay đổi theo thông báo.
3. Lượt đầu đo ảnh dọc đúng lúc blob URL mới đang giải mã nên naturalWidth0 và phép tính trảNaN. Test chờ một mẫu đo hợp lệ qua expect.poll; vẫn bắt buộc ảnh/canvas khớp tọa độ chính xác, cùng contain và pixel bbox đỏ[198,40,57,255]. Không nới timeout hoặc thay thuật toán tracking.
4. Bài xóa bổ sung so sánh boundingBox danh sách trước/sau DELETE và kiểm tra thông báo nằm trong vùng aria-live sẵn có. Giữ kiểm tra Hủy/focus, phân quyền, UUID/If-Match,204, mất phản hồi sau commit/GET404 và không tự gửi lại DELETE.

### Artifact ứng viên và bản đang chạy

- Bundle D4: frontend/.runtime/group-delete-d4-dist-20261126; index SHA256 `500097f41342375b63e9ae43225f4b3f9e5792136216f047f6181e4f24412a6b`; JS index-BrWky54h.js, CSS index-BPOD121x.css.
- Backend/migration/test/contracts hash khớp D2. Frontend đổi đúng EventsPage/GroupList/styles để sửa chỗ thông báo; ApiClient/modal/detail giữ nguyên D3. Không tuyên bố toàn bộ source UI khớp D3.
- Bundle D3 giữ SHA256 fa7682958d43edc7d7f032d4b5c59e9106785e601b688985410489621c515cb9; UI15187/API18007 vẫn200 và UI vẫn đúng D3. Preview này chưa được chuyển sang ứng viên D4.
- 18082: health200, tám dịch vụ healthy, DB vẫn a13e20261125 và0 cột xóa; mount/HTTP hash vẫn config-values-dist-20261126/C96C3EBD... Không ghi dữ liệu nghiệp vụ để kiểm tra.
- PowerShell7.6.9 thực thi; native Windows PowerShell5.1.26100.9818 parse hai validator thành công, không suy diễn đã chạy toàn bộ suite bằng PS5. Node24.12.0/npm11.6.2, backend Python3.12.14/pytest8.4.2, Playwright1.58.2/Chrome158.0.8127.88; không cài gói/đổi image/lock.
- Ảnh/log của lượt lỗi và lượt đạt đều được giữ; ảnh cuối theo run_id6295ba... tại docs-ai/designs/group-delete-d4-20261126/. Đây là fixture tổng hợp, không phải số liệu độ chính xác hoặc benchmark4–8 camera thật.

Báo cáo: docs-ai/designs/group-delete-d4-20261126-results.json; trạng thái chỉ đọc: group-delete-d4-20261126-readonly.json.

## Trạng thái bàn giao

D4 [x]. Dừng trước D5: chưa build image backend triển khai, chưa tạo backup DB mới/diễn tập migration trên clone mới hoặc nâng18082. Bản đang chạy chưa có nút xóa; cần triển khai đồng bộ DB1.4/API2.3/UI từ ứng viên đã test, giữ volume media. Không chạy riêng backend source mới trên DB cũ. Task8.1 tiếp tục chờ video/nhãn; không có xóa hàng loạt/vĩnh viễn hoặc màn khôi phục.
