import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import fs from "node:fs/promises";
import path from "node:path";
import { chromium, expect } from "@playwright/test";

// Read-only release verification. Never submit handling, delete, camera or configuration changes.
const root = path.resolve(import.meta.dirname, "../..");
const args = process.argv.slice(2);
assert(args.length === 2 && args[0] === "--target" && ["trial", "main"].includes(args[1]),
  "Usage: node check_individual_alerts_release.mjs --target trial|main");
const target = args[1];
const deployment = target === "trial"
  ? { origin: "http://127.0.0.1:60381", project: "fa26ai42-rule-check-6c3442cd07" }
  : { origin: "http://127.0.0.1:18082", project: "fa26ai42-wall-preview" };
const output = path.join(root, "infra/.runtime/individual-alerts-browser", `${target}-${Date.now()}`);
await fs.mkdir(output, { recursive: true });
const proof = { target, origin: deployment.origin, started_at: new Date().toISOString(),
  read_only: true, authentication: "existing active admin session, minted inside its backend",
  limitations: ["DB reset and backup integrity are verified separately by the deployment receipt.",
    "This read-only check does not modify handling status or send external notifications."] };
let token = "", browser, page, deadline;
const failures = [];

function safeError(error) {
  return String(error?.message ?? error).replaceAll(token || "[no-token]", "[redacted]").slice(0, 1500);
}
function frameProbe() {
  const samples = {};
  document.addEventListener("load", event => {
    const image = event.target;
    if (!(image instanceof HTMLImageElement) || !image.matches(".latest-camera-frame")) return;
    const tile = image.closest(".camera-tile"), name = tile?.getAttribute("aria-label");
    if (!tile || !name) return;
    const index = [...document.querySelectorAll(".camera-tile")].indexOf(tile);
    const series = samples[`${index}:${name}`] ??= [];
    series.push({ at: performance.now(), width: image.naturalWidth, height: image.naturalHeight });
    if (series.length > 200) series.shift();
  }, true);
  window.individualReleaseProbe = { samples };
}

async function verifyGeometry(expected) {
  const tiles = page.locator(".camera-tile");
  await expect(tiles).toHaveCount(expected);
  await expect.poll(() => tiles.locator(".latest-camera-frame").evaluateAll(images =>
    images.filter(image => image.complete && image.naturalWidth > 0).length), { timeout: 12000 }).toBe(expected);
  const values = await tiles.evaluateAll(rows => rows.map(row => {
    const image = row.querySelector(".latest-camera-frame"), canvas = row.querySelector(".live-camera-overlay");
    const viewport = row.querySelector(".camera-video-viewport");
    const ir = image.getBoundingClientRect(), cr = canvas.getBoundingClientRect(), vr = viewport.getBoundingClientRect();
    return { name: row.getAttribute("aria-label"), image: { width: image.naturalWidth, height: image.naturalHeight },
      canvas: { width: canvas.width, height: canvas.height },
      rectangle_delta: [Math.abs(ir.x - cr.x), Math.abs(ir.y - cr.y), Math.abs(ir.width - cr.width), Math.abs(ir.height - cr.height)],
      viewport_ratio: vr.width / vr.height, image_fit: getComputedStyle(image).objectFit,
      canvas_fit: getComputedStyle(canvas).objectFit };
  }));
  for (const value of values) {
    assert.deepEqual(value.canvas, value.image, "Image and overlay intrinsic dimensions differ");
    assert(value.rectangle_delta.every(delta => delta < 1), "Overlay and image rectangles differ");
    assert(Math.abs(value.viewport_ratio - 16 / 9) < .02, "Camera viewport does not reserve 16:9");
    assert.equal(value.image_fit, "contain"); assert.equal(value.canvas_fit, "contain");
  }
  return values;
}

async function playAndSeek(video) {
  await expect(video).toBeVisible({timeout:20000});
  await expect.poll(() => video.evaluate(media => Number.isFinite(media.duration) ? media.duration : 0),
    { timeout: 9000 }).toBeGreaterThan(0);
  await video.evaluate(async media => { media.muted = true; await media.play(); });
  await expect.poll(() => video.evaluate(media => media.currentTime), { timeout: 4000 }).toBeGreaterThan(0);
  const result = await video.evaluate(async media => {
    media.pause();
    const requested = Math.min(media.duration / 2, Math.max(0, media.duration - .05));
    if (Math.abs(media.currentTime - requested) > .01) await new Promise((resolve, reject) => {
      const timeout = setTimeout(() => reject(Error("Seek timed out")), 5000);
      media.addEventListener("seeked", () => { clearTimeout(timeout); resolve(); }, { once: true });
      media.currentTime = requested;
    });
    return { duration_seconds: media.duration, seeked_seconds: media.currentTime, width: media.videoWidth, height: media.videoHeight };
  });
  assert(result.width > 0 && result.height > 0 && result.seeked_seconds > 0);
  return result;
}

