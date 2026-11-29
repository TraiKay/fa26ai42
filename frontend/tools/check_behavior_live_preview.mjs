import assert from "node:assert/strict";
import fs from "node:fs/promises";
import path from "node:path";
import { chromium, expect } from "@playwright/test";

const root = path.resolve(import.meta.dirname, "../..");
const read = async file => (await fs.readFile(file, "utf8")).replace(/^\uFEFF/, "");
const folder = (await read(path.join(root, "infra/.runtime/behavior-ui-current.txt"))).trim();
const manifest = JSON.parse(await read(path.join(folder, "preview.json")));
const origin = new URL(manifest.origin);
assert(origin.origin === manifest.origin && origin.hostname === "127.0.0.1"
  && Number(origin.port) >= 18110 && Number(origin.port) <= 18130 && manifest.cameras.length === 8
  && manifest.synthetic === false && /^fa26ai42-behavior-ui-[a-f0-9]{10}$/.test(manifest.project));
const environment = Object.fromEntries((await read(path.join(folder, "preview.env"))).split(/\r?\n/)
  .filter(line => line.includes("=")).map(line => [line.slice(0, line.indexOf("=")), line.slice(line.indexOf("=") + 1)]));
assert(environment.WEB_PORT === origin.port && environment.BOOTSTRAP_ADMIN_USERNAME === "behavior-preview");
const output = path.join(folder, "chrome-" + Date.now());
await fs.mkdir(output);
const browser = await chromium.launch({ channel: "chrome" });

function collectLiveTimings() {
  const spans = new WeakMap();
  const objectUrls = new Map();
  const latestPayloads = new Map();
  const records = [];
  const labels = new Set();
  const labelRects = new WeakMap();
  const labelLayout = { checkedLabels: 0, multiLabelDraws: 0, overlapPairs: 0, outsideFrame: 0 };
  window.behaviorPreviewProbe = { records, labels, labelLayout };
  const fetchOriginal = window.fetch.bind(window);
  window.fetch = async (...args) => {
    const url = new URL(args[0] instanceof Request ? args[0].url : args[0], location.href);
    const started = performance.now();
    const response = await fetchOriginal(...args);
    const match = url.pathname.match(/\/cameras\/([^/]+)\/live-frame-v2(\/image)?$/);
    if (!match || !response.ok) return response;
    const camera = match[1];
    if (!match[2] && response.status === 200) {
      const json = response.json.bind(response);
      response.json = async () => {
        const value = await json();
        latestPayloads.set(camera, { started, session: value.camera_session_id, sequence: value.frame_sequence });
        return value;
      };
    } else if (match[2]) {
      const blob = response.blob.bind(response);
      const session = url.searchParams.get("camera_session_id");
      const sequence = Number(url.searchParams.get("frame_sequence"));
      const metadata = latestPayloads.get(camera);
      response.blob = async () => {
        const bytes = await blob();
        if (metadata?.session === session && metadata.sequence === sequence) {
          spans.set(bytes, { camera, session, sequence, started: metadata.started, imageStarted: started });
        }
        return bytes;
      };
    }
    return response;
  };
  const createObjectURL = URL.createObjectURL.bind(URL);
  URL.createObjectURL = blob => {
    const url = createObjectURL(blob);
    if (spans.has(blob)) objectUrls.set(url, spans.get(blob));
    return url;
  };
  const revokeObjectURL = URL.revokeObjectURL.bind(URL);
  URL.revokeObjectURL = url => {
    objectUrls.delete(url);
    revokeObjectURL(url);
  };
  document.addEventListener("load", event => {
    const img = event.target;
    if (!(img instanceof HTMLImageElement) || !img.matches(".latest-camera-frame")) return;
    const sample = objectUrls.get(img.currentSrc);
    if (!sample) return;
    requestAnimationFrame(() => {
      const ready = performance.now();
      records.push({ ...sample, ready, totalMs: ready - sample.started, imageMs: ready - sample.imageStarted });
      if (records.length > 2048) records.shift();
    });
  }, true);
  const fill = CanvasRenderingContext2D.prototype.fillText;
  CanvasRenderingContext2D.prototype.fillText = function (label, ...args) {
    if (labels.size < 100) labels.add(label);
    return fill.call(this, label, ...args);
  };
  const clearRect = CanvasRenderingContext2D.prototype.clearRect;
  CanvasRenderingContext2D.prototype.clearRect = function (...args) {
    if (this.canvas.matches(".live-camera-overlay")) labelRects.set(this.canvas, []);
    return clearRect.apply(this, args);
  };
  const fillRect = CanvasRenderingContext2D.prototype.fillRect;
  CanvasRenderingContext2D.prototype.fillRect = function (x, y, w, h) {
    const boxes = labelRects.get(this.canvas);
    if (boxes) {
      labelLayout.checkedLabels += 1;
      if (boxes.length === 1) labelLayout.multiLabelDraws += 1;
      if (x < 0 || y < 0 || x + w > this.canvas.width + 0.001 || y + h > this.canvas.height + 0.001) {
        labelLayout.outsideFrame += 1;
      }
      for (const [a, b, width, height] of boxes) {
        const overlapWidth = Math.min(x + w, a + width) - Math.max(x, a);
        const overlapHeight = Math.min(y + h, b + height) - Math.max(y, b);
        if (overlapWidth > 0.001 && overlapHeight > 0.001) labelLayout.overlapPairs += 1;
      }
      boxes.push([x, y, w, h]);
    }
    return fillRect.call(this, x, y, w, h);
  };
}

