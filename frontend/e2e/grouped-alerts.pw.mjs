import { expect, test } from "@playwright/test";
import { mkdir } from "node:fs/promises";

const password=`e2e-${process.env.E2E_RUN_ID}`;
const artifactTask=process.env.E2E_DIST_DIR?.includes("task06") ? "task06/regression" : process.env.E2E_DIST_DIR?.includes("task05") ? "task05/regression" : process.env.E2E_DIST_DIR?.includes("task04") ? "task04/regression" : "task03";
const artifacts=process.env.E2E_DIST_DIR?.includes("ui-en-vi") ? `.runtime/ui-en-vi-evidence/${process.env.E2E_RUN_ID}/grouped` : process.env.E2E_DIST_DIR?.includes("group-delete-d4") ? `../docs-ai/designs/group-delete-d4-20261126/${process.env.E2E_RUN_ID}/grouped` : `../docs-ai/designs/alerts-review-20261125/${artifactTask}`;
async function login(page) {
  await page.goto("/login");await page.getByLabel("Tên đăng nhập").fill("e2e-guard");await page.getByLabel("Mật khẩu").fill(password);
  await page.getByRole("button",{name:"Đăng nhập",exact:true}).click();await expect(page.getByRole("heading",{name:"Giám sát trực tiếp"})).toBeVisible();
}
test("real backend group actions are atomic and false_alarm remains distinct",async({page,request})=>{
  const response=await request.post("/api/v1/auth/token",{data:{username:"e2e-guard",password}});
  const headers={Authorization:`Bearer ${(await response.json()).access_token}`};
  const groups=await (await request.get("/api/v1/events/groups?chip=pending",{headers})).json();const group=groups.items[0];expect(group).toBeTruthy();
  await login(page);await page.goto(`/events?group=${group.group_id}`);
  await expect(page.getByRole("heading",{name:/Xâm nhập.*ROI gốc/})).toBeVisible();
  await page.getByRole("button",{name:"Báo nhầm cả nhóm",exact:true}).click();
  const dialog=page.getByRole("dialog");await expect(dialog).toContainText(`${group.pending_count} lần chưa xử lý`);
  await dialog.getByLabel("Ghi chú xử lý").fill("Báo nhầm trong bài kiểm thử UI");
  const patch=page.waitForRequest(r=>r.method()==="PATCH" && r.url().endsWith(`/events/groups/${group.group_id}`));
  await dialog.getByRole("button",{name:"Xác nhận",exact:true}).click();const body=(await patch).postDataJSON();
  expect(body.expected_pending_count).toBe(group.pending_count);expect(body.operation_id).toMatch(/^[0-9a-f-]{36}$/);
  await expect(dialog).toHaveCount(0);
  const detail=await (await request.get(`/api/v1/events/groups/${group.group_id}`,{headers})).json();
  expect(detail.pending_count).toBe(0);expect(detail.handling_counts.false_alarm).toBe(group.pending_count);
  expect(detail.handling_counts.dismissed).toBe(group.handling_counts.dismissed);
});

