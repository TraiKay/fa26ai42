import { expect, test } from "@playwright/test";

const password = `e2e-${process.env.E2E_RUN_ID}`;

async function signIn(page, username) {
  await page.goto("/login");
  await page.getByLabel("Tên đăng nhập").fill(username);
  await page.getByLabel("Mật khẩu").fill(password);
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await expect(page).toHaveURL(/\/live/);
}

test("màn hình Stream toàn khung: bảo vệ/admin, gap 0, 8 màn có ô X, chọn 4 cam tùy ý, VI/EN và không tràn 1920/1280/375", async ({
  browser,
  context,
  page,
}) => {
  const pageErrors = [];
  page.on("pageerror", (err) => pageErrors.push(err.message));

  const cameras = Array.from({ length: 6 }, (_, index) => ({
    public_id: `22222222-2222-4222-8222-22222222222${index + 1}`,
    name: `CAM 0${index + 1}`,
    enabled: true,
    source_type: "file",
    health_status: "online",
  }));

  const jpegBase64 = await page.evaluate(() => {
    const canvas = document.createElement("canvas");
    canvas.width = 640;
    canvas.height = 360;
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "#1f324a";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    return canvas.toDataURL("image/jpeg").split(",")[1];
  });

  await context.route("**/api/v1/cameras**", async (route) => {
    const pathname = new URL(route.request().url()).pathname;
    if (pathname.endsWith("/cameras")) return route.fulfill({ json: cameras });
    if (pathname.endsWith("/rois")) {
      return route.fulfill({
        json: [
          {
            public_id: "roi-e2e",
            name: "Vùng cổng",
            enabled: true,
            rule_type: "intrusion",
            coordinate_space: { mode: "normalized", width: 1, height: 1 },
            polygon: [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]],
            groups_watched: ["people"],
            groups_forbidden: [],
            rule_parameters: {},
          },
        ],
      });
    }
    if (pathname.endsWith("/image")) {
      return route.fulfill({ contentType: "image/jpeg", body: Buffer.from(jpegBase64, "base64") });
    }
    return route.fulfill({
      json: {
        schema_version: "2.0.0",
        camera_session_id: "e2e-session",
        frame_sequence: 12,
        captured_at: "2026-12-09T03:00:00Z",
        source: { width: 640, height: 360 },
        objects: [
          {
            canonical_track_id: "e2e-session:1",
            class_name: "person",
            semantic_class: null,
            group: "people",
            foot_point: { x: 180, y: 240 },
            bbox: { x1: 140, y1: 100, x2: 220, y2: 240 },
          },
        ],
        behaviors: [],
      },
    });
  });

  // 1. Copy URL /stream sang phiên chưa đăng nhập phải chuyển về /login
  const anonContext = await browser.newContext();
  const anonPage = await anonContext.newPage();
  await anonPage.goto("/stream?slots=8");
  await expect(anonPage).toHaveURL(/\/login/);
  await anonContext.close();

  // 2. Đăng nhập quyền guard (user) ở 1920x1080 -> mở Stream ở Full (8 màn với 6 cam + 2 ô X)
  await page.setViewportSize({ width: 1920, height: 1080 });
  await signIn(page, "e2e-guard");

  const [streamPopup] = await Promise.all([
    page.waitForEvent("popup"),
    page.getByRole("button", { name: "Stream", exact: true }).click(),
  ]);
  streamPopup.on("pageerror", (err) => pageErrors.push(err.message));

  await expect(streamPopup).toHaveURL(/\/stream\?slots=8/);
  await streamPopup.setViewportSize({ width: 1920, height: 1080 });
  await expect(streamPopup.locator(".stream-camera-label")).toHaveCount(6);
  await expect(streamPopup.getByRole("img", { name: "Ô camera trống" })).toHaveCount(2);
  await expect(streamPopup.getByText(/Khung hình lúc/)).toHaveCount(0);
  await expect(streamPopup.getByRole("button", { name: "Cấu hình camera" })).toHaveCount(0);
  await expect(streamPopup.getByRole("navigation")).toHaveCount(0);

  const checkLayout = async (p, expectedGap = "0px") => {
    const metrics = await p.evaluate(() => {
      const grid = document.querySelector(".stream-wall-grid");
      const doc = document.documentElement;
      return {
        gap: grid ? getComputedStyle(grid).gap : null,
        overflowX: doc.scrollWidth - doc.clientWidth,
        overflowY: doc.scrollHeight - doc.clientHeight,
      };
    });
    expect(metrics.gap).toBe(expectedGap);
    expect(metrics.overflowX).toBeLessThanOrEqual(0);
    expect(metrics.overflowY).toBeLessThanOrEqual(0);
  };

  await checkLayout(streamPopup);
  await streamPopup.setViewportSize({ width: 1280, height: 720 });
  await checkLayout(streamPopup);
  await streamPopup.setViewportSize({ width: 375, height: 667 });
  await checkLayout(streamPopup);
  const mobileToolbar = await streamPopup.evaluate(() => {
    const toolbar = document.querySelector(".stream-toolbar");
    const buttons = Array.from(toolbar.querySelectorAll("button"));
    const rects = buttons.map((button) => button.getBoundingClientRect());
    const top = rects[0]?.top ?? 0;
    const singleRow = rects.every((rect) => Math.abs(rect.top - top) < 4);
    const tRect = toolbar.getBoundingClientRect();
    return { singleRow, fitsWidth: tRect.right <= window.innerWidth && tRect.left >= 0 };
  });
  expect(mobileToolbar.singleRow).toBe(true);
  expect(mobileToolbar.fitsWidth).toBe(true);

  const backBtn = streamPopup.getByRole("button", { name: "Quay lại Live", exact: true });
  await backBtn.hover();
  const tooltipStyles = await backBtn.evaluate((closeBtn) => {
    const after = getComputedStyle(closeBtn, "::after");
    return {
      tooltip: closeBtn.getAttribute("data-tooltip"),
      backgroundColor: after.backgroundColor,
      color: after.color,
      opacity: after.opacity,
      svgStroke: closeBtn.querySelector("svg")?.getAttribute("stroke"),
    };
  });
  expect(tooltipStyles.tooltip).toBe("Quay lại Live");
  expect(tooltipStyles.backgroundColor).toBe("rgb(255, 255, 255)");
  expect(tooltipStyles.color).toBe("rgb(24, 32, 45)");
  expect(tooltipStyles.svgStroke).toBe("currentColor");

  // Kiểm tra đổi ngôn ngữ VI/EN trên /stream
  await streamPopup.getByRole("button", { name: "English", exact: true }).click();
  await expect(streamPopup.getByRole("img", { name: "Empty camera slot" })).toHaveCount(2);
  await expect(streamPopup.getByRole("button", { name: "Back to Live", exact: true })).toBeVisible();
  await streamPopup.getByRole("button", { name: "Tiếng Việt", exact: true }).click();
  await streamPopup.close();

  // 3. Từ chế độ 4 camera trên Live -> chọn 2 camera và mở /stream?slots=4 -> 2 cam + 2 ô X
  await page.setViewportSize({ width: 1280, height: 720 });
  await page.getByRole("button", { name: "4 camera", exact: true }).click();
  await page.getByRole("button", { name: "Stream", exact: true }).click();
  const picker = page.getByRole("dialog");
  await picker.getByLabel("CAM 03").click();
  await picker.getByLabel("CAM 04").click();

  const [fourPopup] = await Promise.all([
    page.waitForEvent("popup"),
    picker.getByRole("button", { name: "Mở Stream", exact: true }).click(),
  ]);
  fourPopup.on("pageerror", (err) => pageErrors.push(err.message));

  await fourPopup.setViewportSize({ width: 1280, height: 720 });
  await expect(fourPopup).toHaveURL(/\/stream\?slots=4&cameras=/);
  await expect(fourPopup.locator(".stream-camera-label")).toHaveCount(2);
  await expect(fourPopup.getByRole("img", { name: "Ô camera trống" })).toHaveCount(2);
  await expect.poll(() => fourPopup.locator(".latest-camera-frame").first().evaluate((img) => img.naturalWidth)).toBe(640);
  await checkLayout(fourPopup);

  // 4. Click ô CAM 02 trong 4 màn -> chuyển sang /live?camera=<id> giống Live rồi quay lại
  await fourPopup.getByRole("button", { name: "Mở sự kiện của CAM 02", exact: true }).click();
  await expect(fourPopup).toHaveURL(/\/live\?camera=22222222-2222-4222-8222-222222222222/);
  await expect(fourPopup.getByRole("button", { name: "1 camera", exact: true })).toHaveAttribute("aria-pressed", "true");
  await expect(fourPopup.locator(".camera-activity")).toBeVisible();
  await fourPopup.goBack();
  await expect(fourPopup).toHaveURL(/\/stream\?slots=4&cameras=/);

  // 5. Chế độ 1 màn -> Next/Prev và ArrowLeft/Right, bấm nhãn CAM ↗ mở sự kiện camera
  await fourPopup.getByRole("button", { name: "1 màn", exact: true }).click();
  await expect(fourPopup.locator(".stream-camera-name")).toHaveText("CAM 01");
  await fourPopup.setViewportSize({ width: 375, height: 667 });
  const mobile1SlotToolbar = await fourPopup.evaluate(() => {
    const toolbar = document.querySelector(".stream-toolbar");
    const buttons = Array.from(toolbar.querySelectorAll("button"));
    const rects = buttons.map((button) => button.getBoundingClientRect());
    const top = rects[0]?.top ?? 0;
    return {
      singleRow: rects.every((rect) => Math.abs(rect.top - top) < 4),
      fitsWidth: toolbar.getBoundingClientRect().right <= window.innerWidth,
    };
  });
  expect(mobile1SlotToolbar.singleRow).toBe(true);
  expect(mobile1SlotToolbar.fitsWidth).toBe(true);
  await fourPopup.setViewportSize({ width: 1280, height: 720 });
  await fourPopup.getByRole("button", { name: "Camera tiếp theo", exact: true }).click();
  await expect(fourPopup.locator(".stream-camera-name")).toHaveText("CAM 02");
  await expect(fourPopup).toHaveURL(/\/stream\?slots=1&cameras=22222222-2222-4222-8222-222222222222/);
  await fourPopup.keyboard.press("ArrowLeft");
  await expect(fourPopup.locator(".stream-camera-name")).toHaveText("CAM 01");
  await fourPopup.getByRole("button", { name: "Mở sự kiện của CAM 01", exact: true }).click();
  await expect(fourPopup).toHaveURL(/\/live\?camera=22222222-2222-4222-8222-222222222221/);
  await expect(fourPopup.locator(".camera-activity")).toBeVisible();
  await fourPopup.close();

  expect(pageErrors).toEqual([]);
});

