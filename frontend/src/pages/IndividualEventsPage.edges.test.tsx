import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { apiClient, type ManagedCamera, type SecurityEvent } from "../api/client";
import { alertCounts, alertFixture } from "../test/individualAlertFixtures";
import { LocaleProvider } from "../i18n/LocaleContext";
import { LanguageSwitch } from "../i18n/LanguageSwitch";
import type { AlertItem } from "../alerts/individualTypes";
import { IndividualEventsPage } from "./IndividualEventsPage";

const state = vi.hoisted(() => ({
  behaviors: false, items: undefined as AlertItem[] | undefined, refresh: vi.fn(),
  notice: undefined as {item:AlertItem}|undefined, pulses: {} as Record<string,{item:AlertItem}>,
  detail: undefined as undefined | {onRemoved:(key:string)=>void},
}));
vi.mock("../behaviors/types", async original => ({...await original<typeof import("../behaviors/types")>(),get enableBehaviors(){return state.behaviors;}}));
vi.mock("../auth/AuthContext", () => ({useAuth:()=>({user:{role:"admin"}})}));
vi.mock("../alerts/useAlerts", () => ({useAlerts:()=>({items:state.items,counts:alertCounts(),version:1,refresh:state.refresh,stream:"connected",loading:false,failed:false,more:false,loadMore:vi.fn()})}));
vi.mock("../alerts/useIndividualAttention", () => ({useIndividualAttention:()=>({notice:state.notice,pulses:state.pulses,soundEnabled:false,soundWanted:false,soundFailed:false,toggleSound:vi.fn(),clearNotice:vi.fn()})}));
vi.mock("../alerts/IndividualAlertList", async original => ({...await original<typeof import("../alerts/IndividualAlertList")>(),
  IndividualAlertList:({feed,onOpen,scopeLabel}:{feed:{items?:AlertItem[]};onOpen:(item:AlertItem)=>void;scopeLabel:string})=><section aria-label="List orchestration"><p>{scopeLabel}</p>
    {feed.items?.map(item=><button key={`${item.subject_type}:${item.subject_id}`} onClick={()=>onOpen(item)}>Open {item.subject_id}</button>)}</section>,
}));
vi.mock("../alerts/IndividualAlertDetail", () => ({IndividualAlertDetail:(props:{subject:{subject_type:string;subject_id:string};onRemoved:(key:string)=>void;knownIds?:string[]})=>{
  state.detail=props;
  return <section aria-label="Detail orchestration"><p>{props.subject.subject_id}</p><p>Known {props.knownIds?.join(",")}</p>
    <button onClick={()=>props.onRemoved(`${props.subject.subject_type}:${props.subject.subject_id}`)}>Remove selected</button></section>;
}}));

const stamp="2026-11-29T12:00:00Z";
const camera={public_id:"camera-a",name:"Saved name",source_type:"file",enabled:true,health_status:"online"} as ManagedCamera;
const member=(id:string)=>({event_id:id,started_at:stamp} as SecurityEvent);
const members=(items:SecurityEvent[],next:string|null=null)=>({items,next_cursor:next,group_id:"legacy",group_revision:1,as_of:stamp});
beforeEach(()=>{
  state.behaviors=false;state.items=[];state.notice=undefined;state.pulses={};state.detail=undefined;state.refresh.mockClear();localStorage.clear();
  window.history.replaceState(null,"","/events");
  vi.spyOn(apiClient,"listCameras").mockResolvedValue([camera]);
});
afterEach(()=>{cleanup();vi.restoreAllMocks();vi.unstubAllGlobals();localStorage.clear();window.history.replaceState(null,"","/");});
function mount(){return render(<LocaleProvider><LanguageSwitch/><IndividualEventsPage/></LocaleProvider>);}

