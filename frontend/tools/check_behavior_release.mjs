import assert from "node:assert/strict";
import fs from "node:fs/promises";
import path from "node:path";
import { chromium, expect } from "@playwright/test";

const root = path.resolve(import.meta.dirname, "../..");
const read = async file => (await fs.readFile(file, "utf8")).replace(/^\uFEFF/, "");
const folder = (await read(path.join(root, "infra/.runtime/behavior-release/prepared.txt"))).trim();
const release = JSON.parse(await read(path.join(root, "infra/.runtime/frontend-release-current.json")));
assert.equal(release.project, "fa26ai42-wall-preview");
assert.equal(release.DB_revision, "e15e20261128");
assert.equal(release.behavior_release_run, path.basename(folder));
const d5Folder = (await read(path.join(root, "infra/.runtime/group-delete-release/current.txt"))).trim();
const privateEnv = await read(path.join(d5Folder, "source-private.env"));
const credentials = Object.fromEntries(privateEnv.split(/\r?\n/).filter(line => line.includes("=")).map(line => {
  const at = line.indexOf("=");
  return [line.slice(0, at), line.slice(at + 1)];
}));
const origin = "http://127.0.0.1:18082";
const output = path.join(folder, "chrome-" + Date.now());
await fs.mkdir(output);
const browser = await chromium.launch({ channel: "chrome" });

async function playAndSeek(video) {
  await expect(video).toBeVisible();
  await expect.poll(() => video.evaluate(media => media.duration || 0), { timeout: 20000 }).toBeGreaterThan(0);
  await video.evaluate(async media => { media.muted = true; await media.play(); });
  await expect.poll(() => video.evaluate(media => media.currentTime)).toBeGreaterThan(0);
  const proof = await video.evaluate(async media => {
    media.pause();
    await new Promise((resolve, reject) => {
      media.addEventListener("seeked", resolve, { once: true });
      setTimeout(() => reject(Error("Clip seek timed out")), 15000);
      media.currentTime = media.duration / 2;
    });
    return { duration: media.duration, seekedTo: media.currentTime, width: media.videoWidth };
  });
  assert(proof.width > 0 && proof.seekedTo > 0);
  return proof;
}

