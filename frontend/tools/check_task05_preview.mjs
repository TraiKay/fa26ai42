import fs from "node:fs/promises";
import path from "node:path";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { chromium,expect } from "@playwright/test";

const runtime=(await fs.readFile(".runtime/task05-preview-current.txt","utf8")).replace(/^\uFEFF/,"").trim();
const manifest=JSON.parse((await fs.readFile(path.join(runtime,"preview.json"),"utf8")).replace(/^\uFEFF/,""));
if(manifest.url !== "http://127.0.0.1:15185") throw new Error("Unexpected preview URL");
const browser=await chromium.launch({channel:"chrome"});
try {
  const page=await browser.newPage({viewport:{width:1600,height:1080}}),errors=[];
  page.on("pageerror",error=>errors.push(error.message));
  await page.addInitScript(()=>{
    window.testTones=0;
    window.AudioContext=class {
      state="suspended";currentTime=0;destination={};async resume(){this.state="running";}async close(){this.state="closed";}
      createGain(){return {connect(){},disconnect(){},gain:{setValueAtTime(){},exponentialRampToValueAtTime(){}}};}
      createOscillator(){return {connect(){},disconnect(){},start(){window.testTones++;},stop(){queueMicrotask(()=>this.onended?.());}};}
    };
  });
  async function login(username) {
    await page.goto(manifest.url+"/login");await page.getByLabel("Tên đăng nhập").fill(username);
    await page.getByLabel("Mật khẩu").fill(manifest.test_password);await page.getByRole("button",{name:"Đăng nhập",exact:true}).click();
    await expect(page.getByRole("heading",{name:"Tổng quan",exact:true})).toBeVisible();
  }
  await login(manifest.username);await page.getByRole("link",{name:"Sự kiện",exact:true}).click();
  await expect(page.locator(".alert-panel-status")).toContainText("lần chưa xử lý");
  await expect(page.getByRole("button",{name:"Bật âm báo",exact:true})).toHaveAttribute("aria-pressed","false");
  await page.getByRole("button",{name:"Bật âm báo",exact:true}).click();
  await promisify(execFile)(process.execPath,["tools/demo_task05_attention.mjs","CRITICAL"]);
  const cue=page.getByRole("button",{name:"Nghiêm trọng mới · Xem ngay",exact:true});await expect(cue).toBeVisible();
  await expect.poll(()=>page.evaluate(()=>window.testTones)).toBe(1);
  const artifacts="../docs-ai/designs/alerts-review-20261125/task05";await fs.mkdir(artifacts,{recursive:true});
  await page.screenshot({path:path.join(artifacts,"preview-events-critical.png"),fullPage:true});await cue.click();
  await page.getByRole("link",{name:"Giám sát trực tiếp",exact:true}).click();
  await expect(page.getByRole("img",{name:"Khung hình mới nhất"})).toBeVisible();
  await expect(page.locator(".alert-panel-status")).toContainText("lần chưa xử lý");
  await expect(page.getByRole("button",{name:"Bật âm báo",exact:true})).toBeVisible();
  await promisify(execFile)(process.execPath,["tools/demo_task05_attention.mjs","HIGH"]);
  await expect(page.locator(".camera-attention-ring")).toHaveAttribute("data-risk","HIGH");await expect(cue).toHaveCount(0);
  await page.screenshot({path:path.join(artifacts,"preview-live-high.png"),fullPage:true});
  await page.getByRole("button",{name:"Đăng xuất",exact:true}).click();await login(manifest.admin_username);
  await page.getByRole("link",{name:"Cấu hình",exact:true}).click();await expect(page.getByLabel("Mức độ Xâm nhập")).toHaveValue("HIGH");
  await expect(page.getByLabel("Tín hiệu cảnh báo")).toHaveCount(0);expect(errors).toEqual([]);
  await fs.writeFile(path.join(artifacts,"preview-check.json"),JSON.stringify({url:manifest.url,api_url:manifest.api_url,
    synthetic_media:true,real_test_api:true,guard_login:true,admin_login:true,initial_sound_off:true,sound_instrumented_not_physical_speaker:true,
    three_critical_events_one_tone:true,high_occurrence_in_historical_critical_group_no_false_critical:true,page_errors:errors},null,2));
  console.log("PASS Task 5 preview: login, critical cue, opt-in audio calls, HIGH camera ring, admin isolation");
} finally {await browser.close();}
