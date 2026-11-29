# IA4 — API cảnh báo độc lập, realtime và hàng đợi

Ngày 29/11/2026. Source API 3 đã hoàn tất. Chủ dự án tiếp tục duyệt hoàn thiện giao diện, dọn lịch sử cả 60381/18082 sau sao lưu và cập nhật bản chính; các bước triển khai được ghi riêng, không suy ra từ kết quả source dưới đây.

## 1. Kết quả

- Feed `/api/v1/alerts` dùng SQL UNION cho từng event/occurrence; khóa có cả nguồn và UUID. Cursor ký, phân trang và bộ lọc không dựa vào nhóm cũ. Counts và cảnh báo đang diễn ra dùng cùng snapshot SQL.
- Xử lý, audit, bằng chứng và delivery dùng đúng UUID. Xóa mềm từng event yêu cầu admin, revision và trạng thái kết thúc xử lý; giữ file media. Nhóm cũ chỉ đọc hoặc replay receipt đã có.
- SSE chung phân biệt security-event và behavior-occurrence, publish sau commit. REST là phương án đối soát khi Redis gián đoạn.
- Mỗi định danh/kênh giữ một logical delivery. Lỗi chắc chắn xảy ra trước gửi có thể retry. Kết quả ngoài hệ thống chưa xác minh lưu uncertain, không tự gửi lại. Kết quả muộn có cùng attempt vẫn được ghi nhận.
- Link thông báo dùng DASHBOARD_PUBLIC_BASE_URL đã kiểm tra. Không gửi Telegram/email thật trong bộ kiểm thử.

## 2. Bằng chứng

| Kiểm tra | Kết quả |
| --- | --- |
| Toàn backend | 325 passed, 133,07 giây |
| Windows PowerShell 5.1, bộ IA4 | 77 passed, 25,76 giây |
| Alembic check | Không có thay đổi schema chưa migrate; head f16e20261129 |
| Hợp đồng, compile, export OpenAPI | Đạt |
| Clone dữ liệu thật | 1.132 hàng: 512 event và 620 occurrence, 12 trang; không trùng hoặc mất UUID |
| Fingerprint | 14 bảng clone giữ nguyên trước/sau API chỉ đọc; 15 container nguồn không đổi |
| EXPLAIN feed trên clone | 4,051 ms ở lượt đo; không phải benchmark tải |

Clone receipt: `backend/.runtime/individual-alerts-ia4/474e782eb98d4364a392fae7f1973202/result.json`.
Coverage toàn backend lưu ở `backend/.runtime/individual-alerts-ia4-coverage.json`; không tuyên bố toàn bộ source đạt 100%. Các module mới của IA4 đã được phủ các đường đi chính, bộ hồi quy còn giữ các nhánh cũ chưa phủ.
Schema kiểm PowerShell cuối: `individual_alerts_ia4_d9858086fe124c5aa53f98a4df5598aa`.

## 3. Lệnh kiểm tra

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector\reuse_project'
powershell.exe -NoProfile -File '.\tools\validate_individual_alerts_ia4.ps1'
# Toàn backend, schema test mới riêng:
& '.\tools\validate_individual_alerts_ia4.ps1' -Full
node '.\tools\validate_contracts.mjs'
```

## 4. Giới hạn

Không dùng test API để khẳng định độ chính xác detection/tracking video. REST có thể phục hồi sau thiếu publish nhưng PostgreSQL và Redis chưa có transaction chung. Hết lease gửi ngoài chưa xác minh được giữ uncertain để tránh tự gửi trùng; chưa có thao tác gửi lại thủ công. Thời điểm chốt IA4 chưa thay dịch vụ 60381/18082; xem biên bản triển khai tiếp theo để biết trạng thái thực tế.
