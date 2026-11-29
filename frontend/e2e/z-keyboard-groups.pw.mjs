import { expect,test } from "@playwright/test";
import { mkdir } from "node:fs/promises";
const artifacts=process.env.E2E_DIST_DIR?.includes("ui-en-vi") ? `.runtime/ui-en-vi-evidence/${process.env.E2E_RUN_ID}/keyboard` : process.env.E2E_DIST_DIR?.includes("group-delete-d4") ? `../docs-ai/designs/group-delete-d4-20261126/${process.env.E2E_RUN_ID}/keyboard` : "../docs-ai/designs/alerts-review-20261125/task06";
async function login(page) {
  await page.goto("/login");await page.getByLabel("Tên đăng nhập").fill("e2e-guard");await page.getByLabel("Mật khẩu").fill(`e2e-${process.env.E2E_RUN_ID}`);
  await page.getByRole("button",{name:"Đăng nhập",exact:true}).click();await expect(page.getByRole("heading",{name:"Giám sát trực tiếp",exact:true})).toBeVisible();
}
test("keyboard requests confirmation, preserves draft/focus and sends original UUID/revision only after confirming",async({page,request})=>{
  const seeded=await request.post(`${process.env.E2E_BROWSER_API_URL}/_e2e/events/78?notify=false`,{
    headers:{"X-E2E-Run":process.env.E2E_RUN_ID}
  });
  expect(seeded.ok()).toBe(true);
  const patches=[];page.on("request",request=>{if(request.method() === "PATCH" && request.url().includes("/events/groups/")) patches.push({url:request.url(),body:request.postDataJSON()});});
  await login(page);await page.getByRole("link",{name:"Sự kiện",exact:true}).click();
  const list=page.getByRole("list",{name:"Danh sách nhóm cảnh báo"});await expect(list.locator("[data-group-id]").first()).toBeVisible();
  await list.focus();await page.keyboard.press("j");const row=page.locator(".alert-row-open:focus"),id=await row.locator("..").getAttribute("data-group-id");
  expect(id).toMatch(/^[0-9a-f-]{36}$/);await page.keyboard.press("f");
  const dialog=page.getByRole("dialog");await expect(dialog.getByRole("heading",{name:"Đánh dấu báo nhầm"})).toBeVisible();
  const note=dialog.getByLabel("Ghi chú xử lý");await note.pressSequentially("J K A F - kiem tra bang phim");expect(patches).toHaveLength(0);
  await page.keyboard.press("Escape");await expect(dialog).toHaveCount(0);await expect(page.locator(`[data-group-id="${id}"] .alert-row-open`)).toBeFocused();
  await page.getByRole("button",{name:"English",exact:true}).click();
  await page.locator(`[data-group-id="${id}"] .alert-row-open`).focus();
  await page.keyboard.press("f");
  const englishNote=dialog.getByLabel("Handling note");
  await expect(dialog.getByRole("heading",{name:"Mark as false alarm"})).toBeVisible();
  await expect(englishNote).toHaveValue("J K A F - kiem tra bang phim");await page.keyboard.press("Escape");
  await page.keyboard.press("a");await expect(dialog.getByRole("heading",{name:"Resolve group"})).toBeVisible();expect(patches).toHaveLength(0);
  await englishNote.fill("Đã kiểm tra bằng phím tắt");await mkdir(artifacts,{recursive:true});await page.screenshot({path:`${artifacts}/keyboard-confirmation.png`,fullPage:true});
  await page.keyboard.press("Shift+Tab");await expect(dialog.getByRole("button",{name:"Confirm",exact:true})).toBeFocused();await page.keyboard.press("Enter");
  await expect(dialog).toHaveCount(0);expect(patches).toHaveLength(1);expect(patches[0].url).toContain(`/events/groups/${id}`);
  expect(patches[0].body).toMatchObject({handling_status:"resolved",expected_revision:expect.any(Number),expected_pending_count:expect.any(Number),note:"Đã kiểm tra bằng phím tắt",operation_id:expect.stringMatching(/^[0-9a-f-]{36}$/)});
  const englishList=page.getByRole("list",{name:"Alert groups"});
  await page.getByRole("button",{name:/^Handled \d/}).click();await expect(englishList.locator("[data-group-id]").first()).toBeVisible();await englishList.focus();await page.keyboard.press("j");
  await page.keyboard.press("f");await page.keyboard.press("a");await expect(dialog).toHaveCount(0);expect(patches).toHaveLength(1);
  await page.getByRole("link",{name:"Live monitoring",exact:true}).click();const live=page.getByRole("list",{name:"Alert groups"});
  await page.getByRole("button",{name:/^Handled \d/}).click();await expect(live.locator("[data-group-id]").first()).toBeVisible();await live.focus();await page.keyboard.press("j");
  const href=await page.locator(".alert-row-open:focus").getAttribute("href");await page.keyboard.press("Enter");await expect(page).toHaveURL(new RegExp(href.replaceAll("?","\\?")));
});

