import { act, cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";

import { AlertAdminPage } from "./AlertAdminPage";
import { LanguageSwitch } from "../i18n/LanguageSwitch";
import { LocaleProvider } from "../i18n/LocaleContext";

const channel = { public_id: "channel-1", name: "Dashboard thử", channel_type: "dashboard", enabled: true };
const testDelivery = {
  delivery_ref: "delivery-1", event_id: null, status: "pending", attempt_count: 0,
  created_at: "2026-11-10T01:00:00Z", sent_at: null, next_attempt_at: null, last_error_code: null
};
const json = (data: unknown, status = 200) => Response.json(data, { status });
const older = {
  ...testDelivery, delivery_ref: "delivery-2", event_id: "event-2", status: "failed",
  attempt_count: 4, last_error_code: "temporary_failure"
};

function deferred() {
  let resolve!: (value: Response) => void;
  const promise = new Promise<Response>((done) => { resolve = done; });
  return { resolve, promise };
}

function mount(...responses: Array<Response | Promise<Response>>) {
  const fetcher = vi.fn<typeof fetch>();
  for (const response of responses) fetcher.mockImplementationOnce(() => Promise.resolve(response));
  vi.stubGlobal("fetch", fetcher);
  return { ...render(<><LanguageSwitch /><AlertAdminPage /></>, { wrapper: LocaleProvider }), fetcher, user: userEvent.setup() };
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  localStorage.clear();
});

