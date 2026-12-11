"""Offline/setup HTML view rendered inside WebView2 when the server is unreachable."""

from __future__ import annotations

import html
import json


def build_connection_page_html(server_url: str, error_message: str = "") -> str:
    """Render an accessible Vietnamese/English setup screen matching FA26AI42 theme."""
    escaped_url = html.escape(server_url, quote=True)
    escaped_error = html.escape(error_message)
    banner = (
        f'<div class="alert" role="alert">{escaped_error}</div>'
        if error_message
        else '<div class="hint" role="status">Nhập địa chỉ máy chủ nội bộ FA26AI42 để kết nối phần mềm.</div>'
    )
    js_default_url = json.dumps(server_url)
    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>FA26AI42 Desktop · Kết nối máy chủ</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      min-height: 100vh;
      display: grid;
      place-items: center;
      padding: 20px;
      background: #0f172a;
      color: #f8fafc;
      font-family: "Segoe UI", system-ui, sans-serif;
    }}
    .card {{
      width: min(500px, 100%);
      padding: 24px;
      border-radius: 12px;
      background: #18202d;
      border: 1px solid #334155;
      box-shadow: 0 20px 50px rgba(0, 0, 0, 0.45);
      display: grid;
      gap: 16px;
    }}
    .eyebrow {{
      margin: 0;
      font-size: 12px;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      color: #93c5fd;
      font-weight: 600;
    }}
    h1 {{
      margin: 4px 0 0;
      font-size: 20px;
      font-weight: 700;
    }}
    .alert {{
      padding: 10px 12px;
      border-radius: 8px;
      background: rgba(185, 28, 28, 0.22);
      border: 1px solid #ef4444;
      color: #fecaca;
      font-size: 14px;
      line-height: 1.45;
      overflow-wrap: anywhere;
    }}
    .hint {{
      padding: 10px 12px;
      border-radius: 8px;
      background: rgba(37, 99, 235, 0.16);
      border: 1px solid #3b82f6;
      color: #dbeafe;
      font-size: 14px;
      line-height: 1.45;
    }}
    label {{
      display: grid;
      gap: 6px;
      font-size: 14px;
      font-weight: 600;
    }}
    input {{
      width: 100%;
      padding: 10px 12px;
      border-radius: 8px;
      border: 1px solid #475569;
      background: #0b111b;
      color: #f8fafc;
      font-size: 14px;
    }}
    input:focus {{
      outline: 2px solid #60a5fa;
      outline-offset: 1px;
    }}
    .actions {{
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      justify-content: flex-end;
    }}
    button {{
      min-height: 38px;
      padding: 8px 14px;
      border-radius: 8px;
      border: 1px solid #475569;
      background: #1e293b;
      color: #f8fafc;
      font-size: 14px;
      font-weight: 600;
      cursor: pointer;
    }}
    button.primary {{
      background: #2b7bd8;
      border-color: #60a5fa;
    }}
    button:disabled {{
      opacity: 0.6;
      cursor: wait;
    }}
    #status {{
      margin: 0;
      font-size: 13px;
      color: #cbd5e1;
      min-height: 18px;
    }}
  </style>
</head>
<body>
  <main class="card">
    <div>
      <p class="eyebrow">FA26AI42 · Desktop Client</p>
      <h1>Kết nối máy chủ giám sát</h1>
    </div>
    {banner}
    <form id="connect-form">
      <label>
        Địa chỉ máy chủ (Server URL)
        <input id="server-url" name="server_url" type="url" value="{escaped_url}" required placeholder="http://127.0.0.1:18082" />
      </label>
      <p id="status" role="status" aria-live="polite"></p>
      <div class="actions">
        <button type="button" id="retry-btn">Thử kết nối lại</button>
        <button type="submit" id="save-btn" class="primary">Lưu &amp; Kết nối</button>
      </div>
    </form>
  </main>
  <script>
    const form = document.getElementById("connect-form");
    const input = document.getElementById("server-url");
    const statusEl = document.getElementById("status");
    const retryBtn = document.getElementById("retry-btn");
    const saveBtn = document.getElementById("save-btn");

    function setBusy(busy, text) {{
      saveBtn.disabled = busy;
      retryBtn.disabled = busy;
      statusEl.textContent = text || "";
    }}

    async function submitServer(urlValue) {{
      if (!window.pywebview || !window.pywebview.api) {{
        setBusy(false, "Đang khởi tạo cầu nối WebView2...");
        return;
      }}
      setBusy(true, "Đang kiểm tra kết nối tới máy chủ...");
      try {{
        const res = await window.pywebview.api.connect_server(urlValue);
        if (!res || !res.ok) {{
          setBusy(false, (res && res.message) || "Không thể kết nối máy chủ.");
          return;
        }}
        setBusy(false, "Kết nối thành công, đang mở giao diện giám sát...");
      }} catch (err) {{
        setBusy(false, String(err));
      }}
    }}

    form.addEventListener("submit", (event) => {{
      event.preventDefault();
      void submitServer(input.value);
    }});

    retryBtn.addEventListener("click", () => {{
      void submitServer(input.value || {js_default_url});
    }});
  </script>
</body>
</html>
"""