try {
  const page = await browser.newPage({ viewport: { width: 1600, height: 1000 } });
  const failures = [];
  page.on("pageerror", error => failures.push(error.message));
  await page.route("**/api/**", async route => {
    const request = route.request();
    if (["GET", "HEAD"].includes(request.method()) || request.url() === origin + "/api/v1/auth/token") {
      return route.continue();
    }
    failures.push("Unexpected API write " + request.method() + " " + new URL(request.url()).pathname);
    return route.abort("blockedbyclient");
  });
  await page.goto(origin + "/login");
  await page.getByLabel("Tên đăng nhập").fill(credentials.BOOTSTRAP_ADMIN_USERNAME);
  await page.getByLabel("Mật khẩu").fill(credentials.BOOTSTRAP_ADMIN_PASSWORD);
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login(?:\?|$)/);

  const api = route => origin + "/api/v1" + route;
  const auth = await page.request.post(api("/auth/token"), { data: {
    username: credentials.BOOTSTRAP_ADMIN_USERNAME, password: credentials.BOOTSTRAP_ADMIN_PASSWORD,
  } });
  assert(auth.ok());
  const headers = { Authorization: "Bearer " + (await auth.json()).access_token };
  const get = async (route, extra = {}) => page.request.get(api(route), { headers: { ...headers, ...extra } });
  const json = async route => {
    const response = await get(route);
    assert(response.ok(), route + " returned " + response.status());
    return response.json();
  };
  const cameras = (await json("/cameras")).filter(camera => camera.enabled);
  assert(cameras.length >= 1 && cameras.length <= 8);
  await page.goto(origin + "/live");
  const tiles = page.locator(".camera-tile");
  const select = name => page.getByRole("button", { name, exact: true }).click();
  await expect(tiles).toHaveCount(cameras.length);
  await expect.poll(() => page.locator(".latest-camera-frame").evaluateAll(imgs =>
    imgs.filter(img => img.naturalWidth > 0).length), { timeout: 35000 }).toBe(cameras.length);
  await page.screenshot({ path: path.join(output, "live-full.png") });
  for (const count of [1, 4, 8]) {
    await select(count + " camera");
    await expect(tiles).toHaveCount(Math.min(count, cameras.length));
  }
  await select("Full · Tất cả camera");
  await tiles.last().locator(".camera-hit-area").click({ position: { x: 30, y: 30 } });
  await expect(tiles).toHaveCount(1);
  await expect(page.getByRole("complementary", { name: "Hoạt động camera" })).toBeVisible();
  await page.setViewportSize({ width: 375, height: 812 });
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({ path: path.join(output, "live-mobile.png") });
  await page.setViewportSize({ width: 1600, height: 1000 });

  await page.goto(origin + "/events");
  await expect(page.getByRole("list", { name: "Danh sách nhóm cảnh báo" })).toBeVisible();
  await page.getByRole("link", { name: "Hành vi", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Lịch sử hành vi" })).toBeVisible();
  const behavior = await json("/behavior-occurrences?limit=10");
  await page.screenshot({ path: path.join(output, "behavior-history.png") });
  const occurrence = behavior.items.find(item => item.has_snapshot && item.has_clip);
  if (process.argv.includes("--require-behavior-evidence")) assert(occurrence, "No behavior proof is available");
  let newClip = null;
  if (occurrence) {
    await page.goto(origin + "/events?view=behaviors&occurrence=" + occurrence.occurrence_id);
    const article = page.getByRole("article");
    await article.getByRole("button", { name: "Xem ảnh", exact: true }).click();
    await expect(article.getByAltText("Ảnh bằng chứng")).toBeVisible();
    const ranged = await get("/behavior-occurrences/" + occurrence.occurrence_id + "/media/clip", { Range: "bytes=0-1023" });
    assert.equal(ranged.status(), 206);
    assert.equal((await ranged.body()).length, 1024);
    await article.getByRole("button", { name: "Xem clip", exact: true }).click();
    newClip = { ...(await playAndSeek(article.locator("video"))), kind: occurrence.kind, range: 206 };
    await page.screenshot({ path: path.join(output, "behavior-evidence.png") });
  }
  const behaviorConfig = await json("/config-revisions/behaviors?scope=global");
  await page.goto(origin + "/admin/config");
  await page.getByText("Cấu hình hành vi", { exact: true }).click();
  await expect(page.getByLabel("Thời gian hiện diện (giây)", { exact: true }))
    .toHaveValue(String(behaviorConfig.effective_config.presence.threshold_seconds));
  await expect(page.getByRole("button", { name: "Lưu cấu hình hành vi", exact: true })).toBeDisabled();

  let sample = null;
  const groups = await json("/events/groups?chip=all&limit=20");
  for (const group of groups.items) {
    const rows = await json("/events/groups/" + group.group_id + "/events?limit=25");
    for (const event of rows.items.filter(item => item.status === "ended" && item.clip_path
      && item.metadata?.attributes?.evidence)) {
      const frame = await get("/events/" + event.event_id + "/full-snapshot");
      if (!frame.ok() || !(await frame.body()).subarray(0, 2).equals(Buffer.from([0xff, 0xd8]))) continue;
      const ranged = await get("/events/" + event.event_id + "/clip", { Range: "bytes=0-1023" });
      if (ranged.status() === 206 && (await ranged.body()).length === 1024) {
        sample = { group, event };
        break;
      }
    }
    if (sample) break;
  }
  assert(sample, "No historic full snapshot and seekable clip returned");
  const { group, event } = sample;
  await page.goto(origin + "/events?group=" + group.group_id + "&tab=occurrences");
  await page.getByRole("button", { name: new RegExp("SK-" + event.event_id.slice(0, 8)) }).click();
  await expect(page.getByRole("img", { name: "Ảnh toàn khung tại thời điểm sự kiện" })).toBeVisible();
  await page.getByRole("button", { name: "Xem clip của lần được chọn", exact: true }).click();
  const clip = await playAndSeek(page.getByLabel("Video bằng chứng sự kiện"));
  assert.deepEqual(failures, []);
  const report = { liveCameras: cameras.length, layouts: ["Full", 1, 4, 8], mobile: true,
    behaviorHistoryVisible: true, behaviorItemsObserved: behavior.items.length,
    presenceThresholdSeconds: behaviorConfig.effective_config.presence.threshold_seconds,
    behaviorEvidenceClip: newClip, originalEvidenceClip: clip,
    originalEvidenceRange: 206, pageErrors: failures.length };
  await fs.writeFile(path.join(output, "result.json"), JSON.stringify(report, null, 2) + "\n");
  console.log("PASS 18082 Chrome: Live, Hành vi, old full snapshot, playback and seek", output);
} finally {
  await browser.close();
}
