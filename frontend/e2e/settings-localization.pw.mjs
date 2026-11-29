import { expect, test } from "@playwright/test";

test("Settings switches VI/EN without losing zone, configuration or channel drafts", async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.goto("/login");
  await page.getByLabel("Tên đăng nhập").fill("e2e-admin");
  await page.getByLabel("Mật khẩu").fill(`e2e-${process.env.E2E_RUN_ID}`);
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await page.getByRole("link", { name: "Cài đặt", exact: true }).click();

  await test.step("preserve the stored rule keys and polygon while changing language", async () => {
    await expect(page).toHaveURL(/\/admin\/rois$/);
    await page.getByRole("button", { name: "Thêm vùng", exact: true }).click();
    const zone = "Sân kiểm thử VI EN";
    await page.getByLabel("Tên vùng").fill(zone);
    await page.getByRole("combobox", { name: "Loại luật", exact: true }).selectOption("loitering");
    await page.getByRole("checkbox", { name: "Người", exact: true }).check();
    await page.getByLabel("Thời gian hiện diện (giây)").fill("12.5");
    await page.getByRole("checkbox", { name: "Bật vùng", exact: true }).uncheck();
    const vertex = page.getByRole("button", { name: "Thêm đỉnh", exact: true });
    for (const [x, y] of [[10, 20], [80, 20], [40, 70]]) {
      await page.getByLabel("X (%)").fill(String(x));
      await page.getByLabel("Y (%)").fill(String(y));
      await vertex.click();
    }
    const drawing = page.locator(".roi-drawing");
    const points = await drawing.locator("polygon").getAttribute("points");
    const frame = await drawing.locator("image").getAttribute("href");
    await page.getByRole("button", { name: "English", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Manage monitoring zones" })).toBeVisible();
    await expect(drawing).toHaveAttribute("aria-label", "Zone drawing");
    await expect(drawing.locator("polygon")).toHaveAttribute("points", points);
    await expect(drawing.locator("image")).toHaveAttribute("href", frame);
    await expect(page.getByLabel("Zone name")).toHaveValue(zone);
    await expect(page.getByRole("combobox", { name: "Rule type", exact: true })).toHaveValue("loitering");
    await expect(page.getByRole("checkbox", { name: "People", exact: true })).toBeChecked();
    await expect(page.getByLabel("Dwell time (seconds)")).toHaveValue("12.5");
    await expect(page.getByRole("checkbox", { name: "Enable zone", exact: true })).not.toBeChecked();
    await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
    await page.screenshot({ path: testInfo.outputPath("zones-en.png"), fullPage: true });
    const saveZone = page.waitForResponse(response =>
      response.request().method() === "POST" && new URL(response.url()).pathname.endsWith("/rois"));
    await page.getByRole("button", { name: "Save zone", exact: true }).click();
    const saved = await saveZone;
    expect(saved.status()).toBe(201);
    expect(saved.request().postDataJSON()).toMatchObject({
      name: zone, rule_type: "loitering", groups_watched: ["people"], groups_forbidden: [],
      rule_parameters: { dwell_seconds: 12.5 }, enabled: false, polygon: [[0.1, 0.2], [0.8, 0.2], [0.4, 0.7]],
      coordinate_space: { mode: "normalized" }
    });
    await expect(page.getByRole("button", { name: `Edit ${zone}`, exact: true })).toBeVisible();
  });

  await test.step("retain the effective values, selected scope and numeric draft", async () => {
    const tabs = page.getByRole("navigation", { name: "Settings sections" });
    await tabs.getByRole("link", { name: "Configuration", exact: true }).click();
    await expect(page).toHaveURL(/\/admin\/config$/);
    const form = page.locator(".config-editor");
    const input = form.getByRole("spinbutton", { name: "Debounce (seconds)" });
    await expect(input).toHaveValue(/\d/);
    await form.getByText("Evidence", { exact: true }).click();
    await expect(form.getByRole("combobox", { name: "Save evidence clips" })).toHaveValue(/^(true|false)$/);
    const next = await input.inputValue() === "2.75" ? "3.25" : "2.75";
    await input.fill(next);
    const severity = page.getByRole("combobox", { name: "Intrusion severity" });
    await severity.selectOption("LOW");
    await page.getByRole("button", { name: "Tiếng Việt", exact: true }).click();
    await expect(form.getByRole("spinbutton", { name: "Chống nhiễu (giây)" })).toHaveValue(next);
    await expect(form.getByRole("combobox", { name: "Lưu video bằng chứng" })).toBeVisible();
    await expect(page.getByRole("combobox", { name: "Mức độ Xâm nhập" })).toHaveValue("LOW");
    await expect(page.getByRole("combobox", { name: "Phạm vi" })).toHaveValue("global");
    await page.getByRole("button", { name: "English", exact: true }).click();
    await expect(input).toHaveValue(next);
    await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
    await page.screenshot({ path: testInfo.outputPath("configuration-en.png"), fullPage: true });
    const saveRevision = page.waitForResponse(response =>
      response.request().method() === "POST" && new URL(response.url()).pathname.endsWith("/config-revisions"));
    await form.getByRole("button", { name: "Save revision", exact: true }).click();
    const saved = await saveRevision;
    expect(saved.status()).toBe(201);
    expect(saved.request().postDataJSON()).toMatchObject({
      scope: "global", scope_public_id: null, expected_revision: expect.any(Number),
      config: { timing: { debounce_seconds: Number(next) } }
    });
    await expect(form.getByRole("status")).toHaveText("Revision saved.");
  });

  await test.step("preserve the channel draft and queue a test Dashboard delivery", async () => {
    await page.getByRole("navigation", { name: "Settings sections" })
      .getByRole("link", { name: "Alert channels", exact: true }).click();
    await expect(page).toHaveURL(/\/admin\/alerts$/);
    await page.getByRole("button", { name: "Add channel", exact: true }).click();
    const channel = "Dashboard kiểm thử VI EN";
    await page.getByLabel("Channel name").fill(channel);
    await page.getByRole("button", { name: "Tiếng Việt", exact: true }).click();
    await expect(page.getByLabel("Tên kênh")).toHaveValue(channel);
    await expect(page.getByRole("combobox", { name: "Loại kênh" })).toHaveValue("dashboard");
    await page.getByRole("button", { name: "Lưu kênh", exact: true }).click();
    await page.getByRole("button", { name: `Gửi thử ${channel}`, exact: true }).click();
    await page.getByRole("button", { name: "English", exact: true }).click();
    const confirmation = page.getByRole("region", { name: "Confirm test" });
    await expect(confirmation).toContainText(channel);
    const send = page.waitForResponse(response =>
      response.request().method() === "POST" && new URL(response.url()).pathname.endsWith("/test-send"));
    await confirmation.getByRole("button", { name: "Confirm test", exact: true }).click();
    expect((await send).status()).toBe(202);
    await expect(page.getByText("Test delivery queued.")).toBeVisible();
    const history = page.getByRole("region", { name: "Alert delivery history" });
    await expect(history).toContainText("Pending · 0 attempts");
    await page.setViewportSize({ width: 375, height: 812 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await page.screenshot({ path: testInfo.outputPath("channels-en-mobile.png"), fullPage: true });
    await page.getByRole("button", { name: "Tiếng Việt", exact: true }).click();
    await expect(page.getByRole("region", { name: "Lịch sử gửi cảnh báo" })).toContainText("Chờ gửi · 0 lần thử");
    await expect(page.getByText("Đã đưa lần gửi thử vào hàng đợi.")).toBeVisible();
    await page.reload();
    await expect(page.getByRole("heading", { name: "Quản lý kênh cảnh báo" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Kênh cảnh báo", exact: true })).toHaveAttribute("aria-current", "page");
  });
  expect(errors).toEqual([]);
});