it("paginates legacy members, deduplicates overlapping UUIDs and retries in either language",async()=>{
  window.history.replaceState(null,"","/events?group=legacy");
  const lookup=vi.spyOn(apiClient,"listEventGroupOccurrences").mockResolvedValueOnce(members([member("first")],"next"))
    .mockRejectedValueOnce(new Error("offline")).mockResolvedValueOnce(members([member("first"),member("second")],"last"))
    .mockResolvedValue(members([member("second"),member("third")]));
  mount();await screen.findByRole("button",{name:/SK-first/});
  await userEvent.click(screen.getByRole("button",{name:"Xem thêm"}));
  expect(await screen.findByRole("alert")).toHaveTextContent("Không tải được liên kết cũ");
  await userEvent.click(screen.getByRole("button",{name:"English"}));
  expect(screen.getByRole("alert")).toHaveTextContent("The legacy link is unavailable");
  await userEvent.click(screen.getByRole("button",{name:"Retry"}));
  expect(await screen.findByRole("button",{name:/SK-second/})).toBeVisible();
  expect(screen.getAllByRole("button",{name:/SK-first/})).toHaveLength(1);
  await userEvent.click(screen.getByRole("button",{name:"More"}));
  expect(await screen.findByRole("button",{name:/SK-third/})).toBeVisible();
  expect(lookup).toHaveBeenLastCalledWith("legacy","last",expect.any(AbortSignal));
  await userEvent.click(screen.getByRole("button",{name:/SK-third/}));
  expect(screen.getByRole("region",{name:"Detail orchestration"})).toHaveTextContent("third");
});
it("offers the Vietnamese legacy retry and ignores late member successes or errors after unmount",async()=>{
  window.history.replaceState(null,"","/events?group=legacy");
  const lookup=vi.spyOn(apiClient,"listEventGroupOccurrences").mockRejectedValueOnce(new Error("offline"));
  const first=mount();expect(await screen.findByRole("button",{name:"Thử lại"})).toBeVisible();
  lookup.mockResolvedValueOnce(members([member("retry")]));await userEvent.click(screen.getByRole("button",{name:"Thử lại"}));
  expect(await screen.findByRole("button",{name:/SK-retry/})).toBeVisible();first.unmount();
  for(const rejects of [false,true]){
    let finish!:(value:ReturnType<typeof members>)=>void, fail!:(reason:Error)=>void;
    lookup.mockReturnValueOnce(new Promise((resolve,reject)=>{finish=resolve;fail=reject;}));
    const view=mount();const signal=lookup.mock.calls[lookup.mock.calls.length-1][2];view.unmount();expect(signal.aborted).toBe(true);
    await act(async()=>{if(rejects)fail(new Error("late"));else finish(members([member("late")]));});
  }
});
it.each([false,true])("suppresses late camera lookup after unmount (reject=%s)",async rejects=>{
  let finish!:(value:ManagedCamera[])=>void, fail!:(reason:Error)=>void;
  vi.mocked(apiClient.listCameras).mockReturnValueOnce(new Promise((resolve,reject)=>{finish=resolve;fail=reject;}));
  const view=mount();view.unmount();
  await act(async()=>{if(rejects)fail(new Error("late"));else finish([camera]);});
});
it("clears camera/kind filters, preserves exact selection after another record is removed and shows the empty prompt",async()=>{
  const first=alertFixture({subject_id:"first"}),second=alertFixture({subject_id:"second"});state.items=[first,second];
  state.pulses={"camera-a":{item:first}};
  const view=mount();await screen.findByRole("option",{name:"Saved name"});
  await userEvent.selectOptions(screen.getByLabelText("Camera"),"camera-a");
  await userEvent.selectOptions(screen.getByLabelText("Loại sự kiện"),"intrusion");
  await userEvent.selectOptions(screen.getByLabelText("Loại sự kiện"),"");
  await userEvent.selectOptions(screen.getByLabelText("Camera"),"");
  await userEvent.click(screen.getByRole("button",{name:"Open second"}));
  const callback=state.detail!.onRemoved;
  await act(async()=>{callback("security_event:first");});
  expect(screen.getByRole("region",{name:"Detail orchestration"})).toHaveTextContent("second");
  expect(screen.queryByRole("button",{name:"Open first"})).toBeNull();
  await userEvent.click(screen.getByRole("button",{name:"Remove selected"}));
  expect(screen.getByText("Chọn một cảnh báo để xem chi tiết.")).toBeVisible();
  state.items=undefined;view.rerender(<LocaleProvider><LanguageSwitch/><IndividualEventsPage/></LocaleProvider>);
  await userEvent.click(screen.getByRole("button",{name:"English"}));
  expect(screen.getByText("Select an alert to view details.")).toBeVisible();
  await act(async()=>{callback("security_event:unknown");});
  expect(state.refresh).toHaveBeenCalledTimes(3);
});
it("opens matching attention subjects directly and navigates cross-source notices to their exact occurrence",async()=>{
  state.items=[alertFixture()];state.notice={item:alertFixture({subject_id:"critical-event",risk_level:"CRITICAL"})};
  const view=mount();await userEvent.click(screen.getByRole("button",{name:/Nghiêm trọng mới/}));
  expect(screen.getByRole("region",{name:"Detail orchestration"})).toHaveTextContent("critical-event");
  const nativeWindow=window,assign=vi.fn();
  const location={get search(){return nativeWindow.location.search;},assign};
  vi.stubGlobal("window",new Proxy(nativeWindow,{get(target,key){return key==="location"?location:Reflect.get(target,key,target);}}));
  state.notice={item:alertFixture({subject_type:"behavior_occurrence",subject_id:"critical-occurrence",occurrence_id:"critical-occurrence",event_id:null,risk_level:"CRITICAL"})};
  view.rerender(<LocaleProvider><LanguageSwitch/><IndividualEventsPage/></LocaleProvider>);
  await userEvent.click(screen.getByRole("button",{name:/Nghiêm trọng mới/}));
  expect(assign).toHaveBeenCalledExactlyOnceWith("/events?view=behaviors&occurrence=critical-occurrence");
});
it("unifies English security and behavior filters without history tabs and supports missing saved camera labels",async()=>{
  state.behaviors=true;
  state.notice={item:alertFixture({subject_type:"behavior_occurrence",subject_id:"live-occ",occurrence_id:"live-occ",event_id:null,risk_level:"CRITICAL"})};
  const view=mount();await userEvent.click(screen.getByRole("button",{name:"English"}));
  expect(screen.queryByRole("navigation",{name:"History tabs"})).toBeNull();
  await userEvent.click(screen.getByRole("button",{name:/New critical alert/}));
  expect(screen.getByRole("region",{name:"Detail orchestration"})).toHaveTextContent("live-occ");
  view.unmount();window.history.replaceState(null,"","/events?view=behaviors");
  const loaded=mount();await screen.findByRole("option",{name:"Saved name"});
  expect(screen.getByRole("option",{name:"Intrusion"})).toBeInTheDocument();
  expect(screen.queryByRole("option",{name:"Stationary gathering"})).toBeNull();
  await userEvent.selectOptions(screen.getByLabelText("Event type"),"long_presence");
  await userEvent.selectOptions(screen.getByLabelText("Event type"),"");
  const select=screen.getByLabelText("Camera") as HTMLSelectElement;
  // A saved filter can outlive its camera catalog (for example when another admin removes it).
  const option=document.createElement("option");option.value="removed-camera";option.textContent="Removed camera";select.append(option);
  fireEvent.change(select,{target:{value:"removed-camera"}});
  expect(screen.getByRole("region",{name:"List orchestration"})).toHaveTextContent(/Camera/);
  loaded.unmount();
});
