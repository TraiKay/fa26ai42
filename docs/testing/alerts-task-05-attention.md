# Task 5 — Tín hiệu chú ý tại Live/Sự kiện

Ngày: 26/11/2026. Chủ dự án đã duyệt phạm vi chỉ hai trang và file cấu hình UI riêng. Không đổi DB 1.3.0, Event JSON 1.0.0, Dashboard API 2.2.0 hoặc cấu trúc config runtime 2.0.0. Không đổi model/tracking, không gửi thông báo ngoài.

## Hành vi

- Một kết nối SSE được chia sẻ giữa các consumer đang mount trên Live/Sự kiện; đóng khi rời hai trang. Bộ lọc không làm mở thêm kết nối vật lý. Reconnect/cursor tiếp tục dùng client đã có.
- Refresh SSE được gom trong 100 ms, không hủy request đang chạy. Có tối đa một lượt đối soát kế tiếp; SSE liên tục không trì hoãn vô hạn. Đổi scope/rời trang vẫn abort để bỏ phản hồi muộn. Sau một lượt hoàn tất, lịch REST tự chạy lại sau 3 giây.
- Đối soát tín hiệu đọc hết cursor của nhóm Cao trở lên còn pending, không chỉ các hàng đang thấy. Sau baseline đầu tiên, tăng số lần của nhóm sẽ tải các lần mới, qua cursor đến baseline. Mức của lần mới lấy từ event hiện tại ở server; không dùng mức cao nhất trong lịch sử nhóm. Lỗi tra cứu giữ ứng viên để thử lại.
- Snapshot khởi động/lịch sử, SSE lặp hoặc update của cùng event_id không phát lại âm. Event đã xử lý/bỏ qua/báo nhầm không tạo tín hiệu mới; kiểm tra lại định danh sau await để tránh cảnh báo từ kết quả cũ.
- Nhóm có lần mới sau thời điểm đồng bộ trước đó hoặc hàng thay revision có lớp phủ 600 ms. Hàng lịch sử mới tải qua cursor không nháy nhầm. Hàng dùng nguyên group_id làm React key, giữ anchor khi chèn/sắp xếp. Focus còn trên cùng DOM node; nếu hàng bị gỡ thì đưa focus về danh sách. Đổi scope theo UUID/loại/chip reset anchor, kể cả hai camera trùng tên.
- Camera có viền phủ 600 ms cho lần mới Cao/Nghiêm trọng; không thay đổi viewport, canvas, ROI, bbox hay canonical ID. Reduced motion hiển thị chỉ dấu tĩnh rồi tắt, không fade chuyển động.
- Cảnh báo Nghiêm trọng mới có nút **Xem ngay**, kể cả ngoài bộ lọc đang xem. Trên Sự kiện, nút mở đúng group UUID và giữ bộ lọc; trên Live, nút mở camera gốc ở chế độ 1. Không tự đánh dấu đã xử lý. Chỉ dẫn mới nhất được giữ đến khi mở hoặc server xác nhận event đã xử lý.
- Nút **Bật âm báo** mặc định tắt. Web Audio chỉ được khởi tạo/resume sau thao tác này. Chỉ HIGH/CRITICAL, tối đa một âm/5 giây/full group UUID trong tab. Lưu lựa chọn tại localStorage `fa26ai42.alertSound`; khi chuyển trang/tải lại, UI nhắc bấm bật để cấp lại quyền âm thanh theo browser. Không phát bù các sự kiện cũ khi bật. Nếu browser chặn thì báo trạng thái và có thể bấm bật lại.
- Không có badge menu, đổi title tab, toast hoặc âm thanh tại trang Quản trị. Kênh Telegram/email không tham gia tính năng này.

File `frontend/src/alerts/attentionConfig.ts` chứa đúng bốn thời gian đã duyệt: flashMs=600, soundMinIntervalMs=5000, reconcileMs=3000, refreshDebounceMs=100. Đây là thời gian trình bày/đối soát, không phải luật sinh sự kiện AI.

## Lệnh kiểm tra

Từ bất kỳ thư mục PowerShell, dùng đường dẫn tuyệt đối:

```powershell
& 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\tools\validate_task05.ps1'
```

