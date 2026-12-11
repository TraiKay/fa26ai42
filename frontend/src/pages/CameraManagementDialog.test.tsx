import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ACCESS_TOKEN_STORAGE_KEY } from "../auth/storage";
import { LocaleProvider } from "../i18n/LocaleContext";
import { LanguageSwitch } from "../i18n/LanguageSwitch";
import { LivePage } from "./LivePage";
import { alertCounts, alertPage } from "../test/individualAlertFixtures";

vi.mock("../auth/AuthContext", () => ({ useAuth: () => ({ user: { role: "admin" } }) }));
vi.mock("../alerts/useIndividualAttention", () => ({
  useIndividualAttention: () => ({ pulses: {}, soundEnabled: false, soundWanted: false, soundFailed: false,
    toggleSound: vi.fn(), clearNotice: vi.fn() })
}));
vi.mock("./CameraActivity", () => ({ CameraActivity: () => <aside aria-label="Hoạt động camera" /> }));

Object.defineProperties(HTMLDialogElement.prototype, {
  showModal: { configurable: true, value(this: HTMLDialogElement) { this.open = true; } },
  close: { configurable: true, value(this: HTMLDialogElement) { this.open = false; } }
});

const camera = { public_id: "camera-1", name: "Cổng thử", source_type: "rtsp", enabled: true, health_status: "online" };
const other = { ...camera, public_id: "camera-2", name: "Cổng sau" };
const json = (data: unknown, status = 200) => Response.json(data, { status });

function mount(...responses: Array<Response | Promise<Response>>) {
  return openLive("/live?manage=cameras", responses);
}

function openLive(
  path: string,
  responses: Array<Response | Promise<Response>>,
  mediaSources?: (signal?: AbortSignal) => Promise<Response>,
  withLanguageSwitch = false,
) {
  sessionStorage.setItem(ACCESS_TOKEN_STORAGE_KEY, "test-token");
  const fetcher = vi.fn<typeof fetch>();
  for (const response of responses) fetcher.mockImplementationOnce(() => Promise.resolve(response));
  vi.stubGlobal("fetch", (...args: Parameters<typeof fetch>) => {
    const url = String(args[0]);
    if (url.includes("/alerts/counts")) return Promise.resolve(json(alertCounts()));
    if (url.includes("/alerts?")) return Promise.resolve(json(alertPage()));
    if (url.endsWith("/rois")) return Promise.resolve(json([]));
    if (url.endsWith("/live-frame")) return Promise.resolve(new Response(null, { status: 204 }));
    if (url.endsWith("/cameras/media-sources")) {
      return mediaSources
        ? mediaSources(args[1]?.signal ?? undefined)
        : Promise.resolve(json({ media_root: "/workspace/media", items: [] }));
    }
    return fetcher(...args);
  });
  return { user: userEvent.setup(), fetcher, ...render(
    <MemoryRouter initialEntries={[path]}>
      <LocaleProvider>
        {withLanguageSwitch && <LanguageSwitch />}
        <LivePage />
      </LocaleProvider>
    </MemoryRouter>
  ) };
}

const panel = () => within(screen.getByRole("dialog"));

afterEach(() => {
  localStorage.clear();
  cleanup();
  vi.unstubAllGlobals();
});

