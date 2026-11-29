# Task 3 — Panel nhóm cảnh báo và trang Sự kiện

Ngày kiểm chứng: 25/11/2026. Chủ dự án duyệt đưa form chọn mức độ sang Task 4 cùng API/config 2.0; Task 3 dừng ở hai màn Live/Sự kiện. Không đổi DB schema, Event JSON hoặc cấu trúc cấu hình runtime trong task này.

## Đã triển khai

- Live một camera và Sự kiện dùng chung GroupList/useGroups, lấy nhóm/counts thật từ API Task 1B. Chip Chưa xử lý/Cao trở lên/Hôm nay/Đã xử lý theo toàn bộ scope máy chủ; không tính trên 100 event đã tải. Lọc camera/loại; phân trang cursor, đối soát từ trang đầu và deduplicate theo UUID/revision.
- Một nhóm ×100 chiếm một hàng; thumbnail full-frame + capture bbox tải khi hàng xuất hiện; hỗ trợ legacy crop. Panel có chiều cao theo viewport, header/chip/status/footer cố định, chỉ danh sách cuộn; cột chi tiết cuộn độc lập. 1600×1080 thấy ít nhất tám hàng đầy đủ; 375 px không tràn ngang. Màu vạch/nhãn tương ứng bốn mức, hàng giữ nền trắng, nội dung đã xử lý vẫn dễ đọc.
- Bấm nhóm trên Live mở `/events?group=<UUID>`, Xem N lần mở tab occurrences. Xem camera dùng `/live?camera=<UUID>`. Giữ Full/1/4/8, viewport 16:9, các overlay lỗi và định danh canonical/trail/session hiện có.
- Tổng quan nhóm, danh sách các lần có cursor, chi tiết từng event và định danh đầy đủ/copy; ảnh toàn khung dùng bbox_at_capture với source_width/height, không lấy bbox hiện tại. Tên camera/ROI được tra theo bản ghi; metadata.attributes được đọc đúng và vẫn nhận fallback cũ.
- Phát/tua/tải clip qua Bearer Blob, cleanup object URL; 404 hoặc lỗi mạng tự thử lại có backoff; lỗi giải mã báo rõ. Lịch sử gửi đọc API an toàn theo event, không suy diễn đã gửi từ danh sách trống.
- Xử lý/Báo nhầm cả nhóm qua hộp xác nhận số pending chính xác. Draft theo group UUID được giữ khi hủy/poll; cùng operation_id/body khi thử lại kết quả chưa chắc chắn; 409 yêu cầu xem lại, không tự đổi nonce/revision. Focus trap, Escape khi chưa lưu, khôi phục focus và abort khi rời trang.
- Chi tiết từng lần giữ các thao tác xác nhận/đã xử lý/bỏ qua, thêm Báo nhầm cho trạng thái chưa kết thúc xử lý. Tên mức xuất hiện trên UI nghiệp vụ; score tương thích nằm trong Thông tin kỹ thuật. Lịch sử thiếu risk_policy được ghi là theo quy tắc cũ, không gán nhầm thành mức quản trị.

## Kiểm tra từ mọi thư mục PowerShell

```powershell
& 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\tools\validate_task03_alert_ui.ps1'
```

Script dùng Docker test PostgreSQL 55432/Redis 56379, lấy secret test mà không in giá trị; Chrome mở backend/schema `browser_<run_id>` riêng, không ghi DB preview. Backend test chỉ bind localhost, gửi thử dùng fake sender. Script khôi phục biến môi trường sau khi chạy. Không cài thư viện hay tải model.

- 213 frontend test đạt; statements 1507/1507, branches 1088/1088, functions 434/434, lines 1212/1212 — 100% cả bốn chỉ số, không giảm gate/exclude code nghiệp vụ.
- Typecheck và Vite build đạt; bundle test ở frontend/.runtime/task03-dist. Không ghi đè dist đang mount vào preview 18082.
- 13/13 Chrome E2E đạt: auth/role, Full/1/4/8, cấu hình/ROI/kênh cũ, xử lý từng event và cả nhóm qua API thật, SSE cursor/recovery, bbox/full image, clip play/seek, responsive, canonical ID/class/session và lưới ổn định khi lỗi/phục hồi.
- Contract validator và 15 frozen source trong FE_SPEC.md khớp code. Hai script PowerShell mới parse được bằng Windows PowerShell 5.1.26100.9818; chạy kiểm thử thực bằng PowerShell 7.6.9, Node 24.12.0/npm 11.6.2. Chưa tuyên bố đã thực thi toàn bộ test bằng PS5.
- Backend source không đổi trong Task 3; 190 backend test/coverage 100% là kết quả Task 2 trước đó. Task 3 kiểm tra tích hợp API thật qua Chrome, không chạy lại AI/model/benchmark không liên quan.

