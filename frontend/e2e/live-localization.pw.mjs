import { expect, test } from "@playwright/test";
import { countsFixture, groupFixture } from "../src/test/alertFixtures.ts";

test.use({ timezoneId: "Asia/Ho_Chi_Minh" });

test("Live switches language with nine sources, preserving camera, frame and alert filter", async ({ page }, testInfo) => {
  const cameraId = "018f479c-d3dc-7a14-9364-f11e0fc51ea1";
  const cameraName = "CAM 05 · Sân trước";
  const zoneName = "Vùng cổng";
  const capturedAt = "2026-11-27T17:00:01Z";
  const previousDay = "2026-11-27T16:59:59Z";
  const currentGroup = {
    ...groupFixture(), camera_id: cameraId, camera_name: cameraName, roi_name: zoneName, last_started_at: capturedAt
  };
  const previousGroup = {
    ...groupFixture("group-previous"), camera_id: cameraId, camera_name: cameraName, roi_name: "Vùng hôm trước",
    last_started_at: previousDay
  };
  const counts = {
    ...countsFixture(), as_of: capturedAt, today_start: "2026-11-27T17:00:00Z", today_end: "2026-11-28T17:00:00Z"
  };
  const cameras = Array.from({ length: 9 }, (_, index) => ({
    public_id: index === 4 ? cameraId : `11111111-1111-4111-8111-11111111111${index}`,
    name: index === 4 ? cameraName : `CAM 0${index + 1}`,
    enabled: true, source_type: "file", health_status: "online"
  }));
  let session = "first-session";
  let sequence = 1;
  let jpegFailed = false;
  let roisFailed = false;
  const todayQueries = [];
  page.on("request", (request) => {
    const url = new URL(request.url());
    if (url.searchParams.get("chip") === "today") todayQueries.push(url.searchParams.get("camera_id"));
  });
  await page.addInitScript(() => {
    window.liveLabels = new Set();
    const drawText = CanvasRenderingContext2D.prototype.fillText;
    CanvasRenderingContext2D.prototype.fillText = function (text, ...args) {
      if (this.canvas.classList.contains("live-camera-overlay")) window.liveLabels.add(text);
      return drawText.call(this, text, ...args);
    };
  });
  await page.setViewportSize({ width: 1600, height: 1000 });
  await page.goto("/login");
  await page.route(/\/api\/v1\/events\/groups\?/, (route) => {
    const query = new URL(route.request().url()).searchParams;
    return route.fulfill({ json: {
      items: query.get("chip") === "today" ? [currentGroup] : [currentGroup, previousGroup],
      next_cursor: null, as_of: capturedAt, timezone: counts.timezone
    } });
  });
  await page.route(/\/api\/v1\/events\/counts(?:\?|$)/, (route) => route.fulfill({ json: counts }));
  const jpeg = await page.evaluate(() => {
    const canvas = document.createElement("canvas");
    canvas.width = 640;
    canvas.height = 360;
    const context = canvas.getContext("2d");
    context.fillStyle = "#26384a";
    context.fillRect(0, 0, canvas.width, canvas.height);
    return canvas.toDataURL("image/jpeg").split(",")[1];
  });
  await page.route("**/api/v1/cameras**", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/cameras")) return route.fulfill({ json: cameras });
    if (path.endsWith("/rois")) return route.fulfill(roisFailed ? { status: 503, json: {} } : { json: [{
      public_id: "roi-main", name: zoneName, enabled: true, rule_type: "intrusion",
      coordinate_space: { mode: "normalized", width: 1, height: 1 },
      polygon: [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]],
      groups_watched: ["people"], groups_forbidden: [], rule_parameters: {}
    }] });
    if (path.endsWith("/image")) return route.fulfill(jpegFailed
      ? { status: 503, json: {} } : { contentType: "image/jpeg", body: Buffer.from(jpeg, "base64") });
    if (!path.includes(cameraId)) return route.fulfill({ status: 204 });
    return route.fulfill({ json: {
      camera_session_id: session, frame_sequence: sequence, captured_at: capturedAt,
      source: { width: 640, height: 360 },
      objects: [{ canonical_track_id: `${session}:8`, class_name: "person", semantic_class: null,
        group: "people", foot_point: { x: 220, y: 250 }, bbox: { x1: 180, y1: 120, x2: 260, y2: 250 } }]
    } });
  });
  await page.getByLabel("Tên đăng nhập").fill("e2e-guard");
  await page.getByLabel("Mật khẩu").fill(`e2e-${process.env.E2E_RUN_ID}`);
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await expect(page.locator(".camera-tile")).toHaveCount(8);
  await expect(page.getByText("1 camera đang chờ suất xử lý. Hệ thống chạy tối đa 8 camera.")).toBeVisible();
  await expect(page.getByRole("region", { name: "CAM 09", exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "4 camera", exact: true }).click();
  await page.getByRole("combobox", { name: "Nhóm camera" }).selectOption("1");
  await page.getByRole("button", { name: `Xem ${cameraName}`, exact: true }).click();
  const tile = page.getByRole("region", { name: cameraName });
  const video = tile.locator(".camera-video-viewport");
  const image = video.locator("img");
  await expect(image).toHaveAttribute("alt", "Khung hình mới nhất");
  const imageUrl = await image.getAttribute("src");
  const time = tile.locator("time");
  const meta = tile.locator(".camera-frame-meta");
  await expect(time).toHaveText("00:00:01");
  await expect(meta).toHaveAttribute("data-tooltip", /00:00:01 · 28\/11\/2026/);

  const activity = page.locator(".camera-activity");
  await activity.getByRole("button", { name: /^Hôm nay\b/ }).click();
  await expect.poll(() => todayQueries.includes(cameraId)).toBe(true);
  const en = page.getByRole("button", { name: "English", exact: true });
  await en.focus();
  await en.press("Enter");
  await expect(en).toBeFocused();
  await expect(page.getByRole("heading", { name: "Live monitoring", exact: true })).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Camera", exact: true })).toHaveValue(cameraId);
  await expect(activity.getByRole("button", { name: /^Today\b/ })).toHaveAttribute("aria-pressed", "true");
  await expect(activity.getByRole("link", { name: /^Intrusion · Vùng cổng/ })).toBeVisible();
  await expect(activity.getByRole("link", { name: /^Intrusion · Vùng hôm trước/ })).toHaveCount(0);
  await expect(image).toHaveAttribute("alt", "Latest frame");
  await expect(image).toHaveAttribute("src", imageUrl);
  await expect(time).toHaveAttribute("datetime", capturedAt);
  await expect(time).toHaveText("00:00:01");
  await expect(meta).toHaveAttribute("data-tooltip", /00:00:01 · 11\/28\/2026/);
  await expect.poll(() => page.evaluate(() => Array.from(window.liveLabels))).toEqual(expect.arrayContaining([
    "Người · ID 8", "Person · ID 8", `Trong ROI · ${zoneName}`, `Inside ROI · ${zoneName}`
  ]));
  await expect(video.getByText("New tracking session")).toHaveCount(0);

  await activity.getByRole("button", { name: /^Unhandled\b/ }).click();
  await expect(activity.getByRole("link", { name: /^Intrusion · Vùng hôm trước/ })).toBeVisible();
  await activity.getByRole("button", { name: /^Resolve group/ }).first().click();
  const confirmation = page.getByRole("dialog", { name: "Resolve group" });
  await confirmation.getByLabel("Handling note").fill("Bản nháp kiểm thử");
  await confirmation.getByRole("button", { name: "Cancel", exact: true }).click();
  await activity.getByRole("button", { name: /^Resolve group/ }).first().click();
  await expect(confirmation.getByLabel("Handling note")).toHaveValue("Bản nháp kiểm thử");
  await page.keyboard.press("Escape");
  await expect(confirmation).toHaveCount(0);

  const geometry = await video.boundingBox();
  jpegFailed = true;
  roisFailed = true;
  sequence++;
  await expect(video.getByText("Showing the previous frame. Retrying automatically.")).toBeVisible();
  await expect(video.getByText("Could not load monitoring zones. Retrying automatically.")).toBeVisible();
  await expect(video.locator(".camera-status-overlay")).toHaveAttribute("aria-live", "polite");
  await expect(image).toHaveAttribute("src", imageUrl);
  expect(await video.boundingBox()).toEqual(geometry);
  await page.screenshot({ path: testInfo.outputPath("live-en-retry.png") });
  jpegFailed = false;
  roisFailed = false;
  session = "second-session";
  sequence = 1;
  await expect(video.getByText("New tracking session")).toBeVisible();
  await expect(video.getByText(/Retrying automatically/)).toHaveCount(0);
  expect(await video.boundingBox()).toEqual(geometry);
  await page.getByRole("button", { name: "Full · All cameras", exact: true }).click();
  await expect(page.locator(".camera-tile")).toHaveCount(8);
  await expect(page.getByText("1 camera waiting for capacity. The system supports up to 8 cameras.")).toBeVisible();
  await page.setViewportSize({ width: 375, height: 812 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});
