import { chromium } from "@playwright/test";
import { pathToFileURL } from "node:url";
import { resolve } from "node:path";

const targets = process.argv.slice(2);
if (!targets.length) throw new Error("Provide one or more local event clips");
const browser = await chromium.launch({ channel: "chrome", headless: true });
let failed = false;
try {
  for (const target of targets) {
    const page = await browser.newPage();
    await page.goto(pathToFileURL(resolve(target)).href);
    const playback = await page.evaluate(async () => {
      const video = document.querySelector("video");
      if (!video) return { ok: false, reason: "Missing video element" };
      video.muted = true;
      try {
        await Promise.race([
          video.play(),
          new Promise((_, reject) => setTimeout(() => reject(new Error("Playback timeout")), 10000))
        ]);
        video.pause();
        const duration = video.duration;
        await new Promise((resolve, reject) => {
          video.addEventListener("seeked", resolve, { once: true });
          video.addEventListener("error", () => reject(new Error("Seek failed")), { once: true });
          setTimeout(() => reject(new Error("Seek timeout")), 10000);
          video.currentTime = duration / 2;
        });
        return { ok: video.readyState >= 2 && video.videoWidth > 0, duration,
          width: video.videoWidth, height: video.videoHeight, seekedTo: video.currentTime };
      } catch (error) {
        return { ok: false, errorCode: video.error?.code ?? null, reason: String(error.message) };
      }
    });
    console.log(JSON.stringify({ file: resolve(target), ...playback }));
    failed ||= !playback.ok;
    await page.close();
  }
} finally {
  await browser.close();
}
if (failed) process.exitCode = 1;
