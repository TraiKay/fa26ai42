import fs from "node:fs/promises";
import path from "node:path";
import { chromium,expect } from "@playwright/test";
const mode=process.argv[2] || "live";
if(!["paused","live"].includes(mode)) throw Error("Use paused or live");
const folder=(await fs.readFile("../infra/.runtime/alerts-cutover/current.txt","utf8")).replace(/^\uFEFF/,"").trim();
const release=JSON.parse(await fs.readFile(path.join(folder,"approved-release.json"),"utf8"));
if(!release.approval_received || release.choice !== "keep_media") throw Error("Approved cutover required");
const env=Object.fromEntries((await fs.readFile(path.join(folder,"source-schema-private.env"),"utf8")).split(/\r?\n/).filter(Boolean).map(line=>{const at=line.indexOf("=");return [line.slice(0,at),line.slice(at+1)];}));
const browser=await chromium.launch({channel:"chrome"});
try {
  const page=await browser.newPage({viewport:{width:1600,height:1080}}),errors=[],writes=[];
  page.on("pageerror",error=>errors.push(error.message));page.on("request",request=>{
    if(!["GET","HEAD"].includes(request.method()) && !request.url().endsWith("/auth/token")) writes.push(request.method()+" "+request.url());
  });
  await page.goto("http://127.0.0.1:18082/login");await page.getByLabel("Tên đăng nhập").fill(env.BOOTSTRAP_ADMIN_USERNAME);
  await page.getByLabel("Mật khẩu").fill(env.BOOTSTRAP_ADMIN_PASSWORD);await page.getByRole("button",{name:"Đăng nhập",exact:true}).click();
  await expect(page.getByRole("heading",{name:"Tổng quan",exact:true})).toBeVisible();
  await page.getByRole("link",{name:"Sự kiện",exact:true}).click();const list=page.getByRole("list",{name:"Danh sách nhóm cảnh báo"});
  await expect(list.locator("[data-group-id]").first()).toBeVisible();await list.focus();await page.keyboard.press("j");await page.keyboard.press("k");await page.keyboard.press("Enter");
  await expect(page.getByRole("region",{name:"Chi tiết nhóm cảnh báo"})).toBeVisible();
  let clipPlayback;
  if(mode === "live") {
    await expect(page.getByRole("img",{name:"Ảnh toàn khung tại thời điểm sự kiện"})).toBeVisible({timeout:30000});
    await expect(page.getByRole("region",{name:"Chi tiết nhóm cảnh báo"}).getByLabel("Vị trí đối tượng lúc chụp")).toBeVisible();
    await page.getByRole("tab",{name:"Clip bằng chứng",exact:true}).click();
    const video=page.getByLabel("Video bằng chứng sự kiện");
    await expect(video).toBeVisible({timeout:30000});
    clipPlayback=await video.evaluate(async element=>{
      element.muted=true;
      await Promise.race([element.play(),new Promise((_,reject)=>setTimeout(()=>reject(Error("Playback timeout")),15000))]);
      element.pause();
      await new Promise((resolve,reject)=>{
        element.addEventListener("seeked",resolve,{once:true});
        setTimeout(()=>reject(Error("Seek timeout")),15000);
        element.currentTime=element.duration/2;
      });
      return {width:element.videoWidth,height:element.videoHeight,duration:element.duration,seekedTo:element.currentTime,readyState:element.readyState};
    });
    expect(clipPlayback.width).toBeGreaterThan(0);expect(clipPlayback.readyState).toBeGreaterThanOrEqual(2);
  }
  await expect(page.getByRole("button",{name:"Bật âm báo",exact:true})).toHaveAttribute("aria-pressed","false");
  const out=path.join(folder,"browser");await fs.mkdir(out,{recursive:true});await page.screenshot({path:path.join(out,`events-${mode}.png`),fullPage:true});
  await page.getByRole("link",{name:"Cấu hình",exact:true}).click();
  await expect(page.getByLabel("Mức độ Xâm nhập")).toHaveValue("HIGH");await expect(page.getByLabel("Mức độ Vi phạm vùng cấm")).toHaveValue("HIGH");
  await expect(page.getByLabel("Mức độ Lảng vảng")).toHaveValue("HIGH");
  await expect(page.getByLabel("Tín hiệu cảnh báo")).toHaveCount(0);
  let cameraCount=0;
  if(mode === "live") {
    await page.getByRole("link",{name:"Giám sát trực tiếp",exact:true}).click();
    await expect(page.locator(".camera-tile")).toHaveCount(5);await expect(page.getByRole("img",{name:"Khung hình mới nhất"})).toHaveCount(5,{timeout:30000});
    await expect.poll(()=>page.locator(".latest-camera-frame").evaluateAll(images=>images.filter(img=>img.naturalWidth>0).length),{timeout:30000}).toBe(5);
    cameraCount=5;await page.screenshot({path:path.join(out,"live-full-five-videos.png"),fullPage:true});
    await page.getByRole("button",{name:"4 camera",exact:true}).click();await expect(page.locator(".camera-tile")).toHaveCount(4);
    await page.getByRole("button",{name:"8 camera",exact:true}).click();await expect(page.locator(".camera-tile")).toHaveCount(5);
    await page.getByRole("button",{name:"Full · Tất cả camera",exact:true}).click();
    const last=page.locator(".camera-open").last();await last.click();await expect(page.getByRole("complementary",{name:"Hoạt động camera"})).toBeVisible();
    await expect(page.getByRole("complementary",{name:"Hoạt động camera"}).locator("[data-group-id]").first()).toBeVisible({timeout:30000});
    await expect(page.getByRole("img",{name:"Khung hình mới nhất"})).toHaveCount(1);
    await page.screenshot({path:path.join(out,"live-camera-five-detail.png"),fullPage:true});
    await page.setViewportSize({width:375,height:812});expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
    await page.screenshot({path:path.join(out,"live-mobile.png"),fullPage:true});
  }
  expect(errors).toEqual([]);expect(writes).toEqual([]);
  await fs.writeFile(path.join(folder,`browser-${mode}-check.json`),JSON.stringify({mode,url:"http://127.0.0.1:18082",real_existing_user_login:true,
    grouped_events:true,keyboard_navigation:true,manual_levels_high:true,sound_default_off:true,admin_no_attention:true,camera_count:cameraCount,
    full_1_4_8_checked:mode === "live",JPEGs_decoded:cameraCount,full_frame_bbox:mode === "live",clip_playback:clipPlayback,no_handling_or_config_write:true,page_errors:errors},null,2));
  console.log(`PASS approved 18082 browser ${mode}: login, grouped events, keyboard, config${mode === "live" ? ", five videos and Full/1/4/8" : ""}`);
} finally {await browser.close();}
