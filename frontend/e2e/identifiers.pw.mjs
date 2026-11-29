import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";

test("canonical ID nhất quán qua bố cục, class, sự kiện và đổi phiên", async ({ page, request }) => {
  const password = `e2e-${process.env.E2E_RUN_ID}`;
  const tokenResponse = await request.post("/api/v1/auth/token", {data:{username:"e2e-guard",password}});
  const headers = {Authorization: `Bearer ${(await tokenResponse.json()).access_token}`};
  const events = await (await request.get("/api/v1/events",{headers})).json();
  const event = events.find((item) => item.risk_score === 70 && item.metadata.attributes.evidence?.full_snapshot_path);
  expect(event).toBeTruthy();
  const frame = await (await request.get(`/api/v1/cameras/${event.camera_id}/live-frame`,{headers})).json();
  expect(event.canonical_track_id).toBe(frame.camera_session_id + ":8");
  const jpeg = Buffer.from(readFileSync("../backend/scripts/browser-test-frame.b64","ascii"),"base64");
  let session = frame.camera_session_id;
  let track = 8;
  let className = "person";
  let sequence = 0;
  const cameras = [{public_id:event.camera_id,name:"Camera E2E",enabled:true},
    ...[2,3,4].map((id)=>({public_id:`22222222-2222-4222-8222-22222222222${id}`,name:`Nguồn ${id}`,enabled:true}))];
  await page.addInitScript(() => {
    window.trackingLabels = [];
    const fill = CanvasRenderingContext2D.prototype.fillText;
    CanvasRenderingContext2D.prototype.fillText = function(text,...args) {
      if (text.includes(" · ID ")) window.trackingLabels.push(text);
      if (window.trackingLabels.length > 100) window.trackingLabels.shift();
      return fill.call(this,text,...args);
    };
    Object.defineProperty(navigator,"clipboard",{value:{writeText:async(value)=>{window.copiedIdentifiers=value;}}});
  });
  await page.route("**/api/v1/cameras",route=>route.fulfill({json:cameras}));
  await page.route("**/live-frame/image?*",route=>route.fulfill({contentType:"image/jpeg",body:jpeg}));
  await page.route("**/live-frame",route=>{
    const objects=[
      {canonical_track_id:session+":"+track,class_name:className,semantic_class:null,
        group:"people",foot_point:{x:200,y:250},bbox:{x1:100,y1:80,x2:240,y2:250}},
      {canonical_track_id:session+":12",class_name:"moto",semantic_class:null,
        group:"two_wheelers",foot_point:{x:400,y:250},bbox:{x1:300,y1:150,x2:440,y2:250}}
    ];
    return route.fulfill({json:{...frame,source:{width:640,height:360},camera_session_id:session,
      frame_sequence:++sequence,objects: sequence%2 ? objects : objects.reverse()}});
  });
  await page.goto("/login");
  await page.getByLabel("Tên đăng nhập").fill("e2e-guard");
  await page.getByLabel("Mật khẩu").fill(password);
  await page.getByRole("button",{name:"Đăng nhập",exact:true}).click();
  await page.getByRole("link",{name:"Giám sát trực tiếp"}).click();
  for (const mode of ["1 camera","4 camera","8 camera","Full · Tất cả camera"]) {
    await page.evaluate(()=>{window.trackingLabels=[];});
    await page.getByRole("button",{name:mode,exact:true}).click();
    await expect.poll(()=>page.evaluate(()=>window.trackingLabels.includes("Người · ID 8"))).toBe(true);
    await expect.poll(()=>page.evaluate(()=>window.trackingLabels.includes("Xe máy · ID 12"))).toBe(true);
    await expect(page.getByText("Phiên tracking mới")).toHaveCount(0);
  }
  await page.getByRole("button",{name:"Xem Camera E2E",exact:true}).click();
  const activity = page.getByRole("complementary",{name:"Hoạt động camera"});
  if (!["new", "acknowledged"].includes(event.handling_status)) {
    await activity.getByRole("group", { name: "Lọc cảnh báo" }).getByRole("button", { name: /^Đã xử lý/ }).click();
  }
  await activity.getByRole("link",{name:/Xâm nhập/}).click();
  await page.getByRole("tab",{name:/Các lần/}).click();
  await page.getByRole("button",{name:/Người · ID 8/}).click();
  const detail=page.getByRole("region",{name:"Chi tiết sự kiện"});
  await expect(detail.getByText("Camera E2E",{exact:true})).toBeVisible();
  await expect(detail.getByText("ROI gốc E2E",{exact:true})).toBeVisible();
  await expect(detail.getByRole("definition").filter({hasText:/^Người · ID 8$/})).toBeVisible();
  await expect(detail.getByText("SK-"+event.event_id.slice(0,8),{exact:true})).toBeVisible();
  const facts=await detail.locator(":scope > .event-facts").innerText();
  expect(facts).not.toContain(event.camera_id);
  expect(facts).not.toContain(event.canonical_track_id);
  await detail.getByText("Thông tin kỹ thuật").click();
  await detail.getByRole("button",{name:"Sao chép định danh"}).click();
  expect(await page.evaluate(()=>JSON.parse(window.copiedIdentifiers))).toEqual({
    event_id:event.event_id,camera_id:event.camera_id,roi_id:event.roi_id,
    canonical_track_id:event.canonical_track_id,camera_session_id:frame.camera_session_id
  });
  await page.getByRole("link",{name:"Xem camera",exact:true}).click();
  className="truck";
  await expect.poll(()=>page.evaluate(()=>window.trackingLabels.includes("Xe tải · ID 8"))).toBe(true);
  className="person";
  track=9;
  await expect.poll(()=>page.evaluate(()=>window.trackingLabels.includes("Người · ID 9"))).toBe(true);
  await expect(page.getByText("Phiên tracking mới")).toHaveCount(0);
  session="aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";
  track=8;
  await expect(page.getByText("Phiên tracking mới",{exact:true})).toBeVisible();
  await expect(page.getByText("Phiên tracking mới",{exact:true})).toHaveCount(0,{timeout:7000});
  await page.getByRole("button",{name:"Full · Tất cả camera"}).click();
  await expect(page.getByRole("region",{name:"Camera E2E",exact:true}).getByText("Phiên tracking mới")).toHaveCount(0);
});
