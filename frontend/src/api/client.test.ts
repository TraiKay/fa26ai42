import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiClient, resolveApiBaseUrl } from "./client";

const jsonResponse = (body: unknown, status = 200): Response =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" }
  });

describe("ApiClient", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("đăng nhập bằng JSON và không gửi Authorization", async () => {
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValue(jsonResponse({ access_token: "jwt-token", token_type: "bearer", expires_in: 900 }));
    vi.stubGlobal("fetch", fetchMock);
    const client = new ApiClient({ baseUrl: "/api/v1", getAccessToken: () => null });

    await expect(client.login("operator", "password-123")).resolves.toEqual({
      access_token: "jwt-token",
      token_type: "bearer",
      expires_in: 900
    });

    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/auth/token",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ username: "operator", password: "password-123" })
      })
    );
    const headers = new Headers(fetchMock.mock.calls[0]?.[1]?.headers);
    expect(headers.get("Content-Type")).toBe("application/json");
    expect(headers.has("Authorization")).toBe(false);
  });

  it("gửi Bearer token khi đọc người dùng hiện tại", async () => {
    const currentUser = {
      public_id: "11111111-1111-4111-8111-111111111111",
      username: "operator",
      role: "user" as const,
      is_active: true
    };
    const fetchMock = vi.fn<typeof fetch>().mockResolvedValue(jsonResponse(currentUser));
    vi.stubGlobal("fetch", fetchMock);
    const client = new ApiClient({ baseUrl: "/api/v1/", getAccessToken: () => "jwt-token" });

    await expect(client.getCurrentUser()).resolves.toEqual(currentUser);

    expect(fetchMock).toHaveBeenCalledWith("/api/v1/auth/me", expect.any(Object));
    const headers = new Headers(fetchMock.mock.calls[0]?.[1]?.headers);
    expect(headers.get("Authorization")).toBe("Bearer jwt-token");
  });

  it("gọi unauthorized handler khi API trả 401", async () => {
    const onUnauthorized = vi.fn();
    vi.stubGlobal("fetch", vi.fn<typeof fetch>().mockResolvedValue(jsonResponse({ detail: "Phiên hết hạn" }, 401)));
    const client = new ApiClient({
      baseUrl: "/api/v1",
      getAccessToken: () => "expired-token",
      onUnauthorized
    });

    await expect(client.getCurrentUser()).rejects.toMatchObject({ status: 401, message: "Phiên hết hạn" });
    expect(onUnauthorized).toHaveBeenCalledOnce();
  });

  it("không xóa phiên khi API trả 403", async () => {
    const onUnauthorized = vi.fn();
    vi.stubGlobal("fetch", vi.fn<typeof fetch>().mockResolvedValue(jsonResponse({ detail: "Không đủ quyền" }, 403)));
    const client = new ApiClient({
      baseUrl: "/api/v1",
      getAccessToken: () => "valid-token",
      onUnauthorized
    });

    await expect(client.getCurrentUser()).rejects.toMatchObject({ status: 403, message: "Không đủ quyền" });
    expect(onUnauthorized).not.toHaveBeenCalled();
  });

  it("dùng lỗi HTTP an toàn khi response lỗi không phải JSON", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn<typeof fetch>().mockResolvedValue(new Response("gateway failure", { status: 502 }))
    );
    const client = new ApiClient({ baseUrl: "/api/v1", getAccessToken: () => null });

    await expect(client.getCurrentUser()).rejects.toMatchObject({
      status: 502,
      message: "Yêu cầu không thành công (502)"
    });
  });

  it("cho phép thay unauthorized handler sau khi khởi tạo", async () => {
    const fetchMock = vi.fn<typeof fetch>().mockResolvedValue(jsonResponse({ detail: "Hết phiên" }, 401));
    vi.stubGlobal("fetch", fetchMock);
    const client = new ApiClient({ baseUrl: "/api/v1", getAccessToken: () => "expired" });

    await expect(client.getCurrentUser()).rejects.toMatchObject({ status: 401 });
    const replacement = vi.fn();
    client.setUnauthorizedHandler(replacement);
    await expect(client.getCurrentUser()).rejects.toMatchObject({ status: 401 });

    expect(replacement).toHaveBeenCalledOnce();
  });

  it("không dùng detail rỗng hoặc sai kiểu làm public error", async () => {
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(jsonResponse({ detail: "" }, 500))
      .mockResolvedValueOnce(jsonResponse({ detail: { internal: "secret" } }, 500));
    vi.stubGlobal("fetch", fetchMock);
    const client = new ApiClient({ baseUrl: "/api/v1", getAccessToken: () => null });

    await expect(client.getCurrentUser()).rejects.toMatchObject({ message: "Yêu cầu không thành công (500)" });
    await expect(client.getCurrentUser()).rejects.toMatchObject({ message: "Yêu cầu không thành công (500)" });
  });

  it("chuẩn hóa API base URL từ môi trường", () => {
    expect(resolveApiBaseUrl(" https://example.test/api/v1 ")).toBe("https://example.test/api/v1");
    expect(resolveApiBaseUrl("   ")).toBe("/api/v1");
    expect(resolveApiBaseUrl(undefined)).toBe("/api/v1");
  });

  it("gọi đúng endpoint ROI clip và các API kho lưu video", async () => {
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(new Response(new Blob(["mp4"]), { status: 200 }))
      .mockResolvedValueOnce(new Response(new Blob(["roi"]), { status: 200 }))
      .mockResolvedValueOnce(new Response(new Blob(["jpg"]), { status: 200 }))
      .mockResolvedValueOnce(new Response(new Blob(["broi"]), { status: 200 }))
      .mockResolvedValueOnce(jsonResponse({ delete_all_enabled: true }))
      .mockResolvedValueOnce(jsonResponse({ media_root: "/workspace/media", protected_directories: [], storage: {}, database: {}, policy: {}, recent_items: [] }))
      .mockResolvedValueOnce(jsonResponse({ delete_all_enabled: false }))
      .mockResolvedValueOnce(jsonResponse({ deleted_files: 1, deleted_directories: 0, freed_bytes: 100 }))
      .mockResolvedValueOnce(jsonResponse({ deleted_files: 2, deleted_directories: 1, freed_bytes: 200 }))
      .mockResolvedValueOnce(jsonResponse({ dry_run: true, mode: "orphans", deleted_files: 0, deleted_directories: 0, freed_bytes: 0, cleared_db_media_refs: 0, deleted_db_events: 0, deleted_db_behaviors: 0 }))
      .mockResolvedValueOnce(jsonResponse({ deleted_events: 1, deleted_event_groups: 1, deleted_behavior_occurrences: 0, deleted_deliveries: 0, deleted_other_rows: 0, deleted_files: 1, deleted_directories: 1, freed_bytes: 50 }));
    vi.stubGlobal("fetch", fetchMock);
    const client = new ApiClient({ baseUrl: "/api/v1", getAccessToken: () => "jwt-token" });
    const ac = new AbortController();

    await client.getEventClip("e1", ac.signal);
    await client.getEventClip("e1", ac.signal, "roi");
    await client.getBehaviorMedia("b1", "snapshot", ac.signal, "roi");
    await client.getBehaviorMedia("b1", "clip", ac.signal, "roi");
    await expect(client.getStorageUiFlags(ac.signal)).resolves.toEqual({ delete_all_enabled: true });
    await client.getStorageStats(ac.signal);
    await client.updateStorageSettings({ delete_all_enabled: false }, ac.signal);
    await client.deleteSubjectMedia("security_event", "e1", true, ac.signal);
    await client.deleteSubjectMedia("behavior_occurrence", "b1", false, ac.signal);
    await client.runStorageCleanup({ mode: "orphans", dry_run: true }, ac.signal);
    await client.deleteAllHistory("secret-pw", ac.signal);

    expect(fetchMock.mock.calls[0]?.[0]).toBe("/api/v1/events/e1/clip");
    expect(fetchMock.mock.calls[1]?.[0]).toBe("/api/v1/events/e1/clip?annotated=roi");
    expect(fetchMock.mock.calls[2]?.[0]).toBe("/api/v1/behavior-occurrences/b1/media/snapshot");
    expect(fetchMock.mock.calls[3]?.[0]).toBe("/api/v1/behavior-occurrences/b1/media/clip?annotated=roi");
    expect(fetchMock.mock.calls[4]?.[0]).toBe("/api/v1/storage/ui-flags");
    expect(fetchMock.mock.calls[5]?.[0]).toBe("/api/v1/storage/stats");
    expect(fetchMock.mock.calls[6]?.[0]).toBe("/api/v1/storage/settings");
    expect(fetchMock.mock.calls[7]?.[0]).toBe("/api/v1/storage/media/security_event/e1?include_snapshots=true");
    expect(fetchMock.mock.calls[8]?.[0]).toBe("/api/v1/storage/media/behavior_occurrence/b1?include_snapshots=false");
    expect(fetchMock.mock.calls[9]?.[0]).toBe("/api/v1/storage/cleanup");
    expect(fetchMock.mock.calls[10]?.[0]).toBe("/api/v1/storage/delete-all");
  });

  it("không kích hoạt onUnauthorized khi sai mật khẩu admin ở delete-all hoặc cleanup", async () => {
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(jsonResponse({ detail: "Invalid admin password" }, 401))
      .mockResolvedValueOnce(jsonResponse({ detail: "Invalid admin password" }, 401))
      .mockResolvedValueOnce(jsonResponse({ media_root: "/workspace/media", items: [] }, 200));
    vi.stubGlobal("fetch", fetchMock);
    const onUnauthorized = vi.fn();
    const client = new ApiClient({ baseUrl: "/api/v1", getAccessToken: () => "jwt-token", onUnauthorized });

    await expect(client.deleteAllHistory("wrong-pw")).rejects.toMatchObject({ status: 401 });
    await expect(client.runStorageCleanup({ mode: "wipe_videos", password: "wrong-pw" })).rejects.toMatchObject({ status: 401 });
    expect(onUnauthorized).not.toHaveBeenCalled();

    const ac = new AbortController();
    await expect(client.listCameraMediaSources(ac.signal)).resolves.toEqual({
      media_root: "/workspace/media",
      items: [],
    });
    expect(fetchMock.mock.calls[2]?.[0]).toBe("/api/v1/cameras/media-sources");
  });
});
