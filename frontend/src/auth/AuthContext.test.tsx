import { act, render } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { AuthApi, CurrentUser } from "../api/client";
import { AuthProvider } from "./AuthContext";
import { ACCESS_TOKEN_STORAGE_KEY } from "./storage";

const currentUser: CurrentUser = {
  public_id: "11111111-1111-4111-8111-111111111111",
  username: "operator",
  role: "user",
  is_active: true
};

const deferred = <T,>() => {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((promiseResolve, promiseReject) => {
    resolve = promiseResolve;
    reject = promiseReject;
  });
  return { promise, resolve, reject };
};

const createDeferredApi = (promise: Promise<CurrentUser>): AuthApi => ({
  login: vi.fn(),
  getCurrentUser: vi.fn(() => promise),
  setUnauthorizedHandler: vi.fn()
});

describe("AuthProvider cleanup", () => {
  it("thay unauthorized handler bằng no-op khi unmount", () => {
    let unauthorizedHandler: () => void = () => {
      throw new Error("handler chưa được thay thế");
    };
    const api: AuthApi = {
      login: vi.fn(),
      getCurrentUser: vi.fn(),
      setUnauthorizedHandler: vi.fn((handler: () => void) => {
        unauthorizedHandler = handler;
      })
    };
    const view = render(
      <AuthProvider api={api}>
        <span>child</span>
      </AuthProvider>
    );

    view.unmount();

    expect(api.setUnauthorizedHandler).toHaveBeenCalledTimes(2);
    expect(() => unauthorizedHandler()).not.toThrow();
  });

  it("không cập nhật state khi /auth/me resolve sau unmount", async () => {
    sessionStorage.setItem(ACCESS_TOKEN_STORAGE_KEY, "token");
    const request = deferred<CurrentUser>();
    const view = render(
      <AuthProvider api={createDeferredApi(request.promise)}>
        <span>child</span>
      </AuthProvider>
    );
    view.unmount();

    await act(async () => request.resolve(currentUser));
    expect(sessionStorage.getItem(ACCESS_TOKEN_STORAGE_KEY)).toBe("token");
  });

  it("không logout khi /auth/me reject sau unmount", async () => {
    sessionStorage.setItem(ACCESS_TOKEN_STORAGE_KEY, "token");
    const request = deferred<CurrentUser>();
    const view = render(
      <AuthProvider api={createDeferredApi(request.promise)}>
        <span>child</span>
      </AuthProvider>
    );
    view.unmount();

    await act(async () => request.reject(new Error("late failure")));
    expect(sessionStorage.getItem(ACCESS_TOKEN_STORAGE_KEY)).toBe("token");
  });
});
