import fs from "node:fs/promises";
import path from "node:path";
import {chromium,expect} from "@playwright/test";

const folder=(await fs.readFile(".runtime/group-delete-preview-current.txt","utf8")).replace(/^\uFEFF/,"").trim();
const manifest=JSON.parse((await fs.readFile(path.join(folder,"preview.json"),"utf8")).replace(/^\uFEFF/,""));
const fixture=JSON.parse((await fs.readFile(path.join(folder,"fixture.json"),"utf8")).replace(/^\uFEFF/,""));
if(manifest.url!=="http://127.0.0.1:15187"||manifest.api_url!=="http://127.0.0.1:18007"||!manifest.synthetic) throw Error("Test preview only");
const browser=await chromium.launch({channel:"chrome"});
try {
  const errors=[],writes=[];
  for(const [username,admin] of [[manifest.admin_username,true],[manifest.guard_username,false]]) {
    const context=await browser.newContext({viewport:{width:1440,height:1000}}),page=await context.newPage();
    page.on("pageerror",error=>errors.push(error.message));page.on("request",request=>{
      if(!["GET","HEAD"].includes(request.method())&&!request.url().endsWith("/auth/token")) writes.push(request.method()+" "+request.url());
    });
    await page.goto(manifest.url+"/login");await page.getByLabel("Tên đăng nhập").fill(username);await page.getByLabel("Mật khẩu").fill(manifest.test_password);
    await page.getByRole("button",{name:"Đăng nhập",exact:true}).click();await page.getByRole("link",{name:"Sự kiện",exact:true}).click();
    await page.getByRole("combobox",{name:"Camera",exact:true}).selectOption(fixture.camera_id);await page.getByRole("button",{name:/Đã xử lý/}).click();
    const id=fixture.groups.find(item=>item.name==="primary").group_id;await page.locator(`[data-group-id="${id}"] .alert-row-open`).click();
    const button=page.getByRole("button",{name:"Xóa nhóm",exact:true});
    if(admin) {
      await button.click();const dialog=page.getByRole("dialog",{name:"Xóa nhóm cảnh báo?"});
      await expect(dialog).toContainText("2 lần");await expect(dialog.getByRole("button",{name:"Hủy",exact:true})).toBeFocused();
      await page.screenshot({path:path.join(folder,"admin-confirmation.png"),fullPage:true});
      await page.keyboard.press("Escape");await expect(dialog).toHaveCount(0);
    } else {await expect(button).toHaveCount(0);}
    await context.close();
  }
  expect(errors).toEqual([]);expect(writes).toEqual([]);
  await fs.writeFile(path.join(folder,"readonly-check.json"),JSON.stringify({url:manifest.url,admin_guard_login:true,admin_only_delete_button:true,
    real_test_API:true,confirmation_count:true,cancel_default:true,no_confirmed_delete:true,no_mutation: true,page_errors:errors},null,2));
  console.log("PASS D3 preview: admin/guard, closed group, confirmation/cancel; no data changes");
} finally {await browser.close();}
