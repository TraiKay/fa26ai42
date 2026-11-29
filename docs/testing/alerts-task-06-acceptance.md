# Task 6 — Phím tắt, danh sách lớn và nghiệm thu

Ngày kiểm chứng: 26/11/2026. Chủ dự án cho tiếp tục sau Task 5. Không đổi DB 1.3.0, Event JSON 1.0.0, API 2.2.0, config runtime 2.0.0, model hoặc tracking. Không thêm dependency, không nâng deployment 18082, không gửi cảnh báo ngoài, không xóa file.

## Các thay đổi đã hoàn tất

1. **Phím tắt theo focus:** Tab vào “Danh sách nhóm cảnh báo”, hoặc bấm một hàng. J xuống, K lên, giữ ở hai đầu danh sách. Khi focus ở gốc danh sách, dùng nhóm đang chọn làm mốc; nếu chưa có nhóm thì J tới đầu, K tới cuối. Di chuyển chưa mở chi tiết. Enter mở qua đúng button/href sẵn có.
2. **Xử lý có xác nhận:** A mở xác nhận đã xử lý, F mở xác nhận báo nhầm. Không gửi PATCH trước khi bấm Xác nhận. Giữ nguyên group UUID, pending count, revision, operation_id, note, cơ chế retry/409/audit và xử lý từng event. Không xử lý lại nhóm đã đóng; giữ phím A/F không lặp hộp thoại.
3. **Bảo vệ nhập liệu:** chỉ bắt phím trong UL của panel đang có focus; không listener phím toàn document. Bỏ qua input/textarea/select/contenteditable/role textbox/combobox, IME, event đã bị chặn và Ctrl/Alt/Meta. Enter ở nút hành động tiếp tục hành vi native của nút đó. Hộp thoại nằm ngoài UL, dùng focus trap/Escape/bản nháp sẵn có.
4. **Khả năng khám phá:** có gợi ý J/K · Enter · A/F trong header, aria-keyshortcuts và mô tả cho screen reader; UL có thể tới bằng Tab, focus ring rõ. Không tăng chiều cao header; tên scope dài rút gọn kèm title.
5. **Focus khi realtime:** vẫn dùng group_id làm key. Ưu tiên hàng đang có focus làm scroll anchor nếu đang thấy hàng đó; thứ tự hàng khác thay đổi không kéo hàng đang xem ra khỏi viewport. Nếu hàng biến mất thì dùng anchor còn lại và đưa focus về UL khi phù hợp. J/K chỉ cuộn trong danh sách để đưa hàng tới vào vùng nhìn thấy.
6. **Danh sách lớn:** giữ cursor 50 hàng và khử trùng UUID/chọn revision mới hơn. Kiểm tra 1.000 nhóm với các trang chồng nhau, refresh, đổi camera/reset cursor; counts tiếp tục lấy từ server, ví dụ 5.000 nhóm/25.000 lần không bị thay bằng số hàng đang tải. Chưa thêm virtualization vì phép đo chưa cho thấy long task trên 50 ms tại 1.000 hàng. Không thêm thư viện.

Các phím đơn chỉ hoạt động khi focus trong danh sách; đây là lựa chọn để tránh chiếm phím của phần khác và đáp ứng nguyên tắc character-key-shortcut có phạm vi. Chúng không phải phím tắt toàn ứng dụng.

## Kết quả kiểm tra

- 263 tests trong 29 test files đạt. 42 source files: statements **1918/1918**, branches **1360/1360**, functions **521/521**, lines **1468/1468**, đều **100%**. Cấu hình coverage giữ nguyên, không thêm exclude.
- Typecheck/build, contract validator và 15 frozen FE_SPEC sources đạt. Bundle riêng: frontend/.runtime/task06-dist, không ghi đè dist của ứng dụng hoặc Task 3/4/5.
- Chrome **18/18**, không retry: giữ các luồng đăng nhập/quyền/ROI/media/handling/ID/Full/1/4/8/SSE/âm/engine/freshness; thêm xử lý bằng phím với backend thật và 250 nhóm qua cursor. Kiểm tra UUID/revision/nonce/note của PATCH, không ghi trước xác nhận, nhập ghi chú an toàn, focus/bản nháp/route Live đúng.
- Preview 15186/API 18006: login guard, J/K/Enter/A/F, ghi chú không bị bắt phím, Hủy khôi phục focus và giữ draft, link Live dùng UUID gốc, không pageerror. Preview check chỉ hủy, giữ dữ liệu pending cho chủ dự án thao tác.
- Full validation dùng PowerShell 7.6.9, Node 24.12.0/npm 11.6.2. Ba script parse thành công bằng Windows PowerShell 5.1.26100.9818 thật; chưa tuyên bố full suite chạy dưới PS5. Chrome quan sát được **158.0.8127.88**; đây là bản đang cài, không phải cài/nâng browser bởi task này.

RED trước thay đổi được ghi nhận: J/K/A/F/Enter chưa hoạt động; hàng đang focus bị kéo 140 px khi hai hàng xung quanh đổi thứ tự. Test tương ứng đã GREEN sau sửa. Không có Git repository tại workspace nên không có checkpoint commit. Hai lượt đầu của harness đo tải có race giữa kiểm tra nút và click khi trạng thái loading đổi; đã đồng bộ kiểm tra/click trong cùng lượt JS rồi chạy trọn ba cỡ. Không dùng các lượt chưa hoàn tất làm số liệu chính thức.

