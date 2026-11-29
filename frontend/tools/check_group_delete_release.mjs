import fs from "node:fs/promises";
import path from "node:path";
import {chromium,expect} from "@playwright/test";

const mode=process.argv[2] ?? "live";
if(!["paused","live","evidence"].includes(mode))throw Error("Use paused, live or evidence");
const root=path.resolve(import.meta.dirname,"../..");
const folder=(await fs.readFile(path.join(root,"infra/.runtime/group-delete-release/current.txt"),"utf8")).replace(/^\uFEFF/,"").trim();
const release=JSON.parse(await fs.readFile(path.join(folder,"manifest.json"),"utf8"));
if(release.project!=="fa26ai42-wall-preview"||!release.approval_keep_media)throw Error("Approved fixed release required");
const env=Object.fromEntries((await fs.readFile(path.join(folder,"source-private.env"),"utf8")).split(/\r?\n/).filter(Boolean).map(line=>{const at=line.indexOf("=");return [line.slice(0,at),line.slice(at+1)];}));
const browser=await chromium.launch({channel:"chrome"});
try {
  const page=await browser.newPage({viewport:{width:1600,height:1080}}),errors=[],blocked=[];
  page.on("pageerror",error=>errors.push(error.message));
  // Enforce read-only verification, including when a locator or keyboard action is wrong.
  await page.route("**/api/**",async route=>{
    const request=route.request();
    if(!["GET","HEAD"].includes(request.method())&&!request.url().endsWith("/auth/token")){
      blocked.push(request.method()+" "+new URL(request.url()).pathname);return route.abort("blockedbyclient");
    }
    return route.continue();
  });
  await page.goto("http://127.0.0.1:18082/login");
  await page.getByLabel("Tên đăng nhập").fill(env.BOOTSTRAP_ADMIN_USERNAME);await page.getByLabel("Mật khẩu").fill(env.BOOTSTRAP_ADMIN_PASSWORD);
  await page.getByRole("button",{name:"Đăng nhập",exact:true}).click();await expect(page.getByRole("heading",{name:"Tổng quan",exact:true})).toBeVisible();
  if(mode==="evidence"){
    const session=await page.request.post("http://127.0.0.1:18082/api/v1/auth/token",{data:{username:env.BOOTSTRAP_ADMIN_USERNAME,password:env.BOOTSTRAP_ADMIN_PASSWORD}});
    expect(session.ok()).toBe(true);const {access_token}=await session.json();
    const headers={Authorization:`Bearer ${access_token}`};
    const get=async route=>{const response=await page.request.get(`http://127.0.0.1:18082/api/v1${route}`,{headers});expect(response.ok()).toBe(true);return response.json();};
    const groups=await get("/events/groups?chip=all&limit=50");let group,event;
    for(const item of groups.items){
      const occurrences=await get(`/events/groups/${item.group_id}/events?limit=50`);
      const found=occurrences.items.find(row=>row.status==="ended"&&row.clip_path&&row.metadata?.attributes?.evidence);
      if(found){group=item;event=found;break;}
    }
    expect(event).toBeTruthy();
    const snapshot=await page.request.get(`http://127.0.0.1:18082/api/v1/events/${event.event_id}/full-snapshot`,{headers});
    expect(snapshot.status()).toBe(200);expect((await snapshot.body()).subarray(0,2).equals(Buffer.from([255,216]))).toBe(true);
    // End metadata may arrive before the encoder finalizes the same event's MP4.
    // Keep this UUID and wait for readiness, as EvidenceClip does; never accept 404 as success.
    let ranged;const rangeStatuses=[];
    await expect.poll(async()=>{
      ranged=await page.request.get(`http://127.0.0.1:18082/api/v1/events/${event.event_id}/clip`,{headers:{...headers,Range:"bytes=0-1023"}});
      rangeStatuses.push(ranged.status());return ranged.status();
    },{timeout:30000}).toBe(206);
    expect(ranged.status()).toBe(206);expect((await ranged.body()).length).toBe(1024);expect(ranged.headers()["content-range"]).toMatch(/^bytes 0-1023\//);
    await page.goto(`http://127.0.0.1:18082/events?group=${group.group_id}&tab=occurrences`);
    await page.getByRole("button",{name:new RegExp("SK-"+event.event_id.slice(0,8))}).click();
    const detail=page.getByRole("region",{name:"Chi tiết sự kiện"});
    await expect(detail.getByRole("img",{name:"Ảnh toàn khung tại thời điểm sự kiện"})).toBeVisible();
    await expect(detail.getByLabel("Vị trí đối tượng lúc chụp")).toBeVisible();
    await expect(detail.getByRole("definition").filter({hasText:new RegExp("ID "+event.canonical_track_id.split(":").at(-1)+"$")})).toBeVisible();
    await page.getByRole("button",{name:"Xem clip của lần được chọn",exact:true}).click();
    const video=page.getByLabel("Video bằng chứng sự kiện");await expect(video).toBeVisible();
    const playback=await video.evaluate(async element=>{
      element.muted=true;await Promise.race([element.play(),new Promise((_,reject)=>setTimeout(()=>reject(Error("Playback timeout")),15000))]);element.pause();
      await new Promise((resolve,reject)=>{element.addEventListener("seeked",resolve,{once:true});setTimeout(()=>reject(Error("Seek timeout")),15000);element.currentTime=element.duration/2;});
      return {width:element.videoWidth,height:element.videoHeight,duration:element.duration,seekedTo:element.currentTime,readyState:element.readyState};
    });
    expect(playback.width).toBeGreaterThan(0);expect(playback.readyState).toBeGreaterThanOrEqual(2);expect(errors).toEqual([]);expect(blocked).toEqual([]);
    const out=path.join(folder,"browser");await fs.mkdir(out,{recursive:true});await page.screenshot({path:path.join(out,"evidence-playback.png"),fullPage:true});
    await fs.writeFile(path.join(folder,"browser-evidence.json"),JSON.stringify({group_id:group.group_id,event_id:event.event_id,canonical_track_id:event.canonical_track_id,
      full_snapshot_JPEG:true,bbox_visible:true,event_track_ID_matches_API:true,clip_range_status:206,clip_range_bytes:1024,range_status_history:rangeStatuses,playback,page_errors:errors,blocked_writes:blocked,no_data_write:true},null,2));
    console.log("PASS D5 evidence: full JPEG/bbox/original track ID/Range206/Chrome playback and seek; no data writes");
  } else {
  await page.getByRole("link",{name:"Sự kiện",exact:true}).click();
  const list=page.getByRole("list",{name:"Danh sách nhóm cảnh báo"});await expect(list.locator("[data-group-id]").first()).toBeVisible();
  await expect(page.getByRole("button",{name:"Xóa nhóm",exact:true})).toHaveCount(0);
  await list.focus();await page.keyboard.press("j");await page.keyboard.press("k");await page.keyboard.press("Enter");
  await expect(page.getByRole("region",{name:"Chi tiết nhóm cảnh báo"})).toBeVisible();
  const out=path.join(folder,"browser");await fs.mkdir(out,{recursive:true});
  await page.getByRole("button",{name:/Đã xử lý/}).filter({has:page.locator("strong")}).click();
  await expect(list.locator("[data-group-id]").first()).toBeVisible();
  let confirmed=false,groupId;
  for(let index=0;index<await list.locator("[data-group-id]").count();index++){
    const row=list.locator("[data-group-id]").nth(index);await row.locator(".alert-row-open").click();
    const action=page.getByRole("button",{name:"Xóa nhóm",exact:true});await expect(action).toBeVisible();
    if(await action.isEnabled()){
      groupId=await row.getAttribute("data-group-id");await action.click();confirmed=true;break;
    }
  }
  expect(confirmed).toBe(true);
  const dialog=page.getByRole("dialog",{name:"Xóa nhóm cảnh báo?"});await expect(dialog).toBeVisible();
  await expect(dialog.getByRole("button",{name:"Hủy",exact:true})).toBeFocused();
  await expect(dialog).toContainText("Lịch sử");
  await page.screenshot({path:path.join(out,`delete-confirmation-${mode}-desktop.png`),fullPage:true});
  await page.setViewportSize({width:375,height:812});expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  await page.screenshot({path:path.join(out,`delete-confirmation-${mode}-mobile.png`),fullPage:true});
  await page.keyboard.press("Escape");await expect(dialog).toHaveCount(0);
  await expect(list.locator(`[data-group-id="${groupId}"]`)).toHaveCount(1);
  await page.setViewportSize({width:1600,height:1080});await page.screenshot({path:path.join(out,`events-closed-${mode}.png`),fullPage:true});
  await page.getByRole("link",{name:"Cấu hình",exact:true}).click();
  await expect(page.getByLabel("Mức độ Xâm nhập")).toBeVisible();
  await expect(page.getByRole("form",{name:"Form cấu hình"}).getByLabel("Chống nhiễu (giây)")).not.toHaveValue("");
  let cameras=0;
  if(mode==="live"){
    await page.getByRole("link",{name:"Giám sát trực tiếp",exact:true}).click();
    await expect(page.locator(".camera-tile")).toHaveCount(5);
    await expect.poll(()=>page.locator(".latest-camera-frame").evaluateAll(images=>images.filter(img=>img.naturalWidth>0).length),{timeout:30000}).toBe(5);
    cameras=5;await page.screenshot({path:path.join(out,"live-full-five.png"),fullPage:true});
    await page.getByRole("button",{name:"4 camera",exact:true}).click();await expect(page.locator(".camera-tile")).toHaveCount(4);
    await page.getByRole("button",{name:"8 camera",exact:true}).click();await expect(page.locator(".camera-tile")).toHaveCount(5);
    await page.getByRole("button",{name:"Full · Tất cả camera",exact:true}).click();await page.locator(".camera-open").last().click();
    await expect(page.getByRole("complementary",{name:"Hoạt động camera"})).toBeVisible();await expect(page.locator(".camera-tile")).toHaveCount(1);
    await expect(page.getByRole("button",{name:"Xóa nhóm",exact:true})).toHaveCount(0);
    await page.screenshot({path:path.join(out,"live-camera-detail.png"),fullPage:true});
  }
  expect(errors).toEqual([]);expect(blocked).toEqual([]);
  await fs.writeFile(path.join(folder,`browser-${mode}.json`),JSON.stringify({mode,existing_admin_login:true,closed_chip_delete_action:true,cancel_default_focus:true,
    confirmed_delete_sent:false,opened_group_id:groupId,original_row_remains:true,desktop_and_mobile:true,config_values_visible:true,cameras,
    full_1_4_8:mode==="live",Live_has_no_delete_action:mode==="live",blocked_writes:blocked,page_errors:errors},null,2));
  console.log("PASS D5 Chrome",mode,"admin/delete confirmation/cancel; no data writes; cameras",cameras);
  }
} finally {await browser.close();}
