import { expect, test } from "@playwright/test";

test("bảo vệ tải ảnh toàn khung và phát/tua clip qua Bearer Blob", async ({ page, request }) => {
  const token = await request.post("/api/v1/auth/token", {
    data: { username: "e2e-guard", password: `e2e-${process.env.E2E_RUN_ID}` }
  });
  const headers = { Authorization: `Bearer ${(await token.json()).access_token}` };
  const events = await (await request.get("/api/v1/events", { headers })).json();
  const event = events.find(item => item.risk_score === 70);
  expect(event.metadata.attributes.evidence.source_width).toBe(160);
  expect((await request.get(`/api/v1/events/${event.event_id}/clip`)).status()).toBe(401);
  const ranged = await request.get(`/api/v1/events/${event.event_id}/clip`, {
    headers: { ...headers, Range: "bytes=0-31" }
  });
  expect(ranged.status()).toBe(206);
  const deliveries = await request.get(`/api/v1/events/${event.event_id}/deliveries`, { headers });
  expect(deliveries.ok()).toBe(true);
  await page.goto("/login");
  const playback = await page.evaluate(async ({ eventId, headers }) => {
    const photo = await fetch(`/api/v1/events/${eventId}/full-snapshot`, { headers });
    const clip = await fetch(`/api/v1/events/${eventId}/clip`, { headers });
    if (!photo.ok || !clip.ok) throw new Error("Evidence API failed");
    const photoUrl = URL.createObjectURL(await photo.blob());
    const clipUrl = URL.createObjectURL(await clip.blob());
    const image = new Image();
    image.src = photoUrl;
    await image.decode();
    const video = document.createElement("video");
    video.muted = true;
    video.src = clipUrl;
    document.body.append(video);
    try {
      await video.play();
      video.pause();
      await new Promise((resolve, reject) => {
        video.addEventListener("seeked", resolve, { once: true });
        video.addEventListener("error", reject, { once: true });
        video.currentTime = video.duration / 2;
      });
      return { imageWidth: image.naturalWidth, imageHeight: image.naturalHeight,
        width: video.videoWidth, height: video.videoHeight, duration: video.duration,
        at: video.currentTime, error: video.error?.code ?? null };
    } finally {
      video.remove();
      URL.revokeObjectURL(photoUrl);
      URL.revokeObjectURL(clipUrl);
    }
  }, { eventId: event.event_id, headers });
  expect(playback).toMatchObject({ imageWidth:160, imageHeight:96, width:160, height:96, error:null });
  expect(playback.duration).toBeCloseTo(1.5, 1);
  expect(playback.at).toBeCloseTo(playback.duration / 2, 1);
});

test("Events preserves selection, evidence and playback when switching VI/EN", async ({ page, request }, testInfo) => {
  const password = `e2e-${process.env.E2E_RUN_ID}`;
  const token = await request.post("/api/v1/auth/token", { data: { username: "e2e-guard", password } });
  expect(token.ok()).toBe(true);
  const headers = { Authorization: `Bearer ${(await token.json()).access_token}` };
  const events = await (await request.get("/api/v1/events", { headers })).json();
  const event = events.find(item => item.risk_score === 70 && item.metadata.attributes.evidence);
  expect(event).toBeTruthy();
  const filters = new URLSearchParams({ chip: "all", camera_id: event.camera_id, roi_id: event.roi_id, event_type: event.event_type });
  const groups = await (await request.get(`/api/v1/events/groups?${filters}`, { headers })).json();
  const group = groups.items[0];
  expect(group).toBeTruthy();
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/login");
  await page.getByLabel("Tên đăng nhập").fill("e2e-guard");
  await page.getByLabel("Mật khẩu").fill(password);
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await page.getByRole("link", { name: "Sự kiện", exact: true }).click();
  await page.getByRole("combobox", { name: "Camera", exact: true }).selectOption(event.camera_id);
  await page.getByRole("combobox", { name: "Loại sự kiện", exact: true }).selectOption(event.event_type);
  if (group.pending_count === 0) {
    await page.getByRole("group", { name: "Lọc cảnh báo" }).getByRole("button", { name: /^Đã xử lý/ }).click();
  }
  const row = page.locator(`[data-group-id="${group.group_id}"] .alert-row-open`);
  await row.click();
  await page.getByRole("tab", { name: /^Các lần/ }).click();
  await page.getByRole("button", { name: /Người · ID 8/ }).click();
  const snapshot = page.locator(".event-detail img");
  await expect(snapshot).toHaveJSProperty("naturalWidth", 160);
  const snapshotUrl = await snapshot.getAttribute("src");
  await page.getByRole("button", { name: "English" }).click();
  await expect(page.getByRole("heading", { name: "Events", exact: true })).toBeVisible();
  await expect(row).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByRole("combobox", { name: "Event type" })).toHaveValue(event.event_type);
  await expect(page.getByRole("combobox", { name: "Camera", exact: true })).toHaveValue(event.camera_id);
  await expect(page.getByRole("tab", { name: /^Occurrences/ })).toHaveAttribute("aria-selected", "true");
  await expect(snapshot).toHaveAttribute("alt", "Full frame at the time of the event");
  await expect(snapshot).toHaveAttribute("src", snapshotUrl);
  await expect(page.getByRole("region", { name: "Event details" })).toContainText("Person · ID 8");
  await page.getByText("Technical details", { exact: true }).click();
  await expect(page.locator(".event-technical")).toContainText(event.canonical_track_id);
  await page.screenshot({ path: testInfo.outputPath("events-en-occurrence.png") });

  const clipPath = `**/api/v1/events/${event.event_id}/clip`;
  let clipRequests = 0;
  let unavailable = true;
  await page.route(clipPath, route => {
    clipRequests++;
    return unavailable ? route.fulfill({ status: 503, json: {} }) : route.continue();
  });
  await page.getByRole("button", { name: "View clip for selected occurrence" }).click();
  await expect(page.getByText("Could not load the clip. Retrying automatically.")).toBeVisible();
  await page.getByRole("button", { name: "Tiếng Việt" }).click();
  await expect(page.getByText("Không tải được clip. Hệ thống sẽ tự thử lại.")).toBeVisible();
  unavailable = false;
  await page.getByRole("button", { name: "Thử lại clip" }).click();
  const video = page.locator(".alert-clip video");
  await expect(video).toHaveJSProperty("videoWidth", 160);
  const position = await video.evaluate(async player => {
    player.muted = true;
    await player.play();
    player.pause();
    await new Promise(resolve => {
      player.addEventListener("seeked", resolve, { once: true });
      player.currentTime = player.duration / 2;
    });
    return { time: player.currentTime, url: player.src };
  });
  const requestsBeforeSwitch = clipRequests;
  await page.getByRole("button", { name: "English" }).click();
  await expect(page.getByRole("tab", { name: "Evidence clip" })).toHaveAttribute("aria-selected", "true");
  await expect(video).toHaveAttribute("aria-label", "Event evidence video");
  await expect(video).toHaveAttribute("src", position.url);
  expect(await video.evaluate(player => player.currentTime)).toBeCloseTo(position.time, 2);
  expect(clipRequests).toBe(requestsBeforeSwitch);
  await expect(page.getByRole("link", { name: "Download evidence clip" })).toHaveAttribute("download", `event-${event.event_id}.mp4`);
  await expect(page.getByRole("heading", { name: "Notification delivery history" })).toBeVisible();
  await page.setViewportSize({ width: 375, height: 812 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});
