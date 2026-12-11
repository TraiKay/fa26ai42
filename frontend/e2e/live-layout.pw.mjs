import { expect, test } from "@playwright/test";

test("lưới liền kề giữ nguyên hình học qua loading, lỗi, phục hồi và nguồn dọc", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/login");
  const images = await page.evaluate(() => {
    return [[64, 36], [36, 64]].map(([width, height]) => {
      const canvas = document.createElement("canvas");
      canvas.width = width;
      canvas.height = height;
      const context = canvas.getContext("2d");
      context.fillStyle = "#26384a";
      context.fillRect(0, 0, width, height);
      return canvas.toDataURL("image/jpeg").split(",")[1];
    });
  });
  let phase = "loading";
  let roiFailed = false;
  let portrait = false;
  let sequence = 0;
  let release;
  const pending = new Promise((resolve) => { release = resolve; });
  const cameras = Array.from({ length: 4 }, (_, index) => ({
    public_id: `11111111-1111-4111-8111-11111111111${index}`,
    name: `Camera kiểm tra ${index + 1} với tên dài để kiểm tra chiều cao cố định`,
    enabled: true, source_type: "file", health_status: "unknown"
  }));
  await page.route("**/api/v1/cameras**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/cameras")) return route.fulfill({ json: cameras });
    if (path.endsWith("/rois")) return route.fulfill(roiFailed ? { status: 503, json: {} } : { json: [{
      public_id: "roi", name: "Vùng kiểm thử", enabled: true, rule_type: "intrusion",
      coordinate_space: { mode: "normalized", width: 1, height: 1 },
      polygon: [[0,0],[1,0],[1,1],[0,1]], groups_watched: ["people"], groups_forbidden: [], rule_parameters: {}
    }] });
    if (path.endsWith("/image")) return route.fulfill(phase === "image-error" ?
      { status: 503, json: {} } : { contentType: "image/jpeg", body: Buffer.from(images[portrait ? 1 : 0], "base64") });
    if (phase === "loading") await pending;
    if (phase === "error") return route.fulfill({ status: 503, json: {} });
    if (phase === "empty") return route.fulfill({ status: 204 });
    return route.fulfill({ json: {
      camera_session_id: "session", frame_sequence: ++sequence, captured_at: "2026-11-23T00:00:00Z",
      source: portrait ? { width: 36, height: 64 } : { width: 64, height: 36 },
      objects: [{ canonical_track_id: "person", class_name: "person", semantic_class: null,
        group: "people", foot_point: { x: 12, y: 20 }, bbox: { x1: 5, y1: 8, x2: 20, y2: 20 } }]
    } });
  });
  await page.getByLabel("Tên đăng nhập").fill("e2e-guard");
  await page.getByLabel("Mật khẩu").fill(`e2e-${process.env.E2E_RUN_ID}`);
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await page.getByRole("link", { name: "Giám sát trực tiếp" }).click();
  await expect(page.locator(".camera-video-viewport")).toHaveCount(4);
  await expect(page.getByText("Đang tải khung hình…", { exact: true })).toHaveCount(4);

  const geometry = () => page.locator(".camera-tile").evaluateAll((tiles) => tiles.map((tile) =>
    [tile, tile.querySelector("h2"), tile.querySelector(".camera-video-viewport"),
      tile.querySelector(".camera-frame-info")].map((node) => {
      const rect = node.getBoundingClientRect();
      return [rect.x, rect.y, rect.width, rect.height];
    })));
  const baseline = await geometry();
  expect(baseline[1][0][0]).toBeCloseTo(baseline[0][0][0] + baseline[0][0][2], 3);
  expect(baseline[3][0][1]).toBeCloseTo(baseline[0][0][1] + baseline[0][0][3], 3);
  expect(await page.locator(".camera-wall").evaluate((node) => getComputedStyle(node).gap)).toBe("0px");
  expect(await page.locator(".camera-tile").first().evaluate((node) => getComputedStyle(node).borderRadius)).toBe("0px");

  phase = "error";
  release();
  await expect(page.locator(".camera-status-overlay [role=alert]")).toHaveCount(4);
  expect(await geometry()).toEqual(baseline);
  phase = "empty";
  await expect(page.getByText("Camera chưa có khung hình.", { exact: true })).toHaveCount(4);
  expect(await geometry()).toEqual(baseline);
  phase = "ready";
  await expect(page.locator(".latest-camera-frame")).toHaveCount(4);
  expect(await geometry()).toEqual(baseline);
  roiFailed = true;
  await expect(page.getByText(/Không tải được vùng giám sát/)).toHaveCount(4);
  expect(await geometry()).toEqual(baseline);

  for (let cycle = 0; cycle < 3; cycle++) {
    phase = "image-error";
    await expect(page.getByText(/Đang hiển thị ảnh trước đó/)).toHaveCount(4);
    const sources = await page.locator(".latest-camera-frame").evaluateAll((nodes) => nodes.map((node) => node.src));
    expect(await geometry()).toEqual(baseline);
    await expect(page.locator(".camera-status-overlay").first()).toHaveAttribute("aria-live", "polite");
    expect(await page.locator(".camera-status-overlay").first().evaluate((node) => getComputedStyle(node).position)).toBe("absolute");
    expect(await page.locator(".latest-camera-frame").evaluateAll((nodes) => nodes.map((node) => node.src))).toEqual(sources);
    phase = "ready";
    await expect(page.getByText(/Đang hiển thị ảnh trước đó/)).toHaveCount(0);
    expect(await geometry()).toEqual(baseline);
  }
  roiFailed = false;
  portrait = true;
  await expect(page.getByText(/Không tải được vùng giám sát/)).toHaveCount(0);
  await expect.poll(() => page.locator(".latest-camera-frame").first().evaluate((node) => node.naturalWidth)).toBe(36);
  expect(await geometry()).toEqual(baseline);
  // Blob URLs change on each frame. Sample again if the current image is still decoding.
  await expect.poll(async () => {
    const alignment = await page.locator(".live-camera-stage").first().evaluate((stage) => {
    const image = stage.querySelector("img");
    const canvas = stage.querySelector("canvas");
    const fit = (node, width, height) => {
      const rect = node.getBoundingClientRect();
      const scale = Math.min(rect.width / width, rect.height / height);
      return [rect.x + (rect.width - width * scale) / 2,
        rect.y + (rect.height - height * scale) / 2, width * scale, height * scale];
    };
    return {
      image: fit(image, image.naturalWidth, image.naturalHeight), canvas: fit(canvas, canvas.width, canvas.height),
      fits: [getComputedStyle(image).objectFit, getComputedStyle(canvas).objectFit],
      red: Array.from(canvas.getContext("2d").getImageData(5, 8, 1, 1).data)
    };
    });
    return {
      aligned: alignment.image.every((value, index) => Number.isFinite(value) && value === alignment.canvas[index]),
      fits: alignment.fits, red: alignment.red
    };
  }).toEqual({ aligned: true, fits: ["contain", "contain"], red: [198, 40, 57, 255] });
  await page.setViewportSize({ width: 375, height: 812 });
  const mobile = await geometry();
  phase = "image-error";
  await expect(page.getByText(/Đang hiển thị ảnh trước đó/)).toHaveCount(4);
  expect(await geometry()).toEqual(mobile);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});
