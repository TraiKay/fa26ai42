import { afterEach, expect, it, vi } from "vitest";

afterEach(() => { vi.unstubAllGlobals(); vi.resetModules(); });

it.each(["http://127.0.0.1:60381", "http://127.0.0.1:18082"])("bật đúng public ID CAM 01 trên địa chỉ đã duyệt %s", async origin => {
  vi.stubGlobal("window", { location: { origin } });
  const { intrusionTrialCameraId } = await import("./intrusionTrial");
  expect(intrusionTrialCameraId).toBe("d7c668ac-da24-4d21-815e-026e28f4e6f9");
});

it.each(["http://127.0.0.1:18093", "http://localhost:18082", "https://127.0.0.1:18082"])("các địa chỉ khác dùng cách hiển thị đang có: %s", async origin => {
  vi.stubGlobal("window", { location: { origin } });
  const { intrusionTrialCameraId } = await import("./intrusionTrial");
  expect(intrusionTrialCameraId).toBeUndefined();
});