test("contract fixtures: ×100 occupies one row, viewport scroll, full bbox, clip and mobile",async({page,request})=>{
  // Counts/rows are deliberate UI fixtures; media and JWT authorization use the real test API.
  const token=await request.post("/api/v1/auth/token",{data:{username:"e2e-guard",password}});
  const headers={Authorization:`Bearer ${(await token.json()).access_token}`};
  const events=await (await request.get("/api/v1/events",{headers})).json();const event=events.find(row=>row.risk_score===70&&row.metadata.attributes.evidence?.full_snapshot_path);expect(event).toBeTruthy();
  const all=await (await request.get("/api/v1/events/groups?chip=all",{headers})).json();
  const base=await (await request.get(`/api/v1/events/groups/${all.items[0].group_id}`,{headers})).json();
  const group={...base,representative_event_id:event.event_id,representative_event:event,evidence:event.metadata.attributes.evidence,
    camera_name:"CAM 05 · Sân trước",roi_name:"Vùng cổng",event_count:100,pending_count:100,risk_level:"HIGH"};
  const rows=[group,...Array.from({length:8},(_,index)=>({...group,group_id:`fixture-${index}`,event_count:1,pending_count:1,
    roi_name:`Vùng giám sát ${index+1}`,risk_level:["CRITICAL","HIGH","MEDIUM","LOW"][index%4]}))];
  const counts={as_of:new Date().toISOString(),timezone:"Asia/Saigon",pending:{group_count:9,event_count:108},high:{group_count:5,event_count:104},today:{group_count:9,event_count:108},closed:{group_count:0,event_count:0},ongoing:{group_count:0,event_count:0},top_ongoing_group_id:null};
  await page.route("**/events/groups?*",route=>route.fulfill({json:{items:rows,next_cursor:null,as_of:counts.as_of,timezone:counts.timezone}}));
  await page.route("**/events/counts*",route=>route.fulfill({json:counts}));
  await page.route(`**/events/groups/${base.group_id}`,route=>route.fulfill({json:group}));
  await page.route(`**/events/groups/${base.group_id}/events?*`,route=>route.fulfill({json:{group_id:base.group_id,group_revision:group.revision,items:[event],next_cursor:null,as_of:counts.as_of}}));
  await page.setViewportSize({width:1600,height:1080});await login(page);await page.goto(`/events?group=${base.group_id}`);
  const list=page.getByRole("list",{name:"Danh sách nhóm cảnh báo"});await expect(list.locator("li")).toHaveCount(9);
  await expect(list.locator("li").nth(1)).toHaveCSS("background-color","rgb(255, 255, 255)");
  await expect(list.locator("li").nth(1)).toHaveCSS("border-left-color","rgb(226, 75, 74)");
  await expect(list.getByRole("button",{name:/Xâm nhập.*Vùng cổng.*100 lần/})).toHaveCount(1);
  const image=page.getByRole("img",{name:"Ảnh toàn khung tại thời điểm sự kiện"});await expect(image).toBeVisible();await expect.poll(()=>image.evaluate(img=>img.naturalWidth)).toBe(160);
  await expect(page.locator(".alert-detail-body svg")).toHaveAttribute("viewBox","0 0 160 96");
  const visible=await list.evaluate(element=>{const b=element.getBoundingClientRect();return [...element.children].filter(row=>row.getBoundingClientRect().bottom<=Math.min(b.bottom,innerHeight) && row.getBoundingClientRect().top>=Math.max(b.top,0)).length;});expect(visible).toBeGreaterThanOrEqual(8);
  await mkdir(artifacts,{recursive:true});await page.screenshot({path:`${artifacts}/events-1600-fixtures.png`,fullPage:true});
  await page.getByRole("tab",{name:"Các lần (100)"}).click();await page.getByRole("button",{name:/Người · ID 8/}).click();
  await expect(page.getByRole("region",{name:"Chi tiết sự kiện"}).getByRole("definition").filter({hasText:/^Người · ID 8$/})).toBeVisible();
  await page.screenshot({path:`${artifacts}/occurrences-1600-fixtures.png`,fullPage:true});
  await page.getByRole("button",{name:"Xem clip của lần được chọn"}).click();const video=page.getByLabel("Video bằng chứng sự kiện");await expect(video).toBeVisible();
  const playback=await video.evaluate(async element=>{element.muted=true;await element.play();element.pause();await new Promise(resolve=>{element.addEventListener("seeked",resolve,{once:true});element.currentTime=.75;});return {at:element.currentTime,error:element.error};});
  expect(playback.at).toBeCloseTo(.75,1);expect(playback.error).toBeNull();
  await page.getByRole("tab",{name:"Tổng quan",exact:true}).click();
  await page.setViewportSize({width:375,height:812});expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  await page.screenshot({path:`${artifacts}/events-375-fixtures.png`,fullPage:true});
  await page.setViewportSize({width:1280,height:900});await page.goto(`/live?camera=${event.camera_id}`);
  await expect(page.getByRole("complementary",{name:"Hoạt động camera"}).getByRole("link",{name:/Xâm nhập.*Vùng cổng.*100 lần/})).toBeVisible();
  await page.screenshot({path:`${artifacts}/live-1280-fixtures.png`,fullPage:true});
});
