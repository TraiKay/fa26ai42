# Giai đoạn 2 — MLOps và DevOps

Ngày đối chiếu 29/11/2026. Đây là kết quả đọc source và kiểm tra trạng thái container, kèm kế hoạch triển khai. Chưa phải biên bản nghiệm thu CI/CD hoặc monitoring.

**Cập nhật sau khi nhận URL:** chủ dự án đã cung cấp https://github.com/TraiKay/fa26ai42.git. M2.1–M2.3 đã khởi tạo Git trong reuse_project, nối origin, tăng quy tắc loại file, rà danh sách và kiểm tra hợp đồng. Chưa stage/commit/push hoặc dựng sạch; [tiến độ M2](../docs-ai/viec/task-mlops-m2-source-preparation-20261129.md). Các kết luận chưa có Git/repository phía dưới là mốc đối chiếu M1 trước lần cập nhật này.

## 1. Phạm vi và lựa chọn đã nhận

- Chủ dự án hiện chạy local, chưa có repository GitHub/GitLab.
- Đã duyệt dùng máy Docker/GPU hiện tại làm đích CD để trình diễn.
- Đã duyệt hướng bổ sung Prometheus, Grafana, exporter CPU/RAM/GPU và công cụ lint Python/TypeScript. Chưa cài công cụ hoặc chốt phiên bản/cấu trúc cấu hình mới trong bước này.
- GitHub Actions và GHCR là hướng đề xuất, chưa có repository/registry/runner đã kết nối để thực thi.
- Không thay đổi DB, hợp đồng Event, cấu hình nghiệp vụ hoặc triển khai các tính năng đang làm dở.
- Vector Database cho RAG, lịch sử chat và chi phí token không áp dụng cho sản phẩm CV hiện tại. PostgreSQL lưu người dùng, camera, ROI, sự kiện, cấu hình và các bản ghi nghiệp vụ.

## 2. Kết quả theo checklist

| Hạng mục | Bằng chứng hiện có | Phần phải hoàn thiện |
|---|---|---|
| 2.1 CI/CD | Dockerfile, khóa dependency, các script validation và biên bản test/triển khai local. Git đã cài trên host. | Thư mục gốc và reuse_project chưa có Git metadata; chưa tìm thấy workflow GitHub/GitLab. Cần repository, lint/style, workflow CI, build/push registry, CD, lịch sử run và digest image gắn commit. |
| 2.2 Microservices | compose.yaml tách frontend/Nginx, backend FastAPI, ai-worker, PostgreSQL, Redis, event-consumer, config-exporter, alert-worker; migrate chạy một lần. Có healthcheck, volume và image nền ghim digest. | Đóng gói release hiện hành vào image; loại phụ thuộc triển khai vào snapshot .runtime/image chỉ tồn tại local; nghiệm thu sạch trên môi trường riêng, đủ model/video/secrets/GPU. |
| 2.3 Monitoring/logging | Healthcheck API/DB/Redis, heartbeat worker, log Nginx và số liệu FPS trong runtime AI. | Chưa tìm thấy Prometheus/Grafana, endpoint metrics hoặc dashboard CPU/RAM/GPU/API latency. Cần đo thật, lưu dashboard, kiểm tra tín hiệu lỗi và giới hạn log/dung lượng. |

Kiểm tra Docker trong bước này xác nhận tám container chạy dài của project fa26ai42-wall-preview và các container của bản thử 60381 báo healthy. Không có container Prometheus/Grafana trong danh sách đang chạy. Hai ai-worker thuộc project test cũ task75/task76 đang restarting; không sửa hoặc dừng trong lần đối chiếu này. Healthy không chứng minh độ chính xác AI hoặc khả năng phục hồi khi mất dịch vụ.

## 3. Sơ đồ giao tiếp hiện có

```mermaid
flowchart LR
    Browser[React trong trình duyệt] -->|HTTP API và SSE| Nginx
    Nginx -->|HTTP /api| API[FastAPI]
    API -->|SQL qua psycopg| PG[(PostgreSQL)]
    API -->|Redis protocol| Redis[(Redis)]
    Exporter[Config exporter] --> PG
    Exporter -->|Cấu hình runtime| Redis
    AI[AI worker] -->|Đọc cấu hình, ghi Live và stream sự kiện| Redis
    Redis --> Consumer[Event consumer]
    Consumer --> PG
    AI --> Media[(Volume media)]
    Media --> API
    Alert[Alert worker] --> PG
```

