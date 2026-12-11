# Công cụ kiểm tra & hiệu chỉnh (`tools/`)

- `validate_contracts.mjs`: Kiểm tra hợp đồng JSON Schema, tệp cấu hình YAML trong `config/`, fixture ví dụ trong `docs/contracts/examples/` và xác nhận `.env.example` không chứa giá trị bí mật thật.
  ```powershell
  node tools/validate_contracts.mjs
  ```
- `calibration/`: Tiện ích hỗ trợ vẽ và hiệu chỉnh tọa độ vùng giám sát ROI (`zone_drawer.py`, `zone_drawing_page.py`). Xem thêm tại [tools/calibration/README.md](calibration/README.md).
