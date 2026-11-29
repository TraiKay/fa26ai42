import { readFile, mkdir } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { resolve, join } from "node:path";
import { parseArgs } from "node:util";
import { chromium } from "../frontend/node_modules/playwright/index.mjs";
import { expect } from "../frontend/node_modules/@playwright/test/index.mjs";

const root = new URL("../", import.meta.url);
const { values } = parseArgs({ options: {
  "env-file": { type: "string", default: fileURLToPath(new URL("infra/.runtime/task75.env", root)) },
  "output-dir": { type: "string", default: fileURLToPath(new URL("infra/.runtime/task75-browser", root)) },
} });
const environment = Object.fromEntries((await readFile(resolve(values["env-file"]), "utf8"))
  .split(/\r?\n/).filter((line) => line && !line.startsWith("#") && line.includes("="))
  .map((line) => [line.slice(0, line.indexOf("=")), line.slice(line.indexOf("=") + 1)]));
if (!/^\d+$/.test(environment.WEB_PORT) || Number(environment.WEB_PORT) < 1024
  || Number(environment.WEB_PORT) > 65535) throw new Error("Invalid local web port");
const base = `http://127.0.0.1:${environment.WEB_PORT}`;
const output = resolve(values["output-dir"]);
await mkdir(output, { recursive: true });
const browser = await chromium.launch({ channel: "chrome", headless: true });
try {
  const page = await browser.newPage({ viewport: { width: 1365, height: 900 } });
  const errors = [];
  page.on("pageerror", () => errors.push("browser exception"));
  await page.goto(`${base}/login`);
  await page.getByLabel("Tên đăng nhập", { exact: true }).fill(environment.BOOTSTRAP_ADMIN_USERNAME);
  await page.getByLabel("Mật khẩu", { exact: true }).fill(environment.BOOTSTRAP_ADMIN_PASSWORD);
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Tổng quan", exact: true })).toBeVisible();
  await page.goto(`${base}/events`);
  await page.getByRole("list", { name: "Danh sách sự kiện", exact: true }).getByRole("button").first().click();
  const detail = page.getByRole("region", { name: "Chi tiết sự kiện", exact: true });
  await expect(detail).toBeVisible();
  await expect(detail.locator("img")).toBeVisible();
  await expect.poll(() => detail.locator("img").evaluate((image) => image.naturalWidth)).toBeGreaterThan(0);
  await page.screenshot({ path: join(output, "events.png"), fullPage: true });
  await page.goto(`${base}/admin/alerts`);
  await expect(page.getByRole("heading", { name: "Quản lý kênh cảnh báo", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Lịch sử Docker smoke dashboard", exact: true }).click();
  await expect(page.getByRole("region", { name: "Lịch sử gửi cảnh báo", exact: true })).toBeVisible();
  await expect(page.getByText(/^Đã gửi ·/).first()).toBeVisible();
  await page.screenshot({ path: join(output, "alerts.png"), fullPage: true });
  expect(errors).toEqual([]);
  console.log("PASS browser login, deep routes, real event snapshot and dashboard delivery history");
  console.log(`Screenshots: ${output}`);
} finally {
  await browser.close();
}