function percentile(values, ratio) {
  const sorted = [...values].sort((a, b) => a - b);
  return Math.round(sorted[Math.ceil(sorted.length * ratio) - 1] * 100) / 100;
}

try {
  const page = await browser.newPage({ viewport: { width: 1600, height: 1000 } });
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  page.setDefaultTimeout(12000);
  await page.addInitScript(collectLiveTimings);
  await page.goto(origin.origin + "/login", { waitUntil: "domcontentloaded" });
  await page.getByLabel("Tên đăng nhập").fill(environment.BOOTSTRAP_ADMIN_USERNAME);
  await page.getByLabel("Mật khẩu").fill(environment.BOOTSTRAP_ADMIN_PASSWORD);
  const login = page.waitForResponse(response => response.url().endsWith("/api/v1/auth/token")
    && response.request().method() === "POST", { timeout: 25000 });
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  assert.equal((await login).status(), 200);
  await expect(page.getByRole("heading", { name: "Giám sát trực tiếp" })).toBeVisible({ timeout: 20000 });

  const access = await page.evaluate(() => sessionStorage.getItem("fa26ai42.access_token"));
  assert(access);
  const options = { headers: { Authorization: "Bearer " + access } };
  for (const camera of manifest.cameras) {
    const endpoint = origin.origin + "/api/v1/cameras/" + camera.camera_id + "/live-frame";
    const legacy = await page.request.get(endpoint, options);
    assert.equal((await legacy.json()).schema_version, "1.0.0");
    const response = await page.request.get(endpoint + "-v2", options);
    assert.equal(response.status(), 200);
    const frame = await response.json();
    assert.equal(frame.camera_id, camera.camera_id);
    assert.equal(frame.schema_version, "2.0.0");
    const query = new URLSearchParams({ camera_session_id: frame.camera_session_id,
      frame_sequence: String(frame.frame_sequence) });
    const image = await page.request.get(endpoint + "-v2/image?" + query, options);
    assert.equal(image.status(), 200);
    const bytes = await image.body();
    const marker = Buffer.from(frame.camera_session_id + ":" + frame.frame_sequence, "ascii");
    assert.equal(bytes.readUInt32BE(0), 0xffd8fffe);
    assert.equal(bytes.readUInt16BE(4), marker.length + 2);
    assert(bytes.subarray(6, 6 + marker.length).equals(marker));
    assert.equal(bytes.readUInt16BE(bytes.length - 2), 0xffd9);
  }

  const tiles = page.locator(".camera-tile");
  const viewport = page.locator(".camera-tile, .camera-tile .camera-video-viewport, .camera-tile .camera-frame-info");
  const readyCount = () => page.locator(".latest-camera-frame").evaluateAll(items =>
    items.filter(img => img.complete && img.naturalWidth > 0).length);
  const geometry = () => viewport.evaluateAll(items => items.map(item => {
    const { left, top, width, height } = item.getBoundingClientRect();
    return [left + scrollX, top + scrollY, width, height].map(v => Math.round(v * 10) / 10);
  }));
  const assertOverlay = async (index = 0) => {
    await expect.poll(() => tiles.nth(index).evaluate(element => {
      const image = element.querySelector(".latest-camera-frame");
      const overlay = element.querySelector(".live-camera-overlay");
      if (!image?.naturalWidth || !overlay) return false;
      const a = image.getBoundingClientRect();
      const b = overlay.getBoundingClientRect();
      return overlay.width === image.naturalWidth && overlay.height === image.naturalHeight
        && ["top", "left", "width", "height"].every(key => Math.abs(a[key] - b[key]) <= 0.5);
    })).toBe(true);
  };
  const selectLayout = text => page.getByRole("button", { name: text, exact: true }).click();
  await expect(tiles).toHaveCount(8);
  await expect.poll(readyCount, { timeout: 50000 }).toBe(8);
  await expect.poll(() => page.evaluate(() => [...window.behaviorPreviewProbe.labels].some(x => x.includes(" · ID "))))
    .toBe(true);
  await expect.poll(() => page.evaluate(() => [...window.behaviorPreviewProbe.labels].some(x => x.includes("Vùng thử"))))
    .toBe(true);
  for (let i = 0; i < 8; i++) await assertOverlay(i);
  await page.screenshot({ path: path.join(output, "live-full.png") });

  const start = await page.evaluate(() => performance.now());
  await page.waitForTimeout(10000);
  const performanceSamples = await page.evaluate(started => window.behaviorPreviewProbe.records
    .filter(row => row.started >= started && row.ready <= started + 10000), start);
  const performanceResult = {};
  for (const camera of manifest.cameras) {
    const rows = performanceSamples.filter(sample => sample.camera === camera.camera_id);
    assert(new Set(rows.map(sample => sample.session + ":" + sample.sequence)).size >= 5,
      "Expected at least five distinct displayed v2 frames per camera");
    performanceResult[camera.name] = { decodedFrames10s: rows.length,
      metadataToReadyMedianMs: percentile(rows.map(row => row.totalMs), 0.5),
      metadataToReadyP95Ms: percentile(rows.map(row => row.totalMs), 0.95),
      imageRequestToReadyP95Ms: percentile(rows.map(row => row.imageMs), 0.95) };
  }
  await fs.writeFile(path.join(output, "performance.json"), JSON.stringify({
    durationSeconds: 10, cameras: performanceResult,
    totalMetadataToReadyP95Ms: percentile(performanceSamples.map(row => row.totalMs), 0.95),
    totalImageToReadyP95Ms: percentile(performanceSamples.map(row => row.imageMs), 0.95),
  }, null, 2) + "\n");

  const experimentCamera = manifest.cameras[0];
  const firstTile = tiles.first();
  const firstImage = firstTile.locator(".latest-camera-frame");
  const imageFilter = url => url.pathname.endsWith("/" + experimentCamera.camera_id + "/live-frame-v2/image");
  const roiFilter = url => url.pathname.endsWith("/" + experimentCamera.camera_id + "/rois");
  let imageFailures = 0;
  let roiFailures = 0;
  const failImage = route => { imageFailures += 1; return route.fulfill({ status: 404, body: "test gap" }); };
  const failRoi = route => { roiFailures += 1; return route.fulfill({ status: 503, body: "test ROI gap" }); };
  for (let cycle = 0; cycle < 2; cycle++) {
    const before = await geometry();
    const previousFailures = imageFailures;
    await page.route(imageFilter, failImage);
    if (cycle === 0) await page.route(roiFilter, failRoi);
    const stale = firstTile.getByText(/Đang hiển thị ảnh trước đó/);
    await expect(stale).toBeVisible();
    const old = await firstImage.getAttribute("src");
    await expect.poll(() => imageFailures).toBeGreaterThan(previousFailures + 1);
    assert.equal(await firstImage.getAttribute("src"), old);
    if (cycle === 0) {
      await expect.poll(() => roiFailures).toBeGreaterThan(0);
      await expect(firstTile.locator(".camera-status-overlay")).toContainText(/vùng giám sát/i);
      await page.screenshot({ path: path.join(output, "live-status-overlay.png") });
      await page.unroute(roiFilter, failRoi);
    }
    assert.deepEqual(await geometry(), before);
    await page.unroute(imageFilter, failImage);
    await expect(stale).toHaveCount(0);
    await expect.poll(() => firstImage.getAttribute("src")).not.toBe(old);
    assert.deepEqual(await geometry(), before);
    await assertOverlay();
  }

  await selectLayout("4 camera");
  await expect(tiles).toHaveCount(4);
  const group = page.locator(".live-camera-controls select");
  await group.selectOption("1");
  await expect(tiles.first()).toHaveAttribute("aria-label", manifest.cameras[4].name);
  await expect.poll(readyCount).toBe(4);
  await selectLayout("8 camera");
  await expect(tiles).toHaveCount(8);
  await expect.poll(readyCount).toBe(8);
  await selectLayout("1 camera");
  await expect(tiles).toHaveCount(1);
  await selectLayout("Full · Tất cả camera");
  await tiles.nth(1).locator(".camera-hit-area").click({ position: { x: 30, y: 30 } });
  await expect(tiles).toHaveCount(1);
  await expect(tiles.first()).toHaveAttribute("aria-label", manifest.cameras[1].name);
  await expect(page.getByRole("complementary", { name: "Hoạt động camera" })).toBeVisible();
  await expect.poll(readyCount).toBe(1);
  await assertOverlay();
  await page.screenshot({ path: path.join(output, "live-detail.png") });
  await page.setViewportSize({ width: 375, height: 812 });
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  await page.screenshot({ path: path.join(output, "live-mobile.png") });
  await page.setViewportSize({ width: 1600, height: 1000 });
  await selectLayout("Full · Tất cả camera");

  const labelLayout = await page.evaluate(() => window.behaviorPreviewProbe.labelLayout);
  assert(labelLayout.multiLabelDraws > 0);
  assert.equal(labelLayout.overlapPairs, 0);
  assert.equal(labelLayout.outsideFrame, 0);
  const signal = page.locator(".live-behavior-links a").first();
  await expect(signal).toBeVisible({ timeout: 180000 });
  const href = await signal.getAttribute("href");
  const occurrence = new URL(href, origin).searchParams.get("occurrence");
  assert(/^[a-f0-9-]{36}$/.test(occurrence));
  await page.locator(".live-behavior-links a[href=" + JSON.stringify(href) + "]").click();
  await expect(page).toHaveURL(new RegExp("occurrence=" + occurrence));
  await expect(page.getByRole("heading", { name: "Lịch sử hành vi" })).toBeVisible();
  const article = page.getByRole("article");
  await expect(article).toContainText(/Hiện diện lâu|Người ở gần xe|Tụ tập tại chỗ/);
  await article.getByRole("button", { name: "Xem ảnh", exact: true }).click();
  await expect(article.getByAltText("Ảnh bằng chứng")).toBeVisible();
  const clip = article.getByRole("button", { name: "Xem clip", exact: true });
  await expect(clip).toBeVisible({ timeout: 75000 });
  await clip.click();
  const video = article.locator("video");
  await expect.poll(() => video.evaluate(media => Number.isFinite(media.duration) && media.duration > 0)).toBe(true);
  await video.evaluate(async media => {
    media.muted = true;
    await media.play();
  });
  await expect.poll(() => video.evaluate(media => media.currentTime)).toBeGreaterThan(0);
  const duration = await video.evaluate(async media => {
    media.pause();
    const time = media.duration / 2;
    if (Math.abs(media.currentTime - time) > 0.01) {
      await new Promise(resolve => {
        media.addEventListener("seeked", resolve, { once: true });
        media.currentTime = time;
      });
    }
    if (Math.abs(media.currentTime - time) >= 0.08) throw Error("Evidence clip seek mismatch");
    return media.duration;
  });
  assert(duration > 0 && duration <= 15);
  await page.screenshot({ path: path.join(output, "behavior-real-evidence.png") });
  await page.goto(origin.origin + "/admin/config");
  await page.getByText("Cấu hình hành vi", { exact: true }).click();
  await expect(page.getByLabel("Thời gian hiện diện (giây)")).toHaveValue("60");
  assert.deepEqual(errors, []);
  const outcome = { passed: true, browser: browser.version(), origin: origin.origin, detailCamera: manifest.cameras[1].name,
    matchedLiveV2Images: manifest.cameras.length, legacyLiveV1: true, labelLayout,
    performance10s: performanceResult, totalMetadataToReadyP95Ms: percentile(performanceSamples.map(row => row.totalMs), 0.95),
    totalImageToReadyP95Ms: percentile(performanceSamples.map(row => row.imageMs), 0.95),
    imageFailures, roiFailures, layoutShiftsObserved: 0, occurrence, clipDurationSeconds: duration, pageErrors: errors };
  await fs.writeFile(path.join(output, "result.json"), JSON.stringify(outcome, null, 2) + "\n");
  console.log("PASS Chrome real MP4 preview", output);
} catch (error) {
  const pages = browser.contexts().flatMap(context => context.pages());
  if (pages[0]) await pages[0].screenshot({ path: path.join(output, "failure.png") }).catch(() => {});
  throw error;
} finally {
  await browser.close();
}
