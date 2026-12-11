import { expect,test } from "@playwright/test";
import { readFile,mkdir } from "node:fs/promises";
import { randomUUID } from "node:crypto";

const artifacts=process.env.E2E_DIST_DIR?.includes("ui-en-vi") ? `.runtime/ui-en-vi-evidence/${process.env.E2E_RUN_ID}/attention` : process.env.E2E_DIST_DIR?.includes("group-delete-d4") ? `../docs-ai/designs/group-delete-d4-20261126/${process.env.E2E_RUN_ID}/attention` : `../docs-ai/designs/alerts-review-20261125/${process.env.E2E_DIST_DIR?.includes("task06") ? "task06/regression" : "task05"}`;
async function login(page) {
  await page.goto("/login");await page.getByLabel("Tên đăng nhập").fill("e2e-admin");
  await page.getByLabel("Mật khẩu").fill(`e2e-${process.env.E2E_RUN_ID}`);
  await page.getByRole("button",{name:"Đăng nhập",exact:true}).click();await expect(page.getByRole("heading",{name:"Giám sát trực tiếp"})).toBeVisible();
}

test("real SSE burst, critical outside filter, REST recovery, camera geometry and page-only attention",async({page,request})=>{
  test.setTimeout(60000);
  const errors=[];page.on("pageerror",error=>errors.push(error.message));
  await page.addInitScript(()=>{
    window.testTones=[];window.testAudioCloses=0;window.testStreams={active:0,max:0};
    window.AudioContext=class {
      state="suspended";currentTime=0;destination={};
      async resume(){this.state="running";}
      async close(){this.state="closed";window.testAudioCloses++;}
      createGain(){return {connect(){},disconnect(){},gain:{setValueAtTime(){},exponentialRampToValueAtTime(){}}};}
      createOscillator(){return {connect(){},disconnect(){},start(){window.testTones.push(Date.now());},stop(){queueMicrotask(()=>this.onended?.());}};}
    };
    const original=window.fetch.bind(window);
    window.fetch=(input,init)=>{
      if(!String(input).endsWith("/events/stream")) return original(input,init);
      const drop=new AbortController();let active=true;
      window.testStreams.active++;window.testStreams.max=Math.max(window.testStreams.max,window.testStreams.active);
      const close=()=>{if(active){active=false;window.testStreams.active--;}};
      init.signal.addEventListener("abort",close,{once:true});
      window.addEventListener("attention-drop-stream",()=>{drop.abort();close();},{once:true,signal:init.signal});
      return original(input,{...init,signal:AbortSignal.any([init.signal,drop.signal])}).catch(error=>{close();throw error;});
    };
  });
  const template=JSON.parse(await readFile("../docs/contracts/examples/event-start-v1.json","utf8"));
  // Test-only ingester endpoint, synthetic Event JSON v1; no notification sender or model run.
  async function publish(level="CRITICAL") {
    const payload=structuredClone(template),now=new Date().toISOString();
    payload.event_id=randomUUID();payload.canonical_track_id=`${randomUUID()}:8`;
    payload.dedup_key=`${payload.camera_id}:${payload.roi_id}:${payload.event_type}:${payload.canonical_track_id}`;
    payload.timestamps={started_at:now,last_observed_at:now,ended_at:null};
    payload.risk={score:level === "CRITICAL" ? 90 : 70,level,factors:{base:level === "CRITICAL" ? 90 : 70,duration_bonus:0}};
    payload.media={snapshot_path:null,clip_path:null};
    const response=await request.post(`${process.env.E2E_BROWSER_API_URL}/_e2e/policy-event`,{headers:{"X-E2E-Run":process.env.E2E_RUN_ID},data:payload});
    expect(response.status()).toBe(200);return payload;
  }
  await login(page);await page.getByRole("link",{name:"Sự kiện",exact:true}).click();
  await expect(page.getByText("Đã kết nối luồng sự kiện.",{exact:true})).toBeVisible();
  await expect(page.getByRole("button",{name:"Bật âm báo",exact:true})).toHaveAttribute("aria-pressed","false");
  await expect(page.getByRole("button",{name:/Nghiêm trọng mới/})).toHaveCount(0);
  expect(await page.evaluate(()=>window.testTones.length)).toBe(0);
  await page.getByLabel("Loại sự kiện").selectOption("restricted");
  await expect(page.getByText("Không có nhóm cảnh báo trong bộ lọc này.")).toBeVisible();
  await page.getByRole("button",{name:"Bật âm báo",exact:true}).click();
  const controls=page.locator(".alert-attention-controls");const before=await controls.boundingBox();
  await Promise.all([publish(),publish(),publish()]);
  const cue=page.getByRole("button",{name:"Nghiêm trọng mới · Xem ngay",exact:true});await expect(cue).toBeVisible();
  await expect.poll(()=>page.evaluate(()=>window.testTones.length)).toBe(1);
  expect(await controls.boundingBox()).toEqual(before);expect(await page.evaluate(()=>window.testStreams.max)).toBe(1);
  await mkdir(artifacts,{recursive:true});await page.screenshot({path:`${artifacts}/critical-outside-filter.png`,fullPage:true});
  await cue.click();await expect(page.getByRole("heading",{name:/Xâm nhập.*ROI gốc/})).toBeVisible();
  await expect(page.getByLabel("Loại sự kiện")).toHaveValue("restricted");await expect(cue).toHaveCount(0);
  await page.route("**/events/stream",route=>route.abort());
  await page.evaluate(()=>window.dispatchEvent(new Event("attention-drop-stream")));
  await expect(page.getByText("Đang kết nối lại luồng sự kiện…")).toBeVisible();
  await publish();await expect(cue).toBeVisible({timeout:10000});
  const tones=await page.evaluate(()=>window.testTones);for(let i=1;i<tones.length;i++) expect(tones[i]-tones[i-1]).toBeGreaterThanOrEqual(5000);
  await page.unroute("**/events/stream");
  await page.route("**/api/v1/cameras",async route=>{
    const response=await route.fetch(),items=await response.json();
    await route.fulfill({json:[items[0],...Array.from({length:3},(_,i)=>({...items[0],public_id:`018f479c-d3dc-7a14-9364-f11e0fc51ea${i+2}`,name:`Camera mô phỏng ${i+2}`}))]});
  });
  const liveBaseline=page.waitForResponse(response=>response.url().includes("/events/counts") && response.ok());
  await page.getByRole("link",{name:"Giám sát trực tiếp",exact:true}).click();await liveBaseline;
  await expect(page.locator(".camera-tile")).toHaveCount(4);await expect(page.getByRole("img",{name:"Khung hình mới nhất"})).toBeVisible();
  await expect(page.getByRole("button",{name:"Bật âm báo",exact:true})).toBeVisible();
  const geometry=()=>page.locator(".camera-video-viewport").evaluateAll(nodes=>nodes.map(node=>{const r=node.getBoundingClientRect();return [r.x,r.y,r.width,r.height];}));
  const rects=await geometry();
  // Wait for the initial attention baseline, then insert a genuinely new start.
  await expect.poll(()=>page.evaluate(()=>window.testStreams.active)).toBe(1);
  await publish();await expect(page.locator(".camera-attention-ring")).toBeVisible();expect(await geometry()).toEqual(rects);
  await page.screenshot({path:`${artifacts}/live-camera-attention.png`,fullPage:true});
  await cue.click();await expect(page.getByRole("combobox",{name:"Camera",exact:true})).toHaveValue(template.camera_id);
  await page.getByRole("link",{name:"Cài đặt",exact:true}).click();
  await page.getByRole("link",{name:"Cấu hình",exact:true}).click();await expect(page.getByRole("heading",{name:"Quản lý cấu hình",exact:true})).toBeVisible();
  await expect(page.getByLabel("Tín hiệu cảnh báo")).toHaveCount(0);await expect.poll(()=>page.evaluate(()=>window.testStreams.active)).toBe(0);
  const stopped=await page.evaluate(()=>window.testTones.length);await publish();expect(await page.evaluate(()=>window.testTones.length)).toBe(stopped);
  expect(await page.evaluate(()=>window.testAudioCloses)).toBeGreaterThan(0);expect(errors).toEqual([]);
});

