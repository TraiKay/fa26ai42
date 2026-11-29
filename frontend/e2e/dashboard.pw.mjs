import { expect, test } from "@playwright/test";

const password = `e2e-${process.env.E2E_RUN_ID}`;
const api = process.env.E2E_BROWSER_API_URL;
const streamPath = "/api/v1/events/stream";
const cameraId = "018f479c-d3dc-7a14-9364-f11e0fc51ea1";

async function login(page, username = "e2e-guard") {
  await page.goto("/login");
  await page.getByLabel("Tên đăng nhập").fill(username);
  await page.getByLabel("Mật khẩu").fill(password);
  await page.getByRole("button", { name: "Đăng nhập" }).click();
  await expect(page.getByRole("heading", { name: "Giám sát trực tiếp" })).toBeVisible();
}

async function signOut(page) {
  await page.locator(".session-menu summary").click();
  await page.getByRole("button", { name: "Đăng xuất" }).click();
}

async function seedEvent(request, score, notify) {
  const response = await request.post(`${api}/_e2e/events/${score}?notify=${notify}`, {
    headers: { "X-E2E-Run": process.env.E2E_RUN_ID }
  });
  expect(response.ok()).toBe(true);
  return response.json();
}

test("xem tám nguồn cùng lúc và chuyển sang nhóm bốn trên màn hình hẹp", async ({ page, request }) => {
  await page.addInitScript(() => {
    window.roiBoxColors = [];
    const draw = CanvasRenderingContext2D.prototype.strokeRect;
    CanvasRenderingContext2D.prototype.strokeRect = function(...args) {
      window.roiBoxColors.push(this.strokeStyle);
      return draw.apply(this, args);
    };
  });
  let frameFixture;
  await page.route("**/cameras/*/live-frame", async (route) => {
    if (!route.request().url().includes(cameraId)) return route.fulfill({status:204});
    const frame = {...frameFixture};
    frame.objects = [{canonical_track_id:"test-person",class_id:3,class_name:"person",group:"people",
      semantic_class:null,confidence:.95,bbox:{x1:5,y1:1,x2:10,y2:3},foot_point:{x:8,y:3}}];
    return route.fulfill({json:frame});
  });
  const token = await request.post("/api/v1/auth/token", { data: { username: "e2e-admin", password } });
  const headers = { Authorization: `Bearer ${(await token.json()).access_token}` };
  frameFixture = await (await request.get(`/api/v1/cameras/${cameraId}/live-frame`,{headers})).json();
  const ids = [];
  try {
    for (let i = 2; i <= 8; i++) {
      const response = await request.post("/api/v1/cameras", { headers, data: {
        name: `Nguồn thử ${i}`, source_type: "file", source_uri: `samples/test-${i}.mp4`, enabled: true
      } });
      expect(response.ok()).toBe(true);
      ids.push((await response.json()).public_id);
    }
    await login(page);
    await page.getByRole("link", { name: "Giám sát trực tiếp" }).click();
    await expect(page.getByRole("button", { name: "Full · Tất cả camera" })).toHaveAttribute("aria-pressed", "true");
    await expect(page.locator(".camera-tile")).toHaveCount(8);
    await expect(page.getByRole("img", { name: "Khung hình mới nhất" })).toBeVisible();
    await expect.poll(() => page.evaluate(() => window.roiBoxColors.includes("#c62839"))).toBe(true);
    await expect(page.getByRole("region", { name: "Nguồn thử 8" })).toContainText("chưa có khung hình");
    await page.getByRole("button", { name: "Xem Camera E2E", exact: true }).click();
    const activity = page.getByRole("complementary", { name: "Hoạt động camera" });
    await expect(activity.getByRole("heading", { name: "Cảnh báo" })).toBeVisible();
    await activity.getByRole("link", { name: /Xâm nhập/ }).first().click();
    await expect(page.getByRole("region", { name: "Chi tiết nhóm cảnh báo" })).toBeVisible();
    await page.getByRole("link", { name: "Xem camera", exact:true }).click();
    await page.getByRole("button", { name: "Full · Tất cả camera" }).click();
    await page.getByRole("button", { name: "Xem Nguồn thử 8", exact: true }).click();
    await expect(activity.getByText("Không có nhóm cảnh báo trong bộ lọc này.")).toBeVisible();
    await page.getByRole("button", { name: "Full · Tất cả camera" }).click();
    await page.setViewportSize({ width: 375, height: 812 });
    await page.getByRole("button", { name: "4 camera" }).click();
    await page.getByLabel("Nhóm camera").selectOption("1");
    await expect(page.locator(".camera-tile")).toHaveCount(4);
    await expect(page.getByRole("heading", { name: "Nguồn thử 8" })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  } finally {
    await page.unrouteAll({behavior:"wait"});
    for (const id of ids) await request.delete(`/api/v1/cameras/${id}`, { headers });
  }
});

test("đăng nhập bằng bàn phím, đổi VI/EN, khôi phục phiên và đăng xuất", async ({ page }) => {
  await page.goto("/live");
  await expect(page).toHaveURL(/\/login$/);
  const username = page.getByLabel("Tên đăng nhập");
  const passwordInput = page.getByLabel("Mật khẩu");
  await page.keyboard.press("Tab");
  await expect(page.getByRole("button", { name: "Tiếng Việt" })).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("button", { name: "English" })).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(username).toBeFocused();
  await username.fill("e2e-guard");
  await page.keyboard.press("Tab");
  await expect(passwordInput).toBeFocused();
  await passwordInput.fill("invalid-demo-password");
  await passwordInput.press("Enter");
  await expect(page.getByRole("alert")).toHaveText("Tên đăng nhập hoặc mật khẩu không đúng");
  await page.getByRole("button", { name: "English" }).click();
  await expect(page.getByLabel("Username")).toHaveValue("e2e-guard");
  const passwordEn = page.getByLabel("Password");
  await expect(passwordEn).toHaveValue("invalid-demo-password");
  await expect(page.getByRole("alert")).toHaveText("Incorrect username or password");
  await passwordEn.fill(password);
  await passwordEn.press("Enter");
  await expect(page).toHaveURL(/\/live$/);
  const navigation = page.getByRole("navigation", { name: "Main navigation" });
  await expect(navigation.getByRole("link", { name: "Live monitoring" })).toHaveAttribute("aria-current", "page");
  await expect(navigation.getByRole("link")).toHaveCount(2);
  await expect(navigation.getByRole("link", { name: "Demo", exact: true })).toHaveCount(0);
  await page.reload();
  await expect(navigation.getByRole("link", { name: "Live monitoring" })).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await page.goto("/demo");
  await expect(page.getByRole("heading", { name: "Page not found", exact: true })).toBeVisible();
  await expect(navigation.getByRole("link", { name: "Demo", exact: true })).toHaveCount(0);
  await page.locator(".session-menu summary").click();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
});

