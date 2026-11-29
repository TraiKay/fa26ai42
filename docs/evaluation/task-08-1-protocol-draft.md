# Đề xuất giao thức đánh giá Task 8

**Cập nhật 26/11/2026:** panel đã triển khai trên 18082, có năm video nghiệp vụ được dùng phát triển. [Biên bản kiểm kê](task-08-1-video-inventory-20261126.md) đã xác minh file/model, nhưng lựa chọn dữ liệu đánh giá và tình trạng nhãn còn chờ chủ dự án. Các phần dưới là đề xuất, chưa có metric chất lượng và chưa khóa matching.

Ngày 21/11/2026. Chủ dự án đã duyệt chỉ YOLOv10n, hướng CSV/JSON riêng và benchmark 30 giây warm-up, 10 phút đo. Quy tắc/ngưỡng matching chưa chốt vì cần thử video trước. Chủ dự án sẽ cung cấp đường dẫn video và tình trạng nhãn.

## Căn cứ và phạm vi

Đã đọc lại các mục 6–8 và phần điều chỉnh trong `FA26AI42 - Project Description and Technical Requirements (English).docx` tại đường dẫn chủ dự án cung cấp.

DOCX yêu cầu test set độc lập, ground truth event gán thủ công, benchmark tải liên tục và báo cáo JSON/CSV/Markdown/HTML có biểu đồ. Phần điều chỉnh giữ weights được cung cấp và không train lại; RT-DETR là tùy chọn khi có thời gian.

DOCX còn mô tả sáu lớp và ba weights có sẵn. Quyết định của chủ dự án và manifest đang triển khai xác nhận năm lớp và mới có YOLOv10n. Bản đánh giá phải dùng ánh xạ thực tế; không tạo class detector person_moto hoặc tự điền kết quả của model chưa được cung cấp.

## Dữ liệu và tính độc lập

1. Cần đường dẫn ảnh, nhãn, data.yaml hoặc tài liệu class mapping, danh sách train/test và nguồn gốc weights.
2. Kiểm tra class ID/tên trước chạy. Không tự coi ID của COCO hoặc dataset khác giống model này.
3. Test set chỉ dùng đánh giá. Không dùng kết quả test để chọn ngưỡng vận hành hoặc tinh chỉnh model.
4. Có thể kiểm tra trùng file bằng hash và báo thiếu thông tin nguồn. Không có danh sách train không đồng nghĩa đã chứng minh test độc lập.
5. Hai MP4 mẫu đã dùng phát triển/smoke. Có thể dùng làm dữ liệu công cụ hoặc benchmark khi ghi rõ, chưa đủ căn cứ coi là tập test chất lượng độc lập.
6. Fixture tổng hợp chỉ kiểm tra thuật toán tính metric; không gắn nhãn là kết quả thực nghiệm của hệ thống.

## Ba nhóm báo cáo

| Nhóm | Chỉ số/nội dung | Dữ liệu cần có |
| --- | --- | --- |
| AI Performance | mAP@0.5, mAP@0.5:0.95, P/R/F1 theo lớp; chất lượng event và lỗi theo nhóm tình huống | Nhãn bbox test và nhãn event thủ công |
| System Performance | FPS, latency p50/p95/p99, GPU, VRAM, CPU, RAM, thời gian chạy, rớt frame nếu đo được | Video/RTSP, log timer và tài nguyên thực tế |
| User Evaluation | Detection correctness, alert effectiveness, dashboard usability | Phản hồi người dùng thật và quy trình khảo sát công khai |

Thiếu dữ liệu được ghi `chưa đánh giá` kèm lý do. Không ghi 0%, không tạo phiếu khảo sát hoặc số đo giả và không kết luận nghiệm thu chất lượng khi hạng mục bắt buộc còn thiếu.

## Model quality

