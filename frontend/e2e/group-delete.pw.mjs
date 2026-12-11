import {expect,test} from "@playwright/test";
import {execFile} from "node:child_process";
import {promisify} from "node:util";
import {randomUUID} from "node:crypto";
import {mkdir,writeFile} from "node:fs/promises";

test("admin deletes closed groups only after confirmation; lost response requires reconciliation",async({page,request})=>{
  test.setTimeout(60000);
  const password=`e2e-${process.env.E2E_RUN_ID}`;
  const session=await request.post("/api/v1/auth/token",{data:{username:"e2e-admin",password}});
  const headers={Authorization:`Bearer ${(await session.json()).access_token}`};
  const python=process.platform==="win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python";
  const fixture=JSON.parse((await promisify(execFile)(python,["scripts/seed_group_delete_browser.py"],{cwd:"../backend",env:process.env,timeout:15000})).stdout.trim());
  const primary=fixture.groups.find(item=>item.name==="primary"),uncertain=fixture.groups.find(item=>item.name==="uncertain");
  async function getGroup(id) {return request.get(`/api/v1/events/groups/${id}`,{headers});}
  async function resolve(id) {
    const response=await getGroup(id);if(response.status()===404) return;
    const group=await response.json();
    if(group.pending_count) expect((await request.patch(`/api/v1/events/groups/${id}`,{headers,data:{operation_id:randomUUID(),expected_revision:group.revision,
      expected_pending_count:group.pending_count,handling_status:"resolved"}})).status()).toBe(200);
  }
  const errors=[],deletes=[];page.on("pageerror",error=>errors.push(error.message));
  page.on("request",request=>{if(request.method()==="DELETE") deletes.push(request);});
  async function login(username) {
    await page.goto("/login");await page.getByLabel("Tên đăng nhập").fill(username);await page.getByLabel("Mật khẩu").fill(password);
    await page.getByRole("button",{name:"Đăng nhập",exact:true}).click();await page.getByRole("link",{name:"Sự kiện",exact:true}).click();
    await page.getByRole("combobox",{name:"Camera",exact:true}).selectOption(fixture.camera_id);
  }
  const row=id=>page.locator(`[data-group-id="${id}"]`);
  const select=async id=>{await row(id).locator(".alert-row-open").click();};
  const artifacts=process.env.E2E_DIST_DIR?.includes("ui-en-vi") ? `.runtime/ui-en-vi-evidence/${process.env.E2E_RUN_ID}/delete` : process.env.E2E_DIST_DIR?.includes("group-delete-d4") ? `../docs-ai/designs/group-delete-d4-20261126/${process.env.E2E_RUN_ID}/delete` : "../docs-ai/designs/group-delete-d3-20261126";await mkdir(artifacts,{recursive:true});
  try {
    await resolve(primary.group_id);await resolve(uncertain.group_id);
    await login("e2e-guard");await page.getByRole("button",{name:/Đã xử lý/}).click();await select(primary.group_id);
    await expect(page.getByRole("button",{name:"Xóa nhóm",exact:true})).toHaveCount(0);
    await page.locator(".session-menu summary").click();
    await page.getByRole("button",{name:"Đăng xuất",exact:true}).click();await login("e2e-admin");
    await expect(page.getByRole("button",{name:"Xóa nhóm",exact:true})).toHaveCount(0);
    await page.getByRole("button",{name:/Đã xử lý/}).click();await select(primary.group_id);
    const detail=await (await getGroup(primary.group_id)).json();
    await page.getByRole("button",{name:"Xóa nhóm",exact:true}).click();
    const dialog=page.getByRole("dialog",{name:"Xóa nhóm cảnh báo?"});
    await expect(dialog).toContainText("2 lần");await expect(dialog).toContainText("Camera thử xóa nhóm");await expect(dialog.getByRole("button",{name:"Hủy",exact:true})).toBeFocused();
    await page.keyboard.press("Shift+Tab");await expect(dialog.getByRole("button",{name:"Xác nhận xóa",exact:true})).toBeFocused();
    await page.keyboard.press("Tab");await expect(dialog.getByRole("button",{name:"Hủy",exact:true})).toBeFocused();
    await page.screenshot({path:`${artifacts}/confirmation-desktop.png`,fullPage:true});
    await page.setViewportSize({width:375,height:812});expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
    await page.screenshot({path:`${artifacts}/confirmation-mobile.png`,fullPage:true});
    await page.keyboard.press("Escape");await expect(dialog).toHaveCount(0);expect(deletes).toHaveLength(0);
    await page.setViewportSize({width:1440,height:1000});
    await page.getByRole("button",{name:"English",exact:true}).click();
    await expect(page.getByRole("button",{name:/^Handled 2/})).toHaveAttribute("aria-pressed","true");
    await expect(row(primary.group_id).locator(".alert-row-open")).toHaveAttribute("aria-pressed","true");
    await page.getByRole("button",{name:"Delete group",exact:true}).click();
    const englishDialog=page.getByRole("dialog",{name:"Delete alert group?"});
    await expect(englishDialog).toContainText("2 occurrences");
    await expect(englishDialog.getByRole("button",{name:"Cancel",exact:true})).toBeFocused();
    await page.screenshot({path:`${artifacts}/confirmation-en.png`,fullPage:true});
    const list=page.getByRole("list",{name:"Danh sách nhóm cảnh báo"});
    const englishList=page.getByRole("list",{name:"Alert groups"});
    const listBefore=await englishList.boundingBox();
    await englishDialog.getByRole("button",{name:"Confirm deletion",exact:true}).click();
    await expect(row(primary.group_id)).toHaveCount(0);expect(deletes).toHaveLength(1);
    await expect(page.locator(".alert-panel-status")).toContainText("Group removed from the list.");
    await expect(page.locator(".alert-panel-status")).toHaveAttribute("aria-live","polite");
    expect(await englishList.boundingBox()).toEqual(listBefore);
    await page.getByRole("button",{name:"Tiếng Việt",exact:true}).click();
    await expect(page.locator(".alert-panel-status")).toContainText("Đã xóa nhóm khỏi danh sách.");
    expect(deletes[0].url()).toContain(`/events/groups/${primary.group_id}`);expect(deletes[0].headers()["if-match"]).toBe(`"${detail.revision}"`);expect(deletes[0].postData()).toBeNull();
    expect((await getGroup(primary.group_id)).status()).toBe(404);
    expect((await request.get(`/api/v1/events/${primary.event_ids[0]}`,{headers})).status()).toBe(200);
    await expect(page.getByRole("button",{name:/Đã xử lý 1/})).toBeVisible();
    await select(uncertain.group_id);let commitLost=false;
    await page.route(`**/events/groups/${uncertain.group_id}`,async route=>{
      if(route.request().method()!=="DELETE") return route.continue();
      expect((await route.fetch()).status()).toBe(204);commitLost=true;await route.abort("failed");
    });
    await page.getByRole("button",{name:"Xóa nhóm",exact:true}).click();await dialog.getByRole("button",{name:"Xác nhận xóa",exact:true}).click();
    await expect(dialog.getByRole("button",{name:"Kiểm tra trạng thái",exact:true})).toBeVisible();expect(commitLost).toBe(true);
    expect(deletes).toHaveLength(2);await dialog.getByRole("button",{name:"Kiểm tra trạng thái",exact:true}).click();
    await expect(dialog).toHaveCount(0);await expect(row(uncertain.group_id)).toHaveCount(0);expect(deletes).toHaveLength(2);
    await expect(page.getByRole("button",{name:/Đã xử lý 0/})).toBeVisible();await expect(page.getByRole("list",{name:"Danh sách nhóm cảnh báo"})).toBeFocused();
    await page.screenshot({path:`${artifacts}/deleted-reconciled.png`,fullPage:true});expect(errors).toEqual([]);
    await writeFile(`${artifacts}/browser-result.json`,JSON.stringify({run_id:process.env.E2E_RUN_ID,synthetic_fixture:true,production_touched:false,
      role_tab_guard:true,cancel_default_focus:true,focus_trap:true,desktop_mobile:true,DELETEs:deletes.length,If_Match_original_revision:true,
      response_lost_after_commit_reconciled:true,no_automatic_delete_retry:true,counters_and_selection:true,event_history_preserved:true,page_errors:errors},null,2));
  } finally {
    await page.unrouteAll({behavior:"wait"});
    // Only synthetic UUIDs created by this helper, never application data.
    for(const item of fixture.groups) {
      await resolve(item.group_id);const response=await getGroup(item.group_id);if(response.status()===404) continue;
      const group=await response.json();expect((await request.delete(`/api/v1/events/groups/${item.group_id}`,{headers:{...headers,"If-Match":`"${group.revision}"`}})).status()).toBe(204);
    }
  }
});
