import { act, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";

import { RoiAdminPage } from "./RoiAdminPage";
import { LanguageSwitch } from "../i18n/LanguageSwitch";
import { LocaleProvider } from "../i18n/LocaleContext";

const cameras = [{ public_id: "cam/1", name: "Cổng" }, { public_id: "cam2", name: "Sân" }];
const roi = {
  public_id: "roi/1", name: "Lối đi", rule_type: "restricted", enabled: true,
  polygon: [[10, 10], [80, 10], [20, 60]],
  coordinate_space: { width: 100, height: 100, mode: "pixel" },
  groups_watched: ["people"], groups_forbidden: ["four_wheelers"], rule_parameters: { extra: 2 }
};
const json = (value: unknown, status = 200) => Response.json(value, { status });
const emptyFrame = () => new Response(null, { status: 204 });
const metadata = { frame_sequence: 6, source: { width: 640, height: 360 } };

function deferred() {
  let resolve!: (response: Response) => void;
  const promise = new Promise<Response>((done) => { resolve = done; });
  return { promise, resolve };
}

function drawAt(...positions: Array<[number, number]>) {
  const drawing = screen.getByLabelText("Bản vẽ vùng giám sát");
  vi.spyOn(drawing, "getBoundingClientRect").mockReturnValue(new DOMRect(0, 0, 100, 100));
  for (const [clientX, clientY] of positions) fireEvent.click(drawing, { clientX, clientY });
  return drawing;
}

function mount(...responses: Array<Response | Promise<Response>>) {
  const fetcher = vi.fn<typeof fetch>();
  for (const response of responses) fetcher.mockImplementationOnce(() => Promise.resolve(response));
  vi.stubGlobal("fetch", fetcher);
  return { ...render(<><LanguageSwitch /><RoiAdminPage /></>, { wrapper: LocaleProvider }), user: userEvent.setup(), fetcher };
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  localStorage.clear();
});