AI hiện là worker xử lý video, không có bằng chứng endpoint inference gRPC/REST riêng trong Compose. Live dùng ảnh JPEG và metadata; luồng thông báo dùng SSE. Không gọi hệ thống hiện tại là WebSocket nếu chưa bổ sung giao thức đó.

Consumer chỉ ACK sau khi xử lý ingest và công bố cập nhật thành công. Nhánh lỗi giữ message pending. Hàm consume_once hiện đọc message mới với `>`; giữ pending chưa đủ chứng minh tự reclaim/retry toàn bộ message cũ. Bài nghiệm thu gián đoạn phải kiểm tra riêng backlog, replay, idempotency và phục hồi; chưa tuyên bố không mất sự kiện.

## 4. Từ local đến CI/CD thật

Đề xuất tạo repository private tên fa26ai42, lấy reuse_project làm gốc source được phát hành. Trước lần push đầu phải kiểm tra danh sách file để loại bí mật, video riêng, weights, backup và artifact runtime. Chưa tạo repository hoặc push trong bước này.

Luồng đề xuất sau khi có repository

```mermaid
flowchart LR
    Commit[Commit hoặc PR] --> CI[Style, lint, typecheck, unit và integration test]
    CI --> Gate{Main và CI đạt?}
    Gate -->|Có| Build[Build image và push GHCR theo commit/digest]
    Build --> Runner[Runner trên máy Docker/GPU]
    Runner --> Stage[Compose trình diễn riêng, volume riêng]
    Stage --> Smoke[Health, login, video, sự kiện, metrics]
    Smoke --> Evidence[Run history và biên bản]
```

- Unit test thuần và API/data-contract có thể chạy tách khỏi model/video riêng. Integration PostgreSQL/Redis dùng dịch vụ test riêng. GPU/model smoke phải chỉ rõ job, nguồn weights và điều kiện chạy.
- Job deploy chỉ nhận commit tin cậy sau CI; không chạy mã PR không tin cậy trên runner có quyền Docker của máy cá nhân.
- Runner Windows cần truy cập Docker Desktop Linux engine trong đúng ngữ cảnh tài khoản. Cài runner thành service chưa chứng minh có quyền truy cập Docker/GPU; phải thử thực tế.
- Không dựng release bằng cách ghi đè source trong thư mục đang vận hành. Pull image đã build, ghim digest, tạo project trình diễn riêng trước khi bàn cutover 18082.
- Máy local phải bật, có mạng và Docker/GPU hoạt động để job deploy chạy. Đây là đích trình diễn local; chưa có bằng chứng vận hành production liên tục.

Máy mới vẫn phải chuẩn bị Docker hỗ trợ NVIDIA, model chủ dự án, video và secret. Source không được phụ thuộc ổ D hoặc thư mục người dùng cụ thể. Không tuyên bố clone rồi compose up đạt khi chưa nghiệm thu nguồn sạch.

## 5. Sáu task lớn và điều kiện hoàn tất

Mỗi task có các task nhỏ, ghi bằng chứng và dừng báo cáo cuối bước theo quy trình dự án.

