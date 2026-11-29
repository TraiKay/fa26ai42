import fs from "node:fs/promises";
import path from "node:path";
import {chromium,expect} from "@playwright/test";
const root=path.resolve(import.meta.dirname,"../..");
const folder=(await fs.readFile(path.join(root,"ai-worker/.runtime/coordattn-release-current.txt"),"utf8")).replace(/^\uFEFF/,"").trim();
const privateFolder=(await fs.readFile(path.join(root,"infra/.runtime/group-delete-release/current.txt"),"utf8")).replace(/^\uFEFF/,"").trim();
const env=Object.fromEntries((await fs.readFile(path.join(privateFolder,"source-private.env"),"utf8")).split(/\r?\n/).filter(Boolean).map(line=>{const at=line.indexOf("=");return [line.slice(0,at),line.slice(at+1)];}));
const browser=await chromium.launch({channel:"chrome"});
try{
  const page=await browser.newPage({viewport:{width:1600,height:1080}}),errors=[],blocked=[];
  page.on("pageerror",error=>errors.push(error.message));
  await page.route("**/api/**",route=>{
    const request=route.request();
    if(!["GET","HEAD"].includes(request.method())&&!request.url().endsWith("/auth/token")){
      blocked.push(request.method()+" "+new URL(request.url()).pathname);return route.abort("blockedbyclient");
    }
    return route.continue();
  });
  await page.addInitScript(()=>{
    window.modelTrackLabels=[];const fill=CanvasRenderingContext2D.prototype.fillText;
    CanvasRenderingContext2D.prototype.fillText=function(text,...args){
      if(text.includes(" · ID ")){window.modelTrackLabels.push(text);if(window.modelTrackLabels.length>100)window.modelTrackLabels.shift();}
      return fill.call(this,text,...args);
    };
  });
  await page.goto("http://127.0.0.1:18082/login");await page.getByLabel("Tên đăng nhập").fill(env.BOOTSTRAP_ADMIN_USERNAME);await page.getByLabel("Mật khẩu").fill(env.BOOTSTRAP_ADMIN_PASSWORD);
  await page.getByRole("button",{name:"Đăng nhập",exact:true}).click();await expect(page.getByRole("heading",{name:"Tổng quan",exact:true})).toBeVisible();
  await page.getByRole("link",{name:"Giám sát trực tiếp",exact:true}).click();
  await expect(page.locator(".camera-tile")).toHaveCount(5);
  await expect.poll(()=>page.locator(".latest-camera-frame").evaluateAll(images=>images.filter(img=>img.naturalWidth>0).length),{timeout:30000}).toBe(5);
  await expect.poll(()=>page.evaluate(()=>window.modelTrackLabels.length),{timeout:30000}).toBeGreaterThan(0);
  const out=path.join(folder,"browser");await fs.mkdir(out,{recursive:true});await page.screenshot({path:path.join(out,"full-five-new-model.png"),fullPage:true});
  await page.getByRole("button",{name:"4 camera",exact:true}).click();await expect(page.locator(".camera-tile")).toHaveCount(4);
  await page.getByRole("button",{name:"8 camera",exact:true}).click();await expect(page.locator(".camera-tile")).toHaveCount(5);
  await page.getByRole("button",{name:"Full · Tất cả camera",exact:true}).click();await page.locator(".camera-open").last().click();
  await expect(page.locator(".camera-tile")).toHaveCount(1);await expect(page.getByRole("complementary",{name:"Hoạt động camera"})).toBeVisible();
  await expect(page.locator(".live-camera-overlay")).toHaveCount(1);await page.screenshot({path:path.join(out,"camera-five-new-model.png"),fullPage:true});
  await page.setViewportSize({width:375,height:812});expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  await page.screenshot({path:path.join(out,"mobile-new-model.png"),fullPage:true});
  expect(errors).toEqual([]);expect(blocked).toEqual([]);
  const labels=await page.evaluate(()=>[...new Set(window.modelTrackLabels)]);
  await fs.writeFile(path.join(folder,"browser-live.json"),JSON.stringify({passed:true,browser:browser.version(),five_JPEGs:true,Full_1_4_8:true,
    overlay_and_track_labels:true,track_label_samples:labels.slice(0,20),mobile375_no_overflow:true,blocked_writes:blocked,page_errors:errors,no_config_or_handling_write:true},null,2));
  console.log("PASS model Live UI: five JPEGs, tracking labels, Full/1/4/8, camera detail and mobile; no data writes");
}finally{await browser.close();}
