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
});
