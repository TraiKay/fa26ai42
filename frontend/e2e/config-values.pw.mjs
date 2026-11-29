import { expect, test } from "@playwright/test";

test("config shows effective numbers across scopes and persists only edited values",async({page,request})=>{
  const password=`e2e-${process.env.E2E_RUN_ID}`;
  const login=await request.post("/api/v1/auth/token",{data:{username:"e2e-admin",password}});
  const headers={Authorization:`Bearer ${(await login.json()).access_token}`};
  const get=async path=>{const response=await request.get(`/api/v1${path}`,{headers});expect(response.ok()).toBe(true);return response.json();};
  const cameraResponse=await request.post("/api/v1/cameras",{headers,data:{name:"Camera thử cấu hình số",source_type:"file",source_uri:"samples/config-only.mp4",enabled:false}});
  expect(cameraResponse.status()).toBe(201);const camera=await cameraResponse.json();
  const roiResponse=await request.post(`/api/v1/cameras/${camera.public_id}/rois`,{headers,data:{name:"ROI thử cấu hình số",rule_type:"intrusion",
    polygon:[[0,0],[1,0],[1,1]],coordinate_space:{width:1,height:1,mode:"normalized"},groups_watched:["people"],enabled:false}});
  expect(roiResponse.status()).toBe(201);const roi=await roiResponse.json();
  async function seed(scope,id,config) {
    const revisions=await get("/config-revisions");
    const current=revisions.find(item=>item.scope===scope&&item.scope_public_id===id&&item.is_active);
    const response=await request.post("/api/v1/config-revisions",{headers,data:{scope,scope_public_id:id,config_version:"2.0.0",expected_revision:current?.revision??0,config}});
    expect(response.status()).toBe(201);
  }
  const global=await get("/config-revisions/effective?scope=global");
  const baseline={...global.active_override,timing:{...global.active_override.timing,debounce_seconds:1}};
  await seed("global",null,baseline);
  await seed("camera",camera.public_id,{timing:{end_grace_seconds:6},media:{clip_enabled:false}});
  await seed("roi",roi.public_id,{timing:{debounce_seconds:0}});
  const errors=[];page.on("pageerror",error=>errors.push(error.message));
  await page.goto("/login");await page.getByLabel("Tên đăng nhập").fill("e2e-admin");await page.getByLabel("Mật khẩu").fill(password);
  await page.getByRole("button",{name:"Đăng nhập",exact:true}).click();
  await page.getByRole("link",{name:"Cài đặt",exact:true}).click();
  await page.getByRole("link",{name:"Cấu hình",exact:true}).click();
  const form=page.getByRole("form",{name:"Form cấu hình"});
  await expect(form.getByLabel("Chống nhiễu (giây)")).toHaveValue("1");
  expect(await form.locator('input[type="number"]').evaluateAll(inputs=>inputs.every(input=>input.value!==""))).toBe(true);
  await expect(form.getByPlaceholder("Kế thừa")).toHaveCount(0);
  await expect(form.getByRole("option",{name:"Kế thừa"})).toHaveCount(0);
  await expect(form.getByRole("button",{name:"Lưu revision"})).toBeDisabled();
  await form.getByLabel("Chống nhiễu (giây)").fill("2.5");
  const saved=page.waitForResponse(response=>response.url().endsWith("/config-revisions")&&response.request().method()==="POST");
  await form.getByRole("button",{name:"Lưu revision"}).click();
  const result=await saved;expect(result.status()).toBe(201);
  expect(result.request().postDataJSON().config).toEqual({...baseline,timing:{...baseline.timing,debounce_seconds:2.5}});
  await expect(form.getByRole("status")).toHaveText("Đã lưu revision.");
  await page.getByRole("combobox",{name:"Phạm vi",exact:true}).selectOption("camera");await page.getByRole("combobox",{name:"Camera",exact:true}).selectOption(camera.public_id);
  await expect(form.getByLabel("Chống nhiễu (giây)")).toHaveValue("2.5");
  await expect(form.getByLabel("Chờ trước khi kết thúc (giây)")).toHaveValue("6");
  await form.getByText("Bằng chứng",{exact:true}).click();await expect(form.getByLabel("Lưu video bằng chứng")).toHaveValue("false");
  await page.getByRole("combobox",{name:"Phạm vi",exact:true}).selectOption("roi");await page.getByRole("combobox",{name:"Camera",exact:true}).selectOption(camera.public_id);
  await page.getByRole("combobox",{name:"Vùng giám sát",exact:true}).selectOption(roi.public_id);
  await expect(form.getByLabel("Chống nhiễu (giây)")).toHaveValue("0");
  await expect(form.getByLabel("Chờ trước khi kết thúc (giây)")).toHaveValue("6");
  const input=form.getByLabel("Chống nhiễu (giây)");await input.fill("");await form.getByRole("button",{name:"Lưu revision"}).click();
  expect(await input.evaluate(element=>element.validity.valueMissing)).toBe(true);
  await input.fill("3");await form.getByRole("button",{name:"Lưu revision"}).click();await expect(form.getByRole("status")).toHaveText("Đã lưu revision.");
  const revisions=await get("/config-revisions");expect(revisions.find(item=>item.scope==="roi"&&item.scope_public_id===roi.public_id&&item.is_active).config).toEqual({timing:{debounce_seconds:3}});
  await page.reload();await page.getByRole("combobox",{name:"Phạm vi",exact:true}).selectOption("roi");await page.getByRole("combobox",{name:"Camera",exact:true}).selectOption(camera.public_id);
  await page.getByRole("combobox",{name:"Vùng giám sát",exact:true}).selectOption(roi.public_id);await expect(form.getByLabel("Chống nhiễu (giây)")).toHaveValue("3");
  expect(errors).toEqual([]);
});