test("250 groups over cursors keep UUID focus through reorder and safely ignore editing",async({page,request})=>{
  const token=await request.post("/api/v1/auth/token",{data:{username:"e2e-guard",password:`e2e-${process.env.E2E_RUN_ID}`}});
  const headers={Authorization:`Bearer ${(await token.json()).access_token}`};const all=await (await request.get("/api/v1/events/groups?chip=all",{headers})).json();
  const base=await (await request.get(`/api/v1/events/groups/${all.items[0].group_id}`,{headers})).json();
  let rows=Array.from({length:250},(_,i)=>({...base,group_id:`keyboard-${i}`,requested_group_id:`keyboard-${i}`,revision:1,event_count:1,pending_count:1,roi_name:`Vùng ${i}`,first_started_at:"2026-10-28T00:00:00Z",last_started_at:"2026-10-28T00:00:00Z"}));
  await page.route("**/events/groups?*",route=>{const start=Number(new URL(route.request().url()).searchParams.get("cursor") || 0);return route.fulfill({json:{items:rows.slice(start,start+50),next_cursor:start+50<250 ? String(start+50) : null,as_of:new Date().toISOString(),timezone:"Asia/Saigon"}});});
  await page.route("**/events/counts*",route=>route.fulfill({json:{as_of:new Date().toISOString(),timezone:"Asia/Saigon",pending:{group_count:5000,event_count:25000},high:{group_count:5000,event_count:25000},today:{group_count:0,event_count:0},closed:{group_count:0,event_count:0},ongoing:{group_count:0,event_count:0},top_ongoing_group_id:null}}));
  await page.route(/\/events\/groups\/[^/?]+$/,route=>{const id=new URL(route.request().url()).pathname.split("/").pop();return route.fulfill({json:{...base,group_id:id,requested_group_id:id}});});
  await login(page);await page.getByRole("link",{name:"Sự kiện",exact:true}).click();const list=page.getByRole("list",{name:"Danh sách nhóm cảnh báo"});
  const loadMore = page.getByRole("button", { name: "Tải thêm", exact: true });
  for (let count = 50; count <= 250; count += 50) {
    await expect(list.locator("[data-group-id]")).toHaveCount(count);
    if (count === 250) break;
    // Activate only once, while enabled. Reconciliation can disable the button during a pointer click.
    await expect(async () => {
      const clicked = await loadMore.evaluate(button => {
        if (button.disabled) return false;
        button.click();
        return true;
      }, undefined, { timeout: 750 });
      expect(clicked).toBe(true);
    }).toPass({ timeout: 6000 });
  }
  await expect(page.getByText("5000 nhóm · 25000 lần chưa xử lý")).toBeVisible();
  expect(await list.locator("[data-group-id]").evaluateAll(nodes=>new Set(nodes.map(node=>node.dataset.groupId)).size)).toBe(250);
  const target=list.locator('[data-group-id="keyboard-110"] .alert-row-open');await target.focus();await page.keyboard.press("j");
  const focused=list.locator('[data-group-id="keyboard-111"] .alert-row-open');await expect(focused).toBeFocused();
  const at=await focused.boundingBox();const node=await focused.elementHandle();
  const middle=rows.findIndex(row=>row.group_id === "keyboard-111");[rows[middle-1],rows[middle+1]]=[rows[middle+1],rows[middle-1]];rows=rows.map(row=>({...row,revision:2}));
  await expect(list.locator(".alert-row-flash").first()).toBeAttached({timeout:6000});expect(await node.evaluate(element=>element === document.activeElement)).toBe(true);
  expect((await focused.boundingBox()).y).toBeCloseTo(at.y,1);await page.keyboard.press("Enter");
  await expect(focused).toHaveAttribute("aria-pressed","true");
  await mkdir(artifacts,{recursive:true});await page.screenshot({path:`${artifacts}/keyboard-250-cursors.png`,fullPage:true});
  const filter=page.getByLabel("Loại sự kiện");await filter.focus();await page.keyboard.press("f");await expect(page.getByRole("dialog")).toHaveCount(0);
});
