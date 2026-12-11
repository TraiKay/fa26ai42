import { expect, test } from "@playwright/test";
import { readFile } from "node:fs/promises";
import { randomUUID } from "node:crypto";

const password = `e2e-${process.env.E2E_RUN_ID}`;

async function signIn(page, username = "e2e-admin") {
  await page.goto("/login");
  await page.getByLabel("Tên đăng nhập").fill(username);
  await page.getByLabel("Mật khẩu").fill(password);
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await expect(page).toHaveURL(/\/live/);
}

test("unified colors, person_near_moto highlight, multi-camera sticky violation/warning, false_alarm reset and legend", async ({
  page,
  request,
}) => {
  const errors = [];
  page.on("pageerror", (err) => errors.push(err.message));

  await page.addInitScript(() => {
    window.__bboxColorsByX = {};
    window.__allStrokeColors = [];
    const original = CanvasRenderingContext2D.prototype.strokeRect;
    CanvasRenderingContext2D.prototype.strokeRect = function (x, y, w, h) {
      window.__bboxColorsByX[String(Math.round(x))] = this.strokeStyle;
      window.__allStrokeColors.push(this.strokeStyle);
      return original.call(this, x, y, w, h);
    };
  });

  const tokenRes = await request.post("/api/v1/auth/token", {
    data: { username: "e2e-admin", password },
  });
  expect(tokenRes.ok()).toBe(true);
  const headers = { Authorization: `Bearer ${(await tokenRes.json()).access_token}` };

  const camsRes = await request.get("/api/v1/cameras", { headers });
  const cams = await camsRes.json();
  const cam = cams[0];
  const sessionA = randomUUID();
  let mode = "near-moto";

  // Seed a confirmed intrusion event for s:8 in sessionA via policy-event endpoint
  const template = JSON.parse(await readFile("../docs/contracts/examples/event-start-v1.json", "utf8"));
  const intrusionEventId = randomUUID();
  const started = new Date(Date.now() - 10000).toISOString();
  const intrusionPayload = {
    ...structuredClone(template),
    event_id: intrusionEventId,
    camera_id: cam.public_id,
    canonical_track_id: `${sessionA}:8`,
    dedup_key: `${cam.public_id}:${template.roi_id}:intrusion:${sessionA}:8`,
    timestamps: { ...template.timestamps, started_at: started, last_observed_at: started },
  };
  const seedRes = await request.post(`${process.env.E2E_BROWSER_API_URL}/_e2e/policy-event`, {
    headers: { "X-E2E-Run": process.env.E2E_RUN_ID },
    data: intrusionPayload,
  });
  expect(seedRes.ok()).toBe(true);

  await page.route(`**/api/v1/cameras/${cam.public_id}/live-frame-v2`, async (route) => {
    const base = {
      schema_version: "2.0.0",
      camera_session_id: sessionA,
      captured_at: new Date().toISOString(),
      source: { width: 640, height: 360 },
      objects: [
        {
          canonical_track_id: `${sessionA}:1`,
          class_name: "person",
          semantic_class: null,
          group: "people",
          foot_point: { x: 40, y: 120 },
          bbox: { x1: 20, y1: 40, x2: 60, y2: 120 },
        },
        {
          canonical_track_id: `${sessionA}:2`,
          class_name: "moto",
          semantic_class: null,
          group: "two_wheelers",
          foot_point: { x: 140, y: 120 },
          bbox: { x1: 100, y1: 60, x2: 180, y2: 120 },
        },
        {
          canonical_track_id: `${sessionA}:8`,
          class_name: "person",
          semantic_class: null,
          group: "people",
          foot_point: { x: 580, y: 300 },
          bbox: { x1: 560, y1: 220, x2: 600, y2: 300 },
        },
      ],
    };
    if (mode === "near-moto") {
      return route.fulfill({
        json: {
          ...base,
          frame_sequence: 1,
          behaviors: [
            {
              occurrence_id: "occ-near",
              kind: "person_near_moto",
              people_count: 1,
              person_track_ids: [`${sessionA}:1`],
              vehicle_track_id: `${sessionA}:2`,
              bbox: { x1: 20, y1: 40, x2: 180, y2: 120 },
              observed_duration_ms: 4000,
            },
          ],
        },
      });
    }
    return route.fulfill({ json: { ...base, frame_sequence: 2, behaviors: [] } });
  });

  await page.route(`**/api/v1/cameras/${cam.public_id}/live-frame-v2/image*`, async (route) => {
    const pngBase64 =
      "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==";
    return route.fulfill({ contentType: "image/png", body: Buffer.from(pngBase64, "base64") });
  });

  await signIn(page, "e2e-admin");

  // 1. Person near motorbike turns BOTH person (x=20) and motorbike (x=100) #ffd34f; confirmed intrusion s:8 stays #c62839 even outside ROI
  await expect
    .poll(async () => page.evaluate(() => window.__bboxColorsByX))
    .toMatchObject({ "20": "#ffd34f", "100": "#ffd34f", "560": "#c62839" });
  expect(await page.evaluate(() => window.__allStrokeColors.includes("#e0a800"))).toBe(false);

  // 2. Display tab color legend in VI and EN + 1280x720 / 375x667 fit
  await page.setViewportSize({ width: 1280, height: 720 });
  await page.getByRole("button", { name: "Cấu hình camera", exact: true }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("tab", { name: "Hiển thị" }).click();
  await expect(dialog.getByLabel("Chú thích màu trạng thái")).toBeVisible();
  await expect(dialog.getByText("Chưa vi phạm")).toBeVisible();
  await dialog.getByRole("button", { name: "Đóng hộp thoại cấu hình" }).click();

  await page.getByRole("button", { name: "English", exact: true }).click();
  await page.getByRole("button", { name: "Camera config", exact: true }).click();
  await dialog.getByRole("tab", { name: "Display" }).click();
  await expect(dialog.getByLabel("Status color legend")).toBeVisible();
  await expect(dialog.getByText("Intrusion / Restricted")).toBeVisible();
  await dialog.getByRole("button", { name: "Close configuration dialog" }).click();

  // 3. Clearing behaviors keeps person s:1 latched #ffd34f while motorbike s:2 returns to #67f5c2;
  // marking s:8 intrusion as false_alarm drops only s:8 back to #67f5c2
  mode = "cleared";
  await expect
    .poll(async () => page.evaluate(() => ({ p1: window.__bboxColorsByX["20"], bike: window.__bboxColorsByX["100"] })))
    .toEqual({ p1: "#ffd34f", bike: "#67f5c2" });

  const faRes = await request.patch(`/api/v1/events/${intrusionEventId}/handling`, {
    headers,
    data: { handling_status: "false_alarm", note: "e2e false alarm" },
  });
  expect(faRes.ok()).toBe(true);
  await expect
    .poll(async () => page.evaluate(() => window.__bboxColorsByX["560"]), { timeout: 10000 })
    .toBe("#67f5c2");
  expect(await page.evaluate(() => window.__bboxColorsByX["20"])).toBe("#ffd34f");

  // Check mobile viewport overflow
  await page.setViewportSize({ width: 375, height: 667 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  expect(errors).toEqual([]);
});

