import { randomUUID } from "node:crypto";
import { defineConfig } from "@playwright/test";

const runId = process.env.E2E_RUN_ID ?? randomUUID().replaceAll("-", "");
if (!/^[a-f0-9]{32}$/.test(runId)) throw new Error("E2E_RUN_ID không hợp lệ");
process.env.E2E_RUN_ID = runId;
function testPort(value, fallback) {
  const port = Number(value ?? fallback);
  if (!Number.isInteger(port) || port < 1024 || port > 65535) throw new Error("Cổng Chrome E2E không hợp lệ");
  return port;
}

const apiPort = testPort(process.env.E2E_BROWSER_API_PORT, 18000);
const uiPort = testPort(process.env.E2E_BROWSER_UI_PORT, 15173);
if (apiPort === uiPort) throw new Error("Chrome E2E cần hai cổng khác nhau");
const apiUrl = `http://127.0.0.1:${apiPort}`;
const baseURL = `http://127.0.0.1:${uiPort}`;
process.env.E2E_BROWSER_API_URL = apiUrl;
const distDir = process.env.E2E_DIST_DIR || "dist";
if (!/^[a-zA-Z0-9_./-]+$/.test(distDir) || distDir.includes("..")) throw new Error("E2E_DIST_DIR không hợp lệ");
const python = process.platform === "win32"
  ? "..\\backend\\.venv\\Scripts\\python.exe"
  : "../backend/.venv/bin/python";

export default defineConfig({
  testDir: "./e2e",
  testMatch: "**/*.pw.mjs",
  workers: 1,
  retries: 0,
  forbidOnly: true,
  reporter: "list",
  outputDir: `.runtime/e2e/${runId}`,
  use: { baseURL, channel: "chrome", screenshot: "only-on-failure" },
  webServer: [
    {
      command: `${python} ../backend/scripts/run_browser_test_api.py`,
      url: `${apiUrl}/health`,
      env: { E2E_RUN_ID: runId, E2E_API_PORT: String(apiPort) },
      stderr: "pipe"
    },
    {
      command: `npm run preview -- --host 127.0.0.1 --port ${uiPort} --strictPort --outDir ${distDir}`,
      url: baseURL,
      env: { DEV_API_PROXY_TARGET: apiUrl },
      stderr: "pipe"
    }
  ]
});
