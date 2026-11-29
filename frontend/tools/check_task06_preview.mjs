import fs from "node:fs/promises";
import path from "node:path";
import { chromium,expect } from "@playwright/test";
const runtime=(await fs.readFile(".runtime/task06-preview-current.txt","utf8")).replace(/^\uFEFF/,"").trim();
const manifest=JSON.parse((await fs.readFile(path.join(runtime,"preview.json"),"utf8")).replace(/^\uFEFF/,""));
if(manifest.url !== "http://127.0.0.1:15186" || manifest.api_url !== "http://127.0.0.1:18006") throw Error("Task 6 test preview only");
const browser=await chromium.launch({channel:"chrome"});
try {
  const page=await browser.newPage({viewport:{width:1600,height:1080}}),errors=[],writes=[];
  page.on("pageerror",error=>errors.push(error.message));page.on("request",request=>{if(request.method()==="PATCH") writes.push(request.url());});
  await page.goto(manifest.url+"/login");await page.getByLabel("Tên đăng nhập").fill(manifest.username);await page.getByLabel("Mật khẩu").fill(manifest.test_password);
  await page.getByRole("button",{name:"Đăng nhập",exact:true}).click();await page.getByRole("link",{name:"Sự kiện",exact:true}).click();
  const list=page.getByRole("list",{name:"Danh sách nhóm cảnh báo"});await expect(list.locator("[data-group-id]").first()).toBeVisible();await list.focus();await page.keyboard.press("j");await page.keyboard.press("k");
  const focused=page.locator(".alert-row-open:focus"),id=await focused.locator("..").getAttribute("data-group-id");
  await page.keyboard.press("f");const dialog=page.getByRole("dialog");await expect(dialog.getByRole("heading",{name:"Đánh dấu báo nhầm"})).toBeVisible();
  await dialog.getByLabel("Ghi chú xử lý").pressSequentially("J K A F");expect(writes).toEqual([]);await page.keyboard.press("Escape");
  await expect(page.locator(`[data-group-id="${id}"] .alert-row-open`)).toBeFocused();await page.keyboard.press("a");
  await expect(dialog.getByRole("heading",{name:"Xử lý cả nhóm"})).toBeVisible();await expect(dialog.getByLabel("Ghi chú xử lý")).toHaveValue("J K A F");
  const out="../docs-ai/designs/alerts-review-20261125/task06";await fs.mkdir(out,{recursive:true});await page.screenshot({path:`${out}/preview-keyboard-confirmation.png`,fullPage:true});
  await page.keyboard.press("Escape");await page.keyboard.press("Enter");await expect(page.locator(`[data-group-id="${id}"] .alert-row-open`)).toHaveAttribute("aria-pressed","true");
  await page.getByRole("link",{name:"Giám sát trực tiếp",exact:true}).click();await expect(page.getByRole("img",{name:"Khung hình mới nhất"})).toBeVisible();
  const live=page.getByRole("list",{name:"Danh sách nhóm cảnh báo"});await expect(live.locator("[data-group-id]").first()).toBeVisible();await live.focus();await page.keyboard.press("j");
  const href=await page.locator(".alert-row-open:focus").getAttribute("href");await page.keyboard.press("Enter");await expect(page).toHaveURL(new RegExp(href.replaceAll("?","\\?")));
  await expect(page.getByRole("heading",{name:/Xâm nhập.*ROI gốc/})).toBeVisible();await page.screenshot({path:`${out}/preview-events-keyboard.png`,fullPage:true});
  expect(writes).toEqual([]);expect(errors).toEqual([]);
  await fs.writeFile(`${out}/preview-check.json`,JSON.stringify({url:manifest.url,api_url:manifest.api_url,chrome:browser.version(),synthetic_media:true,real_test_api:true,guard_login:true,
    keyboard_JK_Enter_AF:true,typing_safe:true,confirmation_required_before_write:true,cancel_restores_focus:true,draft_preserved:true,live_link_original_uuid:true,page_errors:errors},null,2));
  console.log("PASS Task 6 preview: keyboard, confirmation, draft/focus, Live route, no page errors");
} finally {await browser.close();}