| Task | Việc và task nhỏ | Phụ thuộc | Xong khi kiểm tra được |
|---|---|---|---|
| M1 Đối chiếu và chốt phạm vi | Đọc hướng dẫn; rà Compose/Dockerfile/test/monitoring; ghi thiếu hụt và lựa chọn của chủ dự án. | Yêu cầu | [x] Có ma trận hiện trạng và sáu task; biết repository chưa có, đích deploy local đã duyệt. |
| M2 Chuẩn bị source phát hành và dựng sạch | Chốt revision sau phần cảnh báo đang làm; rà file/secret; đề xuất cấu hình triển khai; build đủ source; kiểm model/hash/video; dùng project/volume riêng. | M1, cấu hình mới được duyệt trước khi áp dụng | [ ] Release chạy trên môi trường sạch, không bind app/bundle từ .runtime hoặc dùng đường dẫn cá nhân; login/video/event/health đạt, dữ liệu đang chạy giữ nguyên. |
| M3 CI kiểm tra tự động | Chọn và ghim lint/style; sửa từng nhóm; gom lệnh test; thêm workflow CI và service PostgreSQL/Redis test. | M2; repository để chạy từ xa | [ ] Commit/PR sinh run thật; style/lint/typecheck/unit/data/API/integration và build đạt, artifact test gắn đúng commit; job skip được giải thích. |
| M4 Registry và CD | Kết nối GHCR; build/tag/digest image; đăng ký runner; deploy Compose trình diễn riêng; health/smoke và diễn tập quay về image trước. | M3, repository và quyền account, cấu hình runner/deploy được duyệt | [ ] Main sinh image và run deploy tự động trên local GPU; có run URL, image digest, release receipt và bằng chứng rollback tương thích DB. |
| M5 Monitoring và logging | Chốt phiên bản/exporter phù hợp Docker Desktop/WSL; trình config metrics; đo API duration/count/error, CPU/RAM/GPU/VRAM, AI FPS và độ mới heartbeat; provision dashboard; giới hạn log. | M2; có thể chuẩn bị trong lúc chờ repository; config được duyệt | [ ] Dashboard có dữ liệu thật của đúng project; API latency có đơn vị và khoảng đo; SSE có phép đo phù hợp, không tính một kết nối dài như request thông thường; GPU lỗi/không hỗ trợ được ghi rõ. |
| M6 Nghiệm thu và tập phản biện | Chạy toàn luồng commit→CI→registry→deploy; dựng lại từ source sạch; gây lỗi có kiểm soát trên project thử; lưu báo cáo và diễn giải giới hạn. | M4, M5 | [ ] Có run history thật, dashboard, release manifest, lệnh dựng lại, bằng chứng phục hồi và bảng trả lời hội đồng. |

M2 đã bắt đầu phần Git/source, M2.4–M2.5 còn mở; M3–M6 chưa bắt đầu. Chưa chọn phiên bản mới hoặc thay cấu trúc cấu hình. Mọi dependency/image mới phải cập nhật requirement.txt, lockfile phù hợp và docs/versions.md sau khi kiểm chứng.

## 6. Bộ bằng chứng để trình hội đồng

1. URL repository, commit và lịch sử Actions thật; mở từng job CI/build/push/deploy.
2. Image digest và release receipt đối chiếu với commit; không dùng ảnh chụp thay lịch sử tự động.
3. Compose và hướng dẫn môi trường sạch; model SHA, điều kiện GPU và secret cấp ngoài Git.
4. Dashboard vận hành thật với thời gian, đơn vị, project/camera và trạng thái nguồn metrics.
5. Thử gián đoạn PostgreSQL/Redis/AI trên project riêng; thời điểm lỗi, hàng đợi, phát lại, khôi phục và giới hạn mất dữ liệu.
6. Backup/restore và rollback đã diễn tập. Không tự downgrade DB khi đổi image; phải xét tương thích schema.

## 7. Kiểm tra bước đối chiếu

Chạy từ reuse_project, chỉ đọc

```powershell
Get-Content '.\docs\mlops-devops-stage2-20261129.md'
Get-Content '.\compose.yaml'
Get-Content '.\infra\alerts-release.yaml'
docker compose version
docker ps --format '{{.Names}} | {{.Status}} | {{.Ports}}'
```

Không chạy migration, reset DB hoặc smoke tạo dữ liệu trên project thật để xác minh tài liệu này. Không chạy lại build/test trong bước chỉ lập hồ sơ này.

## 8. Nguồn kiểm tra

- [Compose](../compose.yaml), [hướng dẫn vận hành](../infra/README.md), [overlay release](../infra/alerts-release.yaml).
- [Backend dependencies](../backend/pyproject.toml), [AI dependencies](../ai-worker/pyproject.toml), [frontend scripts](../frontend/package.json).
- [Consumer](../backend/src/fa26ai42_backend/redis_events.py), [healthcheck](../infra/check_health.py), [runtime AI](../ai-worker/app/runtime.py), [Nginx](../infra/nginx.conf).
- [Quy tắc dự án](../AGENTS.md), [đối chiếu trước](../docs-ai/viec/task-audit-mlops-devops-20261129.md).
- GitHub hướng dẫn [tạo repository](https://docs.github.com/en/repositories/creating-and-managing-repositories/creating-a-new-repository), [thêm self-hosted runner](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/add-runners), [publish Docker image](https://docs.github.com/en/actions/tutorials/publish-packages/publish-docker-images). Các hướng dẫn đã tra cứu, chưa phải bằng chứng workflow của dự án chạy thành công.
