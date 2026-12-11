import { expect, test } from "@playwright/test";

const password = `e2e-${process.env.E2E_RUN_ID}`;

const cameraTest = test.extend({
  createdCameras: async ({ request }, use) => {
    const cameras = new Map();
    await use(cameras);
    for (const [id, headers] of cameras) {
      const response = await request.delete(`/api/v1/cameras/${id}`, { headers });
      expect([204, 404]).toContain(response.status());
    }
  }
});

async function signIn(page, username) {
  await page.goto("/login");
  await page.getByLabel("Tên đăng nhập").fill(username);
  await page.getByLabel("Mật khẩu").fill(password);
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await expect(page).toHaveURL(/\/live$/);
}

cameraTest("quản lý camera trên Live bằng VI/EN, giữ quyền và xác nhận gỡ", async ({ page, request, createdCameras }, testInfo) => {
  await signIn(page, "e2e-guard");
  await expect(page.getByRole("button", { name: "Quản lý camera", exact: true })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "+ Thêm camera", exact: true })).toHaveCount(0);
  await page.goto("/live?manage=cameras");
  await expect(page.getByRole("heading", { name: "Giám sát trực tiếp", exact: true })).toBeVisible();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await page.goto("/admin/cameras");
  await expect(page).toHaveURL(/\/forbidden$/);

  const guardSession = await request.post("/api/v1/auth/token", { data: { username: "e2e-guard", password } });
  const guard = { Authorization: `Bearer ${(await guardSession.json()).access_token}` };
  const denied = await request.post("/api/v1/cameras", {
    headers: guard, data: { name: "Denied", source_type: "file", source_uri: "samples/denied.mp4", enabled: true }
  });
  expect(denied.status()).toBe(403);

  await page.locator(".session-menu summary").click();
  await page.getByRole("button", { name: "Đăng xuất", exact: true }).click();
  await signIn(page, "e2e-admin");
  const adminSession = await request.post("/api/v1/auth/token", { data: { username: "e2e-admin", password } });
  const admin = { Authorization: `Bearer ${(await adminSession.json()).access_token}` };

  async function saveNew(name, type, source, enabled) {
    const editor = page.getByRole("dialog", { name: "Add camera", exact: true });
    await editor.getByLabel("Camera name").fill(name);
    await editor.getByLabel("Source type").selectOption(type);
    await editor.getByLabel("Video source").fill(source);
    await expect(editor.getByLabel("Enable camera")).toBeChecked();
    await editor.getByLabel("Enable camera").setChecked(enabled);
    const response = page.waitForResponse((candidate) =>
      candidate.request().method() === "POST" && new URL(candidate.url()).pathname === "/api/v1/cameras"
    );
    await editor.getByRole("button", { name: "Save camera" }).click();
    const result = await response;
    expect(result.status()).toBe(201);
    const camera = await result.json();
    createdCameras.set(camera.public_id, admin);
    return camera;
  }

  const rtspId = await test.step("add, edit and toggle cameras while preserving the selected source", async () => {
    await page.getByRole("button", { name: "English" }).click();
    const add = page.getByRole("button", { name: "+ Add camera", exact: true });
    await add.click();
    await expect(page.getByLabel("Camera name")).toBeFocused();
    await page.screenshot({ path: testInfo.outputPath("add-camera-en.png"), fullPage: true });
    const file = await saveNew("E2E file camera", "file", "samples/camera-ui.mp4", true);
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await expect(add).toBeFocused();
    const cameraPicker = page.getByRole("combobox", { name: "Camera", exact: true });
    await cameraPicker.selectOption(file.public_id);
    await expect(page.getByRole("region", { name: "E2E file camera" })).toContainText("This camera has no frame yet.");

    // Auto-match pasted Windows path and select from server library dropdown
    await add.click();
    const matchEditor = page.getByRole("dialog", { name: "Add camera", exact: true });
    await matchEditor.getByLabel("Camera name").fill("E2E Auto Match");
    await matchEditor.getByLabel("Source type").selectOption("file");
    const serverSelect = matchEditor.getByLabel("Quick select from server video library");
    await expect(serverSelect).toContainText("bussiness-test/xam-nhap/1796874882080_e2e.mp4");
    await matchEditor.getByLabel("Video source").fill(
      '"D:\\thinh\\backup_code_bussiness\\reuse_project\\media\\bussiness-test\\xam-nhap\\1796874882080_e2e.mp4"'
    );
    await expect(matchEditor.getByLabel("Video source")).toHaveValue("bussiness-test/xam-nhap/1796874882080_e2e.mp4");
    await expect(matchEditor.getByText("Auto-matched relative path: bussiness-test/xam-nhap/1796874882080_e2e.mp4")).toBeVisible();
    const matchedPost = page.waitForResponse((candidate) =>
      candidate.request().method() === "POST" && new URL(candidate.url()).pathname === "/api/v1/cameras"
    );
    await matchEditor.getByRole("button", { name: "Save camera" }).click();
    const matchedRes = await matchedPost;
    expect(matchedRes.status()).toBe(201);
    const matchedCam = await matchedRes.json();
    createdCameras.set(matchedCam.public_id, admin);
    await cameraPicker.selectOption(file.public_id);

    const manage = page.getByRole("button", { name: "Manage cameras", exact: true });
    await manage.click();
    const manager = page.getByRole("dialog", { name: "Manage cameras", exact: true });
    await manager.getByRole("button", { name: "Add camera", exact: true }).click();
    const rtsp = await saveNew("E2E RTSP camera", "rtsp", "rtsp://example.invalid/preview", false);
    const rtspRow = manager.getByRole("listitem").filter({ hasText: "E2E RTSP camera" });
    await expect(rtspRow).toContainText("Disabled");
    for (const method of ["PATCH", "DELETE"]) {
      const deniedChange = await request.fetch(`/api/v1/cameras/${rtsp.public_id}`, {
        method, headers: guard, ...(method === "PATCH" ? { data: { enabled: true } } : {})
      });
      expect(deniedChange.status()).toBe(403);
    }
    const patch = page.waitForRequest((candidate) => candidate.method() === "PATCH");
    await manager.getByRole("button", { name: "Enable E2E RTSP camera", exact: true }).click();
    expect((await patch).postDataJSON()).toEqual({ enabled: true });
    await expect(rtspRow).toContainText("Enabled");
    await manager.getByRole("button", { name: "Edit E2E RTSP camera", exact: true }).click();
    const edit = page.getByRole("dialog", { name: "Edit camera · E2E RTSP camera", exact: true });
    await edit.getByLabel("Camera name").fill("E2E RTSP renamed");
    await expect(edit.getByLabel("Video source")).toHaveValue("");
    await edit.getByRole("button", { name: "Save camera" }).click();
    await expect(manager.getByRole("button", { name: "Disable E2E RTSP renamed" })).toBeVisible();
    await manager.getByRole("button", { name: "Close", exact: true }).click();
    await expect(cameraPicker).toHaveValue(file.public_id);
    return rtsp.public_id;
  });

  await test.step("open the old URL, cancel removal, then confirm and close", async () => {
    const manager = page.getByRole("dialog", { name: "Manage cameras", exact: true });
    await page.goto("/admin/cameras");
    await expect(page).toHaveURL(/\/live\?manage=cameras$/);
    await expect(manager).toBeVisible();
    await page.setViewportSize({ width: 320, height: 800 });
    expect(await manager.evaluate((element) => element.scrollWidth <= element.clientWidth)).toBe(true);
    await page.screenshot({ path: testInfo.outputPath("manage-cameras-320.png"), fullPage: true });
    await manager.getByRole("button", { name: "Remove E2E RTSP renamed" }).click();
    const confirmation = page.getByRole("dialog", { name: "Remove E2E RTSP renamed?", exact: true });
    await expect(confirmation.getByRole("button", { name: "Cancel", exact: true })).toBeFocused();
    await confirmation.getByRole("button", { name: "Cancel", exact: true }).click();
    await expect(manager.getByText("E2E RTSP renamed", { exact: true })).toBeVisible();
    await manager.getByRole("button", { name: "Remove E2E RTSP renamed" }).click();
    const removal = page.waitForResponse((candidate) =>
      candidate.request().method() === "DELETE" && candidate.url().endsWith(rtspId)
    );
    await confirmation.getByRole("button", { name: "Confirm removal", exact: true }).click();
    expect((await removal).status()).toBe(204);
    createdCameras.delete(rtspId);
    await expect(manager.getByText("E2E RTSP renamed", { exact: true })).toHaveCount(0);
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await expect(page).toHaveURL(/\/live$/);
  });
});