Script dùng package/venv/Chrome và hai container test hiện có, không cài thư viện. Ghi chỉ schema/Redis prefix test riêng; build vào frontend/.runtime/task05-dist, giữ dist của 18082 và Task 3/4. `-SkipBrowser` chỉ kiểm tra coverage/build/contracts/frozen sources. `-BrowserOnly` chạy Chrome trên bundle đã build.

Unit đã kiểm chứng: 257 tests, 41 source files, statements/branches/functions/lines 100% (1872 statements, 1317 branches, 515 functions, 1440 lines). Các test RED đã tái hiện request bị hủy do burst SSE, mất scroll anchor và nháy nhầm hàng lịch sử tải thêm; các test thêm cho xử lý đồng thời/replay/abort/audio/storage/paging/reduced motion.

Chrome cuối 16/16 đạt, gồm các luồng đăng nhập/quyền/ROI/media/handling/cursor/Full/1/4/8/ID/engine/freshness cũ và hai bài realtime mới. Preview 15185 đã kiểm tra lại trên bundle cuối: guard/admin login, ba lần CRITICAL chỉ một tone, HIGH mới trong nhóm có lịch sử CRITICAL không tạo chỉ dẫn nghiêm trọng, Live có ảnh/viền và không có tín hiệu tại quản trị; không pageerror. Kết quả task-5-results.json; log frontend/.runtime/task05-unit-build.log và task05-browser-final.log. PS7.6.9 chạy validation; ba script được parse thêm bằng Windows PowerShell 5.1.26100.9818 thật, không tuyên bố full suite chạy dưới PS5.

Chrome dùng audio giả để đếm Web Audio calls; không phải xác nhận loa vật lý. Bài mới bắn Event JSON tổng hợp vào endpoint test của harness, không đánh giá detector hoặc tracking accuracy. Bài Task 4 đi qua engine thật vẫn nằm trong hồi quy. Không chạy lại toàn bộ AI/backend pytest trong Task 5 vì không sửa source của hai phần đó; kết quả Task 4 được giữ trong báo cáo riêng.

## Bản xem thử riêng

Sau khi kiểm tra đạt, khởi động:

```powershell
& 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\tools\start_task05_preview.ps1'
```

URL đã chạy http://127.0.0.1:15185, API 18005. Nếu cổng đang dùng, script dừng; không tự giết process. Đây là DB/media tổng hợp riêng, không phải hệ thống năm video 18082. Xem tài khoản test/PID từ manifest local, không đưa token/mật khẩu triển khai vào tài liệu:

```powershell
$previewRoot = (Get-Content -LiteralPath 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\frontend\.runtime\task05-preview-current.txt' -Raw).Trim()
Get-Content -LiteralPath (Join-Path $previewRoot 'preview.json') | ConvertFrom-Json | Select-Object url, username, admin_username, test_password
```

Đăng nhập, mở Sự kiện, thử chọn loại khác Xâm nhập rồi bật âm báo. Tạo ba lần tổng hợp cùng nhóm bằng:

```powershell
node 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\frontend\tools\demo_task05_attention.mjs' CRITICAL
```

Nút Xem ngay phải xuất hiện dù ngoài bộ lọc; một nhóm không phát âm quá một lần trong 5 giây. Chuyển sang Live, đợi đồng bộ rồi chạy lại lệnh để xem viền camera. Tham số HIGH thử viền/âm mà không tạo chỉ dẫn Nghiêm trọng. Helper chỉ chấp nhận manifest Task 5 và API local 18005, không có sender ngoài.

## Giới hạn

Chưa nâng hệ thống 18082, chưa làm Task 6/virtualization/phím tắt/đo tải lớn. Đồng bộ REST là tuần tự: API chậm sẽ kéo dài chu kỳ thực tế; không tuyên bố latency cố định 3 giây khi mạng/server chậm. Quét cursor toàn scope ưu tiên tính đúng, chi phí tăng theo số nhóm; đo tải thuộc Task 6. Bộ nhớ dedup/đếm trong page lifetime, rate limit âm trong tab; không đồng bộ nhiều tab hoặc nhiều máy. Lịch sử khi mở trang được giữ yên; không phát lại toàn bộ khoảng offline trước baseline. ID switch/tracking accuracy không được suy ra từ hiệu ứng UI.
