import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useSearchParams } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { App, AppRoutes } from "./App";
import { ApiError, type AuthApi, type CurrentUser } from "./api/client";
import { AuthProvider, useAuth } from "./auth/AuthContext";
import { ACCESS_TOKEN_STORAGE_KEY } from "./auth/storage";
import { useLocale } from "./i18n/LocaleContext";

vi.mock("./pages/LivePage", () => ({
  LivePage: function LivePageStub() {
    const [params] = useSearchParams();
    return <h1>{params.get("manage") === "cameras" ? "Live · Quản lý camera" : "Giám sát trực tiếp"}</h1>;
  }
}));
vi.mock("./pages/RoiAdminPage", () => ({
  RoiAdminPage: () => <h1>Vùng giám sát</h1>
}));
vi.mock("./pages/ConfigAdminPage", () => ({
  ConfigAdminPage: () => <h1>Cấu hình</h1>
}));
vi.mock("./pages/StorageAdminPage", () => ({
  StorageAdminPage: () => <h1>Kho lưu video</h1>
}));
vi.mock("./pages/StreamWallPage", () => ({
  StreamWallPage: () => <h1>Tường Stream</h1>
}));

afterEach(() => {
  vi.restoreAllMocks();
  localStorage.clear();
});

const operator: CurrentUser = {
  public_id: "11111111-1111-4111-8111-111111111111",
  username: "operator",
  role: "user",
  is_active: true
};

const admin: CurrentUser = {
  ...operator,
  public_id: "22222222-2222-4222-8222-222222222222",
  username: "admin",
  role: "admin"
};

interface FakeAuthApi extends AuthApi {
  emitUnauthorized: () => void;
}

const createAuthApi = (currentUser: CurrentUser = operator): FakeAuthApi => {
  let unauthorizedHandler: () => void = () => undefined;
  return {
    login: vi.fn().mockResolvedValue({
      access_token: "jwt-token",
      token_type: "bearer",
      expires_in: 900
    }),
    getCurrentUser: vi.fn().mockResolvedValue(currentUser),
    setUnauthorizedHandler: vi.fn((handler: () => void) => {
      unauthorizedHandler = handler;
    }),
    emitUnauthorized: () => unauthorizedHandler()
  };
};

const renderApp = (api: AuthApi, initialPath = "/") =>
  render(
    <MemoryRouter initialEntries={[initialPath]}>
      <AuthProvider api={api}>
        <AppRoutes />
      </AuthProvider>
    </MemoryRouter>
  );

