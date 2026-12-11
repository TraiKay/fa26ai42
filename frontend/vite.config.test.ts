import { describe, expect, it } from "vitest";

import config from "./vite.config";

describe("Vite development server", () => {
  it("proxy API cùng-origin sang FastAPI local", async () => {
    const resolved =
      typeof config === "function"
        ? await config({ command: "serve", mode: "development", isSsrBuild: false, isPreview: false })
        : config;

    expect(resolved.server?.proxy?.["/api"]).toMatchObject({
      target: "http://127.0.0.1:8000",
      changeOrigin: false
    });
    expect(resolved.preview?.proxy?.["/api"]).toMatchObject({
      target: "http://127.0.0.1:8000",
      changeOrigin: false
    });
  });
});
