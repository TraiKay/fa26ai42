import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { ApiError, apiClient } from "../api/client";
import { LanguageSwitch } from "../i18n/LanguageSwitch";
import { LocaleProvider } from "../i18n/LocaleContext";
import { SeveritySettings } from "./SeveritySettings";

const effective={current_revision:7,config_version:"2.0.0" as const,active_override:{timing:{debounce_seconds:2},grouping:{window_seconds:600}},
  effective_config:{risk:{levels_by_event_type:{intrusion:"HIGH",restricted:"HIGH",loitering:"HIGH"}}},checksum:"checksum"};
beforeEach(()=>{vi.spyOn(apiClient,"getEffectiveConfig").mockResolvedValue(effective);});
afterEach(()=>{vi.restoreAllMocks();localStorage.clear();});

function mount(onSaved=vi.fn()) {
  return render(<><LanguageSwitch /><SeveritySettings onSaved={onSaved}/></>, {wrapper:LocaleProvider});
}

it("defaults to HIGH and writes three manual levels with CAS while retaining every other override",async()=>{
  const save=vi.spyOn(apiClient,"createConfigRevisionV2").mockResolvedValue({scope:"global",scope_public_id:null,revision:8,config_version:"2.0.0",config:{},checksum:"new",is_active:true});
  const done=vi.fn();mount(done);
  expect(await screen.findByLabelText("Mức độ Xâm nhập")).toHaveValue("HIGH");
  await userEvent.selectOptions(screen.getByLabelText("Mức độ Vi phạm vùng cấm"),"MEDIUM");
  await userEvent.click(screen.getByRole("button",{name:"Lưu mức độ"}));
  await waitFor(()=>expect(done).toHaveBeenCalled());
  expect(save).toHaveBeenCalledWith({scope:"global",scope_public_id:null},{...effective.active_override,risk:{levels_by_event_type:{intrusion:"HIGH",restricted:"MEDIUM",loitering:"HIGH"}}},7,expect.any(AbortSignal),"2.0.0");
  expect(screen.getByRole("status")).toHaveTextContent("Đã lưu revision 8");
  await userEvent.click(screen.getByRole("button",{name:"English"}));
  expect(screen.getByRole("status")).toHaveTextContent("Revision 8 saved.");
  expect(screen.getByLabelText("Restricted-area violation severity")).toHaveValue("MEDIUM");
  expect(screen.queryByLabelText("Điểm xâm nhập")).toBeNull();
});
it("409 preserves edit and disables save until explicit reload",async()=>{
  vi.spyOn(apiClient,"createConfigRevisionV2").mockRejectedValue(new ApiError(409,"stale"));
  mount();await userEvent.selectOptions(await screen.findByLabelText("Mức độ Xâm nhập"),"CRITICAL");
  await userEvent.click(screen.getByRole("button",{name:"Lưu mức độ"}));expect(await screen.findByRole("alert")).toHaveTextContent("Có revision mới");
  expect(screen.getByLabelText("Mức độ Xâm nhập")).toHaveValue("CRITICAL");expect(screen.getByRole("button",{name:"Lưu mức độ"})).toBeDisabled();
  await userEvent.click(screen.getByRole("button",{name:"Tải lại mức độ"}));expect(await screen.findByLabelText("Mức độ Xâm nhập")).toHaveValue("HIGH");
});
it("load failure can retry; uncertain save requires a server reload",async()=>{
  vi.mocked(apiClient.getEffectiveConfig).mockRejectedValueOnce(new Error());
  vi.spyOn(apiClient,"createConfigRevisionV2").mockRejectedValue(new Error());
  mount();expect(await screen.findByRole("alert")).toHaveTextContent("Không tải được mức độ");
  await userEvent.click(screen.getByRole("button",{name:"Tải lại mức độ"}));await screen.findByLabelText("Mức độ Xâm nhập");
  await userEvent.click(screen.getByRole("button",{name:"Lưu mức độ"}));expect(await screen.findByRole("alert")).toHaveTextContent("Chưa xác nhận được kết quả");
});
it.each([true,false])("ignores late effective config after unmount %s",async success=>{
  let resolve!:(value:any)=>void;let reject!:(error:Error)=>void;vi.mocked(apiClient.getEffectiveConfig).mockReturnValue(new Promise((a,b)=>{resolve=a;reject=b;}));
  const view=mount();view.unmount();await act(async()=>{if(success)resolve(effective);else reject(new Error());});
});
it.each([true,false])("aborts saving and ignores late result %s",async success=>{
  let resolve!:(value:any)=>void;let reject!:(error:Error)=>void;vi.spyOn(apiClient,"createConfigRevisionV2").mockReturnValue(new Promise((a,b)=>{resolve=a;reject=b;}));
  const done=vi.fn();const view=mount(done);await screen.findByLabelText("Mức độ Xâm nhập");
  await userEvent.click(screen.getByRole("button",{name:"Lưu mức độ"}));expect(screen.getByRole("button",{name:"Đang lưu mức độ…"})).toBeDisabled();view.unmount();
  await act(async()=>{if(success)resolve({revision:8});else reject(new Error());});expect(done).not.toHaveBeenCalled();
});

it("sends config3 when the server is already upgraded",async()=>{
  vi.mocked(apiClient.getEffectiveConfig).mockResolvedValue({...effective,config_version:"3.0.0"});
  const save=vi.spyOn(apiClient,"createConfigRevisionV2").mockResolvedValue({scope:"global",scope_public_id:null,revision:8,config_version:"3.0.0",config:{},checksum:"new",is_active:true});
  mount();await screen.findByLabelText("Mức độ Xâm nhập");
  await userEvent.click(screen.getByRole("button",{name:"Lưu mức độ"}));
  await waitFor(()=>expect(save).toHaveBeenCalledWith(expect.anything(),expect.anything(),7,expect.any(AbortSignal),"3.0.0"));
});

it("preserves 3.1.0 when effective config uses version 3.1.0",async()=>{
  vi.mocked(apiClient.getEffectiveConfig).mockResolvedValue({...effective,config_version:"3.1.0" as unknown as "3.0.0"});
  const save=vi.spyOn(apiClient,"createConfigRevisionV2").mockResolvedValue({scope:"global",scope_public_id:null,revision:8,config_version:"3.1.0",config:{},checksum:"new",is_active:true});
  mount();await screen.findByLabelText("Mức độ Xâm nhập");
  await userEvent.click(screen.getByRole("button",{name:"Lưu mức độ"}));
  await waitFor(()=>expect(save).toHaveBeenCalledWith(expect.anything(),expect.anything(),7,expect.any(AbortSignal),"3.1.0"));
});
