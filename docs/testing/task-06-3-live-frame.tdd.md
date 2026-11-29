# Bằng chứng TDD Task 6.3 - AI worker live-frame publisher

## Nguồn kế hoạch

- `docs-ai/viec/task-06-react-dashboard-roi.md`, mục 6.3.
- Contract giữ nguyên: `docs/contracts/live-frame-schema-v1.json` version `1.0.0`.

## User journeys

- Là bảo vệ, tôi muốn dashboard nhận ảnh JPEG mới nhất cùng metadata track để xem camera gần thời gian thực mà Redis không phải truyền binary.
- Là hệ thống vận hành, tôi muốn giới hạn FPS publish và sequence tăng đơn điệu để tránh tải Redis/filesystem quá mức hoặc dashboard nhận frame lùi.
- Là backend, tôi muốn image path tương đối và tọa độ nằm trong source dimensions để phục vụ file và scale overlay an toàn.

## RED → GREEN

### RED 1 - Publisher chưa tồn tại

Lệnh:

```powershell
Set-Location '.\reuse_project\ai-worker'
& '.\.venv\Scripts\python.exe' -m pytest --basetemp '.\.runtime\pytest-task06-3-red' -q tests/unit/test_live_frame_publisher.py tests/integration/test_live_frame_pipeline_integration.py
```

Kết quả: collection chạy và lỗi đúng dự kiến với `ModuleNotFoundError: No module named 'app.live'` ở hai test file.

### GREEN 1 - JPEG, JSON, rate-limit và lỗi public

Cùng test target sau implementation: `5 passed`.

### RED 2 - Sequence và Redis rejection

Test bổ sung chứng minh implementation ban đầu chưa từ chối sequence lùi và Redis `SET` trả `False`:

```text
2 failed, 1 passed, 8 deselected
```

Sau fix tối thiểu, cùng target đạt:

```text
3 passed, 8 deselected
```

## Test specification

| # | Điều được bảo đảm | Test | Loại | Kết quả |
|---|---|---|---|---|
| 1 | FPS publish dùng monotonic clock; frame bị rate-limit không ghi Redis | `test_publish_rate_limit_uses_monotonic_clock_and_preserves_latest_sequence` | Unit | PASS |
| 2 | Sequence publish thành công phải tăng đơn điệu trong camera session | `test_publish_rejects_non_monotonic_sequence_after_success` | Unit | PASS |
| 3 | Frame/timestamp/object/bbox không hợp lệ bị từ chối | `test_publish_rejects_*` | Unit | PASS |
| 4 | Lỗi JPEG/filesystem/Redis được wrap và không lộ chi tiết nội bộ | `test_publish_wraps_*` | Unit | PASS |
| 5 | JPEG có đúng source dimensions, metadata clip tọa độ và `person_moto` chỉ là semantic class | `test_pipeline_result_writes_jpeg_and_contract_metadata_without_redis_binary` | Integration | PASS |
| 6 | Redis thật chỉ chứa JSON; fixture sinh ra đạt live-frame JSON Schema | `tools/validate_task_06_3.ps1` | Smoke/contract | PASS |

## Coverage và regression

Lệnh cuối:

```powershell
Set-Location 'D:\thinh\backup_code_bussiness\traffic-violation-detector'
$env:TEST_REDIS_URL = 'redis://127.0.0.1:56379/0'
& '.\reuse_project\tools\validate_task_06_3.ps1'
```

Kết quả:

- AI worker regression: `76 passed`.
- Target Task 6.3: `12 passed`.
- `app.live`: `106/106` statements và `28/28` branches, coverage `100.00%`.
- Redis smoke: JSON và JPEG đều được tạo; key test được cleanup sau khi đọc lại.
- Contract validator: fixture live-frame sinh từ publisher đạt schema/semantic checks.

Toàn package AI worker hiện đạt 81% vì các module cũ ngoài Task 6.3 còn nhánh chưa phủ; ngưỡng kế hoạch Task 6 là tối thiểu 80%. Không có test skip. Chưa kiểm thử tải nhiều camera hoặc crash consistency giữa filesystem và Redis; đây không phải phạm vi một-camera của Task 6.3.
