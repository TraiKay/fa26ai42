import { expect, test } from "@playwright/test";

const password = `e2e-${process.env.E2E_RUN_ID}`;

async function login(page, username = "e2e-admin") {
  await page.goto("/login");
  await page.getByLabel("Tên đăng nhập").fill(username);
  await page.getByLabel("Mật khẩu").fill(password);
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Giám sát trực tiếp" })).toBeVisible();
}

test("evidence thumbnails for behaviors, ROI clip export, storage management, and Delete All with password", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));

  await login(page);
  await page.goto("/events");

  // Behavior alert row must display its snapshot thumbnail image instead of empty dot
  const behaviorRow = page.locator('[data-alert-key^="behavior_occurrence:"]').first();
  await expect(behaviorRow).toBeVisible();
  await expect(behaviorRow.locator("img")).toHaveAttribute("src", /^blob:/);

  // Open detail -> Clip tab -> toggle ROI SVG overlay & download annotated ROI MP4
  await behaviorRow.locator(".alert-row-open").click();
  const detail = page.getByRole("region", { name: "Chi tiết cảnh báo" });
  await expect(detail.getByRole("link", { name: "Kho lưu video →" })).toHaveAttribute("href", "/admin/storage");
  await detail.getByRole("tab", { name: "Clip bằng chứng", exact: true }).click();

  const roiToggle = detail.getByLabel("Hiện khung ROI");
  await expect(roiToggle).toBeChecked();
  await expect(detail.getByLabel("Khung ROI trên video")).toBeVisible();
  await roiToggle.uncheck();
  await expect(detail.getByLabel("Khung ROI trên video")).toHaveCount(0);
  await roiToggle.check();

  const roiDownloadPromise = page.waitForResponse(res => res.url().includes("/media/clip?annotated=roi") && res.status() === 200);
  await detail.getByRole("button", { name: "Tải video có khung ROI", exact: true }).click();
  const roiRes = await roiDownloadPromise;
  expect(roiRes.headers()["content-type"]).toContain("video/mp4");

  // Delete All must NOT be visible on Events while disabled
  await expect(page.getByRole("button", { name: "Delete All", exact: true })).toHaveCount(0);

  // Navigate to Settings -> Video storage and test path, dry-run, and ON/OFF switch
  await page.getByRole("link", { name: "Cài đặt", exact: true }).click();
  await page.getByRole("link", { name: "Kho lưu video", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Kho lưu video & Dữ liệu sự kiện" })).toBeVisible();
  await page.getByRole("button", { name: "Xem trước dọn mồ côi", exact: true }).click();
  await expect(page.getByRole("status")).toContainText("Xem trước (orphans)");

  const toggle = page.getByRole("switch");
  await expect(toggle).toHaveAttribute("aria-checked", "false");
  await toggle.click();
  await expect(toggle).toHaveAttribute("aria-checked", "true");

  // Switch to Events, see Delete All button, reject wrong password (401), then confirm valid password
  await page.getByRole("link", { name: "Sự kiện", exact: true }).click();
  const deleteAllBtn = page.getByRole("button", { name: "Delete All", exact: true });
  await expect(deleteAllBtn).toBeVisible();
  await deleteAllBtn.click();

  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Nhập mật khẩu Admin để xác nhận").fill("wrong-password");
  await dialog.getByRole("button", { name: "Xác nhận Delete All", exact: true }).click();
  await expect(dialog.getByRole("alert")).toHaveText("Mật khẩu quản trị không đúng.");

  await dialog.getByLabel("Nhập mật khẩu Admin để xác nhận").fill(password);
  await dialog.getByRole("button", { name: "Xác nhận Delete All", exact: true }).click();
  await expect(dialog).toHaveCount(0);
  await expect(page.locator('[data-alert-key]')).toHaveCount(0);

  // Non-admin user can still never see Delete All even when flag is ON
  await page.getByText("e2e-admin", { exact: true }).click();
  await page.getByRole("button", { name: "Đăng xuất", exact: true }).click();
  await login(page, "e2e-guard");
  await page.goto("/events");
  await expect(page.getByRole("button", { name: "Delete All", exact: true })).toHaveCount(0);
  expect(errors).toEqual([]);
});

