import {expect, test} from "@playwright/test";
import {readFile} from "node:fs/promises";
import {randomUUID} from "node:crypto";

const password = `e2e-${process.env.E2E_RUN_ID}`;
let headers;

async function login(page) {
  await page.goto("/login");
  await page.getByLabel("Tên đăng nhập").fill("e2e-admin");
  await page.getByLabel("Mật khẩu").fill(password);
  await page.getByRole("button", {name: "Đăng nhập", exact: true}).click();
  await expect(page.getByRole("heading", {name: "Giám sát trực tiếp"})).toBeVisible();
}

test.beforeAll(async ({request}) => {
  const response = await request.post("/api/v1/auth/token", {data: {username: "e2e-admin", password}});
  expect(response.ok()).toBe(true);
  headers = {Authorization: `Bearer ${(await response.json()).access_token}`};
});

test("independent security IDs, lifecycle replay, handling, clip and deletion", async ({page, request}) => {
  const errors = []; page.on("pageerror", error => errors.push(error.message));
  const template = JSON.parse(await readFile("../docs/contracts/examples/event-start-v1.json", "utf8"));
  const session = randomUUID(), started = new Date(Date.now() - 20000).toISOString();
  const payloads = [1,2].map(track => ({...structuredClone(template), event_id: randomUUID(),
    canonical_track_id: `${session}:${track}`,
    dedup_key: `${template.camera_id}:${template.roi_id}:intrusion:${session}:${track}`,
    timestamps: {...template.timestamps, started_at: started, last_observed_at: started},
  }));
  for (const payload of payloads) {
    const response = await request.post(`${process.env.E2E_BROWSER_API_URL}/_e2e/policy-event`, {headers: {"X-E2E-Run": process.env.E2E_RUN_ID}, data: payload});
    expect(response.status()).toBe(200);
    expect((await request.post(`${process.env.E2E_BROWSER_API_URL}/_e2e/policy-event`, {headers: {"X-E2E-Run": process.env.E2E_RUN_ID}, data: payload})).status()).toBe(200);
  }
  await login(page);
  await page.goto("/events");
  await expect(page.getByRole("navigation", {name: /Loại lịch sử|History tabs/})).toHaveCount(0);
  await expect(page.getByText("J/K · Enter · A/F")).toHaveCount(0);
  const rows = page.locator('[data-alert-key^="security_event:"]');
  await expect(rows).toHaveCount(3);
  await expect(page.locator(".alert-multiplier")).toHaveCount(0);
  const row = page.locator(`[data-alert-key="security_event:${payloads[0].event_id}"]`);
  await row.locator(".alert-row-open").click();
  const detail = page.getByRole("region", {name: "Chi tiết cảnh báo"});
  await expect(detail.getByText("Người · ID 1", {exact: true})).toBeVisible();
  await detail.getByRole("button", {name: "Đã xử lý", exact: true}).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByText("Chỉ thay đổi trạng thái của cảnh báo đang chọn.")).toBeVisible();
  await dialog.getByRole("button", {name: "Xác nhận", exact: true}).click();
  await expect(dialog).toHaveCount(0);
  await expect.poll(async () => (await (await request.get(`/api/v1/events/${payloads[0].event_id}`, {headers})).json()).handling_status).toBe("resolved");
  expect((await (await request.get(`/api/v1/events/${payloads[1].event_id}`, {headers})).json()).handling_status).toBe("new");
  await page.getByRole("button", {name: /^Đã xử lý \d/}).click();
  await page.locator(`[data-alert-key="security_event:${payloads[0].event_id}"] .alert-row-open`).click();
  await detail.getByRole("button", {name: "Xóa cảnh báo", exact: true}).click();
  await page.getByRole("dialog").getByRole("button", {name: "Xác nhận xóa", exact: true}).click();
  await expect(page.locator(`[data-alert-key="security_event:${payloads[0].event_id}"]`)).toHaveCount(0);
  expect((await (await request.get(`/api/v1/events/${payloads[0].event_id}`, {headers})).json()).hidden).toBe(true);
  await page.getByRole("button", {name: /^Chưa xử lý \d/}).click();
  const media = (await (await request.get("/api/v1/alerts?source=security_event&chip=all", {headers})).json()).items.find(item => item.has_clip);
  await page.goto(`/events?event=${media.subject_id}`);
  await expect(detail.getByRole("img", {name: "Ảnh toàn khung tại thời điểm sự kiện"})).toBeVisible();
  await detail.getByRole("tab", {name: "Clip bằng chứng", exact: true}).click();
  const video = detail.locator("video");
  await expect(video).toBeVisible();
  await expect.poll(() => video.evaluate(element => element.readyState)).toBeGreaterThanOrEqual(1);
  await video.evaluate(async element => {element.muted = true; await element.play();});
  await expect.poll(() => video.evaluate(element => element.currentTime)).toBeGreaterThan(0);
  expect(errors).toEqual([]);
  await page.screenshot({path: `.runtime/e2e/${process.env.E2E_RUN_ID}/individual-security.png`, fullPage: true});
});

test("behavior deep link and stable contiguous Full/1/4/8 camera layout", async ({page, request}) => {
  const errors = []; page.on("pageerror", error => errors.push(error.message));
  await login(page);
  for (const label of ["Full · Tất cả camera", "1 camera", "4 camera", "8 camera"]) {
    await page.getByRole("button", {name: label, exact: true}).click();
    const wall = page.locator(".camera-wall");
    await expect(wall).toBeVisible();
    expect(await wall.evaluate(element => getComputedStyle(element).gap)).toBe("0px");
  }
  const behaviors = await (await request.get("/api/v1/alerts?source=behavior_occurrence&chip=all", {headers})).json();
  expect(behaviors.items.length).toBeGreaterThan(0);
  const item = behaviors.items[0];
  await page.goto(`/events?view=behaviors&occurrence=${item.subject_id}`);
  await expect(page.getByRole("navigation", {name: /Loại lịch sử|History tabs/})).toHaveCount(0);
  await expect(page.getByText("J/K · Enter · A/F")).toHaveCount(0);
  const detail = page.getByRole("region", {name: "Chi tiết cảnh báo"});
  await expect(detail.getByRole("heading", {name: "Hiện diện lâu", exact: true})).toBeVisible();
  await expect(detail.getByText("Người · ID 8", {exact: true})).toBeVisible();
  await detail.getByRole("button", {name: "Báo nhầm", exact: true}).click();
  await page.getByRole("dialog").getByRole("button", {name: "Xác nhận", exact: true}).click();
  await expect.poll(async () => (await (await request.get(`/api/v1/behavior-occurrences/${item.subject_id}`, {headers})).json()).handling_status).toBe("false_alarm");
  await page.getByRole("button", {name: "English", exact: true}).click();
  await expect(page.getByRole("region", {name: "Alert detail"})).toBeVisible();
  await page.setViewportSize({width: 375, height: 812});
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  expect(errors).toEqual([]);
  await page.screenshot({path: `.runtime/e2e/${process.env.E2E_RUN_ID}/individual-behavior-mobile.png`, fullPage: true});
});
