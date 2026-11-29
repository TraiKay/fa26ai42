import fs from "node:fs/promises";
import path from "node:path";
import { chromium, expect } from "@playwright/test";

// Authenticated read-only check. Never submit the real configuration form.
const folder=(await fs.readFile("../infra/.runtime/alerts-cutover/current.txt","utf8")).replace(/^\uFEFF/,"").trim();
const env=Object.fromEntries((await fs.readFile(path.join(folder,"source-schema-private.env"),"utf8")).split(/\r?\n/).filter(Boolean).map(line=>{
  const at=line.indexOf("=");return [line.slice(0,at),line.slice(at+1)];
}));
const browser=await chromium.launch({channel:"chrome"});
try {
  const page=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[],writes=[];
  const base="http://127.0.0.1:18082";
  const session=await page.request.post(`${base}/api/v1/auth/token`,{data:{username:env.BOOTSTRAP_ADMIN_USERNAME,password:env.BOOTSTRAP_ADMIN_PASSWORD}});
  expect(session.ok()).toBe(true);const {access_token}=await session.json();
  const get=async route=>{
    const response=await page.request.get(`${base}/api/v1${route}`,{headers:{Authorization:`Bearer ${access_token}`}});
    expect(response.ok()).toBe(true);return response.json();
  };
  const effective=await get("/config-revisions/effective?scope=global"),revisions=await get("/config-revisions");
  const cameras=(await get("/cameras")).filter(camera=>camera.enabled);
  let selected,roi;
  for(const camera of [...cameras].reverse()) {const rois=await get(`/cameras/${camera.public_id}/rois`);if(rois.length){selected=camera;roi=rois[0];break;}}
  expect(selected).toBeTruthy();expect(roi).toBeTruthy();
  const override=(scope,id)=>revisions.find(item=>item.scope===scope&&item.scope_public_id===id&&item.is_active)?.config||{};
  page.on("pageerror",error=>errors.push(error.message));
  page.on("request",request=>{if(!["GET","HEAD"].includes(request.method())&&!request.url().endsWith("/auth/token")) writes.push(request.method()+" "+request.url());});
  await page.goto(`${base}/login`);await page.getByLabel("Tên đăng nhập").fill(env.BOOTSTRAP_ADMIN_USERNAME);await page.getByLabel("Mật khẩu").fill(env.BOOTSTRAP_ADMIN_PASSWORD);
  await page.getByRole("button",{name:"Đăng nhập",exact:true}).click();await page.getByRole("link",{name:"Cấu hình",exact:true}).click();
  const form=page.getByRole("form",{name:"Form cấu hình"});
  async function check(expected) {
    await expect(form.getByLabel("Chống nhiễu (giây)")).toHaveValue(String(expected.timing.debounce_seconds));
    await expect(form.getByLabel("Chờ trước khi kết thúc (giây)")).toHaveValue(String(expected.timing.end_grace_seconds));
    expect(await form.locator('input[type="number"]').evaluateAll(inputs=>inputs.length>0&&inputs.every(input=>input.value!==""&&input.required))).toBe(true);
    await expect(form.getByPlaceholder("Kế thừa")).toHaveCount(0);await expect(form.getByRole("option",{name:"Kế thừa"})).toHaveCount(0);
    await expect(form.getByRole("button",{name:"Lưu revision"})).toBeDisabled();
  }
  await check(effective.effective_config);
  const out="../infra/.runtime/config-values-20261126";await fs.mkdir(out,{recursive:true});
  await page.screenshot({path:path.join(out,"config-global.png"),fullPage:true});
  await page.getByRole("combobox",{name:"Phạm vi",exact:true}).selectOption("camera");await page.getByRole("combobox",{name:"Camera",exact:true}).selectOption(selected.public_id);
  const cameraOverride=override("camera",selected.public_id);
  const timing={...effective.effective_config.timing,...cameraOverride.timing};await check({timing});
  await page.getByRole("combobox",{name:"Phạm vi",exact:true}).selectOption("roi");await page.getByRole("combobox",{name:"Camera",exact:true}).selectOption(selected.public_id);
  await page.getByRole("combobox",{name:"Vùng giám sát",exact:true}).selectOption(roi.public_id);
  await check({timing:{...timing,...override("roi",roi.public_id).timing}});
  await page.screenshot({path:path.join(out,"config-roi.png"),fullPage:true});
  await page.setViewportSize({width:375,height:812});expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  await page.screenshot({path:path.join(out,"config-mobile.png"),fullPage:true});
  expect(await get("/config-revisions")).toEqual(revisions);expect(writes).toEqual([]);expect(errors).toEqual([]);
  await fs.writeFile(path.join(out,"production-browser-check.json"),JSON.stringify({checked_at:new Date().toISOString(),url:base,
    global_camera_roi_effective_values:true,all_numeric_inputs_filled_required:true,no_inherit_placeholder_or_option:true,
    no_automatic_revision:true,config_revision_count:revisions.length,no_config_or_handling_write:true,mobile_375_no_overflow:true,page_errors:errors},null,2));
  console.log("PASS 18082: concrete effective values at global/camera/ROI, no automatic revision, mobile and no page errors");
} finally {await browser.close();}
