import assert from "node:assert/strict";
import fs from "node:fs/promises";
import path from "node:path";
import { chromium, expect } from "@playwright/test";

const parent = path.resolve(import.meta.dirname, "../../infra/.runtime/behavior-rule-check");
const folder = (await fs.readFile(path.join(parent, "current.txt"), "utf8")).trim();
assert.equal(path.dirname(path.resolve(folder)), parent);
const result = JSON.parse(await fs.readFile(path.join(folder, "result.json"), "utf8"));
const origin = new URL(result.origin);
assert.equal(origin.hostname, "127.0.0.1");
assert.notEqual(origin.port, "18082");
assert.match(result.project, /^fa26ai42-rule-check-[0-9a-f]{10}$/);
const privateEnv = await fs.readFile(path.join(folder, "test-private.env"), "utf8");
const password = privateEnv.match(/^BOOTSTRAP_ADMIN_PASSWORD=([a-f0-9]+)\r?$/m)?.[1];
assert(password);
const output = path.join(folder, "chrome-" + Date.now());
await fs.mkdir(output);

const browser = await chromium.launch({ channel: "chrome" });
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 960 } });
  const errors = [];
  const mutations = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.route("**/api/**", async route => {
    const request = route.request();
    if (["GET", "HEAD"].includes(request.method()) || request.url() === origin.origin + "/api/v1/auth/token") {
      return route.continue();
    }
    mutations.push(request.method() + " " + new URL(request.url()).pathname);
    return route.abort("blockedbyclient");
  });
  await page.goto(new URL("/login", origin).href);
  await page.getByLabel("Tên đăng nhập").fill("behavior-rule-check");
  await page.getByLabel("Mật khẩu").fill(password);
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login(?:\?|$)/);
  const proof = {};
  for (const [key, label] of [["near-open", "Người ở gần xe"], ["group-still", "Tụ tập tại chỗ"]]) {
    const { occurrence_id } = result.positives[key];
    await page.goto(new URL("/events?view=behaviors&occurrence=" + occurrence_id, origin).href);
    await expect(page.getByRole("heading", { name: "Lịch sử hành vi" })).toBeVisible();
    const article = page.getByRole("article");
    await expect(article).toContainText(label);
    await article.getByRole("button", { name: "Xem ảnh", exact: true }).click();
    await expect(article.getByAltText("Ảnh bằng chứng")).toBeVisible();
    await article.getByRole("button", { name: "Xem clip", exact: true }).click();
    const video = article.locator("video");
    await expect.poll(() => video.evaluate(element => element.duration || 0), { timeout: 15000 }).toBeGreaterThan(0);
    await video.evaluate(async element => {
      element.muted = true;
      await element.play();
    });
    await expect.poll(() => video.evaluate(element => element.currentTime)).toBeGreaterThan(0);
    proof[key] = await video.evaluate(async element => {
      element.pause();
      await new Promise((resolve, reject) => {
        setTimeout(() => reject(Error("Behavior evidence seek timed out")), 15000);
        element.addEventListener("seeked", resolve, { once: true });
        element.currentTime = element.duration / 2;
      });
      return { duration: element.duration, seekedTo: element.currentTime, width: element.videoWidth };
    });
    assert(proof[key].width > 0 && proof[key].seekedTo > 0);
    await page.screenshot({ path: path.join(output, key + ".png") });
  }
  assert.deepEqual(errors, []);
  assert.deepEqual(mutations, []);
  await fs.writeFile(path.join(output, "result.json"), JSON.stringify(proof, null, 2) + "\n");
  console.log("PASS Chrome played and sought both behavior clips", output);
} finally {
  await browser.close();
}