describe("Quản lý vùng giám sát", () => {
  it("đổi ngôn ngữ giữ bản vẽ, tên vùng và lỗi đang hiển thị", async () => {
    const { user, fetcher } = mount(json(cameras), json([]), emptyFrame());
    await user.click(await screen.findByRole("button", { name: "Thêm vùng" }));
    const name = screen.getByLabelText("Tên vùng");
    await user.type(name, "Vùng kiểm thử");
    const drawing = drawAt([10, 20], [70, 20], [40, 65]);
    const points = drawing.querySelector("polygon")?.getAttribute("points");
    await user.click(screen.getByRole("button", { name: "Lưu vùng" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Chọn ít nhất một nhóm");
    await user.click(screen.getByRole("button", { name: "English" }));
    expect(screen.getByLabelText("Zone name")).toBe(name);
    expect(name).toHaveValue("Vùng kiểm thử");
    expect(screen.getByLabelText("Zone drawing")).toBe(drawing);
    expect(drawing.querySelector("polygon")).toHaveAttribute("points", points);
    expect(screen.getByRole("alert")).toHaveTextContent("Select at least one object group.");
    expect(fetcher).toHaveBeenCalledTimes(3);
  });

  it("tải vùng theo camera đã chọn", async () => {
    const { user, fetcher } = mount(json(cameras), json([roi]), json([]));
    expect(await screen.findByText("Lối đi")).toBeVisible();
    await user.selectOptions(screen.getByLabelText("Camera"), "cam2");
    expect(await screen.findByText("Camera chưa có vùng giám sát.")).toBeVisible();
    expect(fetcher.mock.calls.map(([url]) => url)).toEqual([
      "/api/v1/cameras", "/api/v1/cameras/cam%2F1/rois", "/api/v1/cameras/cam2/rois"
    ]);
  });

  it("vẽ và lưu intrusion ở tọa độ chuẩn hóa rồi tải lại vùng từ API", async () => {
    const saved = { ...roi, name: "Cổng sau", rule_type: "intrusion" };
    const { user, fetcher } = mount(json(cameras), json([]), emptyFrame(), json(saved, 201), json([saved]));
    await user.click(await screen.findByRole("button", { name: "Thêm vùng" }));
    await screen.findByText(/chưa có khung hình/i);
    await user.type(screen.getByLabelText("Tên vùng"), "Cổng sau");
    await user.click(screen.getByLabelText("Người"));
    const drawing = screen.getByLabelText("Bản vẽ vùng giám sát");
    vi.spyOn(drawing, "getBoundingClientRect").mockReturnValue(new DOMRect(10, 20, 200, 100));
    fireEvent.click(drawing, { clientX: 30, clientY: 40 });
    fireEvent.click(drawing, { clientX: 170, clientY: 40 });
    fireEvent.click(drawing, { clientX: 90, clientY: 90 });
    await user.click(screen.getByRole("button", { name: "Lưu vùng" }));
    expect(await screen.findByText("Cổng sau")).toBeVisible();
    const [url, request] = fetcher.mock.calls[3];
    expect(url).toBe("/api/v1/cameras/cam%2F1/rois");
    expect(request?.method).toBe("POST");
    expect(JSON.parse(String(request?.body))).toEqual({
      name: "Cổng sau", rule_type: "intrusion", polygon: [[0.1, 0.2], [0.8, 0.2], [0.4, 0.7]],
      coordinate_space: { width: 1, height: 1, mode: "normalized" },
      groups_watched: ["people"], groups_forbidden: [], rule_parameters: {}, enabled: true
    });
    await user.click(screen.getByRole("button", { name: "Tải lại danh sách" }));
    expect(await screen.findByText("Cổng sau")).toBeVisible();
    expect(fetcher.mock.calls[4][0]).toBe("/api/v1/cameras/cam%2F1/rois");
  });

  it("giữ tọa độ pixel khi đổi restricted thành loitering và kiểm tra thời gian hiện diện", async () => {
    const saved = { ...roi, rule_type: "loitering", enabled: false };
    const { user, fetcher } = mount(json(cameras), json([roi]), emptyFrame(), json(saved));
    await user.click(await screen.findByRole("button", { name: "Sửa Lối đi" }));
    expect(screen.getByLabelText("Xe bốn bánh")).toBeChecked();
    await user.selectOptions(screen.getByLabelText("Loại luật"), "loitering");
    await user.click(screen.getByRole("button", { name: "Lưu vùng" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Chọn ít nhất một nhóm");
    await user.click(screen.getByLabelText("Người"));
    await user.click(screen.getByRole("button", { name: "Lưu vùng" }));
    expect(screen.getByRole("alert")).toHaveTextContent("lớn hơn 0");
    await user.type(screen.getByLabelText("Thời gian hiện diện (giây)"), "30.5");
    await user.click(screen.getByLabelText("Bật vùng"));
    await user.click(screen.getByRole("button", { name: "Lưu vùng" }));
    expect(await screen.findByText("Đã tắt")).toBeVisible();
    const [url, request] = fetcher.mock.calls[3];
    expect(url).toBe("/api/v1/rois/roi%2F1");
    expect(request?.method).toBe("PATCH");
    expect(JSON.parse(String(request?.body))).toEqual({
      name: roi.name, rule_type: "loitering", polygon: roi.polygon, coordinate_space: roi.coordinate_space,
      groups_watched: ["people"], groups_forbidden: [], rule_parameters: { dwell_seconds: 30.5 }, enabled: false
    });
  });

  it("chỉ gỡ vùng sau khi xác nhận", async () => {
    const { user, fetcher } = mount(json(cameras), json([roi]), new Response(null, { status: 204 }));
    const remove = await screen.findByRole("button", { name: "Gỡ Lối đi" });
    await user.click(remove);
    await user.click(within(screen.getByRole("region", { name: "Xác nhận gỡ vùng" }))
      .getByRole("button", { name: "Hủy" }));
    expect(fetcher).toHaveBeenCalledTimes(2);
    await user.click(remove);
    await user.click(screen.getByRole("button", { name: "Xác nhận gỡ" }));
    expect(await screen.findByText("Camera chưa có vùng giám sát.")).toBeVisible();
    expect(fetcher.mock.calls[2]).toEqual(["/api/v1/rois/roi%2F1", expect.objectContaining({ method: "DELETE" })]);
  });

  it("cho tải lại sau lỗi camera và lỗi danh sách vùng", async () => {
    const { user, fetcher } = mount(json(null, 503), json(cameras), json(null, 503), json([roi]));
    expect(await screen.findByRole("alert")).toHaveTextContent("Không tải được danh sách camera.");
    await user.click(screen.getByRole("button", { name: "Thử lại" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Không tải được danh sách vùng giám sát.");
    expect(screen.getByRole("button", { name: "Thêm vùng" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Tải lại danh sách" }));
    expect(await screen.findByText("Lối đi")).toBeVisible();
    expect(fetcher).toHaveBeenCalledTimes(4);
  });

  it("báo cần thêm camera khi chưa có camera nào", async () => {
    const { fetcher } = mount(json([]));
    expect(await screen.findByText(/Hãy thêm camera/)).toBeVisible();
    expect(fetcher).toHaveBeenCalledOnce();
  });

  it.each([200, 503])("bỏ phản hồi danh sách camera sau khi rời trang (%s)", async (status) => {
    const reply = deferred();
    const { unmount, fetcher } = mount(reply.promise);
    unmount();
    expect(fetcher.mock.calls[0][1]?.signal?.aborted).toBe(true);
    await act(async () => reply.resolve(json(cameras, status)));
    expect(fetcher).toHaveBeenCalledOnce();
  });

  it.each([200, 503])("bỏ phản hồi vùng của camera đã bỏ chọn (%s)", async (status) => {
    const reply = deferred();
    const { user, fetcher } = mount(json(cameras), reply.promise, json([]));
    await user.selectOptions(await screen.findByLabelText("Camera"), "cam2");
    expect(fetcher.mock.calls[1][1]?.signal?.aborted).toBe(true);
    await act(async () => reply.resolve(json([roi], status)));
    expect(await screen.findByText("Camera chưa có vùng giám sát.")).toBeVisible();
    expect(screen.queryByText("Lối đi")).not.toBeInTheDocument();
  });

  it("vẽ trên JPEG, nhập đỉnh bằng bàn phím, hoàn tác và lưu kích thước nguồn", async () => {
    const makeUrl = vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:roi-preview");
    const freeUrl = vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});
    const { user, fetcher } = mount(json(cameras), json([]), json(metadata), new Response("jpeg"), json(roi, 201));
    await user.click(await screen.findByRole("button", { name: "Thêm vùng" }));
    expect(screen.getByLabelText("Camera")).toBeDisabled();
    expect(makeUrl).toHaveBeenCalledOnce();
    expect(fetcher.mock.calls[3][0]).toBe("/api/v1/cameras/cam%2F1/live-frame/image?frame_sequence=6");
    const drawing = drawAt([10, 10], [80, 10], [90, 90]);
    expect(drawing.querySelector("image")).toHaveAttribute("href", "blob:roi-preview");
    await user.click(screen.getByRole("button", { name: "Hoàn tác đỉnh cuối" }));
    expect(screen.getByText("2 đỉnh trong bản vẽ")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Thêm đỉnh" }));
    expect(screen.getByRole("alert")).toHaveTextContent("từ 0 đến 100%");
    await user.type(screen.getByLabelText("X (%)"), "25");
    await user.type(screen.getByLabelText("Y (%)"), "75");
    await user.click(screen.getByRole("button", { name: "Thêm đỉnh" }));
    expect(drawing.querySelector("polygon")).toHaveAttribute("points", "10,10 80,10 25,75");
    await user.type(screen.getByLabelText("Tên vùng"), "Lối đi");
    await user.click(screen.getByLabelText("Người"));
    await user.click(screen.getByLabelText("Người"));
    await user.selectOptions(screen.getByLabelText("Loại luật"), "restricted");
    await user.click(screen.getByLabelText("Xe bốn bánh"));
    await user.click(screen.getByRole("button", { name: "Lưu vùng" }));
    expect(await screen.findByText("Lối đi")).toBeVisible();
    expect(JSON.parse(String(fetcher.mock.calls[4][1]?.body))).toMatchObject({
      rule_type: "restricted", coordinate_space: { width: 640, height: 360, mode: "normalized" },
      polygon: [[0.1, 0.1], [0.8, 0.1], [0.25, 0.75]], groups_watched: [], groups_forbidden: ["four_wheelers"]
    });
    expect(freeUrl).toHaveBeenCalledWith("blob:roi-preview");
  });

  it("chặn tên rỗng, đỉnh trùng và đa giác thẳng hàng rồi cho xóa bản vẽ nháp", async () => {
    const { user, fetcher } = mount(json(cameras), json([]), json(null, 503));
    await user.click(await screen.findByRole("button", { name: "Thêm vùng" }));
    expect(await screen.findByText(/Không tải được khung hình/)).toBeVisible();
    const save = screen.getByRole("button", { name: "Lưu vùng" });
    await user.click(save);
    expect(screen.getByRole("alert")).toHaveTextContent("Nhập tên vùng.");
    await user.type(screen.getByLabelText("Tên vùng"), "Vùng mới");
    await user.click(save);
    expect(screen.getByRole("alert")).toHaveTextContent("ít nhất 3 đỉnh");
    drawAt([10, 10], [20, 20], [30, 30], [10, 10]);
    await user.click(save);
    expect(screen.getByRole("alert")).toHaveTextContent("ít nhất 3 đỉnh");
    await user.click(screen.getByRole("button", { name: "Hoàn tác đỉnh cuối" }));
    await user.click(save);
    expect(screen.getByRole("alert")).toHaveTextContent("tạo thành một vùng có diện tích");
    await user.click(screen.getByRole("button", { name: "Xóa các đỉnh trong bản vẽ" }));
    expect(screen.getByText("0 đỉnh trong bản vẽ")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Hủy" }));
    expect(screen.getByLabelText("Camera")).toBeEnabled();
    expect(fetcher).toHaveBeenCalledTimes(3);
  });

  it("giữ đa giác pixel và thuộc tính cũ khi sửa tên, báo lỗi trùng tên và lỗi máy chủ", async () => {
    const saved = { ...roi, name: "Lối đi mới" };
    const other = { ...roi, public_id: "roi2", name: "Lối khác" };
    const { user, fetcher } = mount(
      json(cameras), json([roi, other]), emptyFrame(), json(null, 409), json(null, 503), json(saved)
    );
    await user.click(await screen.findByRole("button", { name: "Sửa Lối đi" }));
    await user.clear(screen.getByLabelText("Tên vùng"));
    await user.type(screen.getByLabelText("Tên vùng"), saved.name);
    const save = screen.getByRole("button", { name: "Lưu vùng" });
    await user.click(save);
    expect(await screen.findByRole("alert")).toHaveTextContent("Tên vùng đã tồn tại");
    await user.click(save);
    expect(await screen.findByRole("alert")).toHaveTextContent("Không lưu được vùng");
    await user.click(save);
    expect(await screen.findByText(saved.name)).toBeVisible();
    expect(screen.getByText("Lối khác")).toBeVisible();
    const { public_id: _id, ...body } = saved;
    expect(JSON.parse(String(fetcher.mock.calls[5][1]?.body))).toEqual(body);
  });

  it("giữ tham số đang có khi sửa loitering và cho sửa ngưỡng", async () => {
    const existing = { ...roi, rule_type: "loitering", rule_parameters: { dwell_seconds: 25, extra: 2 } };
    const { user, fetcher } = mount(json(cameras), json([existing]), emptyFrame(), json(existing));
    await user.click(await screen.findByRole("button", { name: "Sửa Lối đi" }));
    const dwell = screen.getByLabelText("Thời gian hiện diện (giây)");
    expect(dwell).toHaveValue(25);
    await user.clear(dwell);
    await user.type(dwell, "40");
    await user.click(screen.getByRole("button", { name: "Lưu vùng" }));
    expect(JSON.parse(String(fetcher.mock.calls[3][1]?.body))).toMatchObject({
      rule_parameters: { dwell_seconds: 40, extra: 2 }, groups_forbidden: ["four_wheelers"]
    });
  });

  it.each(["metadata", "image", "image error"])("hủy tải ảnh khi đóng form (%s)", async (stage) => {
    const reply = deferred();
    const responses = stage === "metadata" ? [reply.promise] : [json(metadata), reply.promise];
    const { user, fetcher } = mount(json(cameras), json([]), ...responses);
    await user.click(await screen.findByRole("button", { name: "Thêm vùng" }));
    await user.click(screen.getByRole("button", { name: "Hủy" }));
    expect(fetcher.mock.calls.at(-1)?.[1]?.signal?.aborted).toBe(true);
    const response = stage === "metadata" ? json(metadata) :
      new Response("image", { status: stage === "image error" ? 503 : 200 });
    await act(async () => reply.resolve(response));
    expect(fetcher).toHaveBeenCalledTimes(2 + responses.length);
  });

  it.each([200, 503])("khóa form khi lưu và bỏ kết quả sau khi rời trang (%s)", async (status) => {
    const reply = deferred();
    const { user, unmount, fetcher } = mount(json(cameras), json([roi]), emptyFrame(), reply.promise);
    await user.click(await screen.findByRole("button", { name: "Sửa Lối đi" }));
    const save = screen.getByRole("button", { name: "Lưu vùng" });
    await user.click(save);
    expect(save).toBeDisabled();
    const drawing = screen.getByLabelText("Bản vẽ vùng giám sát");
    fireEvent.click(drawing, { clientX: 40, clientY: 50 });
    expect(screen.getByText("3 đỉnh trong bản vẽ")).toBeVisible();
    unmount();
    expect(fetcher.mock.calls[3][1]?.signal?.aborted).toBe(true);
    await act(async () => reply.resolve(json(roi, status)));
  });

  it("báo lỗi gỡ, giữ vùng rồi cho thử lại", async () => {
    const { user } = mount(json(cameras), json([roi]), json(null, 503), new Response(null, { status: 204 }));
    await user.click(await screen.findByRole("button", { name: "Gỡ Lối đi" }));
    const confirm = screen.getByRole("button", { name: "Xác nhận gỡ" });
    await user.click(confirm);
    expect(await screen.findByRole("alert")).toHaveTextContent("Không gỡ được vùng");
    expect(screen.getByText("Lối đi")).toBeVisible();
    await user.click(confirm);
    expect(await screen.findByText("Camera chưa có vùng giám sát.")).toBeVisible();
  });

  it.each([204, 503])("bỏ kết quả gỡ khi rời trang (%s)", async (status) => {
    const reply = deferred();
    const { user, unmount, fetcher } = mount(json(cameras), json([roi]), reply.promise);
    await user.click(await screen.findByRole("button", { name: "Gỡ Lối đi" }));
    const confirm = screen.getByRole("button", { name: "Xác nhận gỡ" });
    await user.click(confirm);
    expect(confirm).toBeDisabled();
    unmount();
    expect(fetcher.mock.calls[2][1]?.signal?.aborted).toBe(true);
    await act(async () => reply.resolve(new Response(null, { status })));
  });

  it("đọc tham số query camera/rule/roi/returnTo khi chạy trong Router và hiển thị liên kết quay lại Live", async () => {
    const loiterRoi = { ...roi, public_id: "roi-2", name: "Hành lang", rule_type: "loitering", groups_forbidden: [] };
    const fetcher = vi.fn<typeof fetch>()
      .mockResolvedValueOnce(json(cameras))
      .mockResolvedValueOnce(json([loiterRoi]))
      .mockResolvedValueOnce(emptyFrame())
      .mockResolvedValueOnce(emptyFrame());
    vi.stubGlobal("fetch", fetcher);

    render(
      <MemoryRouter initialEntries={["/admin/rois?camera=cam2&rule=loitering&roi=roi-2&returnTo=%2Flive%3Fcamera%3Dcam2"]}>
        <LocaleProvider>
          <LanguageSwitch />
          <RoiAdminPage />
        </LocaleProvider>
      </MemoryRouter>,
    );

    const backLink = await screen.findByRole("link", { name: "← Quay lại Live" });
    expect(backLink).toHaveAttribute("href", "/live?camera=cam2");
    await userEvent.click(screen.getByRole("button", { name: "English" }));
    expect(screen.getByRole("link", { name: "← Back to Live" })).toHaveAttribute("href", "/live?camera=cam2");
    await userEvent.click(screen.getByRole("button", { name: "Tiếng Việt" }));
    expect(screen.getByLabelText("Camera")).toHaveValue("cam2");
    expect(await screen.findByDisplayValue("Hành lang")).toBeVisible();

    await userEvent.click(screen.getByRole("button", { name: "Hủy" }));
    await userEvent.click(screen.getByRole("button", { name: "Thêm vùng" }));
    expect(screen.getByLabelText("Loại luật")).toHaveValue("loitering");
  });

  it("chạy bình thường trong Router khi không có tham số query hoặc ROI không khớp", async () => {
    const fetcher = vi.fn<typeof fetch>()
      .mockResolvedValueOnce(json(cameras))
      .mockResolvedValueOnce(json([roi]))
      .mockResolvedValueOnce(json(cameras))
      .mockResolvedValueOnce(json([roi]));
    vi.stubGlobal("fetch", fetcher);

    const first = render(
      <MemoryRouter initialEntries={["/admin/rois"]}>
        <LocaleProvider>
          <RoiAdminPage />
        </LocaleProvider>
      </MemoryRouter>,
    );
    expect(await screen.findByText("Lối đi")).toBeVisible();
    expect(screen.queryByRole("link", { name: "← Quay lại Live" })).toBeNull();
    first.unmount();

    render(
      <MemoryRouter initialEntries={["/admin/rois?camera=cam2&roi=missing"]}>
        <LocaleProvider>
          <RoiAdminPage />
        </LocaleProvider>
      </MemoryRouter>,
    );
    expect(await screen.findByText("Lối đi")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Lưu vùng" })).toBeNull();
  });
});
