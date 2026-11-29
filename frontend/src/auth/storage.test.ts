import { describe, expect, it } from "vitest";

import {
  ACCESS_TOKEN_STORAGE_KEY,
  clearAccessToken,
  readAccessToken,
  writeAccessToken
} from "./storage";

describe("session auth storage", () => {
  it("lưu, đọc và xóa JWT trong sessionStorage", () => {
    writeAccessToken("jwt-token");
    expect(readAccessToken()).toBe("jwt-token");
    expect(localStorage.getItem(ACCESS_TOKEN_STORAGE_KEY)).toBeNull();

    clearAccessToken();
    expect(readAccessToken()).toBeNull();
  });

  it("từ chối token rỗng", () => {
    expect(() => writeAccessToken("   ")).toThrow("Token không được để trống");
    expect(sessionStorage).toHaveLength(0);
  });
});
