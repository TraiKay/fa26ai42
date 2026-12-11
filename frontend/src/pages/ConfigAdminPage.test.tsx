import { act, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { apiClient } from "../api/client";

import { ConfigAdminPage } from "./ConfigAdminPage";
import { LanguageSwitch } from "../i18n/LanguageSwitch";
import { LocaleProvider } from "../i18n/LocaleContext";

const flags = vi.hoisted(() => ({ behaviors: false }));
vi.mock("../behaviors/types", async (importOriginal) => ({
  ...await importOriginal<typeof import("../behaviors/types")>(),
  get enableBehaviors() { return flags.behaviors; }
}));

const config = { timing: { debounce_seconds: 1, end_grace_seconds: 2 }, video: { fps: 12 } };
const effectiveConfig = {
  ...config, timing:{...config.timing,cooldown_seconds:10,update_interval_seconds:5},
  rules:{loitering:{duration_seconds:30}},
  risk:{levels_by_event_type:{intrusion:"HIGH",restricted:"HIGH",loitering:"HIGH"}},
  media:{snapshot_enabled:true,clip_enabled:true,pre_event_seconds:5,post_event_seconds:5},
  detector:{confidence_threshold:0.25,iou_threshold:0.45},
  tracker:{track_high_threshold:0.5,track_low_threshold:0.1,new_track_threshold:0.6,match_threshold:0.8,
    track_buffer_frames:30,class_vote_window:15,id_recovery_window_frames:30,id_recovery_iou_threshold:0.3,id_recovery_distance_pixels:80},
  association:{person_moto:{enabled:true,max_distance_pixels:80,minimum_overlap_ratio:0.3,confirmation_frames:5,release_frames:10}},
  video:{...config.video,reconnect_enabled:true,reconnect_initial_delay_seconds:1,reconnect_max_delay_seconds:30,reconnect_backoff_multiplier:2}
};
const effective = {current_revision:1,config_version:"2.0.0" as const,active_override:config,effective_config:effectiveConfig,checksum:"hash"};
const revision = {
  scope: "global", scope_public_id: null, revision: 1, config_version: "1.0.0", checksum: "old",
  is_active: true, config, created_at: "2026-11-08T01:00:00Z"
};
const saved = {
  ...revision, revision: 2, config_version: "1.1.0", checksum: "new",
  config: { ...config, timing: { ...config.timing, debounce_seconds: 1.5 } }
};
const json = (data: unknown, status = 200) => Response.json(data, { status });
const camera = { public_id: "gate/1", name: "Cổng" };
const overflow = Array.from({ length: 500 }, (_, index) => ({
  ...revision, scope: "camera", scope_public_id: "other", revision: index + 1
}));

function deferred() {
  let resolve!: (response: Response) => void;
  const promise = new Promise<Response>((done) => { resolve = done; });
  return { promise, resolve };
}

async function editDebounce(user: ReturnType<typeof userEvent.setup>, value: string) {
  const input = await screen.findByLabelText("Chống nhiễu (giây)");
  await user.clear(input);
  await user.type(input, value);
}

const submit = () => fireEvent.submit(screen.getByRole("form", { name: "Form cấu hình" }));
const saveButton = () => screen.getByRole("button", { name: "Lưu revision" });

function mount(...responses: Array<Response | Promise<Response>>) {
  const fetcher = vi.fn<typeof fetch>();
  for (const response of responses) fetcher.mockImplementationOnce(() => Promise.resolve(response));
  vi.stubGlobal("fetch", fetcher);
  return { ...render(<><LanguageSwitch /><ConfigAdminPage /></>, { wrapper: LocaleProvider }), fetcher, user: userEvent.setup() };
}

beforeEach(()=>vi.spyOn(apiClient,"getEffectiveConfig").mockResolvedValue(effective));
afterEach(() => {vi.unstubAllGlobals();vi.restoreAllMocks();localStorage.clear();flags.behaviors=false;});

describe("Quản lý cấu hình", () => {
  it("lưu tham số bằng config3 sau khi máy chủ đã chuyển sang phiên bản 3",async()=>{
    vi.mocked(apiClient.getEffectiveConfig).mockResolvedValue({...effective,config_version:"3.0.0"});
    const {user,fetcher}=mount(json([revision]),json([revision]),json({...saved,config_version:"3.0.0"},201));
    await editDebounce(user,"1.5");await user.click(saveButton());
    expect(await screen.findByText("Đã lưu revision.")).toBeVisible();
    expect(JSON.parse(String(fetcher.mock.calls[2][1]?.body)).config_version).toBe("3.0.0");
  });
  it("giữ vị trí phần hành vi tùy chọn theo phạm vi đang chọn", async () => {
    flags.behaviors = true;
    vi.spyOn(apiClient, "getBehaviorConfig").mockImplementation(async (target) => ({
      ...target, config_version: "2.1.0", current_revision: 0, effective_config: {},
    }));
    const { user } = mount(json([]), json([camera]));
    await screen.findByRole("form", { name: "Form cấu hình" });
    const section = screen.getByText("Cấu hình hành vi");
    await user.click(screen.getByRole("button", { name: "English" }));
    expect(screen.getByText("Cấu hình hành vi")).toBe(section);
    await user.selectOptions(screen.getByLabelText("Scope"), "camera");
    const target = await screen.findByLabelText("Camera");
    expect(screen.queryByText("Cấu hình hành vi")).toBeNull();
    await user.selectOptions(target, camera.public_id);
    expect(screen.getByText("Cấu hình hành vi")).toBeVisible();
  });

  it("giữ số đang nhập, phần mở rộng và mức rủi ro khi đổi ngôn ngữ", async () => {
    const { user, fetcher } = mount(json([]));
    await editDebounce(user, "2.5");
    const input = screen.getByLabelText("Chống nhiễu (giây)");
    const evidence = screen.getByText("Bằng chứng").closest("details");
    await user.click(screen.getByText("Bằng chứng"));
    await user.selectOptions(screen.getByLabelText("Mức độ Xâm nhập"), "LOW");
    await user.click(screen.getByRole("button", { name: "English" }));
    expect(screen.getByLabelText("Debounce (seconds)")).toBe(input);
    expect(input).toHaveValue(2.5);
    expect(screen.getByText("Evidence").closest("details")).toBe(evidence);
    expect(evidence).toHaveAttribute("open");
    expect(screen.getByLabelText("Intrusion severity")).toHaveValue("LOW");
    await user.clear(input);
    await user.click(screen.getByRole("button", { name: "Save revision" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Enter a number for “Debounce (seconds)”");
    await user.click(screen.getByRole("button", { name: "Tiếng Việt" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Nhập số cụ thể cho “Chống nhiễu (giây)”");
    expect(fetcher).toHaveBeenCalledTimes(1);
  });

  it("hiển thị số hiệu lực và Bật/Tắt khi chưa có override, không tự tạo revision",async()=>{
    const {fetcher}=mount(json([]));
    expect(await screen.findByLabelText("Chống nhiễu (giây)")).toHaveValue(1);
    expect(screen.getByLabelText("Chờ trước sự kiện tiếp theo (giây)")).toHaveValue(10);
    expect(screen.getByLabelText("Ngưỡng độ tin cậy")).toHaveValue(0.25);
    expect(screen.getByLabelText("Lưu video bằng chứng")).toHaveValue("true");
    const form=screen.getByRole("form",{name:"Form cấu hình"});
    expect(within(form).queryByPlaceholderText("Kế thừa")).toBeNull();
    expect(within(form).queryByRole("option",{name:"Kế thừa"})).toBeNull();
    expect([...form.querySelectorAll('input[type="number"]')].every(input=>(input as HTMLInputElement).value!=="")).toBe(true);
    expect(saveButton()).toBeDisabled();expect(fetcher).toHaveBeenCalledOnce();
  });
  it("chỉ lưu giá trị đã sửa thay vì chép toàn bộ defaults vào override",async()=>{
    const {user,fetcher}=mount(json([]),json([]),json({...saved,config:{timing:{debounce_seconds:3}}},201));
    await editDebounce(user,"3");await user.click(saveButton());
    expect(await screen.findByText("Đã lưu revision.")).toBeVisible();
    expect(JSON.parse(String(fetcher.mock.calls[2][1]?.body))).toMatchObject({expected_revision:0,config:{timing:{debounce_seconds:3}}});
    expect(screen.getByLabelText("Chờ trước sự kiện tiếp theo (giây)")).toHaveValue(10);
  });
  it("ROI hiển thị lần lượt global, camera rồi ROI; giữ số 0 và false",async()=>{
    const roi={public_id:"roi-1",name:"Sân"};
    const cameraRevision={...revision,scope:"camera",scope_public_id:camera.public_id,config:{timing:{debounce_seconds:4,end_grace_seconds:6},media:{clip_enabled:false}}};
    const roiRevision={...revision,scope:"roi",scope_public_id:roi.public_id,config:{timing:{debounce_seconds:0}}};
    const {user}=mount(json([cameraRevision,roiRevision]),json([camera]),json([roi]));
    await user.selectOptions(screen.getByLabelText("Phạm vi"),"roi");
    await user.selectOptions(await screen.findByLabelText("Camera"),camera.public_id);
    await user.selectOptions(await screen.findByLabelText("Vùng giám sát"),roi.public_id);
    expect(await screen.findByLabelText("Chống nhiễu (giây)")).toHaveValue(0);
    expect(screen.getByLabelText("Chờ trước khi kết thúc (giây)")).toHaveValue(6);
    expect(screen.getByLabelText("Chờ trước sự kiện tiếp theo (giây)")).toHaveValue(10);
    expect(screen.getByLabelText("Lưu video bằng chứng")).toHaveValue("false");
    expect(screen.queryByLabelText("Ngưỡng độ tin cậy")).toBeNull();
  });
  it("lưu mức độ cập nhật lịch sử global và giữ draft tham số đang nhập",async()=>{
    const {user}=mount(json([revision,{...revision,scope:"camera",scope_public_id:"other",is_active:false}]),json({...saved,config_version:"2.0.0"},201));
    const input=await screen.findByLabelText("Chống nhiễu (giây)");await user.clear(input);await user.type(input,"4");
    await user.selectOptions(screen.getByLabelText("Mức độ Xâm nhập"),"LOW");await user.click(screen.getByRole("button",{name:"Lưu mức độ"}));
    expect(await screen.findByText(/Đã lưu revision 2/)).toBeVisible();expect(input).toHaveValue(4);
    expect(screen.getByRole("list",{name:"Lịch sử revision"})).toHaveTextContent("Revision 2 · Đang lưu");
    expect(screen.queryByLabelText("Điểm xâm nhập")).toBeNull();
  });
  it("an old history response cannot overwrite a newly saved severity revision",async()=>{
    const pending=deferred();const {user,fetcher}=mount(pending.promise,json(saved,201));
    await user.selectOptions(await screen.findByLabelText("Mức độ Xâm nhập"),"LOW");await user.click(screen.getByRole("button",{name:"Lưu mức độ"}));
    expect(await screen.findByRole("list",{name:"Lịch sử revision"})).toHaveTextContent("Revision 2 · Đang lưu");
    await act(async()=>pending.resolve(json([revision])));
    expect(screen.getByRole("list",{name:"Lịch sử revision"})).toHaveTextContent("Revision 2 · Đang lưu");
    expect(fetcher.mock.calls[0][1]?.signal?.aborted).toBe(true);
  });
  it("lưu revision toàn hệ thống, giữ các cấu hình khác và hiển thị lịch sử", async () => {
    const { user, fetcher } = mount(json([revision]), json([revision]), json(saved, 201));
    const input = await screen.findByLabelText("Chống nhiễu (giây)");
    expect(input).toHaveValue(1);
    await user.clear(input);
    await user.type(input, "1.5");
    await user.click(screen.getByRole("button", { name: "Lưu revision" }));
    const history = screen.getByRole("list", { name: "Lịch sử revision" });
    expect(await within(history).findByText(/Revision 2 · Đang lưu/)).toBeVisible();
    expect(within(history).getByText(/Revision 1 · Đã thay thế/)).toBeVisible();
    const [url, options] = fetcher.mock.calls[2];
    expect(url).toBe("/api/v1/config-revisions");
    expect(options?.method).toBe("POST");
    expect(JSON.parse(String(options?.body))).toEqual({
      scope: "global", scope_public_id: null, config_version: "2.0.0", expected_revision:1, config: saved.config
    });
  });

  it("chọn ROI bằng tên theo camera và lưu đúng mã phạm vi", async () => {
    const roi = { public_id: "yard-1", name: "Sân" };
    const roiRevision = { ...saved, scope: "roi", scope_public_id: roi.public_id, revision: 1 };
    const { user, fetcher } = mount(json([]), json([camera]), json([roi]), json([]), json(roiRevision, 201));
    await user.selectOptions(await screen.findByLabelText("Phạm vi"), "roi");
    await user.selectOptions(await screen.findByRole("combobox", { name: "Camera" }), camera.public_id);
    await user.selectOptions(await screen.findByRole("combobox", { name: "Vùng giám sát" }), roi.public_id);
    await editDebounce(user,"2");
    await user.click(screen.getByRole("button", { name: "Lưu revision" }));
    expect(await screen.findByText(/Revision 1 · Đang lưu/)).toBeVisible();
    expect(fetcher.mock.calls.map(([url]) => url)).toEqual([
      "/api/v1/config-revisions", "/api/v1/cameras", "/api/v1/cameras/gate%2F1/rois",
      "/api/v1/config-revisions", "/api/v1/config-revisions"
    ]);
    expect(JSON.parse(String(fetcher.mock.calls[4][1]?.body))).toMatchObject({
      scope: "roi", scope_public_id: roi.public_id, config: { timing: { debounce_seconds: 2 } }
    });
  });

  it("yêu cầu tải lại khi revision đã đổi từ lúc mở form", async () => {
    const { user, fetcher } = mount(json([revision]), json([saved]), json([saved]));
    const input = await screen.findByLabelText("Chống nhiễu (giây)");
    await user.clear(input);
    await user.type(input, "3");
    await user.click(screen.getByRole("button", { name: "Lưu revision" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Có revision mới");
    expect(screen.getByRole("button", { name: "Lưu revision" })).toBeDisabled();
    expect(fetcher).toHaveBeenCalledTimes(2);
    await user.click(screen.getByRole("button", { name: "Tải lại revision" }));
    expect(await screen.findByLabelText("Chống nhiễu (giây)")).toHaveValue(1.5);
  });

  it("lưu phạm vi camera với giá trị cụ thể và chọn tắt video bằng chứng", async () => {
    const cameraRevision = { ...revision, scope: "camera", scope_public_id: camera.public_id };
    const result = { ...cameraRevision, revision: 2,
      config: { timing: { debounce_seconds:0,end_grace_seconds: 2 }, video: { fps: 12 }, media: { clip_enabled: false } } };
    const { user, fetcher } = mount(json([cameraRevision]), json([camera]), json([cameraRevision, revision]), json(result));
    await user.selectOptions(screen.getByLabelText("Phạm vi"), "camera");
    await user.selectOptions(await screen.findByRole("combobox", { name: "Camera" }), camera.public_id);
    await editDebounce(user,"0");
    await user.click(screen.getByText("Bằng chứng"));
    await user.selectOptions(screen.getByLabelText("Lưu video bằng chứng"), "false");
    await user.click(saveButton());
    expect(await screen.findByText("Đã lưu revision.")).toBeVisible();
    expect(screen.getByLabelText("Chống nhiễu (giây)")).toHaveValue(0);
    expect(screen.getByLabelText("Lưu video bằng chứng")).toHaveValue("false");
    expect(JSON.parse(String(fetcher.mock.calls[3][1]?.body))).toMatchObject({
      scope: "camera", scope_public_id: camera.public_id, config: result.config
    });
  });

  it("không lưu ô số trống thành thao tác bỏ override",async()=>{
    const {user,fetcher}=mount(json([revision]));
    await user.clear(await screen.findByLabelText("Chống nhiễu (giây)"));submit();
    expect(await screen.findByRole("alert")).toHaveTextContent("Nhập số cụ thể");
    expect(fetcher).toHaveBeenCalledOnce();
  });

  it.each(["error","missing"])("chặn form khi không xác minh được số cụ thể và cho thử lại (%s)",async failure=>{
    const getter=vi.mocked(apiClient.getEffectiveConfig).mockResolvedValueOnce(effective);
    if(failure === "error") getter.mockRejectedValueOnce(new Error("offline"));
    else getter.mockResolvedValueOnce({...effective,effective_config:{...effectiveConfig,media:{}}});
    getter.mockResolvedValue(effective);
    const {user}=mount(json([revision]));
    expect(await screen.findByRole("alert")).toHaveTextContent("Không tải được đầy đủ giá trị cấu hình");
    expect(screen.queryByRole("form",{name:"Form cấu hình"})).toBeNull();
    await user.click(screen.getByRole("button",{name:"Thử lại giá trị cấu hình"}));
    expect(await screen.findByLabelText("Chờ trước sự kiện tiếp theo (giây)")).toHaveValue(10);
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it.each(["resolve","reject"])("bỏ phản hồi giá trị hiệu lực sau khi đóng trang (%s)",async outcome=>{
    let resolve!:(value:typeof effective)=>void;let reject!:(error:Error)=>void;
    const pending=new Promise<typeof effective>((done,fail)=>{resolve=done;reject=fail;});
    const getter=vi.mocked(apiClient.getEffectiveConfig).mockResolvedValueOnce(effective).mockReturnValueOnce(pending);
    const {unmount}=mount(json([revision]));
    await screen.findByText("Đang tải giá trị cấu hình…");
    unmount();expect(getter.mock.calls[1][0].aborted).toBe(true);
    await act(async()=>{if(outcome === "resolve") resolve(effective);else reject(new Error("offline"));});
  });

  it("không đoán giá trị camera cha của ROI khi lịch sử bị cắt ở 500 revision",async()=>{
    const roi={public_id:"roi-1",name:"Sân"};
    const roiRevision={...revision,scope:"roi",scope_public_id:roi.public_id};
    const {user}=mount(json([roiRevision,...overflow.slice(1)]),json([camera]),json([roi]));
    await user.selectOptions(screen.getByLabelText("Phạm vi"),"roi");
    await user.selectOptions(await screen.findByLabelText("Camera"),camera.public_id);
    await user.selectOptions(await screen.findByLabelText("Vùng giám sát"),roi.public_id);
    expect(await screen.findByRole("alert")).toHaveTextContent("Lịch sử đã đạt giới hạn");
    expect(screen.queryByRole("form",{name:"Form cấu hình"})).toBeNull();
  });

  it("chặn lưu khi chưa đổi gì hoặc ngưỡng không hợp lệ", async () => {
    const { user, fetcher } = mount(json([revision]));
    await screen.findByLabelText("Chống nhiễu (giây)");
    submit();
    await editDebounce(user, "-1");
    submit();
    expect(screen.getByRole("alert")).toHaveTextContent("Giá trị không hợp lệ");
    await editDebounce(user, "1");
    expect(saveButton()).toBeDisabled();
    expect(fetcher).toHaveBeenCalledOnce();
  });

  it("thử lại sau khi không tải được revision và danh sách phạm vi", async () => {
    const { user } = mount(json(null, 503), json([]), json(null, 503), json([]));
    expect(await screen.findByRole("alert")).toHaveTextContent("Không tải được revision");
    await user.click(screen.getByRole("button", { name: "Thử lại" }));
    await screen.findByLabelText("Chống nhiễu (giây)");
    await user.selectOptions(screen.getByLabelText("Phạm vi"), "camera");
    expect(await screen.findByRole("alert")).toHaveTextContent("Không tải được camera");
    await user.click(screen.getByRole("button", { name: "Thử lại" }));
    expect(await screen.findByText("Chưa có camera.")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Lưu revision" })).not.toBeInTheDocument();
  });

  it("chặn chỉnh phạm vi nếu bản đang lưu có thể nằm ngoài 500 revision", async () => {
    mount(json(overflow));
    expect(await screen.findByRole("alert")).toHaveTextContent("Lịch sử đã đạt giới hạn");
    expect(screen.queryByRole("form")).not.toBeInTheDocument();
  });

  it.each([{ rows: overflow }, { rows: [{ ...revision, checksum: "other" }] }])(
    "dừng khi kiểm tra lại không thấy đúng checksum revision ($#)", async ({ rows }) => {
      const { user, fetcher } = mount(json([revision]), json(rows));
      await editDebounce(user, "3");
      await user.click(saveButton());
      expect(await screen.findByRole("alert")).toHaveTextContent("chưa xác minh được bản đang lưu");
      submit();
      expect(fetcher).toHaveBeenCalledTimes(2);
    }
  );

  it.each([409, 503])("hiển thị lỗi API khi tạo revision (%s)", async (status) => {
    const { user } = mount(json([revision]), json([revision]), json(null, status));
    await editDebounce(user, "3");
    await user.click(saveButton());
    expect(await screen.findByRole("alert")).toHaveTextContent(status === 409 ? "Có revision mới" : "Không lưu được");
    expect(screen.getByLabelText("Chống nhiễu (giây)")).toHaveValue(3);
    expect(saveButton().matches(":disabled")).toBe(status === 409);
  });

  it.each([200, 503])("bỏ phản hồi revision sau khi đóng trang (%s)", async (status) => {
    const reply = deferred();
    const { unmount, fetcher } = mount(reply.promise);
    unmount();
    expect(fetcher.mock.calls[0][1]?.signal?.aborted).toBe(true);
    await act(async () => reply.resolve(json([], status)));
  });

  it.each(["get", "post", "post error"])("hủy lưu revision khi rời trang (%s)", async (stage) => {
    const reply = deferred();
    const responses = stage === "get" ? [reply.promise] : [json([revision]), reply.promise];
    const { user, unmount, fetcher } = mount(json([revision]), ...responses);
    await editDebounce(user, "3");
    await user.click(saveButton());
    expect(saveButton()).toBeDisabled();
    expect(screen.getByLabelText("Phạm vi")).toBeDisabled();
    submit();
    const count = stage === "get" ? 2 : 3;
    expect(fetcher).toHaveBeenCalledTimes(count);
    unmount();
    expect(fetcher.mock.calls[count - 1][1]?.signal?.aborted).toBe(true);
    const response = stage === "get" ? json([revision]) : json(saved, stage === "post error" ? 503 : 201);
    await act(async () => reply.resolve(response));
    expect(fetcher).toHaveBeenCalledTimes(count);
  });

  it("giữ phiên bản 3.1.0 khi máy chủ đã bật cấu hình phát hiện theo camera", async () => {
    vi.mocked(apiClient.getEffectiveConfig).mockResolvedValue({
      ...effective,
      config_version: "3.1.0" as unknown as "3.0.0",
    });
    const rev31 = { ...revision, config_version: "3.1.0" };
    const { user, fetcher } = mount(json([rev31]), json([rev31]), json({ ...saved, config_version: "3.1.0" }, 201));
    await editDebounce(user, "2.5");
    await user.click(saveButton());
    expect(await screen.findByText("Đã lưu revision.")).toBeVisible();
    expect(JSON.parse(String(fetcher.mock.calls[2][1]?.body)).config_version).toBe("3.1.0");
  });
});
