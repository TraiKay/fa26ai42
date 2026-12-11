import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "../api/client";
import { ACCESS_TOKEN_STORAGE_KEY } from "../auth/storage";
import { getCameraDetectionSettings, patchCameraDetectionSettings } from "./detectionApi";

afterEach(() => {
  sessionStorage.clear();
  vi.unstubAllGlobals();
});

describe("detectionApi", () => {
  it("loads and patches detection settings with auth token when present", async () => {
    sessionStorage.setItem(ACCESS_TOKEN_STORAGE_KEY, "jwt-abc");
    const fetchSpy = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(Response.json({ camera_id: "cam/1", current_revision: 1 }))
      .mockResolvedValueOnce(Response.json({ camera_id: "cam/1", current_revision: 2 }));
    vi.stubGlobal("fetch", fetchSpy);

    const got = await getCameraDetectionSettings("cam/1");
    expect(got.current_revision).toBe(1);
    expect(fetchSpy.mock.calls[0][0]).toBe("/api/v1/cameras/cam%2F1/detection-settings");
    expect((fetchSpy.mock.calls[0][1]?.headers as Record<string, string>).Authorization).toBe(
      "Bearer jwt-abc",
    );

    const patched = await patchCameraDetectionSettings("cam/1", {
      expected_revision: 1,
      expected_context_checksum: "a".repeat(64),
      rules: { gathering: { enabled: false } },
    });
    expect(patched.current_revision).toBe(2);
    expect(fetchSpy.mock.calls[1][1]?.method).toBe("PATCH");
  });

  it("maps HTTP errors cleanly for JSON detail, non-string detail, plain text and empty body", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn<typeof fetch>()
        .mockResolvedValueOnce(Response.json({ detail: "Xung đột revision" }, { status: 409 }))
        .mockResolvedValueOnce(Response.json({ detail: 123 }, { status: 422 }))
        .mockResolvedValueOnce(new Response("Bad Gateway", { status: 502 }))
        .mockResolvedValueOnce(new Response(null, { status: 403 })),
    );

    await expect(getCameraDetectionSettings("c1")).rejects.toMatchObject({
      status: 409,
      message: "Xung đột revision",
    });
    await expect(getCameraDetectionSettings("c1")).rejects.toMatchObject({
      status: 422,
      message: '{"detail":123}',
    });
    await expect(getCameraDetectionSettings("c1")).rejects.toMatchObject({
      status: 502,
      message: "Bad Gateway",
    });
    await expect(getCameraDetectionSettings("c1")).rejects.toBeInstanceOf(ApiError);
  });
});