describe("Quản lý camera", () => {
  it("tạo camera file bằng API admin và hiển thị bản ghi mới", async () => {
    const { user, fetcher } = mount(json([]), json({ ...camera, source_type: "file" }, 201));
    await screen.findByText("Chưa có camera.");
    await user.click(screen.getByRole("button", { name: "Thêm camera" }));
    await user.type(screen.getByLabelText("Tên camera"), "Cổng thử");
    await user.selectOptions(screen.getByLabelText("Loại nguồn"), "file");
    await user.type(screen.getByLabelText("Nguồn video"), "videos/demo.mp4");
    await user.click(screen.getByRole("button", { name: "Lưu camera" }));
    expect(await panel().findByText("Cổng thử")).toBeVisible();
    const [url, options] = fetcher.mock.calls[1];
    expect(url).toBe("/api/v1/cameras");
    expect(options?.method).toBe("POST");
    expect(new Headers(options?.headers).get("Authorization")).toBe("Bearer test-token");
    expect(JSON.parse(String(options?.body))).toEqual({
      name: "Cổng thử", source_type: "file", source_uri: "videos/demo.mp4", enabled: true
    });
  });

  it("sửa và tắt camera mà không ghi đè nguồn hoặc secret khi để trống", async () => {
    const { user, fetcher } = mount(json([camera, other]), json({ ...camera, enabled: false }));
    await user.click(await screen.findByRole("button", { name: "Sửa Cổng thử" }));
    expect(screen.getByLabelText("Nguồn video")).toHaveValue("");
    await user.click(screen.getByLabelText("Bật camera"));
    await user.click(screen.getByRole("button", { name: "Lưu camera" }));
    expect(await panel().findByText("RTSP · Đã tắt")).toBeVisible();
    expect(panel().getByText("Cổng sau")).toBeVisible();
    const [url, options] = fetcher.mock.calls[1];
    expect(url).toBe("/api/v1/cameras/camera-1");
    expect(options?.method).toBe("PATCH");
    expect(JSON.parse(String(options?.body))).toEqual({ name: "Cổng thử", enabled: false });
  });

  it("chặn nguồn RTSP có thông tin đăng nhập trước khi gọi API", async () => {
    const { user, fetcher } = mount(json([]));
    await screen.findByText("Chưa có camera.");
    await user.click(screen.getByRole("button", { name: "Thêm camera" }));
    await user.type(screen.getByLabelText("Tên camera"), "Cổng thử");
    await user.type(screen.getByLabelText("Nguồn video"), "rtsp://demo:demo@camera.test/live");
    await user.click(screen.getByRole("button", { name: "Lưu camera" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("không được chứa thông tin đăng nhập");
    expect(fetcher).toHaveBeenCalledOnce();
  });

  it("chỉ gỡ camera khỏi danh sách sau khi xác nhận và nhận 204", async () => {
    const { user, fetcher } = mount(json([camera]), new Response(null, { status: 204 }));
    const remove = await screen.findByRole("button", { name: "Gỡ Cổng thử" });
    await user.click(remove);
    const cancel = panel().getByRole("button", { name: "Hủy" });
    expect(cancel).toHaveFocus();
    await user.click(cancel);
    expect(fetcher).toHaveBeenCalledOnce();
    await user.click(panel().getByRole("button", { name: "Gỡ Cổng thử" }));
    await user.click(screen.getByRole("button", { name: "Xác nhận gỡ" }));
    expect(await screen.findByText("Chưa có camera.")).toBeVisible();
    expect(fetcher.mock.calls[1]).toEqual(["/api/v1/cameras/camera-1", expect.objectContaining({ method: "DELETE" })]);
  });

  it.each([
    ["rtsp", "khong-la-url", "Nhập địa chỉ RTSP hoặc RTSPS hợp lệ"],
    ["rtsp", "https://camera.test/live", "Nhập địa chỉ RTSP hoặc RTSPS hợp lệ"],
    ["rtsp", "rtsp:///live", "Nhập địa chỉ RTSP hoặc RTSPS hợp lệ"],
    ["file", "C:/video.mp4", "đường dẫn tương đối"],
    ["file", "/video.mp4", "đường dẫn tương đối"],
    ["file", "videos/../video.mp4", "đường dẫn tương đối"]
  ])("từ chối nguồn %s không hợp lệ (%s)", async (type, source, error) => {
    const { user, fetcher } = mount(json([]));
    await screen.findByText("Chưa có camera.");
    await user.click(screen.getByRole("button", { name: "Thêm camera" }));
    await user.type(screen.getByLabelText("Tên camera"), "Cổng thử");
    await user.selectOptions(screen.getByLabelText("Loại nguồn"), type);
    await user.type(screen.getByLabelText("Nguồn video"), source);
    await user.click(screen.getByRole("button", { name: "Lưu camera" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(error);
    expect(fetcher).toHaveBeenCalledOnce();
  });

  it("kiểm tra tên, nguồn mới và biến môi trường trước khi lưu", async () => {
    const { user, fetcher } = mount(json([]), json(camera, 201));
    await screen.findByText("Chưa có camera.");
    await user.click(screen.getByRole("button", { name: "Thêm camera" }));
    const save = screen.getByRole("button", { name: "Lưu camera" });
    await user.click(save);
    expect(screen.getByRole("alert")).toHaveTextContent("Nhập tên camera.");
    await user.type(screen.getByLabelText("Tên camera"), "Cổng thử");
    await user.click(save);
    expect(screen.getByRole("alert")).toHaveTextContent("Nhập nguồn video");
    await user.type(screen.getByLabelText("Nguồn video"), "rtsps://camera.test/live");
    await user.click(screen.getByText("Tùy chọn nâng cao", { selector: "summary" }));
    const secret = screen.getByLabelText("Tham chiếu bí mật");
    await user.type(secret, "not-a-reference");
    await user.click(save);
    expect(screen.getByRole("alert")).toHaveTextContent("Nhập tên biến môi trường hợp lệ");
    await user.clear(secret);
    await user.type(secret, "CAMERA_GATE_AUTH");
    await user.click(save);
    expect(await panel().findByText("Cổng thử")).toBeVisible();
    expect(JSON.parse(String(fetcher.mock.calls[1][1]?.body))).toMatchObject({ secret_ref: "CAMERA_GATE_AUTH" });
  });

  it("chỉ gửi null khi người dùng chọn bỏ tham chiếu bí mật", async () => {
    const { user, fetcher } = mount(json([camera]), json(camera));
    await user.click(await screen.findByRole("button", { name: "Sửa Cổng thử" }));
    await user.click(screen.getByText("Tùy chọn nâng cao", { selector: "summary" }));
    await user.click(screen.getByLabelText("Bỏ tham chiếu bí mật hiện tại"));
    const secret = screen.getByLabelText("Tham chiếu bí mật");
    await user.type(secret, "CAMERA_GATE_AUTH");
    await user.click(screen.getByRole("button", { name: "Lưu camera" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Chỉ chọn một cách");
    await user.clear(secret);
    await user.click(screen.getByRole("button", { name: "Lưu camera" }));
    expect(JSON.parse(String(fetcher.mock.calls[1][1]?.body))).toMatchObject({ secret_ref: null });
  });

  it("thử lại khi tải danh sách thất bại và hủy form", async () => {
    const { user } = mount(json({}, 503), json([]));
    expect(await panel().findByRole("alert")).toHaveTextContent("Không tải được danh sách camera.");
    await user.click(screen.getByRole("button", { name: "Tải lại danh sách" }));
    await screen.findByText("Chưa có camera.");
    await user.click(screen.getByRole("button", { name: "Thêm camera" }));
    await user.click(screen.getByRole("button", { name: "Hủy" }));
    expect(screen.queryByRole("button", { name: "Lưu camera" })).not.toBeInTheDocument();
  });

  it.each([409, 422])("giữ dữ liệu đang nhập khi máy chủ từ chối thay đổi (%s)", async (status) => {
    const { user } = mount(json([camera]), json({}, status));
    await user.click(await screen.findByRole("button", { name: "Sửa Cổng thử" }));
    await user.clear(screen.getByLabelText("Tên camera"));
    await user.type(screen.getByLabelText("Tên camera"), "Tên đang nhập");
    await user.click(screen.getByRole("button", { name: "Lưu camera" }));
    expect(await panel().findByRole("alert")).toHaveTextContent(status === 409
      ? "Tên camera đã tồn tại." : "Thông tin camera không hợp lệ.");
    expect(screen.getByLabelText("Tên camera")).toHaveValue("Tên đang nhập");
  });

  it("tải lại trước khi ghi lần nữa nếu chưa xác nhận được thay đổi", async () => {
    const renamed = { ...camera, name: "Tên trên máy chủ" };
    const { user, fetcher } = mount(json([camera]), json({}, 503), json([renamed]));
    await user.click(await screen.findByRole("button", { name: "Sửa Cổng thử" }));
    await user.click(screen.getByRole("button", { name: "Lưu camera" }));
    expect(await panel().findByRole("alert")).toHaveTextContent("Không xác nhận được thay đổi.");
    expect(panel().getByRole("button", { name: "Sửa Cổng thử" })).toBeDisabled();
    await user.click(panel().getByRole("button", { name: "Đóng" }));
    expect(screen.getByRole("button", { name: "+ Thêm camera" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Quản lý camera" }));
    await user.click(panel().getByRole("button", { name: "Tải lại danh sách" }));
    expect(await panel().findByRole("button", { name: "Sửa Tên trên máy chủ" })).toBeEnabled();
    expect(fetcher).toHaveBeenCalledTimes(3);
  });

  it("lưu từ Live khi chưa có camera và đóng hộp thêm trực tiếp", async () => {
    const { user } = openLive("/live", [json([]), json(camera, 201)]);
    await screen.findByText("Chưa có camera để giám sát.");
    await user.click(screen.getByRole("button", { name: "+ Thêm camera" }));
    expect(panel().getByLabelText("Bật camera")).toBeChecked();
    await user.type(panel().getByLabelText("Tên camera"), camera.name);
    await user.type(panel().getByLabelText("Nguồn video"), "rtsp://camera.test/live");
    await user.click(panel().getByRole("button", { name: "Lưu camera" }));
    expect(await screen.findByRole("region", { name: camera.name })).toBeVisible();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "+ Thêm camera" })).toHaveFocus();
  });

  it("Escape đóng Quản lý camera và trả focus về nút mở", async () => {
    mount(json([]));
    await panel().findByText("Chưa có camera.");
    fireEvent(screen.getByRole("dialog"), new Event("cancel", { cancelable: true }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Quản lý camera" })).toHaveFocus();
  });

  it("hiện camera bật, tắt và chờ, đồng bộ Live khi đổi trạng thái", async () => {
    const extra = Array.from({ length: 7 }, (_, i) => ({
      ...camera, public_id: `extra-${i}`, name: `Camera ${i}`
    }));
    const off = { ...other, enabled: false };
    const queued = { ...camera, name: "Cổng phụ", public_id: "queued" };
    const { user, fetcher } = openLive("/live?camera=camera-1&manage=cameras", [
      json([camera, off, ...extra, queued]),
      json({ ...off, enabled: true }),
      json({ ...camera, enabled: false })
    ]);
    expect(await panel().findByText("RTSP · Chờ suất xử lý")).toBeVisible();
    await user.click(panel().getByRole("button", { name: "Bật Cổng sau" }));
    expect(JSON.parse(String(fetcher.mock.calls[1][1]?.body))).toEqual({ enabled: true });
    expect(screen.getByLabelText("Camera")).toHaveValue(camera.public_id);
    await user.click(panel().getByRole("button", { name: "Tắt Cổng thử" }));
    expect(screen.getByLabelText("Camera")).toHaveValue(other.public_id);
    expect(panel().getByRole("button", { name: "Bật Cổng thử" })).toBeEnabled();
  });

  it.each([200, 503])("hủy tải danh sách khi rời trang (%s)", async (status) => {
    let finish!: (value: Response) => void;
    const pending = new Promise<Response>((resolve) => { finish = resolve; });
    const { fetcher, unmount } = mount(pending);
    expect(panel().getByRole("status")).toHaveTextContent("Đang tải");
    unmount();
    expect(fetcher.mock.calls[0][1]?.signal?.aborted).toBe(true);
    await act(async () => finish(json([], status)));
  });

  it.each([200, 503])("khóa form khi lưu và bỏ kết quả sau khi rời trang (%s)", async (status) => {
    let finish!: (value: Response) => void;
    const pending = new Promise<Response>((resolve) => { finish = resolve; });
    const { user, fetcher, unmount } = mount(json([camera]), pending);
    await user.click(await screen.findByRole("button", { name: "Sửa Cổng thử" }));
    const save = screen.getByRole("button", { name: "Lưu camera" });
    const form = save.closest("form")!;
    act(() => {
      fireEvent.submit(form);
      fireEvent.submit(form);
    });
    expect(fetcher).toHaveBeenCalledTimes(2);
    expect(save).toBeDisabled();
    expect(panel().getByRole("status")).toHaveTextContent("Đang lưu thay đổi");
    fireEvent(screen.getByRole("dialog"), new Event("cancel", { cancelable: true }));
    expect(screen.getByRole("dialog")).toBeVisible();
    unmount();
    expect(fetcher.mock.calls[1][1]?.signal?.aborted).toBe(true);
    await act(async () => finish(json(camera, status)));
  });

  it("tự khớp đường dẫn dán từ Windows, chọn nhanh từ kho server và báo 422 thiếu tệp", async () => {
    const mediaList = {
      media_root: "/workspace/media",
      items: [
        { relative_path: "bussiness-test/xam-nhap/1796874882080_cam.mp4", size_bytes: 4035241, directory: "bussiness-test/xam-nhap" },
        { relative_path: "samples/gate.mp4", size_bytes: 102400, directory: "samples" },
      ],
    };
    const { user, fetcher } = openLive(
      "/live?manage=cameras",
      [
        json([]),
        json({ detail: "Không tìm thấy tệp video trên kho máy chủ: bussiness-test/missing.mp4. Hãy đặt tệp vào thư mục được gắn." }, 422),
        json({ ...camera, name: "Xâm nhập 03", source_type: "file" }, 201),
      ],
      () => Promise.resolve(json(mediaList)),
      true,
    );

    await screen.findByText("Chưa có camera.");
    await user.click(screen.getByRole("button", { name: "Thêm camera" }));
    await user.type(screen.getByLabelText("Tên camera"), "Xâm nhập 03");
    await user.selectOptions(screen.getByLabelText("Loại nguồn"), "file");

    const picker = await screen.findByLabelText("Chọn nhanh video có sẵn trên máy chủ");
    await expect(within(picker).findByText(/1796874882080_cam\.mp4/)).resolves.toBeVisible();

    const sourceInput = screen.getByLabelText("Nguồn video");
    fireEvent.change(sourceInput, {
      target: { value: '"D:\\thinh\\backup_code_bussiness\\reuse_project\\media\\bussiness-test\\xam-nhap\\1796874882080_cam.mp4"' },
    });
    expect(sourceInput).toHaveValue("bussiness-test/xam-nhap/1796874882080_cam.mp4");
    expect(screen.getByText("Đã tự khớp đường dẫn tương đối: bussiness-test/xam-nhap/1796874882080_cam.mp4")).toBeVisible();

    // Choosing a valid option clears auto-matched banner; selecting empty placeholder afterwards preserves sourceUri
    await user.selectOptions(picker, "samples/gate.mp4");
    expect(sourceInput).toHaveValue("samples/gate.mp4");
    expect(screen.queryByText(/Đã tự khớp đường dẫn tương đối/)).not.toBeInTheDocument();
    await user.selectOptions(picker, "");
    expect(sourceInput).toHaveValue("samples/gate.mp4");

    // Test missing file 422 localization & recovery
    fireEvent.change(sourceInput, { target: { value: "bussiness-test/missing.mp4" } });
    await user.click(screen.getByRole("button", { name: "Lưu camera" }));
    expect(await panel().findByRole("alert")).toHaveTextContent(
      "Không tìm thấy tệp video trong kho máy chủ: bussiness-test/missing.mp4.",
    );

    // Language switch translates 422 missing file error cleanly and auto-match works in English too
    await user.click(screen.getByRole("button", { name: "English" }));
    expect(panel().getByRole("alert")).toHaveTextContent(
      "Video file not found in server media folder: bussiness-test/missing.mp4.",
    );

    fireEvent.change(sourceInput, {
      target: { value: '"D:\\proj\\media\\bussiness-test\\xam-nhap\\1796874882080_cam.mp4"' },
    });
    expect(screen.getByText("Auto-matched relative path: bussiness-test/xam-nhap/1796874882080_cam.mp4")).toBeVisible();
    await user.selectOptions(screen.getByLabelText("Quick select from server video library"), "bussiness-test/xam-nhap/1796874882080_cam.mp4");
    await user.click(screen.getByRole("button", { name: "Save camera" }));
    expect(await panel().findByText("Xâm nhập 03")).toBeVisible();
    expect(JSON.parse(String(fetcher.mock.calls[2][1]?.body))).toEqual({
      name: "Xâm nhập 03",
      source_type: "file",
      source_uri: "bussiness-test/xam-nhap/1796874882080_cam.mp4",
      enabled: true,
    });
  });

  it("hiển thị trạng thái lỗi/hủy tải danh sách video và xóa ghi chú tự khớp khi quay lại RTSP", async () => {
    let resolvePending!: (value: Response) => void;
    let calls = 0;
    const { user, unmount } = openLive(
      "/live?manage=cameras",
      [json([])],
      () => {
        calls += 1;
        if (calls === 1) return Promise.reject(new Error("rpc down"));
        return new Promise<Response>((resolve) => { resolvePending = resolve; });
      },
    );

    await screen.findByText("Chưa có camera.");
    await user.click(screen.getByRole("button", { name: "Thêm camera" }));
    await user.selectOptions(screen.getByLabelText("Loại nguồn"), "file");
    expect(await panel().findByText(/Không tải được danh sách video/)).toBeVisible();

    fireEvent.change(screen.getByLabelText("Nguồn video"), { target: { value: "bussiness-test\\xam-nhap\\raw.mp4" } });
    expect(screen.getByText(/bussiness-test\/xam-nhap\/raw\.mp4/)).toBeVisible();

    await user.selectOptions(screen.getByLabelText("Loại nguồn"), "rtsp");
    expect(screen.queryByText(/Đã tự khớp/)).not.toBeInTheDocument();

    // Re-enter file mode and unmount mid-load to exercise aborted signal branches
    await user.selectOptions(screen.getByLabelText("Loại nguồn"), "file");
    expect(panel().getByText("Đang quét danh sách video trên máy chủ…")).toBeVisible();
    unmount();
    await act(async () => resolvePending(json({ media_root: "/workspace/media", items: [] })));
  });

  it("bỏ qua lỗi nếu tải danh sách video bị hủy do unmount lúc reject", async () => {
    let rejectPending!: (reason?: unknown) => void;
    const { user, unmount } = openLive(
      "/live?manage=cameras",
      [json([])],
      () => new Promise<Response>((_resolve, reject) => { rejectPending = reject; }),
    );
    await screen.findByText("Chưa có camera.");
    await user.click(screen.getByRole("button", { name: "Thêm camera" }));
    await user.selectOptions(screen.getByLabelText("Loại nguồn"), "file");
    unmount();
    await act(async () => rejectPending(new Error("aborted")));
  });
});