test("reordering keeps scroll and focused row, flash respects reduced motion, responsive geometry stays fixed",async({page,request})=>{
  await mkdir(artifacts,{recursive:true});
  const token=await request.post("/api/v1/auth/token",{data:{username:"e2e-admin",password:`e2e-${process.env.E2E_RUN_ID}`}});
  const headers={Authorization:`Bearer ${(await token.json()).access_token}`};
  const all=await (await request.get("/api/v1/events/groups?chip=all",{headers})).json();
  const base=await (await request.get(`/api/v1/events/groups/${all.items[0].group_id}`,{headers})).json();
  let rows=Array.from({length:24},(_,i)=>({...base,group_id:`fixture-row-${i}`,requested_group_id:`fixture-row-${i}`,revision:1,event_count:1,pending_count:1,
    last_started_at:"2026-10-28T04:10:00Z",first_started_at:"2026-10-28T04:10:00Z",roi_name:`Vùng kiểm tra ${i}`}));
  await page.route("**/events/groups?*",route=>route.fulfill({json:{items:rows,next_cursor:null,as_of:new Date().toISOString(),timezone:"Asia/Saigon"}}));
  await page.route(/\/api\/v1\/events\/groups\/[^/]+$/,route=>{
    const id=new URL(route.request().url()).pathname.split("/").pop();return route.fulfill({json:{...base,group_id:id,requested_group_id:id}});
  });
  await page.emulateMedia({reducedMotion:"reduce"});await page.setViewportSize({width:1600,height:1080});
  await login(page);await page.getByRole("link",{name:"Sự kiện",exact:true}).click();
  const list=page.getByRole("list",{name:"Danh sách nhóm cảnh báo"});await expect(list.locator("li")).toHaveCount(24);
  await list.evaluate(node=>{node.scrollTop=350;node.dispatchEvent(new Event("scroll"));});
  const target=list.locator('[data-group-id="fixture-row-6"] .alert-row-open');await target.focus();
  const position=await target.boundingBox();const node=await target.elementHandle();
  rows=[{...rows[0],group_id:"fixture-new",revision:2},...rows.map(row=>({...row,revision:2}))];
  // Automatic reconciliation, while the user keeps focus inside the list.
  await expect(list.locator("li")).toHaveCount(25,{timeout:6000});
  expect(await node.evaluate(element=>element === document.activeElement)).toBe(true);
  const after=await target.boundingBox();expect(after.y).toBeCloseTo(position.y,1);expect(after.height).toBe(position.height);
  const flash=list.locator(".alert-row-flash").first();await expect(flash).toHaveCSS("animation-timing-function","steps(1)");
  await page.screenshot({path:`${artifacts}/scroll-focus-reduced-motion.png`,fullPage:true});
  await expect(list.locator(".alert-row-flash")).toHaveCount(0);
  await page.setViewportSize({width:375,height:812});expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  await page.screenshot({path:`${artifacts}/attention-mobile.png`,fullPage:true});
});
