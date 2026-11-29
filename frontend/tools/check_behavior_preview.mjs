import assert from "node:assert/strict";
import fs from "node:fs/promises";
import path from "node:path";
import {chromium,expect} from "@playwright/test";

const root=path.resolve(import.meta.dirname,"..");
const folder=(await fs.readFile(path.join(root,".runtime/behavior-preview-current.txt"),"utf8")).replace(/^\uFEFF/,"").trim();
const manifest=JSON.parse((await fs.readFile(path.join(folder,"preview.json"),"utf8")).replace(/^\uFEFF/,""));
const target=new URL(manifest.url);
assert(manifest.synthetic && target.origin===manifest.url && target.protocol==="http:" && target.hostname==="127.0.0.1"
  && Number(target.port)>=15190 && Number(target.port)<=15210 && /^[a-f0-9]{32}$/.test(manifest.run));
const browser=await chromium.launch({channel:"chrome"});
try {
  const page=await browser.newPage({viewport:{width:1200,height:850}});
  page.setDefaultTimeout(10000);
  const errors=[];
  page.on("pageerror",error=>errors.push(error.message));
  const auth=await page.request.post(`${manifest.url}/api/v1/auth/token`,{data:{username:"e2e-admin",password:`e2e-${manifest.run}`}});
  assert.equal(auth.status(),200);
  await page.addInitScript(token=>sessionStorage.setItem("fa26ai42.access_token",token),(await auth.json()).access_token);
  const liveReady=page.waitForResponse(res=>res.url().includes("live-frame-v2/image") && res.status()===200);
  await page.goto(`${manifest.url}/live`);
  await liveReady;
  const signal=page.getByRole("link",{name:"Hiện diện lâu · 00:01:01"});
  await expect(signal).toBeVisible();
  await expect(page.locator(".latest-camera-frame").first()).toBeVisible();
  await page.screenshot({path:path.join(folder,"behavior-live.png")});
  await signal.click();
  await expect(page.getByRole("heading",{name:"Lịch sử hành vi"})).toBeVisible();
  await expect(page.getByRole("heading",{name:"Hiện diện lâu"})).toBeVisible();
  await page.getByRole("button",{name:"Xem ảnh"}).click();
  await expect(page.getByAltText("Ảnh bằng chứng")).toBeVisible();
  await page.getByRole("button",{name:"Xem clip"}).click();
  const video=page.locator("video");
  await expect(video).toBeVisible();
  await expect.poll(()=>video.evaluate(media=>Number.isFinite(media.duration) && media.duration>0)).toBe(true);
  await video.evaluate(async media=>{
    media.muted=true;
    await media.play();
  });
  await expect.poll(()=>video.evaluate(media=>media.currentTime)).toBeGreaterThan(0);
  const seeked=await video.evaluate(async media=>{
    media.pause();
    const targetTime=media.duration/2;
    if(Math.abs(media.currentTime-targetTime)<0.01) return true;
    const actual=await new Promise(resolve=>{
      media.addEventListener("seeked",()=>resolve(media.currentTime),{once:true});
      media.currentTime=targetTime;
    });
    return Math.abs(actual-targetTime)<0.05;
  });
  assert(seeked);
  const handleButton=page.getByRole("button",{name:"Đã xử lý"});
  if(await handleButton.count()) {
    await handleButton.click();
  }
  await expect(page.getByRole("article").getByText(/Đã xử lý/)).toBeVisible();
  await page.screenshot({path:path.join(folder,"behavior-history.png")});
  await page.goto(`${manifest.url}/admin/config`);
  await page.getByText("Cấu hình hành vi",{exact:true}).click();
  const dwell=page.getByLabel("Thời gian hiện diện (giây)");
  await expect(dwell).toBeVisible();
  const previous=await dwell.inputValue();
  const desired=previous==="62"?"63":"62";
  await dwell.fill(desired);
  await page.getByRole("button",{name:"Lưu cấu hình hành vi"}).click();
  await expect(page.getByText("Đã lưu cấu hình hành vi.")).toBeVisible();
  await expect(dwell).toHaveValue(desired);
  await page.screenshot({path:path.join(folder,"behavior-settings.png")});
  assert.deepEqual(errors,[]);
  await fs.writeFile(path.join(folder,"browser-result.json"),JSON.stringify({passed:true,browser:browser.version(),live_v2:true,
    history:true,evidence_playable:true,handling:true,settings:true,errors},null,2));
  console.log("PASS Chrome behavior preview",folder);
} finally {await browser.close();}
