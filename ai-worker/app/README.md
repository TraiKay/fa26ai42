# Ranh giới module AI worker

- `detection`: seam nhận frame và trả detection không chứa state tracking.
- `tracking`: seam nhận detection arrays và trả tracked object; canonical state sẽ được hợp nhất ở Task 03.
- `zones`: seam dữ liệu ROI và truy vấn foot-point, không quyết định event lifecycle.
- `events`: typed event config, pipeline adapter và SecurityEventEngine cho intrusion, restricted, loitering cùng lifecycle/risk.
- `media`: snapshot cropper, video writer và EvidenceManager có pre/post-event ring buffer.
- `live`: latest JPEG + contract metadata publisher; binary chỉ ghi media root, Redis chỉ nhận JSON.
- `geometry`: tính toán thuần, không I/O và không biết domain event.
- `media`: adapter ghi ảnh/video; caller sở hữu event lifecycle và đường dẫn.
- `visualization`: overlay hiển thị, không quyết định event hoặc risk.
- `shared`: hạ tầng chung không chứa luật nghiệp vụ.

Module không được import từ `src` của project cũ. Dependency nặng được import lười trong adapter để geometry/ROI tests vẫn thu thập độc lập.