RED trước ghép UI: các test API và grouped pages thất bại vì thiếu client/list mới. Bổ sung test lỗi/abort/coverage trong quá trình thực hiện. Các test danh sách cũ đã được chuyển vào check2delete/task03-tests, không xóa; các hành vi còn dùng được kiểm tra lại ở EventDetail.test.tsx và nhóm test mới. Kiểm tra hình học Live cũ vẫn chạy. Locator E2E được đổi theo luồng mới; lỗi mock request còn chạy khi đóng trang đã sửa bằng fixture frame trả ngay và chờ route kết thúc.

## Bản xem thử để thao tác

```powershell
& 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\tools\start_task03_preview.ps1'
```

Mở http://127.0.0.1:15183. Backend ở 18003, schema và Redis prefix riêng cho mỗi lần mở. Tên đăng nhập/password test/PID nằm trong manifest, không phải tài khoản của ứng dụng hiện tại:

```powershell
$previewRoot = (Get-Content -LiteralPath 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\frontend\.runtime\task03-preview-current.txt' -Raw).Trim()
Get-Content -LiteralPath (Join-Path $previewRoot 'preview.json') | ConvertFrom-Json | Select-Object url, username, test_password
```

Đã kiểm tra Chrome đăng nhập, Sự kiện, Live và không có pageerror bằng frontend/tools/check_task03_preview.mjs. Preview chỉ có dữ liệu/ảnh/clip tổng hợp nhỏ phục vụ kiểm tra UI; không phải camera thật, đánh giá model hay benchmark. Không có alert-worker gửi thông báo ngoài. Script từ chối mở nếu cổng đang dùng. Hai process preview và test containers được giữ chạy để chủ dự án xem; không tự dọn file/schema. Khi dừng, đối chiếu PID trong manifest và process rồi dừng đúng hai process này.

## Ảnh và dữ liệu kiểm tra

Trong docs-ai/designs/alerts-review-20261125/task03:

- events-1600-fixtures.png, occurrences-1600-fixtures.png, events-375-fixtures.png, live-1280-fixtures.png: số nhóm là fixture UI được ghi rõ trong E2E; ảnh/clip là dữ liệu tổng hợp, tải qua API test thật có JWT. Không trình các số này như kết quả vận hành thực tế.
- events-real-test-api.png, live-real-test-api.png: UI đang chạy trên preview riêng, counts/list thực của DB test với một event seed.
- preview-check.json: kết quả đăng nhập/Live/Sự kiện, không có lỗi JavaScript.
- task-3-results.json ở thư mục cha: kết quả và phạm vi nghiệm thu.

## Chưa làm và giới hạn

- Chưa nâng DB/backend/image của hệ thống năm video ở cổng 18082. Bản này vẫn dùng phiên bản trước; không trỏ frontend mới vào backend cũ vì API groups/media mới chưa có ở đó.
- Form quản trị mức độ, API/config 2.0, áp dụng mức cố định mặc định Cao và cooldown vùng: Task 4, chưa bắt đầu. Banner ongoing/freshness cũng nằm Task 4.
- Tín hiệu chú ý/realtime nâng cao: Task 5. Badge toàn app/toast/tiêu đề tab/âm báo còn phụ thuộc phạm vi câu hỏi 1 chưa được trả lời. Poll/SSE đối soát cơ bản vẫn hoạt động trong Task 3.
- Phím tắt J/K/A/F, tải lớn/virtualization theo đo đạc, benchmark và nghiệm thu tổng thể: Task 6. Phân trang hiện không phải snapshot bất biến khi dữ liệu đổi.
- Blob tải toàn clip vào bộ nhớ; chưa benchmark clip dài/tám camera cùng phát event. Clip mp4v lịch sử không tự chuyển đổi. Không thay thuật toán tracking để làm ID trông ổn định.
- Không có Git repository nên không tạo commit checkpoint. Không xóa file; hai test cũ ở check2delete chỉ chủ dự án mới xóa.

Dừng sau Task 3 để chủ dự án nghiệm thu; không tự chuyển sang Task 4.
