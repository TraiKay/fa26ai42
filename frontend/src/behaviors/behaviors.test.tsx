import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ACCESS_TOKEN_STORAGE_KEY } from "../auth/storage";
import { apiClient } from "../api/client";
import { LanguageSwitch } from "../i18n/LanguageSwitch";
import { LocaleProvider } from "../i18n/LocaleContext";

import { BehaviorHistory } from "./BehaviorHistory";
import { BehaviorSettings } from "./BehaviorSettings";
import type { BehaviorOccurrence } from "./types";

vi.mock("./types", async (importOriginal) => ({
  ...await importOriginal<typeof import("./types")>(),
  enableBehaviors: true,
}));

const initial: BehaviorOccurrence = {
  occurrence_id: "first", camera_id: "cam/05", camera_name: "Sân trước", roi_name: "Bãi xe",
  kind: "person_near_moto", status: "ended", started_at: "2026-11-28T00:00:00Z",
  last_observed_at: "2026-11-28T00:01:00Z", ended_at: "2026-11-28T00:01:00Z",
  observed_duration_ms: 60000, risk_level: "HIGH", handling_status: "acknowledged",
  person_track_ids: ["session:8"], vehicle_track_id: "session:4", has_snapshot: true, has_clip: true,
};
const another: BehaviorOccurrence = {
  ...initial, occurrence_id: "other", kind: "gathering", roi_name: null, vehicle_track_id: null,
  has_snapshot: false, has_clip: false, handling_status: "new",
};
const defaults = {
  tracking: { recovery_seconds: 1.5, recovery_distance_ratio: 0.04 },
  presence: { enabled: true, threshold_seconds: 60 },
  roi_loitering: { enabled: true },
  gathering: {
    enabled: false, threshold_seconds: 30, max_group_span_ratio: 0.12, max_motion_ratio: 0.015, motion_window_seconds: 3,
  },
  timing: { max_observation_gap_seconds: 1, missing_grace_seconds: 2 },
  near_moto: { enabled: false, distance_ratio: 0.04, confirm_seconds: 2, parked_seconds: 3, max_motion_ratio: 0.015 },
  evidence: { max_clip_seconds: 15, pre_trigger_seconds: 5, post_trigger_seconds: 10 },
  levels_by_kind: { long_presence: "HIGH", person_near_moto: "HIGH", gathering: "HIGH" },
  channels_by_kind: { long_presence: [], person_near_moto: [], gathering: [] },
  history_update_seconds: 5,
};
const json = (value: unknown, status = 200) => Response.json(value, { status });
const failure = () => json({ detail: "Thử lại" }, 503);

function deferredResponse() {
  let resolve!: (value: Response) => void;
  const promise = new Promise<Response>(receive => { resolve = receive; });
  return { promise, resolve };
}

function mockFetch(resolve: (url: URL, options: RequestInit) => Response | Promise<Response>) {
  sessionStorage.setItem(ACCESS_TOKEN_STORAGE_KEY, "test-token");
  vi.spyOn(apiClient,"getEffectiveConfig").mockResolvedValue({current_revision:1,config_version:"2.0.0",active_override:{},effective_config:{},checksum:"test"});
  const fetcher = vi.fn(async (input: string, options: RequestInit) => resolve(new URL(input, window.location.origin), options));
  vi.stubGlobal("fetch", fetcher);
  return fetcher;
}

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  localStorage.clear();
  sessionStorage.clear();
  window.history.replaceState(null, "", "/");
});