describe("authentication and RBAC app shell", () => {
  it("chuyển trang Demo về đăng nhập khi chưa có phiên", async () => {
    renderApp(createAuthApi(), "/demo");
    expect(await screen.findByRole("heading", { name: "Đăng nhập hệ thống" })).toBeInTheDocument();
  });

  it.each([admin, operator])("ẩn Demo và từ chối đường dẫn cũ cho $role", async account => {
    sessionStorage.setItem(ACCESS_TOKEN_STORAGE_KEY, "navigation-test-token");
    const user = userEvent.setup();
    renderApp(createAuthApi(account), "/demo");
    expect(await screen.findByRole("heading", { name: "Không tìm thấy trang" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Trình diễn" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "English" }));
    expect(screen.getByRole("heading", { name: "Page not found" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Demo" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("link", { name: "Live monitoring" }));
    expect(await screen.findByRole("heading", { name: "Giám sát trực tiếp" })).toBeInTheDocument();
  });

  it("render App production wrapper ở trạng thái chưa đăng nhập", async () => {
    render(<App />);
    expect(await screen.findByRole("heading", { name: "Đăng nhập hệ thống" })).toBeInTheDocument();
  });

  it("đăng nhập, lưu token và logout mà không lưu mật khẩu", async () => {
    const api = createAuthApi();
    const user = userEvent.setup();
    renderApp(api);

    expect(await screen.findByRole("heading", { name: "Đăng nhập hệ thống" })).toBeInTheDocument();
    await user.type(screen.getByLabelText("Tên đăng nhập"), "operator");
    await user.type(screen.getByLabelText("Mật khẩu"), "password-123");
    await user.click(screen.getByRole("button", { name: "Đăng nhập" }));

    expect(await screen.findByRole("heading", { name: "Giám sát trực tiếp" })).toBeInTheDocument();
    expect(sessionStorage.getItem(ACCESS_TOKEN_STORAGE_KEY)).toBe("jwt-token");
    expect(JSON.stringify(sessionStorage)).not.toContain("password-123");
    expect(api.login).toHaveBeenCalledWith("operator", "password-123");

    await user.click(screen.getByText("operator", { selector: "summary strong" }));
    await user.click(screen.getByRole("button", { name: "Đăng xuất" }));
    expect(await screen.findByRole("heading", { name: "Đăng nhập hệ thống" })).toBeInTheDocument();
    expect(sessionStorage.getItem(ACCESS_TOKEN_STORAGE_KEY)).toBeNull();
  });

  it("phục hồi phiên bằng /auth/me khi sessionStorage có token", async () => {
    sessionStorage.setItem(ACCESS_TOKEN_STORAGE_KEY, "persisted-token");
    const api = createAuthApi(admin);
    renderApp(api);

    expect(await screen.findByText("admin")).toBeInTheDocument();
    expect(api.getCurrentUser).toHaveBeenCalledOnce();
    expect(screen.getByRole("link", { name: "Cài đặt" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Tài khoản" })).not.toBeInTheDocument();
  });

  it("xóa token khi không thể phục hồi phiên", async () => {
    sessionStorage.setItem(ACCESS_TOKEN_STORAGE_KEY, "invalid-token");
    const api = createAuthApi();
    vi.mocked(api.getCurrentUser).mockRejectedValueOnce(new Error("Phiên không hợp lệ"));
    renderApp(api);

    expect(await screen.findByRole("heading", { name: "Đăng nhập hệ thống" })).toBeInTheDocument();
    expect(sessionStorage.getItem(ACCESS_TOKEN_STORAGE_KEY)).toBeNull();
  });

  it("xóa phiên và về trang đăng nhập khi API báo 401", async () => {
    sessionStorage.setItem(ACCESS_TOKEN_STORAGE_KEY, "expired-token");
    const api = createAuthApi();
    renderApp(api);
    expect(await screen.findByRole("heading", { name: "Giám sát trực tiếp" })).toBeInTheDocument();

    act(() => api.emitUnauthorized());

    expect(await screen.findByRole("heading", { name: "Đăng nhập hệ thống" })).toBeInTheDocument();
    expect(sessionStorage.getItem(ACCESS_TOKEN_STORAGE_KEY)).toBeNull();
  });

  it("user không thấy navigation quản trị và bị chặn khi mở route admin", async () => {
    sessionStorage.setItem(ACCESS_TOKEN_STORAGE_KEY, "user-token");
    const api = createAuthApi(operator);
    renderApp(api, "/admin/users");

    expect(await screen.findByRole("heading", { name: "Bạn không có quyền truy cập" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Cài đặt" })).not.toBeInTheDocument();
    expect(sessionStorage.getItem(ACCESS_TOKEN_STORAGE_KEY)).toBe("user-token");
  });

  it("admin dùng ba tab cài đặt với link quản trị cũ và ẩn Kênh cảnh báo", async () => {
    sessionStorage.setItem(ACCESS_TOKEN_STORAGE_KEY, "admin-token");
    const api = createAuthApi(admin);
    const user = userEvent.setup();
    const view = renderApp(api, "/admin/config");

    expect(await screen.findByRole("heading", { name: "Cấu hình" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Cài đặt" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Cấu hình" })).toHaveAttribute("aria-current", "page");
    expect(screen.queryByRole("link", { name: "Camera" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Kênh cảnh báo" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("link", { name: "Vùng giám sát" }));
    expect(await screen.findByRole("heading", { name: "Vùng giám sát" })).toBeInTheDocument();
    await user.click(screen.getByRole("link", { name: "Kho lưu video" }));
    expect(await screen.findByRole("heading", { name: "Kho lưu video" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "English" }));
    expect(screen.getByRole("link", { name: "Video storage" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Settings" })).toHaveAttribute("aria-current", "page");
    expect(screen.queryByRole("link", { name: "Alert channels" })).not.toBeInTheDocument();
    view.unmount();

    const removedAdminView = renderApp(createAuthApi(admin), "/admin/alerts");
    expect(await screen.findByRole("heading", { name: "Page not found" })).toBeInTheDocument();
    removedAdminView.unmount();

    const removedOperatorView = renderApp(createAuthApi(operator), "/admin/alerts");
    expect(await screen.findByRole("heading", { name: "Page not found" })).toBeInTheDocument();
    removedOperatorView.unmount();
  });

  it("chuyển link Tài khoản cũ về Live khi có quyền admin", async () => {
    sessionStorage.setItem(ACCESS_TOKEN_STORAGE_KEY, "admin-token");
    renderApp(createAuthApi(admin), "/admin/users");
    expect(await screen.findByRole("heading", { name: "Giám sát trực tiếp" })).toBeInTheDocument();
  });

  it.each([
    [admin, "Live · Quản lý camera"],
    [operator, "Bạn không có quyền truy cập"]
  ] as const)("giữ quyền ở đường dẫn quản lý camera cũ cho $role", async (account, heading) => {
    sessionStorage.setItem(ACCESS_TOKEN_STORAGE_KEY, "test-token");
    renderApp(createAuthApi(account), "/admin/cameras");
    expect(await screen.findByRole("heading", { name: heading })).toBeInTheDocument();
  });

  it("giữ dữ liệu đăng nhập, dịch lỗi đã hiện và nhớ VI/EN qua lần mở lại", async () => {
    const api = createAuthApi();
    vi.mocked(api.login).mockRejectedValueOnce(new ApiError(401, "Tên đăng nhập hoặc mật khẩu không đúng"));
    const user = userEvent.setup();
    const app = renderApp(api, "/login");
    await user.type(screen.getByLabelText("Tên đăng nhập"), "operator");
    await user.type(screen.getByLabelText("Mật khẩu"), "try-again");
    await user.click(screen.getByRole("button", { name: "Đăng nhập" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Tên đăng nhập hoặc mật khẩu không đúng");

    await user.click(screen.getByRole("button", { name: "English" }));
    expect(screen.getByLabelText("Username")).toHaveValue("operator");
    expect(screen.getByLabelText("Password")).toHaveValue("try-again");
    expect(screen.getByRole("alert")).toHaveTextContent("Incorrect username or password");
    expect(document.documentElement.lang).toBe("en");
    expect(JSON.stringify(localStorage)).not.toContain("try-again");
    app.unmount();

    renderApp(api, "/login");
    expect(screen.getByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Tiếng Việt" }));
    expect(screen.getByRole("heading", { name: "Đăng nhập hệ thống" })).toBeInTheDocument();
    expect(document.documentElement.lang).toBe("vi");
  });

  it("hiển thị trang 404 bên trong app shell", async () => {
    sessionStorage.setItem(ACCESS_TOKEN_STORAGE_KEY, "user-token");
    renderApp(createAuthApi(), "/khong-ton-tai");

    expect(await screen.findByRole("heading", { name: "Không tìm thấy trang" })).toBeInTheDocument();
  });

  it("hiển thị lỗi đăng nhập công khai và cho phép thử lại", async () => {
    const api = createAuthApi();
    vi.mocked(api.login).mockRejectedValueOnce(new ApiError(401, "Tên đăng nhập hoặc mật khẩu không đúng"));
    const user = userEvent.setup();
    renderApp(api, "/login");

    await user.type(await screen.findByLabelText("Tên đăng nhập"), "operator");
    await user.type(screen.getByLabelText("Mật khẩu"), "wrong-value");
    await user.click(screen.getByRole("button", { name: "Đăng nhập" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Tên đăng nhập hoặc mật khẩu không đúng");
    await waitFor(() => expect(screen.getByRole("button", { name: "Đăng nhập" })).toBeEnabled());
  });

  it.each([new ApiError(500, "secret"), { internal: "secret" }])("dùng lời báo chung khi lỗi không phải sai mật khẩu", async (error) => {
    const api = createAuthApi();
    vi.mocked(api.login).mockRejectedValueOnce(error);
    const user = userEvent.setup();
    renderApp(api, "/login");

    await user.type(await screen.findByLabelText("Tên đăng nhập"), "operator");
    await user.type(screen.getByLabelText("Mật khẩu"), "wrong-value");
    await user.click(screen.getByRole("button", { name: "Đăng nhập" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Không thể đăng nhập");
    expect(screen.getByRole("alert")).not.toHaveTextContent("secret");
  });

  it("báo thiếu dữ liệu theo ngôn ngữ đã lưu mà không gửi request", async () => {
    localStorage.setItem("fa26ai42.ui.locale", "en");
    const user = userEvent.setup();
    const api = createAuthApi();
    renderApp(api, "/login");

    const submit = screen.getByRole("button", { name: "Sign in" });
    await user.click(submit);
    expect(screen.getByRole("alert")).toHaveTextContent("Enter your username and password.");
    await user.type(screen.getByLabelText("Username"), "operator");
    await user.click(submit);
    expect(api.login).not.toHaveBeenCalled();
  });

  it("đổi ngôn ngữ trên trang khi trình duyệt chặn lưu tùy chọn", async () => {
    vi.spyOn(window, "localStorage", "get").mockImplementation(() => {
      throw new DOMException("Storage access blocked", "SecurityError");
    });
    const user = userEvent.setup();
    renderApp(createAuthApi(), "/login");

    expect(screen.getByRole("heading", { name: "Đăng nhập hệ thống" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "English" }));
    expect(screen.getByRole("heading", { name: "Sign in" })).toBeInTheDocument();
  });

  it("phát hiện thành phần dùng locale ngoài provider", () => {
    const OutsideProvider = () => {
      useLocale();
      return null;
    };

    expect(() => render(<OutsideProvider />)).toThrow("useLocale requires LocaleProvider");
  });

  it("báo lỗi khi useAuth nằm ngoài provider", () => {
    const OutsideProvider = () => {
      useAuth();
      return null;
    };

    expect(() => render(<OutsideProvider />)).toThrow("useAuth phải được dùng bên trong AuthProvider");
  });

  it("chuyển route /stream về login khi ẩn danh và mở ngoài AppShell khi đã đăng nhập", async () => {
    renderApp(createAuthApi(), "/stream?slots=8");
    expect(await screen.findByRole("heading", { name: "Đăng nhập hệ thống" })).toBeInTheDocument();

    for (const account of [operator, admin]) {
      sessionStorage.setItem(ACCESS_TOKEN_STORAGE_KEY, "stream-token");
      const view = renderApp(createAuthApi(account), "/stream?slots=8");
      expect(await screen.findByRole("heading", { name: "Tường Stream" })).toBeInTheDocument();
      expect(screen.queryByRole("navigation")).not.toBeInTheDocument();
      view.unmount();
      sessionStorage.clear();
    }
  });

  it("bảo vệ route /admin/storage cho quản trị viên", async () => {
    sessionStorage.setItem(ACCESS_TOKEN_STORAGE_KEY, "storage-admin-token");
    const adminView = renderApp(createAuthApi(admin), "/admin/storage");
    expect(await screen.findByRole("heading", { name: "Kho lưu video" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Kho lưu video" })).toHaveAttribute("aria-current", "page");
    adminView.unmount();

    const opView = renderApp(createAuthApi(operator), "/admin/storage");
    expect(await screen.findByRole("heading", { name: "Bạn không có quyền truy cập" })).toBeInTheDocument();
    opView.unmount();
    sessionStorage.clear();
  });
});