try {
  // stdout remains in memory; never put this token in a file, command argument or log.
  try {
    token = execFileSync(path.join(root, "backend/.venv/Scripts/python.exe"), ["-c",
      "import sys; sys.path.insert(0, sys.argv[1]); from deploy_individual_alerts import token_inside; print(token_inside(sys.argv[2]))",
      path.join(root, "tools"), deployment.project + "-backend-1"],
    { encoding: "utf8", windowsHide: true, timeout: 15000, stdio: ["ignore", "pipe", "pipe"] }).trim();
  } catch { throw Error("Could not obtain an existing active admin session inside the selected backend"); }
  assert(/^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$/.test(token), "Invalid private session result");
  browser = await chromium.launch({ channel: "chrome" });
  deadline = setTimeout(() => { proof.time_limit_reached = true; void browser.close(); }, 90000);
  const context = await browser.newContext({ viewport: { width: 1600, height: 1000 } });
  page = await context.newPage(); page.setDefaultTimeout(8000);
  page.on("pageerror", error => failures.push(safeError(error)));
  await page.route("**/api/**", route => {
    if (["GET", "HEAD"].includes(route.request().method())) return route.continue();
    failures.push("Blocked unexpected API write: " + route.request().method() + " " + new URL(route.request().url()).pathname);
    return route.abort("blockedbyclient");
  });
  await page.addInitScript(({ token, origin }) => {
    if (location.origin === origin) {
      sessionStorage.setItem("fa26ai42.access_token", token);
      localStorage.setItem("fa26ai42.ui.locale", "vi");
      localStorage.setItem("fa26ai42.alertSound", "off");
    }
  }, { token, origin: deployment.origin });
  await page.addInitScript(frameProbe);
  const headers = { Authorization: "Bearer " + token };
  const get = (resource, extra = {}) => page.request.get(deployment.origin + "/api/v1" + resource,
    { headers: { ...headers, ...extra }, timeout: 8000 });
  const json = async resource => {
    const response = await get(resource); assert(response.ok(), `Read API failed: ${resource.split("?")[0]} (${response.status()})`);
    return response.json();
  };
  const cameras = (await json("/cameras")).filter(camera => camera.enabled).slice(0, 8);
  assert(cameras.length > 0, "No enabled cameras to verify");
  proof.camera_ids = cameras.map(camera => camera.public_id);
  await page.goto(deployment.origin + "/live");
  await expect(page.getByRole("heading", { name: "Giám sát trực tiếp", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Full · Tất cả camera", exact: true }).click();
  proof.layouts = { Full: await verifyGeometry(cameras.length) };
  const firstCounts = await page.evaluate(() => Object.fromEntries(Object.entries(window.individualReleaseProbe.samples).map(([key, value]) => [key, value.length])));
  assert.equal(Object.keys(firstCounts).length, cameras.length, "Missing camera image-load observations");
  await expect.poll(() => page.evaluate(previous => Object.entries(previous).every(([name, count]) =>
    (window.individualReleaseProbe.samples[name]?.length ?? 0) >= count + 2), firstCounts), { timeout: 9000 }).toBe(true);
  proof.live_frame_updates = await page.evaluate(() => Object.fromEntries(Object.entries(window.individualReleaseProbe.samples).map(([name, values]) => [name, values.length])));
  await page.screenshot({ path: path.join(output, "live-full.png") });
  for (const layout of [1, 4, 8]) {
    await page.getByRole("button", { name: `${layout} camera`, exact: true }).click();
    proof.layouts[layout] = await verifyGeometry(layout === 1 ? 1 : Math.min(layout, cameras.length));
  }
  await page.getByRole("button", { name: "1 camera", exact: true }).click();
  await expect(page.getByRole("complementary")).toBeVisible();
  await expect(page.getByRole("list", { name: "Danh sách cảnh báo", exact: true })).toBeVisible();
  await page.screenshot({ path: path.join(output, "live-camera-detail.png") });
  await page.getByRole("button", { name: "English", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Live monitoring", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Tiếng Việt", exact: true }).click();

  proof.alerts = {};
  for (const source of ["security_event", "behavior_occurrence"]) {
    const feed = await json(`/alerts?source=${source}&chip=all&limit=100`);
    const counts = await json(`/alerts/counts?source=${source}`);
    const keys = feed.items.map(item => `${item.subject_type}:${item.subject_id}`);
    assert.equal(new Set(keys).size, keys.length, "Duplicate typed alert UUIDs in one API page");
    assert(feed.items.every(item => item.subject_type === source));
    assert(counts.all >= feed.items.length && counts.pending + counts.closed === counts.all, "Record counts do not partition handling states");
    const selected = feed.items.find(item => item.status === "ended" && item.has_snapshot && item.has_clip)
      ?? feed.items.find(item => item.has_snapshot && item.has_clip) ?? feed.items.find(item => item.has_snapshot) ?? feed.items[0];
    const entry = proof.alerts[source] = { count_at_read: counts.all, page_count: feed.items.length, checked: false };
    if (!selected) {
      entry.reason = "No fresh records of this source exist at check time";
      proof.limitations.push(`No ${source} detail/evidence was available during this read-only run.`);
      continue;
    }
    const href = source === "security_event" ? "/events?event=" + selected.subject_id
      : "/events?view=behaviors&occurrence=" + selected.subject_id;
    await page.goto(deployment.origin + href);
    const detail = page.getByRole("region", { name: "Chi tiết cảnh báo", exact: true });
    await expect(detail.locator("h2")).toBeVisible();
    await detail.locator("details.event-technical > summary").click();
    await expect(detail.locator(".event-technical")).toContainText(selected.subject_id);
    if (selected.canonical_track_id) await expect(detail.locator(".event-technical")).toContainText(selected.canonical_track_id);
    if (selected.camera_name) await expect(detail).toContainText(selected.camera_name);
    if (selected.roi_name) await expect(detail).toContainText(selected.roi_name);
    const rows = await page.locator(".individual-alert-list [data-alert-key]").evaluateAll(items => items.map(item => item.dataset.alertKey));
    assert.equal(new Set(rows).size, rows.length, "Duplicate rows in the deployed event list");
    assert(rows.every(key => key.startsWith(source + ":")), "Wrong subject source in the active history tab");
    Object.assign(entry, { checked: true, subject_id: selected.subject_id, href, rendered_rows: rows.length,
      snapshot_declared: selected.has_snapshot, clip_declared: selected.has_clip });
    if (selected.has_snapshot) {
      const image = detail.locator(".alert-evidence img, img.behavior-evidence").first();
      await expect.poll(() => image.evaluate(image => image.complete && image.naturalWidth > 0).catch(() => false), { timeout: 9000 }).toBe(true);
      entry.snapshot_decoded = true;
    }
    await page.screenshot({ path: path.join(output, source + "-detail.png") });
    if (selected.has_clip) {
      await detail.getByRole("tab", { name: "Clip bằng chứng", exact: true }).click();
      entry.clip = await playAndSeek(detail.locator("video"));
      const clipResource = source === "security_event" ? `/events/${selected.subject_id}/clip`
        : `/behavior-occurrences/${selected.subject_id}/media/clip`;
      const range = await get(clipResource, { Range: "bytes=0-15" });
      assert.equal(range.status(), 206, "Evidence clip does not support Range"); entry.range_status = 206;
    } else proof.limitations.push(`${source} ${selected.subject_id}: clip was not ready at check time.`);
    await page.getByRole("button", { name: "English", exact: true }).click();
    await expect(page.getByRole("region", { name: "Alert detail", exact: true }).locator("h2")).toBeVisible();
    assert(page.url().includes(selected.subject_id), "Language change altered the selected subject");
    await page.getByRole("button", { name: "Tiếng Việt", exact: true }).click();
  }
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(deployment.origin + "/live");
  await expect(page.getByRole("heading", { name: "Giám sát trực tiếp", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Full · Tất cả camera", exact: true }).click();
  await verifyGeometry(cameras.length);
  proof.mobile = await page.evaluate(() => ({ width: innerWidth, document_width: document.documentElement.scrollWidth }));
  assert(proof.mobile.document_width <= proof.mobile.width + 1, "Horizontal overflow on mobile");
  await page.screenshot({ path: path.join(output, "mobile-live.png"), fullPage: true });
  assert.deepEqual(failures, []); proof.page_errors = failures;
  proof.completed_at = new Date().toISOString(); proof.passed = true;
  await fs.writeFile(path.join(output, "result.json"), JSON.stringify(proof, null, 2) + "\n");
  console.log("PASS read-only individual-alerts browser verification: " + output);
} catch (error) {
  proof.passed = false; proof.error = safeError(error); proof.page_errors = failures;
  await fs.writeFile(path.join(output, "result.json"), JSON.stringify(proof, null, 2) + "\n");
  if (page && !page.isClosed()) await page.screenshot({ path: path.join(output, "failure.png"), fullPage: true }).catch(() => {});
  console.error("FAIL read-only release verification; inspect " + path.join(output, "result.json"));
  process.exitCode = 1;
} finally {
  clearTimeout(deadline);
  if (browser) await browser.close();
}