describe("Lịch sử hành vi", () => {
  it("lọc thời gian và camera, phân trang, thử lại, xem bằng chứng và lưu trạng thái", async () => {
    const user = userEvent.setup();
    const resolved = { ...initial, handling_status: "resolved" };
    let failList = false;
    let failHandling = true;
    let failSnapshot = true;
    const fetcher = mockFetch((url, options) => {
      if (url.pathname.endsWith("/cameras")) return json([{ public_id: initial.camera_id, name: initial.camera_name }]);
      if (url.pathname.endsWith("/behavior-occurrences")) {
        if (failList) return failure();
        if (url.searchParams.has("kind")) return json({ items: [], next_cursor: null });
        return url.searchParams.has("cursor")
          ? json({ items: [initial, another], next_cursor: null })
          : json({ items: [initial], next_cursor: "page-token" });
      }
      if (url.pathname.endsWith("/first")) return json(initial);
      if (url.pathname.endsWith("/other")) return json(another);
      if (url.pathname.endsWith("/handling")) {
        expect(options.body).toBe(JSON.stringify({ handling_status: "resolved", note: null }));
        return failHandling ? failure() : json(resolved);
      }
      if (url.pathname.endsWith("/media/snapshot")) return failSnapshot ? failure() : new Response("jpeg");
      if (url.pathname.endsWith("/media/clip")) return new Response("mp4");
      throw Error("Unexpected endpoint " + url.pathname);
    });
    let blobCount = 0;
    vi.spyOn(URL, "createObjectURL").mockImplementation(() => `blob:evidence-${++blobCount}`);
    const revoke = vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});
    render(<><LanguageSwitch /><BehaviorHistory /></>, { wrapper: LocaleProvider });
    expect(screen.getByText("Đang tải…")).toBeVisible();
    expect(screen.getByText("Chọn một lượt để xem.")).toBeVisible();
    await user.click(await screen.findByRole("button", { name: "Xem thêm" }));
    expect(await screen.findByRole("button", { name: /Tụ tập tại chỗ/ })).toBeVisible();
    expect(screen.getAllByRole("button", { name: /Người ở gần xe/ })).toHaveLength(1);
    await user.click(screen.getByRole("button", { name: /Tụ tập tại chỗ/ }));
    const detail = within(screen.getByRole("article"));
    expect(await detail.findByText("Chưa có bằng chứng.")).toBeVisible();
    expect(detail.getByText(/Toàn khung/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: /Người ở gần xe/ }));
    expect(await detail.findByText(/Người ID 8 · Xe ID 4/)).toBeVisible();
    expect(detail.queryByRole("button", { name: "Đã xác nhận" })).toBeNull();
    await user.click(detail.getByRole("button", { name: "Xem ảnh" }));
    expect(await detail.findByText("Không tải được bằng chứng.")).toBeVisible();
    failSnapshot = false;
    await user.click(detail.getByRole("button", { name: "Xem ảnh" }));
    expect(await detail.findByRole("img", { name: "Ảnh bằng chứng" })).toHaveAttribute("src", "blob:evidence-1");
    await user.click(detail.getByRole("button", { name: "Xem clip" }));
    expect(await within(screen.getByRole("article")).findByText(/Đã kết thúc/)).toBeVisible();
    await user.click(detail.getByRole("button", { name: "Đã xử lý" }));
    expect(await detail.findByText("Không lưu được trạng thái xử lý.")).toBeVisible();
    failHandling = false;
    await user.click(detail.getByRole("button", { name: "Đã xử lý" }));
    expect(await detail.findByText(/Đã kết thúc · Đã xử lý/)).toBeVisible();
    await user.selectOptions(screen.getByLabelText("Camera"), initial.camera_id);
    expect(within(screen.getByLabelText("Loại hành vi")).queryByRole("option", { name: "Tụ tập tại chỗ" })).toBeNull();
    await user.selectOptions(screen.getByLabelText("Loại hành vi"), "long_presence");
    fireEvent.change(screen.getByLabelText("Từ lúc"), { target: { value: "2026-11-28T07:00" } });
    fireEvent.change(screen.getByLabelText("Đến lúc"), { target: { value: "2026-11-29T07:00" } });
    expect(await screen.findByText("Chưa có lượt hành vi.")).toBeVisible();
    const finalUrl = new URL(fetcher.mock.calls.at(-1)![0], window.location.origin);
    expect(finalUrl.searchParams.get("camera_id")).toBe(initial.camera_id);
    expect(finalUrl.searchParams.get("kind")).toBe("long_presence");
    expect(finalUrl.searchParams.get("from_time")).toBe(new Date("2026-11-28T07:00").toISOString());
    expect(finalUrl.searchParams.get("to_time")).toBe(new Date("2026-11-29T07:00").toISOString());
    expect(finalUrl.searchParams.has("cursor")).toBe(false);
    failList = true;
    await user.click(screen.getByRole("button", { name: "Làm mới" }));
    expect(await screen.findByText(/Không tải được lịch sử/)).toBeVisible();
    expect(revoke).toHaveBeenCalledWith("blob:evidence-1");
    await user.click(screen.getByRole("button", { name: "English" }));
    expect(screen.getByRole("heading", { name: "Behavior history" })).toBeVisible();
  });

  it("mở đúng ID từ deep link và hiện lỗi tải chi tiết", async () => {
    window.history.replaceState(null, "", "/events?view=behaviors&occurrence=from%2Flive");
    const fetcher = mockFetch(url => url.pathname.endsWith("/behavior-occurrences")
      ? json({ items: [], next_cursor: null }) : failure());
    render(<><LanguageSwitch /><BehaviorHistory /></>, { wrapper: LocaleProvider });
    expect(screen.getByText("Đang tải lượt…")).toBeVisible();
    expect(await screen.findByText("Không tải được lượt hành vi.")).toBeVisible();
    expect(fetcher.mock.calls.filter(([url]) => String(url).includes("behavior-occurrences/from%2Flive"))).toHaveLength(1);
    await userEvent.click(screen.getByRole("button", { name: "English" }));
    expect(screen.getByRole("heading", { name: "Behavior history" })).toBeVisible();
  });

  it("tăng đồng hồ mỗi 5 giây khi lượt còn hoạt động và dừng khi kết thúc", async () => {
    vi.useFakeTimers();
    window.history.replaceState(null, "", "/events?view=behaviors&occurrence=first");
    let detailReads = 0;
    mockFetch(url => {
      if (url.pathname.endsWith("/first")) return json({
        ...initial, status: ++detailReads === 1 ? "active" : "ended",
        observed_duration_ms: detailReads === 1 ? 60000 : 65000,
      });
      if (url.pathname.endsWith("/cameras")) return json([]);
      return json({ items: [initial], next_cursor: null });
    });
    render(<BehaviorHistory />, { wrapper: LocaleProvider });
    await act(async () => {});
    expect(screen.getByText(/Đang diễn ra/)).toBeVisible();
    await act(async () => { await vi.advanceTimersByTimeAsync(5000); });
    expect(screen.getByText(/00:01:05/)).toBeVisible();
    expect(screen.getByText(/Đã kết thúc/)).toBeVisible();
    await act(async () => { await vi.advanceTimersByTimeAsync(6000); });
    expect(detailReads).toBe(2);
  });

  it.each([true, false])("bỏ kết quả chi tiết đã hủy khi đổi lượt (thành công=%s)", async (successful) => {
    const user = userEvent.setup();
    const previousDetail = deferredResponse();
    const previousList = deferredResponse();
    window.history.replaceState(null, "", "/events?view=behaviors&occurrence=first");
    const received = mockFetch(url => {
      if (url.pathname.endsWith("/cameras")) return json([]);
      if (url.pathname.endsWith("/first")) return previousDetail.promise;
      if (url.pathname.endsWith("/other")) return json(another);
      if (url.searchParams.get("kind") === "long_presence") return previousList.promise;
      return json({ items: [initial, another], next_cursor: null });
    });
    render(<BehaviorHistory />, { wrapper: LocaleProvider });
    await user.click(await screen.findByRole("button", { name: /Tụ tập tại chỗ/ }));
    expect(await within(screen.getByRole("article")).findByRole("heading", { name: "Tụ tập tại chỗ" })).toBeVisible();
    await user.selectOptions(screen.getByLabelText("Loại hành vi"), "long_presence");
    await user.selectOptions(screen.getByLabelText("Loại hành vi"), "");
    await act(async () => {
      previousDetail.resolve(successful ? json(initial) : failure());
      previousList.resolve(failure());
    });
    expect(screen.getByRole("heading", { name: "Tụ tập tại chỗ" })).toBeVisible();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(received.mock.calls.find(([url]) => url.endsWith("/first"))?.[1].signal?.aborted).toBe(true);
  });

  it("đổi lượt trong lúc chờ bằng chứng và phản hồi xử lý", async () => {
    const user = userEvent.setup();
    const snapshot = deferredResponse();
    const clip = deferredResponse();
    const handling = deferredResponse();
    const createBlob = vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:stale");
    mockFetch((url, options) => {
      if (url.pathname.endsWith("/cameras")) return json([]);
      if (url.pathname.endsWith("/first")) return json(initial);
      if (url.pathname.endsWith("/other")) return json(another);
      if (url.pathname.endsWith("/snapshot")) return snapshot.promise;
      if (url.pathname.endsWith("/clip")) return clip.promise;
      if (options.method === "PATCH") return handling.promise;
      return json({ items: [initial, another], next_cursor: null });
    });
    render(<BehaviorHistory />, { wrapper: LocaleProvider });
    await user.click(await screen.findByRole("button", { name: /Người ở gần xe/ }));
    const detail = within(screen.getByRole("article"));
    await user.click(await detail.findByRole("button", { name: "Xem ảnh" }));
    await user.click(detail.getByRole("button", { name: "Xem clip" }));
    await user.click(detail.getByRole("button", { name: "Đã xử lý" }));
    await user.click(screen.getByRole("button", { name: /Tụ tập tại chỗ/ }));
    expect(await detail.findByRole("heading", { name: "Tụ tập tại chỗ" })).toBeVisible();
    await act(async () => {
      snapshot.resolve(failure());
      clip.resolve(new Response("old clip"));
      handling.resolve(json({ ...initial, handling_status: "resolved" }));
    });
    expect(createBlob).not.toHaveBeenCalled();
    expect(detail.queryByRole("alert")).toBeNull();
    expect(detail.getByRole("heading", { name: "Tụ tập tại chỗ" })).toBeVisible();
    expect(screen.getByRole("button", { name: /Người ở gần xe.*Đã xử lý/ })).toBeVisible();
  });
});

