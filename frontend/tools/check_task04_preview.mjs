import fs from "node:fs/promises";
import path from "node:path";
import { chromium } from "@playwright/test";

const runtime=(await fs.readFile(".runtime/task04-preview-current.txt","utf8")).replace(/^\uFEFF/,"").trim();
const manifest=JSON.parse((await fs.readFile(path.join(runtime,"preview.json"),"utf8")).replace(/^\uFEFF/,""));
const browser=await chromium.launch({channel:"chrome"});
try {
  const page=await browser.newPage({viewport:{width:1600,height:1080}});
  const errors=[];page.on("pageerror",error=>errors.push(error.message));
  await page.goto(manifest.url+"/login");await page.getByLabel("Tên đăng nhập").fill(manifest.username);
  await page.getByLabel("Mật khẩu").fill(manifest.test_password);await page.getByRole("button",{name:"Đăng nhập",exact:true}).click();
  await page.getByRole("link",{name:"Sự kiện",exact:true}).click();
  await page.getByRole("img",{name:"Ảnh toàn khung tại thời điểm sự kiện"}).waitFor();
  const artifacts="../docs-ai/designs/alerts-review-20261125/task04";await fs.mkdir(artifacts,{recursive:true});
  await page.screenshot({path:path.join(artifacts,"events-real-test-api.png"),fullPage:true});
  await page.getByRole("link",{name:"Xem camera",exact:true}).click();
  await page.getByRole("complementary",{name:"Hoạt động camera"}).getByRole("heading",{name:"Cảnh báo",exact:true}).waitFor();
  await page.getByRole("img",{name:"Khung hình mới nhất"}).waitFor();
  await page.screenshot({path:path.join(artifacts,"live-real-test-api.png"),fullPage:true});
  await page.getByRole("button",{name:"Đăng xuất",exact:true}).click();
  await page.getByLabel("Tên đăng nhập").fill(manifest.admin_username);await page.getByLabel("Mật khẩu").fill(manifest.test_password);await page.getByRole("button",{name:"Đăng nhập",exact:true}).click();
  await page.getByRole("link",{name:"Cấu hình",exact:true}).click();
  const level=page.getByLabel("Mức độ Xâm nhập");await level.waitFor();
  if(await level.inputValue()!=="HIGH") throw new Error("Fresh preview should default to HIGH");
  await page.screenshot({path:path.join(artifacts,"admin-default-high-preview.png"),fullPage:true});
  if(errors.length) throw new Error(errors.join("\n"));
  await fs.writeFile(path.join(artifacts,"preview-check.json"),JSON.stringify({url:manifest.url,synthetic_media:true,real_test_api:true,login:true,events:true,live:true,admin_default_high:true,page_errors:errors},null,2));
  console.log("PASS isolated Task 4 preview: login, Events, Live, no page errors");
} finally {await browser.close();}
