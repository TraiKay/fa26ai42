# Nghiệm thu Task 2 — ảnh toàn khung, clip và lịch sử gửi

Ngày 25/11/2026. Chủ dự án duyệt tiếp Task 2 và bổ sung FFmpeg 7:5.1.9-0+deb12u1 cho image AI. DB 1.3.0, top-level Event JSON 1.0.0 và cấu trúc config đã duyệt được giữ nguyên.

## Các phần đã triển khai

1. EvidenceManager lưu raw full.jpg, bbox_at_capture, kích thước nguồn và captured_at của cùng frame start. Nếu transition đến trễ, chỉ dùng frame khớp source_timestamp; không lấy ảnh mới hơn để gắn bbox cũ. Replay start giữ descriptor; update/end mang descriptor cũ.
2. Consumer kiểm tra profile/geometry/thời gian chụp, ghi event_evidence trong transaction và giữ metadata khi update/end bỏ field. Descriptor/policy đã chốt không bị đổi. Không sửa handling của người dùng. Event cũ không có metadata mới vẫn hợp lệ.
3. Full-snapshot/clip/deliveries API theo event, admin/user có Bearer; ảnh/clip private,no-store; clip Range 206/416; chống traversal/path tuyệt đối và giữ lỗi an toàn. Lịch sử chỉ trả dữ liệu cần cho bảo vệ, không trả bí mật hay raw exception.
4. Clip H.264/MP4 yuv420p, ghi .part trước và đổi tên sau encoder thành công. Lỗi ghi ảnh/clip được cô lập, không chặn lifecycle. Bbox tại ảnh là bất biến dù bbox hiện tại di chuyển. Kích thước clip lẻ được pad cạnh dưới/phải cho H.264, không dịch tọa độ gốc.
5. FFmpeg được ghim trong clean và refresh Dockerfile; requirement.txt có tag/ID image và phiên bản 150 OS package được thêm/thay đổi. Không đổi Python/npm dependency hoặc lock.

## Chạy kiểm tra từ bất kỳ thư mục PowerShell

```powershell
& 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\tools\validate_task02_media.ps1' -DockerSmoke
```

Yêu cầu hai .venv đã có, Node/npm/Chrome/Docker và image test đã build. Nếu cần build image test từ dependency image hiện có của preview:

```powershell
& 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project\tools\build_task02_media_image.ps1'
```

Builder không restart hoặc đổi image camera đang chạy. Nó kiểm tra pyproject/uv.lock trùng dependency image, thêm FFmpeg và copy source mới. Đây là kiểm chứng từ image dependency đã có, chưa phải clean build tải toàn bộ CUDA trên máy mới.

Validator chạy AI regression có opt-in tám camera với weights chủ dự án, coverage statement/branch 100% cho evidence_manager/browser_clip_writer, smoke Windows và Linux, phát/tua trên Chrome, toàn backend coverage 100%, frontend coverage 100%, build và E2E. Backend dùng schema test riêng; không migrate DB preview. Container test Linux không có mạng; container đã chạy được giữ lại, không xóa. Build frontend ghi dist theo quy trình hiện hành.

## Kết quả đã chạy

- AI: 118 passed, không skip; hai module media mới/được sửa đạt statement/branch 100%. Đây không phải coverage 100% toàn AI hoặc benchmark chất lượng model.
- Backend: 190 passed, statement/branch 100%.
- Frontend: 169 passed, cả bốn loại coverage 100%; typecheck/build đạt.
- Chrome: 11 passed, gồm ảnh toàn khung và tải clip qua API có JWT thành Blob, phát và tua giữa clip. 401/206 và response delivery được kiểm tra.
- Clip tổng hợp Windows và Linux: H.264, 160×96, yuv420p, 1,5 giây; phát được và seek tới 0,75 giây. Dữ liệu được đánh dấu synthetic_test_evidence, không dùng làm kết quả đánh giá model.
- Contract validator và Alembic check đạt; không có migration DB mới ở Task 2.

Artifacts: ai-worker/.runtime/task02-native-media và task02-linux-media; image manifest task02-media-image.json; kết quả tổng docs-ai/designs/alerts-review-20261125/task-2-results.json. Bản clip/ảnh tổng hợp Linux được lưu base64 trong backend/scripts để E2E không phụ thuộc vào cài AI hoặc Docker mỗi lần.

## RED và các cạnh đã kiểm tra

Trước sửa: ba test AI và 11 test backend mới thất bại do thiếu full-frame/profile/API hoặc lỗi ảnh làm mất lifecycle. Probe Chrome xác nhận mp4v không phát được, H.264 phát/tua được. Probe container cũ xác nhận chưa có FFmpeg/encoder H.264; chủ dự án duyệt dependency trước khi cài vào image test.

Kiểm tra thêm timestamp mili giây, duplicate start, ảnh thiếu/frame đã trôi khỏi buffer, bbox sai, lỗi disk/OpenCV, giữ ảnh đã hoàn chỉnh, pipe/encoder lỗi/timeout, clip không xuất bản nửa chừng, descriptor/policy bất biến và giữ khi field bị bỏ. Không hạ coverage gate hoặc bỏ code nghiệp vụ khỏi phạm vi đo để đạt 100%.

## Giới hạn và phần sau

- Chưa triển khai backend/DB/image mới lên preview 18082; camera đang chạy chưa thay đổi phiên bản.
- Legacy mp4v còn nguyên; chưa tự chuyển đổi clip cũ. Ghi clip mới H.264 không sửa file bằng chứng lịch sử.
- Blob tải toàn clip; chưa đo bộ nhớ/latency clip dài hoặc benchmark encoding tám camera cùng phát event kéo dài.
- Windows OpenCV có thể in chẩn đoán thử OpenH264 trước khi chuyển sang encoder hệ thống; kết quả H.264 đã được ffprobe/Chrome xác nhận. Không yêu cầu tải DLL theo dòng chẩn đoán đó.
- Task 3 mới ghép API vào panel/UI đã duyệt. Task 4 mới áp dụng mức cố định/cooldown vùng; âm báo toàn ứng dụng vẫn chờ phạm vi.