describe("Cấu hình hành vi", () => {
  it("gửi riêng các trường global đã chỉnh, giữ bản nháp khi xung đột và tải lại revision", async () => {
    const user = userEvent.setup();
    const saved = vi.fn();
    let revision = 4;
    let conflict = true;
    const fetcher = mockFetch((url, options) => {
      if (url.pathname.endsWith("/behaviors")) return json({
        current_revision: revision, effective_config: revision === 4
          ? { ...defaults, history_update_seconds: undefined } : defaults,
      });
      expect(options.method).toBe("POST");
      if (conflict) return json({ detail: "Revision đã đổi" }, 409);
      revision += 1;
      return json({ revision }, 201);
    });
    render(<BehaviorSettings target={{ scope: "global", scope_public_id: null }} onSaved={saved} />);
    await user.click(screen.getByText("Cấu hình hành vi"));
    const limit = await screen.findByLabelText("Thời gian hiện diện (giây)");
    expect(limit).toHaveValue(60);
    const submit = screen.getByRole("button", { name: "Lưu cấu hình hành vi" });
    expect(submit).toBeDisabled();
    fireEvent.submit(submit.closest("form")!);
    expect(fetcher.mock.calls.some(([,options]) => options.method === "POST")).toBe(false);
    fireEvent.change(limit, { target: { value: "" } });
    expect(submit).toBeEnabled();
    fireEvent.change(limit, { target: { value: "60" } });
    expect(submit).toBeDisabled();
    fireEvent.change(limit, { target: { value: "62" } });
    const level = within(screen.getByRole("group", { name: "Mức độ" }));
    const long = within(level.getByRole("group", { name: "Hiện diện lâu" }));
    await user.selectOptions(long.getByLabelText("Mức độ"), "LOW");
    fireEvent.change(level.getByLabelText("Chu kỳ cập nhật lịch sử (giây)"), { target: { value: "10" } });
    await user.click(submit);
    expect(await screen.findByText("Revision đã đổi")).toBeVisible();
    expect(limit).toHaveValue(62);
    expect(saved).not.toHaveBeenCalled();
    conflict = false;
    await user.click(submit);
    expect(await screen.findByText("Đã lưu cấu hình hành vi.")).toBeVisible();
    expect(saved).toHaveBeenCalledOnce();
    const request = fetcher.mock.calls.filter(([,options]) => options.method === "POST").at(-1)![1];
    expect(JSON.parse(request.body as string)).toEqual({
      scope: "global", scope_public_id: null, config_version: "2.1.0", expected_revision: 4,
      config: { behaviors: {
        presence: { threshold_seconds: 62 },
        levels_by_kind: { long_presence: "LOW" }, history_update_seconds: 10,
      }},
    });
    expect(await screen.findByLabelText("Thời gian hiện diện (giây)")).toHaveValue(60);
    await user.click(screen.getByRole("button", { name: "Tải lại cấu hình hành vi" }));
    expect(await screen.findByLabelText("Thời gian hiện diện (giây)")).toHaveValue(60);
  });

  it("thử tải lại ROI và chỉnh riêng lịch qua nửa đêm", async () => {
    const user = userEvent.setup();
    let attempts = 0;
    const fetcher = mockFetch((url, options) => {
      if (options.method === "POST") return json({ revision: 2 }, 201);
      expect(url.searchParams.get("scope_public_id")).toBe("roi/5");
      return ++attempts === 1 ? failure() : json({ current_revision: 1, effective_config: defaults });
    });
    render(<BehaviorSettings target={{ scope: "roi", scope_public_id: "roi/5" }} onSaved={vi.fn()} />);
    await user.click(screen.getByText("Cấu hình hành vi"));
    expect(await screen.findByText("Không tải được cấu hình hành vi.")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Tải lại cấu hình hành vi" }));
    expect(screen.queryByLabelText("Bật hiện diện lâu")).toBeNull();
    await user.click(await screen.findByLabelText("Bật luật gần xe"));
    const add = screen.getByRole("button", { name: "Thêm khung giờ" });
    await user.click(add);
    await user.click(add);
    fireEvent.change(screen.getAllByLabelText("Bắt đầu")[0], { target: { value: "22:00" } });
    const tail = within(screen.getByRole("group", { name: "Khung giờ 2" }));
    await user.click(tail.getByRole("button", { name: "Bỏ khung giờ" }));
    const slot = within(screen.getByRole("group", { name: "Khung giờ 1" }));
    await user.click(slot.getByLabelText("Hai"));
    await user.click(slot.getByLabelText("Hai"));
    await user.click(slot.getByLabelText("Ba"));
    fireEvent.change(slot.getByLabelText("Bắt đầu"), { target: { value: "22:00" } });
    fireEvent.change(slot.getByLabelText("Kết thúc"), { target: { value: "06:00" } });
    await user.click(screen.getByRole("button", { name: "Lưu cấu hình hành vi" }));
    expect(await screen.findByText("Đã lưu cấu hình hành vi.")).toBeVisible();
    const request = fetcher.mock.calls.find(([,options]) => options.method === "POST")![1];
    expect(JSON.parse(request.body as string)).toMatchObject({
      scope: "roi", scope_public_id: "roi/5", expected_revision: 1,
      config: { behaviors: { near_moto: { enabled: true, schedules: [
        { start: "22:00", end: "06:00", days: [1, 3, 4, 5, 6, 7] },
      ] } } },
    });
  });

  it.each([true, false])("bỏ lần đọc cấu hình đã hủy (thành công=%s)", async (successful) => {
    const pending = deferredResponse();
    const fetcher = mockFetch(() => pending.promise);
    const view = render(<BehaviorSettings target={{ scope: "camera", scope_public_id: "test-cam" }} onSaved={vi.fn()} />);
    await userEvent.click(screen.getByText("Cấu hình hành vi"));
    await waitFor(() => expect(fetcher).toHaveBeenCalledOnce());
    view.unmount();
    await act(async () => pending.resolve(successful ? json({ effective_config: defaults }) : failure()));
    expect(fetcher.mock.calls[0][1].signal?.aborted).toBe(true);
  });

  it("áp dụng form theo camera và giữ số đã nhập khi lỗi lưu thiếu thông báo", async () => {
    const user = userEvent.setup();
    mockFetch(() => json({ current_revision: 1, effective_config: defaults }));
    const save = vi.spyOn(apiClient, "saveBehaviorConfig").mockRejectedValueOnce(null);
    render(<BehaviorSettings target={{ scope: "camera", scope_public_id: "test-cam" }} onSaved={vi.fn()} />);
    await user.click(screen.getByText("Cấu hình hành vi"));
    const limit = await screen.findByLabelText("Thời gian hiện diện (giây)");
    expect(screen.queryByText("Lịch gần xe theo giờ Việt Nam")).toBeNull();
    fireEvent.change(limit, { target: { value: "75" } });
    await user.click(screen.getByRole("button", { name: "Lưu cấu hình hành vi" }));
    expect(await screen.findByText("Không lưu được cấu hình.")).toBeVisible();
    expect(limit).toHaveValue(75);
    expect(save).toHaveBeenCalledWith({ scope: "camera", scope_public_id: "test-cam" },
      { presence: { threshold_seconds: 75 } }, 1, expect.any(AbortSignal),"2.1.0");
  });
});

it("behavior form saves config3 without dropping the selected camera scope",async()=>{
  mockFetch(()=>json({current_revision:3,effective_config:defaults}));
  vi.mocked(apiClient.getEffectiveConfig).mockResolvedValue({current_revision:1,config_version:"3.0.0",active_override:{},effective_config:{},checksum:"v3"});
  const save=vi.spyOn(apiClient,"saveBehaviorConfig").mockResolvedValue({scope:"camera",scope_public_id:"camera",revision:4,config_version:"3.0.0",config:{},checksum:"saved",is_active:true});
  render(<BehaviorSettings target={{scope:"camera",scope_public_id:"camera"}} onSaved={vi.fn()}/>);
  await userEvent.click(screen.getByText("Cấu hình hành vi"));
  fireEvent.change(await screen.findByLabelText("Thời gian hiện diện (giây)"),{target:{value:"5"}});
  await userEvent.click(screen.getByRole("button",{name:"Lưu cấu hình hành vi"}));
  await waitFor(()=>expect(save).toHaveBeenCalledWith({scope:"camera",scope_public_id:"camera"},{presence:{threshold_seconds:5}},3,expect.any(AbortSignal),"3.0.0"));
});

it("behavior form preserves 3.1.0 when camera or global scope is at 3.1.0",async()=>{
  mockFetch(()=>json({current_revision:4,config_version:"3.1.0",effective_config:defaults}));
  vi.mocked(apiClient.getEffectiveConfig).mockResolvedValue({current_revision:1,config_version:"3.0.0",active_override:{},effective_config:{},checksum:"v3"});
  const save=vi.spyOn(apiClient,"saveBehaviorConfig").mockResolvedValue({scope:"camera",scope_public_id:"camera",revision:5,config_version:"3.1.0",config:{},checksum:"saved",is_active:true});
  render(<BehaviorSettings target={{scope:"camera",scope_public_id:"camera"}} onSaved={vi.fn()}/>);
  await userEvent.click(screen.getByText("Cấu hình hành vi"));
  fireEvent.change(await screen.findByLabelText("Thời gian hiện diện (giây)"),{target:{value:"9"}});
  await userEvent.click(screen.getByRole("button",{name:"Lưu cấu hình hành vi"}));
  await waitFor(()=>expect(save).toHaveBeenCalledWith({scope:"camera",scope_public_id:"camera"},{presence:{threshold_seconds:9}},4,expect.any(AbortSignal),"3.1.0"));
});

it("toggles always_on 24/7 on near_moto while disabling and preserving schedule windows", async () => {
  const user = userEvent.setup();
  const initialDefaults = {
    ...defaults,
    near_moto: {
      ...defaults.near_moto,
      always_on: false,
      schedules: [{ days: [1, 2], start: "22:00", end: "05:00" }],
    },
  };
  mockFetch(() => json({ current_revision: 1, effective_config: initialDefaults }));
  const save = vi.spyOn(apiClient, "saveBehaviorConfig").mockResolvedValue({
    scope: "roi",
    scope_public_id: "roi-1",
    revision: 2,
    config_version: "3.1.0",
    config: {},
    checksum: "saved",
    is_active: true,
  });
  render(<BehaviorSettings target={{ scope: "roi", scope_public_id: "roi-1" }} onSaved={vi.fn()} />);
  await user.click(screen.getByText("Cấu hình hành vi"));
  await user.click(await screen.findByLabelText("Bật suốt (24/7)"));
  expect(await screen.findByText(/Đang bật suốt 24\/7/)).toBeVisible();
  const scheduleGroup = screen.getByRole("group", { name: "Lịch gần xe theo giờ Việt Nam" });
  expect(scheduleGroup).toBeDisabled();
  await user.click(screen.getByRole("button", { name: "Lưu cấu hình hành vi" }));
  await waitFor(() =>
    expect(save).toHaveBeenCalledWith(
      { scope: "roi", scope_public_id: "roi-1" },
      { near_moto: { always_on: true } },
      1,
      expect.any(AbortSignal),
      "2.1.0",
    ),
  );
});

it("renders full-frame label cleanly in BehaviorHistory when roi_name has __system__ prefix", async () => {
  const sysOccurrence: BehaviorOccurrence = {
    ...initial,
    occurrence_id: "sys-near-moto",
    roi_name: "__system__:full_frame:person_near_moto",
  };
  mockFetch((url) => {
    if (url.pathname === "/api/v1/cameras") return json([]);
    if (url.pathname === "/api/v1/behavior-occurrences/sys-near-moto") return json(sysOccurrence);
    return json({ items: [sysOccurrence], next_cursor: null });
  });
  render(<LocaleProvider><LanguageSwitch /><BehaviorHistory /></LocaleProvider>);
  await userEvent.click(await screen.findByRole("button", { name: /Người ở gần xe/ }));
  expect(await screen.findByText("Sân trước · Toàn khung hình")).toBeVisible();
  expect(screen.queryByText(/__system__:/)).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "English" }));
  expect(screen.getByText("Sân trước · Full frame")).toBeVisible();
});