test("phân quyền bảo vệ và quản trị trên UI và API", async ({ page, request }) => {
  await login(page);
  await expect(page.getByRole("link", { name: "Cài đặt" })).toHaveCount(0);
  await page.goto("/admin/config");
  await expect(page).toHaveURL(/\/forbidden$/);
  const session = await request.post("/api/v1/auth/token", {
    data: { username: "e2e-guard", password }
  });
  expect(session.ok()).toBe(true);
  const { access_token } = await session.json();
  const forbidden = await request.get("/api/v1/config-revisions", {
    headers: { Authorization: `Bearer ${access_token}` }
  });
  expect(forbidden.status()).toBe(403);
  await signOut(page);
  await login(page, "e2e-admin");
  const navigation = page.getByRole("navigation", { name: "Điều hướng chính" });
  await expect(navigation.getByRole("link")).toHaveCount(3);
  await page.goto("/demo");
  await expect(page.getByRole("heading", { name: "Không tìm thấy trang", exact: true })).toBeVisible();
  await expect(navigation.getByRole("link", { name: "Trình diễn", exact: true })).toHaveCount(0);
  await navigation.getByRole("link", { name: "Cài đặt", exact: true }).click();
  await expect(page.getByRole("link", { name: "Vùng giám sát", exact: true })).toHaveAttribute("aria-current", "page");
  await page.getByRole("link", { name: "Cấu hình", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Quản lý cấu hình" })).toBeVisible();
  await expect(page.getByRole("spinbutton", { name: "Chống nhiễu (giây)" })).toBeVisible();
});

test("bảo vệ mở bằng chứng, xác nhận và xử lý sự kiện có ghi chú", async ({ page }) => {
  await login(page);
  await page.getByRole("link", { name: "Sự kiện", exact: true }).click();
  await page.getByRole("tab", { name: /Các lần/ }).click();
  const entry = page.getByRole("button", { name: /SK-/ });
  await entry.first().click();
  const detail = page.getByRole("region", { name: "Chi tiết sự kiện" });
  const evidence = detail.getByRole("img", {name:"Ảnh toàn khung tại thời điểm sự kiện"});
  await expect(evidence).toBeVisible();
  await expect.poll(() => evidence.evaluate((img) => img.naturalWidth)).toBe(160);
  await detail.getByLabel("Ghi chú xử lý").fill("Đã kiểm tra tại chỗ");
  await detail.getByRole("button", { name: "Xác nhận", exact: true }).click();
  await expect(entry.first()).toContainText("Đã xác nhận");
  await expect(detail.getByText("Đã kiểm tra tại chỗ", { exact: true })).toBeVisible();
  await detail.getByLabel("Ghi chú xử lý").fill("Đã hoàn tất kiểm tra");
  await detail.getByRole("button", { name: "Đánh dấu đã xử lý" }).click();
  await expect(entry.first()).toContainText("Đã xử lý");
  await page.reload();
  await page.getByRole("button", { name: /Đã xử lý/ }).first().click();
  await page.getByRole("button", { name: /^Xâm nhập.*ROI gốc/ }).first().click();
  await page.getByRole("tab", { name: /Các lần/ }).click();
  await entry.first().click();
  await expect(detail.getByText("Đã hoàn tất kiểm tra", { exact: true })).toBeVisible();
  await expect(detail.getByText("Sự kiện đã ở trạng thái cuối.")).toBeVisible();
});

test("SSE nối lại với cursor và tải bù sự kiện bị lỡ", async ({ page, request }) => {
  await page.addInitScript((path) => {
    const fetchOriginal = window.fetch.bind(window);
    window.fetch = (input, init) => {
      if (!String(input).endsWith(path)) return fetchOriginal(input, init);
      const drop = new AbortController();
      window.addEventListener("e2e-drop-sse", () => drop.abort(), {
        once: true, signal: init.signal
      });
      return fetchOriginal(input, { ...init, signal: AbortSignal.any([init.signal, drop.signal]) });
    };
  }, streamPath);
  await login(page);
  await page.getByRole("link", { name: "Sự kiện", exact: true }).click();
  await expect(page.getByText("Đã kết nối luồng sự kiện.")).toBeVisible();
  const { cursor } = await seedEvent(request, 78, true);
  expect(cursor).toMatch(/^\d+-\d+$/);
  await expect(page.getByRole("button", { name: /^Xâm nhập.*ROI gốc.*2 lần/ })).toBeVisible();
  const resumed = page.waitForRequest((candidate) =>
    candidate.url().endsWith(streamPath) && candidate.headers()["last-event-id"] === cursor);
  await page.evaluate(() => window.dispatchEvent(new Event("e2e-drop-sse")));
  await expect(page.getByText("Đang kết nối lại luồng sự kiện…")).toBeVisible();
  await seedEvent(request, 79, false);
  await resumed;
  await expect(page.getByText("Đã kết nối luồng sự kiện.")).toBeVisible();
  await expect(page.getByRole("button", { name: /^Xâm nhập.*ROI gốc.*3 lần/ })).toBeVisible();
});

test("admin vẽ trên ảnh camera, lưu ROI và mở lại đúng đa giác", async ({ page }) => {
  await login(page, "e2e-admin");
  await page.getByRole("link", { name: "Giám sát trực tiếp" }).click();
  const frame = page.getByRole("img", { name: "Khung hình mới nhất" });
  await expect.poll(() => frame.evaluate((img) => img.naturalWidth)).toBe(16);
  await page.getByRole("link", { name: "Cài đặt", exact: true }).click();
  await page.getByRole("button", { name: "Thêm vùng" }).click();
  await page.getByLabel("Tên vùng").fill("ROI thử trình duyệt");
  await page.getByRole("checkbox", { name: "Người", exact: true }).check();
  await page.getByRole("checkbox", { name: "Bật vùng" }).uncheck();
  const drawing = page.getByRole("img", { name: "Bản vẽ vùng giám sát" });
  await expect(drawing.locator("image")).toBeAttached();
  for (const position of [{ x: 70, y: 60 }, { x: 210, y: 60 }, { x: 150, y: 130 }]) {
    await drawing.click({ position });
  }
  const polygon = drawing.locator("polygon");
  const original = await polygon.getAttribute("points");
  expect(original?.split(" ")).toHaveLength(3);
  const created = page.waitForResponse((response) => response.status() === 201 &&
    response.url().endsWith(`/cameras/${cameraId}/rois`));
  await page.getByRole("button", { name: "Lưu vùng" }).click();
  const response = await created;
  expect((await response.json()).coordinate_space).toEqual({ width: 16, height: 9, mode: "normalized" });
  await page.reload();
  await page.getByRole("button", { name: "Sửa ROI thử trình duyệt" }).click();
  await expect(polygon).toHaveAttribute("points", original);
});

test("màn hình hẹp giữ landmark, nhãn và không tràn ngang", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await login(page, "e2e-admin");
  await expect(page.getByRole("main")).toHaveCount(1);
  await expect(page.getByRole("navigation")).toHaveCount(1);
  await page.getByRole("link", { name: "Cài đặt", exact: true }).click();
  await page.getByRole("link", { name: "Cấu hình", exact: true }).click();
  await expect(page.getByRole("spinbutton", { name: "Chống nhiễu (giây)" })).toBeVisible();
  await page.getByRole("button", { name: "English" }).click();
  await expect(page.getByRole("link", { name: "Configuration", exact: true })).toHaveAttribute("aria-current", "page");
  await page.setViewportSize({ width: 320, height: 768 });
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
});

test("admin tạo kênh và theo dõi gửi thử từ hàng đợi đến lịch sử", async ({ page, request }) => {
  await login(page);
  await expect(page.getByRole("link", { name: "Kênh cảnh báo" })).toHaveCount(0);
  await page.goto("/admin/alerts");
  await expect(page).toHaveURL(/\/forbidden$/);
  await signOut(page);
  await login(page, "e2e-admin");
  await page.getByRole("link", { name: "Cài đặt", exact: true }).click();
  await page.getByRole("link", { name: "Kênh cảnh báo" }).click();
  await page.getByRole("button", { name: "Thêm kênh" }).click();
  await page.getByLabel("Tên kênh").fill("Dashboard thử E2E");
  await page.getByRole("button", { name: "Lưu kênh" }).click();
  await page.getByRole("button", { name: "Gửi thử Dashboard thử E2E" }).click();
  await page.getByRole("button", { name: "Xác nhận gửi thử" }).click();
  const history = page.getByRole("region", { name: "Lịch sử gửi cảnh báo" });
  await expect(history.getByText("Chờ gửi · 0 lần thử")).toBeVisible();
  const response = await request.post(`${api}/_e2e/process-alert`, {
    headers: { "X-E2E-Run": process.env.E2E_RUN_ID }
  });
  expect(response.ok()).toBe(true);
  expect(await response.json()).toEqual({ processed: true });
  await page.getByRole("button", { name: "Tải lịch sử mới nhất" }).click();
  await expect(history.getByText("Đã gửi · 1 lần thử")).toBeVisible();
  await page.reload();
  await page.getByRole("button", { name: "Lịch sử Dashboard thử E2E" }).click();
  await expect(history.getByText("Đã gửi · 1 lần thử")).toBeVisible();
});