it("giữ dữ liệu nhập và dịch lỗi trùng tên kênh khi đổi ngôn ngữ", async () => {
  const { user, fetcher } = mount(json([channel]), json({ detail: "Tên kênh cảnh báo đã tồn tại" }, 409));
  await user.click(await screen.findByRole("button", { name: "Thêm kênh" }));
  const name = screen.getByLabelText("Tên kênh");
  await user.type(name, channel.name);
  await user.selectOptions(screen.getByLabelText("Loại kênh"), "telegram");
  await user.click(screen.getByRole("button", { name: "English" }));
  expect(screen.getByLabelText("Channel name")).toBe(name);
  expect(name).toHaveValue(channel.name);
  expect(screen.getByLabelText("Channel type")).toHaveValue("telegram");
  await user.click(screen.getByRole("button", { name: "Save channel" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("An alert channel with this name already exists.");
  expect(JSON.parse(String(fetcher.mock.calls[1][1]?.body))).toEqual({
    name: channel.name, enabled: true, channel_type: "telegram"
  });
});

it("tạo kênh bằng các ô cấu trúc", async () => {
  const { user, fetcher } = mount(json([]), json(channel, 201));
  await user.click(await screen.findByRole("button", { name: "Thêm kênh" }));
  await user.type(screen.getByLabelText("Tên kênh"), channel.name);
  await user.click(screen.getByRole("button", { name: "Lưu kênh" }));
  expect(await screen.findByText(channel.name)).toBeVisible();
  expect(JSON.parse(String(fetcher.mock.calls[1][1]?.body))).toEqual({
    name: channel.name, enabled: true, channel_type: "dashboard"
  });
});

it("xác nhận trước khi đưa gửi thử vào hàng đợi và mở lịch sử", async () => {
  const { user, fetcher } = mount(json([channel]), json(testDelivery, 202), json({
    items: [testDelivery], next_cursor: null
  }));
  await user.click(await screen.findByRole("button", { name: "Gửi thử Dashboard thử" }));
  expect(fetcher).toHaveBeenCalledTimes(1);
  await user.click(screen.getByRole("button", { name: "Xác nhận gửi thử" }));
  expect(await screen.findByText("Đã đưa lần gửi thử vào hàng đợi.")).toBeVisible();
  expect(await screen.findByText(/Chờ gửi · 0 lần thử/)).toBeVisible();
  expect(fetcher.mock.calls[1][0]).toBe("/api/v1/alert-channels/channel-1/test-send");
  expect(fetcher.mock.calls[1][1]?.method).toBe("POST");
});

it("kiểm tra tên khi sửa, lưu trạng thái tắt và giữ kênh khác", async () => {
  const other = { ...channel, public_id: "channel-2", name: "Kênh khác" };
  const saved = { ...channel, name: "Tên mới", enabled: false };
  const { user, fetcher } = mount(json([channel, other]), json(saved));
  await user.click(await screen.findByRole("button", { name: "Sửa Dashboard thử" }));
  expect(screen.getByText("Loại kênh Dashboard")).toBeVisible();
  await user.clear(screen.getByLabelText("Tên kênh"));
  await user.click(screen.getByRole("button", { name: "Lưu kênh" }));
  expect(screen.getByRole("alert")).toHaveTextContent("Nhập tên kênh");
  await user.type(screen.getByLabelText("Tên kênh"), "Tên mới");
  await user.click(screen.getByLabelText("Bật kênh"));
  await user.click(screen.getByRole("button", { name: "Lưu kênh" }));
  expect(await screen.findByRole("button", { name: "Gửi thử Tên mới" })).toBeDisabled();
  expect(screen.getByText("Kênh khác")).toBeVisible();
  const [url, request] = fetcher.mock.calls[1];
  expect(url).toBe("/api/v1/alert-channels/channel-1");
  expect(request?.method).toBe("PATCH");
  expect(JSON.parse(String(request?.body))).toEqual({ name: "Tên mới", enabled: false });
});

it("tải trang lịch sử cũ, hiển thị lỗi và quay lại trang mới nhất", async () => {
  const { user, fetcher } = mount(json([channel]), json({ items: [testDelivery], next_cursor: "42" }),
    json({ items: [older], next_cursor: null }), json(null, 503), json({ items: [], next_cursor: null }));
  await user.click(await screen.findByRole("button", { name: "Lịch sử Dashboard thử" }));
  await user.click(await screen.findByRole("button", { name: "Trang cũ hơn" }));
  expect(await screen.findByText("Sự kiện event-2")).toBeVisible();
  expect(screen.getByText("Mã kết quả temporary_failure")).toBeVisible();
  expect(fetcher.mock.calls[2][0]).toBe("/api/v1/alert-channels/channel-1/deliveries?before=42");
  const reload = screen.getByRole("button", { name: "Tải lịch sử mới nhất" });
  await user.click(reload);
  expect(await screen.findByRole("alert")).toHaveTextContent("Không tải được lịch sử gửi");
  await user.click(reload);
  expect(await screen.findByText("Chưa có lần gửi.")).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Đóng lịch sử" }));
  expect(screen.queryByRole("region", { name: "Lịch sử gửi cảnh báo" })).not.toBeInTheDocument();
});

it("phân biệt lần gửi sự kiện, hành vi và gửi thử; liên kết giữ đúng định danh gốc ở VI/EN",async()=>{
  const eventId="11111111-1111-4111-8111-111111111111",occurrenceId="22222222-2222-4222-8222-222222222222";
  const {user}=mount(json([channel]),json({items:[
    {...testDelivery,delivery_ref:"event-delivery",subject_type:"security_event",event_id:eventId,occurrence_id:null},
    {...testDelivery,delivery_ref:"behavior-delivery",subject_type:"behavior_occurrence",event_id:null,occurrence_id:occurrenceId,status:"uncertain"},
    {...testDelivery,delivery_ref:"test-delivery",subject_type:"test",event_id:null,occurrence_id:null},
  ],next_cursor:null}));
  await user.click(await screen.findByRole("button",{name:"Lịch sử Dashboard thử"}));
  expect(await screen.findByRole("link",{name:`Hành vi ${occurrenceId}`})).toHaveAttribute("href",`/events?view=behaviors&occurrence=${occurrenceId}`);
  expect(screen.getByRole("link",{name:`Sự kiện ${eventId}`})).toHaveAttribute("href",`/events?event=${eventId}`);
  expect(screen.getByText(/Chưa xác minh kết quả gửi/)).toBeVisible();
  expect(screen.getAllByText("Gửi thử",{selector:"strong"})).toHaveLength(1);
  await user.click(screen.getByRole("button",{name:"English"}));
  expect(screen.getByRole("link",{name:`Behavior ${occurrenceId}`})).toHaveAttribute("href",`/events?view=behaviors&occurrence=${occurrenceId}`);
});

it("thử lại sau lỗi tải danh sách và hủy form", async () => {
  const { user, fetcher } = mount(json(null, 503), json([]));
  expect(await screen.findByRole("alert")).toHaveTextContent("Không tải được danh sách");
  await user.click(screen.getByRole("button", { name: "Tải lại danh sách" }));
  expect(await screen.findByText("Chưa có kênh cảnh báo.")).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Thêm kênh" }));
  await user.click(screen.getByRole("button", { name: "Hủy" }));
  expect(screen.queryByLabelText("Tên kênh")).not.toBeInTheDocument();
  expect(fetcher).toHaveBeenCalledTimes(2);
});

it.each([409, 503])("không gửi lại tự động khi kết quả không rõ (%s)", async (status) => {
  const { user, fetcher } = mount(json([channel]), json({ detail: "Kênh đã tắt" }, status));
  const start = await screen.findByRole("button", { name: "Gửi thử Dashboard thử" });
  await user.click(start);
  await user.click(screen.getByRole("button", { name: "Hủy" }));
  expect(fetcher).toHaveBeenCalledTimes(1);
  await user.click(start);
  await user.click(screen.getByRole("button", { name: "Xác nhận gửi thử" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(status === 409 ? "Kênh đã tắt" : "Không xác nhận được");
  expect(fetcher).toHaveBeenCalledTimes(2);
});

it.each([200, 503])("bỏ kết quả tải kênh khi rời trang (%s)", async (status) => {
  const response = deferred();
  const { unmount, fetcher } = mount(response.promise);
  unmount();
  expect(fetcher.mock.calls[0][1]?.signal?.aborted).toBe(true);
  await act(async () => response.resolve(json([channel], status)));
});

it.each([200, 503])("bỏ kết quả tải lịch sử khi đóng lịch sử (%s)", async (status) => {
  const response = deferred();
  const { user, fetcher } = mount(json([channel]), response.promise);
  await user.click(await screen.findByRole("button", { name: "Lịch sử Dashboard thử" }));
  await user.click(screen.getByRole("button", { name: "Đóng lịch sử" }));
  expect(fetcher.mock.calls[1][1]?.signal?.aborted).toBe(true);
  await act(async () => response.resolve(json({ items: [], next_cursor: null }, status)));
});

it.each([202, 503])("hủy request khi rời trang đang gửi thử (%s)", async (status) => {
  const response = deferred();
  const { user, unmount, fetcher } = mount(json([channel]), response.promise);
  await user.click(await screen.findByRole("button", { name: "Gửi thử Dashboard thử" }));
  const confirm = screen.getByRole("button", { name: "Xác nhận gửi thử" });
  await user.click(confirm);
  expect(confirm).toBeDisabled();
  unmount();
  expect(fetcher.mock.calls[1][1]?.signal?.aborted).toBe(true);
  await act(async () => response.resolve(json(testDelivery, status)));
});
