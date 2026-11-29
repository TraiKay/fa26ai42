import assert from "node:assert/strict";
import fs from "node:fs/promises";
import path from "node:path";
import { chromium, expect } from "@playwright/test";

const root = path.resolve(import.meta.dirname, "../..");
const folder = path.join(root, "infra/.runtime/behavior-rule-check/6c3442cd07");
const input = JSON.parse(await fs.readFile(path.join(folder, "business-cameras.json"), "utf8"));
assert.equal(input.origin, "http://127.0.0.1:60381");
let expectedCount = input.cameras.length;
let quickSettings;
try {
  quickSettings = JSON.parse(await fs.readFile(path.join(folder, "business-quick-test-settings.json"), "utf8"));
  expectedCount = quickSettings.enabled_cameras.length;
} catch (error) {
  if (error.code !== "ENOENT") throw error;
}
const environment = Object.fromEntries((await fs.readFile(path.join(folder, "test-private.env"), "utf8"))
  .split(/\r?\n/).filter(line => line.includes("=")).map(line => {
    const at = line.indexOf("=");
    return [line.slice(0, at), line.slice(at + 1)];
  }));
const output = path.join(folder, "browser-business-" + Date.now());
await fs.mkdir(output);
const browser = await chromium.launch({ channel: "chrome" });
try {
  const page = await browser.newPage({ viewport: { width: 1600, height: 1000 } });
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.route("**/api/**", route => {
    const request = route.request();
    if (["GET", "HEAD"].includes(request.method()) || request.url().endsWith("/api/v1/auth/token")) {
      return route.continue();
    }
    errors.push("Unexpected write " + request.method());
    return route.abort("blockedbyclient");
  });
  await page.addInitScript(() => {
    const series = {};
    const rings = {};
    document.addEventListener("load", event => {
      const frame = event.target;
      if (!(frame instanceof HTMLImageElement) || !frame.matches(".latest-camera-frame")) return;
      const name = frame.closest(".camera-tile")?.getAttribute("aria-label");
      if (name) (series[name] ??= []).push(performance.now());
    }, true);
    document.addEventListener("DOMContentLoaded", () => {
      new MutationObserver(records => {
        for (const record of records) for (const node of record.addedNodes) {
          if (!(node instanceof HTMLElement) || !node.matches(".camera-attention-ring")) continue;
          const name = node.closest(".camera-tile")?.getAttribute("aria-label");
          if (name) rings[name] = (rings[name] ?? 0) + 1;
        }
      }).observe(document.body, { childList: true, subtree: true });
    });
    window.businessProbe = { series, rings };
  });
  await page.goto(input.origin + "/login");
  await page.getByLabel("Tên đăng nhập").fill(environment.BOOTSTRAP_ADMIN_USERNAME);
  await page.getByLabel("Mật khẩu").fill(environment.BOOTSTRAP_ADMIN_PASSWORD);
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await page.waitForURL("**/live");
  const tiles = page.locator(".camera-tile");
  await expect(tiles).toHaveCount(expectedCount);
  await expect.poll(() => page.locator(".latest-camera-frame").evaluateAll(images =>
    images.filter(image => image.naturalWidth > 0).length), { timeout: 30000 }).toBe(expectedCount);
  const geometry = () => tiles.evaluateAll(items => items.map(item => {
    const { x, y, width, height } = item.getBoundingClientRect();
    return [x, y, width, height];
  }));
  const firstGeometry = await geometry();
  await page.waitForTimeout(40000);
  assert.deepEqual(await geometry(), firstGeometry);
  const live = await page.evaluate(() => {
    const cameras = {};
    for (const [name, samples] of Object.entries(window.businessProbe.series)) {
      const intervals = samples.slice(1).map((at, index) => at - samples[index]).sort((a, b) => a - b);
      cameras[name.slice(0, 6)] = {
        imageCount: samples.length,
        medianGapMs: Math.round(intervals[Math.floor(intervals.length / 2)] ?? 0),
        p95GapMs: Math.round(intervals[Math.min(intervals.length - 1, Math.floor(intervals.length * 0.95))] ?? 0),
      };
    }
    return { cameras, rings: window.businessProbe.rings };
  });
  assert.equal(Object.keys(live.cameras).length, expectedCount);
  assert(Object.values(live.cameras).every(camera => camera.imageCount >= 10));
  await page.screenshot({ path: path.join(output, "live-full.png") });

  const auth = await page.request.post(input.origin + "/api/v1/auth/token", { data: {
    username: environment.BOOTSTRAP_ADMIN_USERNAME, password: environment.BOOTSTRAP_ADMIN_PASSWORD,
  } });
  assert(auth.ok());
  const { access_token } = await auth.json();
  const headers = { Authorization: "Bearer " + access_token };
  const json = async resource => {
    const response = await page.request.get(input.origin + "/api/v1" + resource, { headers });
    assert(response.ok(), resource);
    return response.json();
  };
  const available = await json("/cameras");
  const activeIds = new Set(available.filter(camera => camera.enabled).map(camera => camera.public_id));
  if (quickSettings) {
    assert.equal((await json("/config-revisions/effective")).effective_config.association.person_moto.enabled, false);
    for (const [index, section] of [[3, "presence"], [6, "gathering"], [7, "gathering"]]) {
      const config = await json("/config-revisions/behaviors?scope=camera&scope_public_id=" + input.cameras[index].public_id);
      assert.equal(config.effective_config[section].threshold_seconds, 5);
      assert.equal(config.effective_config[section].enabled, true);
    }
    for (const camera of available.filter(camera => camera.enabled)) {
      const frame = await json("/cameras/" + camera.public_id + "/live-frame-v2");
      assert(frame.objects.every(item => item.semantic_class !== "person_moto"));
    }
  }
  const intrusion = {};
  for (const camera of input.cameras.slice(0, 3).filter(camera => activeIds.has(camera.public_id))) {
    const events = await json("/events?camera_id=" + camera.public_id + "&limit=5");
    const event = events.find(item => item.camera_id === camera.public_id && item.event_type === "intrusion");
    assert(event, camera.name + " has no intrusion event");
    intrusion[camera.name.slice(0, 6)] = event.event_id;
  }
  const history = await json("/behavior-occurrences?camera_id=" + input.cameras[4].public_id
    + "&kind=person_near_moto&limit=20");
  const occurrence = history.items.find(item => item.has_snapshot && item.has_clip);
  assert(occurrence, "CAM05 has no finalized near-motorbike evidence");
  await page.goto(input.origin + "/events?view=behaviors&occurrence=" + occurrence.occurrence_id);
  const article = page.getByRole("article");
  await article.getByRole("button", { name: "Xem ảnh", exact: true }).click();
  await expect(article.getByAltText("Ảnh bằng chứng")).toBeVisible();
  await article.getByRole("button", { name: "Xem clip", exact: true }).click();
  const video = article.locator("video");
  await expect.poll(() => video.evaluate(media => media.duration || 0), { timeout: 20000 }).toBeGreaterThan(0);
  await video.evaluate(async media => { media.muted = true; await media.play(); });
  await expect.poll(() => video.evaluate(media => media.currentTime)).toBeGreaterThan(0);
  const clip = await video.evaluate(async media => {
    media.pause();
    await new Promise((resolve, reject) => {
      media.addEventListener("seeked", resolve, { once: true });
      setTimeout(() => reject(Error("Clip seek timed out")), 15000);
      media.currentTime = media.duration / 2;
    });
    return { duration: media.duration, seekedTo: media.currentTime };
  });
  await page.screenshot({ path: path.join(output, "cam05-evidence.png") });
  let presenceOccurrence = null;
  if (quickSettings) {
    const history = await json("/behavior-occurrences?camera_id=" + input.cameras[3].public_id
      + "&kind=long_presence&limit=20");
    const present = history.items.find(item => item.has_snapshot
      && Date.parse(item.started_at) >= Date.parse(quickSettings.applied_at));
    assert(present, "CAM04 has no new presence alert after the five-second configuration");
    presenceOccurrence = present.occurrence_id;
    await page.goto(input.origin + "/events?view=behaviors&occurrence=" + present.occurrence_id);
    const detail = page.getByRole("article");
    await expect(detail).toContainText("Hiện diện lâu");
    await detail.getByRole("button", { name: "Xem ảnh", exact: true }).click();
    await expect(detail.getByAltText("Ảnh bằng chứng")).toBeVisible();
    await page.screenshot({ path: path.join(output, "cam04-presence-alert.png") });
  }
  assert.deepEqual(errors, []);
  const result = { ...live, intrusion, camera05Occurrence: occurrence.occurrence_id,
    presenceOccurrence, clip, layoutStable: true, pageErrors: errors };
  await fs.writeFile(path.join(output, "result.json"), JSON.stringify(result, null, 2) + "\n");
  console.log("PASS camera previews, intrusion history, CAM05 clip, stable layout", output);
  console.log(JSON.stringify(live.cameras));
} finally {
  await browser.close();
}
