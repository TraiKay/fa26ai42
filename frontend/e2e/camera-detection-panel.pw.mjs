import { expect, test } from "@playwright/test";

const password = `e2e-${process.env.E2E_RUN_ID}`;

async function signIn(page, username) {
  await page.goto("/login");
  await page.getByLabel("Tên đăng nhập").fill(username);
  await page.getByLabel("Mật khẩu").fill(password);
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await expect(page).toHaveURL(/\/live/);
}

test("popup cấu hình phát hiện theo camera: phân quyền, lưu DB, xung đột 409, hiển thị local, ROI round-trip và viewport 1280x720 / 375x667", async ({
  page,
  request,
}) => {
  const pageErrors = [];
  page.on("pageerror", (err) => pageErrors.push(err.message));

  await page.setViewportSize({ width: 1280, height: 720 });

  // 1. Guard (user) role: read-only rules, 403 enforced by backend, local display prefs saved
  await signIn(page, "e2e-guard");
  const camerasRes = await request.get("/api/v1/cameras", {
    headers: {
      Authorization: `Bearer ${(await (await request.post("/api/v1/auth/token", { data: { username: "e2e-guard", password } })).json()).access_token}`,
    },
  });
  expect(camerasRes.status()).toBe(200);
  const cameras = await camerasRes.json();
  const camId = cameras[0].public_id;

  const userToken = (
    await (
      await request.post("/api/v1/auth/token", {
        data: { username: "e2e-guard", password },
      })
    ).json()
  ).access_token;

  const initialGet = await request.get(`/api/v1/cameras/${camId}/detection-settings`, {
    headers: { Authorization: `Bearer ${userToken}` },
  });
  expect(initialGet.status()).toBe(200);
  const initialJson = await initialGet.json();
  expect(initialJson.worker_status.status).toBe("unknown");

  const forbiddenPatch = await request.patch(`/api/v1/cameras/${camId}/detection-settings`, {
    headers: { Authorization: `Bearer ${userToken}` },
    data: {
      expected_revision: initialJson.current_revision,
      expected_context_checksum: initialJson.context_checksum,
      rules: { gathering: { enabled: false } },
    },
  });
  expect(forbiddenPatch.status()).toBe(403);

  await page.getByRole("button", { name: "Cấu hình camera", exact: true }).click();
  const guardDialog = page.getByRole("dialog");
  await expect(guardDialog.getByText("Chỉ xem luật")).toBeVisible();
  await expect(guardDialog.getByRole("switch", { name: "Bật/tắt Xâm nhập" })).toBeDisabled();
  await expect(guardDialog.getByLabel("Ngưỡng thời gian cho Hiện diện lâu")).toBeDisabled();
  await expect(guardDialog.getByRole("heading", { name: "Tụ tập tại chỗ" })).toHaveCount(0);

  await guardDialog.getByRole("tab", { name: "Hiển thị" }).click();
  await guardDialog.getByLabel("Hiện bounding box").click();
  await guardDialog.getByRole("button", { name: "Lưu hiển thị" }).click();
  await expect(guardDialog.getByText(/Đã lưu tùy chọn hiển thị/)).toBeVisible();
  await guardDialog.getByRole("button", { name: "Đóng hộp thoại cấu hình" }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);

  // Switch to admin
  await page.locator(".session-menu summary").click();
  await page.getByRole("button", { name: "Đăng xuất", exact: true }).click();
  await signIn(page, "e2e-admin");

  // 2. Desktop 1280x720 fit check & draft preservation + DB save
  await page.getByRole("button", { name: "Cấu hình camera", exact: true }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByText("Đã lưu · rev 0")).toBeVisible();
  await expect(dialog.getByText("Trạng thái AI: chưa rõ")).toBeVisible();

  for (const title of [
    "Xâm nhập",
    "Vi phạm vùng cấm",
    "Lảng vảng trong ROI",
    "Hiện diện lâu",
    "Người ở gần xe máy",
  ]) {
    const heading = dialog.getByRole("heading", { name: title, exact: true });
    await expect(heading).toBeVisible();
    const box = await heading.boundingBox();
    expect(box).not.toBeNull();
    expect(box.y + box.height).toBeLessThanOrEqual(720);
  }
  await expect(dialog.getByRole("heading", { name: "Tụ tập tại chỗ" })).toHaveCount(0);
  const saveBtn = dialog.getByRole("button", { name: "Lưu cấu hình camera", exact: true });
  const saveBox = await saveBtn.boundingBox();
  expect(saveBox).not.toBeNull();
  expect(saveBox.y + saveBox.height).toBeLessThanOrEqual(720);

  // Edit inline threshold_seconds with validation & switch intrusion to full_frame, check draft across Display tab, then save
  const lpThreshold = dialog.getByLabel("Ngưỡng thời gian cho Hiện diện lâu");
  await lpThreshold.fill("0");
  await expect(saveBtn).toBeDisabled();
  await expect(dialog.getByText(/Kiểm tra ngưỡng thời gian/)).toBeVisible();
  await lpThreshold.fill("45.5");
  await expect(saveBtn).toBeEnabled();

  const intrusionCard = dialog.locator("article", { hasText: "Xâm nhập" });
  await intrusionCard.getByRole("button", { name: "Thiết lập phạm vi" }).click();
  await dialog.getByRole("radio", { name: /Toàn khung hình/ }).click();
  await dialog.getByLabel("Xe 2 bánh").check();

  await dialog.getByRole("tab", { name: "Hiển thị" }).click();
  await dialog.getByRole("tab", { name: "Luật phát hiện" }).click();
  await expect(dialog.getByRole("radio", { name: /Toàn khung hình/ })).toBeChecked();
  await dialog.getByRole("button", { name: "← Quay lại danh sách" }).click();
  await expect(intrusionCard).toContainText("Toàn khung hình");

  await saveBtn.click();
  await expect(dialog.getByText("Đã lưu · rev 1")).toBeVisible();

  // Reload browser & confirm persistence in PostgreSQL (including threshold 45.5)
  await page.reload();
  await page.getByRole("button", { name: "Cấu hình camera", exact: true }).click();
  const reloadedDialog = page.getByRole("dialog");
  await expect(reloadedDialog.getByText("Đã lưu · rev 1")).toBeVisible();
  await expect(reloadedDialog.locator("article", { hasText: "Xâm nhập" })).toContainText(
    "Toàn khung hình",
  );
  await expect(reloadedDialog.getByLabel("Ngưỡng thời gian cho Hiện diện lâu")).toHaveValue("45.5");

  // 3. Real 409 conflict & GET reconciliation
  const adminToken = (
    await (
      await request.post("/api/v1/auth/token", {
        data: { username: "e2e-admin", password },
      })
    ).json()
  ).access_token;
  const currentBeforeConflict = await (
    await request.get(`/api/v1/cameras/${camId}/detection-settings`, {
      headers: { Authorization: `Bearer ${adminToken}` },
    })
  ).json();
  const concurrentPatch = await request.patch(`/api/v1/cameras/${camId}/detection-settings`, {
    headers: { Authorization: `Bearer ${adminToken}` },
    data: {
      expected_revision: currentBeforeConflict.current_revision,
      expected_context_checksum: currentBeforeConflict.context_checksum,
      rules: { gathering: { enabled: false } },
    },
  });
  expect(concurrentPatch.status()).toBe(200);

  await reloadedDialog.getByRole("switch", { name: "Bật/tắt Hiện diện lâu" }).click();
  await reloadedDialog.getByRole("button", { name: "Lưu cấu hình camera" }).click();
  await expect(reloadedDialog.getByText("Đã lưu · rev 2")).toBeVisible();
  await expect(reloadedDialog.getByText(/Đã đối soát và tải lại revision mới nhất/)).toBeVisible();

  // 4. Switch to English & verify full EN modal, 1280x720 fit, /admin/rois round-trip and mobile 375x667 in both EN & VI
  await reloadedDialog.getByRole("button", { name: "Đóng hộp thoại cấu hình" }).click();
  await page.getByRole("button", { name: "English", exact: true }).click();
  await page.getByRole("button", { name: "Camera config", exact: true }).click();
  const enDialog = page.getByRole("dialog");
  await expect(enDialog.getByText("Saved · rev 2")).toBeVisible();
  await expect(enDialog.getByText("AI status: unknown")).toBeVisible();
  for (const enTitle of [
    "Intrusion",
    "Restricted area",
    "Loitering in ROI",
    "Long presence",
    "Person near motorbike",
  ]) {
    const heading = enDialog.getByRole("heading", { name: enTitle, exact: true });
    await expect(heading).toBeVisible();
    const box = await heading.boundingBox();
    expect(box).not.toBeNull();
    expect(box.y + box.height).toBeLessThanOrEqual(720);
  }
  await expect(enDialog.getByRole("heading", { name: "Gathering" })).toHaveCount(0);
  await expect(enDialog.getByLabel("Threshold seconds for Long presence")).toHaveValue("45.5");
  const enSaveBox = await enDialog
    .getByRole("button", { name: "Save camera config", exact: true })
    .boundingBox();
  expect(enSaveBox).not.toBeNull();
  expect(enSaveBox.y + enSaveBox.height).toBeLessThanOrEqual(720);

  await enDialog.getByRole("tab", { name: "Display" }).click();
  await expect(enDialog.getByText("Live overlay preview")).toBeVisible();
  await enDialog.getByRole("tab", { name: "Detection rules" }).click();

  await enDialog
    .locator("article", { hasText: "Intrusion" })
    .getByRole("button", { name: "Configure scope" })
    .click();
  await enDialog.getByRole("button", { name: "Draw/Edit ROIs ↗" }).click();
  await expect(page).toHaveURL(new RegExp(`/admin/rois\\?camera=${camId}`));
  await expect(page.getByLabel("Camera")).toHaveValue(camId);
  await page.getByRole("link", { name: "← Back to Live" }).click();
  await expect(page).toHaveURL(new RegExp(`/live\\?camera=${camId}`));

  // 5. Mobile 375x667 viewport in EN and VI: zero horizontal overflow, footer save accessible
  await page.setViewportSize({ width: 375, height: 667 });
  await page.getByRole("button", { name: "Camera config", exact: true }).click();
  const mobileEnDialog = page.getByRole("dialog");
  await expect(mobileEnDialog.getByText("Saved · rev 2")).toBeVisible();
  const enMobileMetrics = await page.evaluate(() => {
    const dialogEl = document.querySelector(".det-modal");
    return {
      docOverflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
      modalOverflow: dialogEl ? dialogEl.scrollWidth - dialogEl.clientWidth : 999,
    };
  });
  expect(enMobileMetrics.docOverflow).toBeLessThanOrEqual(0);
  expect(enMobileMetrics.modalOverflow).toBeLessThanOrEqual(1);
  const enMobileSaveBox = await mobileEnDialog
    .getByRole("button", { name: "Save camera config", exact: true })
    .boundingBox();
  expect(enMobileSaveBox).not.toBeNull();
  expect(enMobileSaveBox.y + enMobileSaveBox.height).toBeLessThanOrEqual(667);
  await mobileEnDialog.getByRole("button", { name: "Close configuration dialog" }).click();

  await page.getByRole("button", { name: "Tiếng Việt", exact: true }).click();
  await page.getByRole("button", { name: "Cấu hình camera", exact: true }).click();
  const mobileViDialog = page.getByRole("dialog");
  await expect(mobileViDialog.getByText("Đã lưu · rev 2")).toBeVisible();
  const viMobileMetrics = await page.evaluate(() => {
    const dialogEl = document.querySelector(".det-modal");
    return {
      docOverflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
      modalOverflow: dialogEl ? dialogEl.scrollWidth - dialogEl.clientWidth : 999,
    };
  });
  expect(viMobileMetrics.docOverflow).toBeLessThanOrEqual(0);
  expect(viMobileMetrics.modalOverflow).toBeLessThanOrEqual(1);
  const viMobileSaveBox = await mobileViDialog
    .getByRole("button", { name: "Lưu cấu hình camera", exact: true })
    .boundingBox();
  expect(viMobileSaveBox).not.toBeNull();
  expect(viMobileSaveBox.y + viMobileSaveBox.height).toBeLessThanOrEqual(667);
  await mobileViDialog.getByRole("button", { name: "Đóng hộp thoại cấu hình" }).click();

  // 5b. Desktop 1280x720: customize person_near_moto confirm_seconds, Always on 24/7 & per-ROI inline override
  await page.setViewportSize({ width: 1280, height: 720 });
  await page.getByRole("button", { name: "Cấu hình camera", exact: true }).click();
  const nearDialog = page.getByRole("dialog");
  await expect(nearDialog.getByText("Đã lưu · rev 2")).toBeVisible();
  const nearCard = nearDialog.locator("article", { hasText: "Người ở gần xe máy" });
  await nearCard.getByRole("button", { name: "Thiết lập phạm vi" }).click();
  await nearDialog.getByRole("radio", { name: /Toàn khung hình/ }).click();
  const ffConfirm = nearDialog.getByLabel("Thời gian tiếp cận trước khi bắt cho Toàn khung hình");
  await expect(ffConfirm).toHaveValue("5");
  await nearDialog.getByLabel("Bật điều kiện gần xe máy toàn khung").check();
  await ffConfirm.fill("7.5");
  await nearDialog.getByLabel("Bật suốt (24/7)").check();
  await expect(nearDialog.getByText(/Đang bật suốt 24\/7/)).toBeVisible();
  await nearDialog.getByRole("button", { name: "← Quay lại danh sách" }).click();
  await expect(nearCard).toContainText("Toàn khung hình · 7.5s · 24/7");
  await expect(nearCard).toContainText("Đang bật");
  await nearDialog.getByRole("button", { name: "Lưu cấu hình camera", exact: true }).click();
  await expect(nearDialog.getByText("Đã lưu · rev 3")).toBeVisible();

  await nearCard.getByRole("button", { name: "Thiết lập phạm vi" }).click();
  await nearDialog.getByRole("radio", { name: /ROI đã vẽ/ }).click();
  const firstRoiCheck = nearDialog.locator(".det-roi-row input[type='checkbox']").first();
  if (!(await firstRoiCheck.isChecked())) await firstRoiCheck.check();
  const inlineBox = nearDialog.locator(".det-roi-inline-near-moto").first();
  await inlineBox.getByLabel("Bật gần xe tại ROI này").check();
  await inlineBox.getByLabel("Bật suốt (24/7)").check();
  await inlineBox.locator("input[type='number']").fill("6.5");
  await nearDialog.getByRole("button", { name: "Lưu cấu hình camera", exact: true }).click();
  await expect(nearDialog.getByText("Đã lưu · rev 4")).toBeVisible();
  await nearDialog.getByRole("button", { name: "Đóng hộp thoại cấu hình" }).click();

  await page.reload();
  await page.getByRole("button", { name: "Cấu hình camera", exact: true }).click();
  const persistedDialog = page.getByRole("dialog");
  await expect(persistedDialog.getByText("Đã lưu · rev 4")).toBeVisible();
  await persistedDialog.locator("article", { hasText: "Người ở gần xe máy" }).getByRole("button", { name: "Thiết lập phạm vi" }).click();
  await expect(persistedDialog.locator(".det-roi-inline-near-moto").first().locator("input[type='number']")).toHaveValue("6.5");
  await expect(persistedDialog.locator(".det-roi-inline-near-moto").first().getByLabel("Bật suốt (24/7)")).toBeChecked();
  await persistedDialog.getByRole("button", { name: "Đóng hộp thoại cấu hình" }).click();

  // 6. Verify /live and unified /events omit J/K · Enter · A/F and redundant Cảnh báo / Hành vi tabs
  await expect(page.getByText("J/K · Enter · A/F")).toHaveCount(0);
  await page.getByRole("link", { name: "Sự kiện", exact: true }).click();
  await expect(page).toHaveURL(/\/events/);
  await expect(page.getByRole("heading", { name: "Sự kiện", exact: true })).toBeVisible();
  await expect(page.getByRole("navigation", { name: /Loại lịch sử|History tabs/ })).toHaveCount(0);
  await expect(page.getByText("J/K · Enter · A/F")).toHaveCount(0);
  const typeSelect = page.getByLabel("Loại sự kiện");
  await expect(typeSelect.locator('option[value="intrusion"]')).toHaveCount(1);
  await expect(typeSelect.locator('option[value="long_presence"]')).toHaveCount(1);

  expect(pageErrors).toEqual([]);
});