Đề xuất dùng Ultralytics đang khóa trong môi trường và ghi rõ phiên bản, model hash, split, class mapping, kích thước ảnh, device và tham số đánh giá. mAP50–95 tổng hợp AP theo các mức IoU; cách đọc các kết quả cần theo đúng phiên bản đang cài. Tham khảo [validation mode](https://docs.ultralytics.com/modes/val/) và [metrics API](https://docs.ultralytics.com/reference/utils/metrics/).

Đã kiểm tra source metrics.py của bản 8.4.189 đang cài: P/R/F1 trả về từ ap_per_class được chọn tại điểm max-F1 của đường cong. Báo cáo phải phân biệt kết quả này với P/R/F1 tại ngưỡng confidence vận hành đã cố định. Không dùng điểm tối ưu tìm trên test làm ngưỡng triển khai.

Đã duyệt chỉ đánh giá YOLOv10n hiện có. Báo cáo một model và ghi rõ hai fallback chưa được đánh giá. Không tự tải thêm hoặc tạo kết quả so sánh cho weights chưa có.

## Nhãn event và cấu hình riêng — đã duyệt hướng thực hiện

CSV dùng sáu trường đã được chủ dự án duyệt trong câu hỏi số 3:

| Trường | Ý nghĩa |
| --- | --- |
| video_id | Định danh video có trong manifest đánh giá |
| roi_id | Định danh vùng trong bộ ROI đóng băng của lần đánh giá |
| event_type | intrusion, restricted hoặc loitering |
| object_group | people, two_wheelers hoặc four_wheelers |
| start_seconds | Thời điểm điều kiện bất thường bắt đầu theo PTS của video |
| end_seconds | Thời điểm điều kiện bất thường kết thúc theo PTS của video |

Mỗi dòng là một đối tượng/sự kiện gán thủ công, không gộp tất cả đối tượng cùng vùng vào một dòng. Các trường kỹ thuật như annotation_id, ghi chú, trạng thái review hoặc track ID thủ công sẽ được xem xét cùng tính mơ hồ khi gán nhãn trước khi chốt schema. Track ID thủ công không tự bằng canonical_track_id do ByteTrack sinh.

Với loitering, thời điểm bắt đầu là khi đủ dwell time theo quy tắc đánh giá, không phải lúc vừa vào ROI. Nhãn bám tình huống thật, không lấy start/end dự đoán làm GT. Khoảng âm, rỗng, vượt thời lượng và nhãn chưa review phải được phát hiện.

Đã duyệt hướng JSON cấu hình đánh giá riêng, gồm nguồn dữ liệu/split, weights, ROI snapshot, chính sách matching, ngưỡng metric, warm-up/duration và đường dẫn báo cáo. Chưa tạo file JSON hoặc schema thực thi. Matching và ngưỡng event cần có chế độ thử/chỉnh; chưa chốt giá trị 0,5 làm chuẩn nghiệm thu.

## Event matching — chờ duyệt

Phản hồi của chủ dự án: có video và cần thử trước khi chỉnh. Vì vậy các mục dưới đây vẫn là đề xuất; chưa coi phản hồi này là duyệt thuật toán hoặc ngưỡng. Các lần thử để chỉnh tham số phải tách khỏi số liệu nghiệm thu cuối.

- Đề xuất ghép một-một giữa dự đoán và GT trên cùng video, ROI, loại sự kiện và nhóm đối tượng.
- Đề xuất temporal IoU tối thiểu 0,5, tính theo độ dài phần giao chia phần hợp của hai khoảng thời gian. Đây là lựa chọn dự án đang xin duyệt, không tuyên bố dùng toàn bộ giao thức ActivityNet. Tham khảo mã nguồn [temporal detection evaluation](https://github.com/activitynet/ActivityNet/blob/master/Evaluation/eval_detection.py).
- Khớp được tính TP; dự đoán thừa là FP; GT không có khớp là FN. Phải kiểm tra các trường hợp nhiều đối tượng và nhiều khoảng chồng nhau để tránh ghép tham lam làm mất TP.
- FP/giờ dùng tổng thời lượng video đã được gán nhãn đầy đủ, gồm các đoạn không có sự kiện. Không thay mẫu số bằng tổng thời lượng event.
- Độ trễ bắt đầu dùng thời điểm start dự đoán trừ thời điểm bắt đầu bất thường trong GT. Giữ giá trị có dấu để thấy cả cảnh báo sớm; chỉ thống kê trên cặp khớp và báo tỷ lệ khớp đi kèm.
- Timestamp video, wall clock và timer monotonic có ý nghĩa khác nhau. Không tự trừ timestamp từ nhiều máy/tiến trình rồi gọi là end-to-end latency khi chưa xác minh đồng hồ và điểm đo.
- Nếu không có tracking GT, không báo MOTA, IDF1 hoặc kết luận tracking accuracy.

## Benchmark — đã duyệt mốc thời lượng

Chủ dự án đã duyệt một camera trên laptop hiện tại, warm-up 30 giây, đo 10 phút. Chưa chạy benchmark vì đang chờ nguồn video. Nếu video ngắn phải lặp, ghi tên/hash, số vòng lặp, cách reset session và thời lượng đo thật. Chỉ số benchmark đó không chứng minh độ đa dạng hoặc chất lượng test set.

Phân biệt xử lý nhanh nhất trên MP4 với xử lý có pacing theo tốc độ nguồn/RTSP. Không so FPS của hai chế độ như cùng một phép đo. Phạm vi độ trễ phải nêu rõ detector, pipeline đầy đủ hoặc từ frame đến dashboard.

Tắt/chọn rõ deployment nào tham gia phép đo để các worker đang chạy khác không làm sai diễn giải tải tài nguyên. Việc dừng dịch vụ hoặc chạy tải dài chưa được thực hiện trong 8.1.

## Đầu ra và tính tái lập

Mỗi run có thư mục mới, ghi model/data/config hash, phiên bản runtime, profile đo và trạng thái từng nhóm metric. Báo cáo chung phải giữ nguồn gốc số liệu, denominator, số mẫu mỗi lớp, mục thiếu dữ liệu và điều kiện đo. Các file cũ được giữ nguyên.

Chỉ triển khai các định dạng và giá trị đang đề xuất sau khi chủ dự án duyệt. Không thay schema DB, Event JSON v1 hoặc cấu hình runtime của hệ thống.