Toàn AI/backend pytest không chạy lại do không sửa source hai phần đó; hồi quy Chrome đi qua backend thật và bài policy dùng engine thật vẫn đạt. Không suy diễn UI coverage thành coverage toàn hệ thống.

## Đo danh sách trước/sau

Chrome 158.0.8127.88, 1600×1080, API fixture tổng hợp có cursor 50 hàng. Mỗi cỡ một lượt mỗi bản. “Tải hết” gồm mở trang/khôi phục auth và tải tuần tự các trang. “Refresh → paint” gồm debounce 100 ms, mạng test, đọc lại cursor và hai requestAnimationFrame; không phải riêng thời gian React. Không có model hoặc video trong phép đo.

| Hàng | Tải hết trước / sau (ms) | Refresh → paint trước / sau (ms) | DOM nodes trước / sau | Long tasks >50 ms trước / sau |
|---|---:|---:|---:|---:|
| 200 | 523,6 / 525,4 | 201,9 / 192,7 | 2913 / 2919 | 0 / 0 |
| 500 | 1298,1 / 1324,9 | 307,1 / 386,9 | 7113 / 7119 | 0 / 0 |
| 1000 | 2943,9 / 2932,3 | 624,8 / 601,4 | 14113 / 14119 | 0 / 0 |

Tất cả cỡ có đúng số UUID duy nhất. Đây là quan sát một lượt, không đủ để công bố cải thiện hoặc hồi quy thống kê; mốc 500 hàng có refresh cao hơn ở bản sau được giữ nguyên trong báo cáo. Không suy ra p95, FPS video, tải DB thật hoặc hiệu năng máy yếu. Giữ phân trang hiện tại; nếu số nhóm/tải thật lớn hơn hoặc thiết bị yếu xuất hiện chậm, đo lại trước khi thêm virtualization. 375 px được kiểm tra bố cục, chưa benchmark 1.000 hàng trên thiết bị di động thật.

Artifact: docs-ai/designs/alerts-review-20261125/task06/list-baseline.json/.csv/.html và list-final.json/.csv/.html. File HTML chứa biểu đồ standalone, không dùng CDN. Kết quả tổng hợp tại task-6-results.json; log frontend/.runtime/task06-unit-build.log và task06-browser.log. Đây không phải báo cáo đánh giá model/độ chính xác tracking hoặc benchmark hệ thống nhiều camera.

## Lệnh kiểm tra từ bất kỳ thư mục PowerShell

```powershell
& 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\tools\validate_task06.ps1'
```

Script dùng venv, npm packages, Chrome và container test có sẵn; không cài dependency. Chỉ ghi schema/Redis prefix test riêng. `-SkipBrowser` chạy unit/coverage/build/contracts; `-BrowserOnly` chỉ Chrome trên bundle đã build. Không dùng cả hai switch cùng lúc.

Đo lại khi hai preview đang chạy:

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\frontend'
node '.\tools\measure_task06_list.mjs' baseline
node '.\tools\measure_task06_list.mjs' final
```

`baseline` đọc manifest Task 5/15185, `final` đọc Task 6/15186. Dữ liệu list được mock trong browser; không seed hay cập nhật DB ứng dụng. Các lượt chạy lại cập nhật artifact đo ở cùng tên.

## Bản xem thử để nghiệm thu

Mở http://127.0.0.1:15186. Dữ liệu tổng hợp riêng, một camera có ảnh test; không phải deployment năm video 18082.

```powershell
$previewRoot = (Get-Content -LiteralPath 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\frontend\.runtime\task06-preview-current.txt' -Raw).Trim()
Get-Content -LiteralPath (Join-Path $previewRoot 'preview.json') | ConvertFrom-Json | Select-Object url, username, admin_username, test_password
```

Nếu preview chưa chạy:

```powershell
& 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\tools\start_task06_preview.ps1'
```

Script dừng nếu cổng đang dùng; không tự giết process hay xóa dữ liệu. Credentials test/PID chỉ nằm trong manifest local.

Kiểm tra tay trong vài phút:

- [ ] Đăng nhập, vào Sự kiện, Tab/bấm vào danh sách. J/K đổi focus; Enter mở hàng được focus.
- [ ] A/F mở đúng xác nhận; ghi chú có thể nhập các chữ J/K/A/F bình thường. Hủy/Escape không ghi và giữ draft/focus.
- [ ] Chỉ bấm Xác nhận khi muốn sửa trạng thái của dữ liệu test. Nhóm đã đóng không được A/F xử lý lại.
- [ ] Từ Live chọn một hàng, Enter mở đúng group trên trang Sự kiện.
- [ ] Tên camera/ROI, ID đối tượng, bằng chứng, Full/1/4/8, chip/counts, âm báo và thao tác cũ tiếp tục hoạt động.

## Phần chưa triển khai

Không nâng DB/backend/worker/dist của hệ thống 18082, không chạy converter/backfill trên DB ứng dụng. Preview/media còn là tổng hợp, RTSP thật và tải DB lớn chưa đo. Âm thanh hồi quy có instrumentation, chưa kiểm chứng loa vật lý. Không có virtualization, phím toàn document hoặc tính năng ngoài phạm vi đã duyệt. Bộ nhớ attention/dedup và cooldown qua restart/nhiều worker giữ các giới hạn đã ghi ở Task 4/5. Bàn giao source/test của sáu task, dừng chờ nghiệm thu và chỉ triển khai môi trường ứng dụng khi có bước được duyệt riêng.
