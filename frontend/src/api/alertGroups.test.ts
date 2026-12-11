import { afterEach, expect, it, vi } from "vitest";
import { ApiClient } from "./client";

afterEach(() => { vi.unstubAllGlobals(); });

it("DELETE nhóm dùng UUID gốc, If-Match đúng revision và đọc204 không parseJSON",async()=>{
  const fetcher=vi.fn<typeof fetch>().mockResolvedValue(new Response(null,{status:204}));vi.stubGlobal("fetch",fetcher);
  const client=new ApiClient({baseUrl:"/api/v1",getAccessToken:()=>"token"}),signal=new AbortController().signal;
  await expect(client.deleteEventGroup("group/id",7,signal)).resolves.toBeUndefined();
  const [url,options]=fetcher.mock.calls[0];expect(url).toBe("/api/v1/events/groups/group%2Fid");
  expect(options?.method).toBe("DELETE");expect(options?.signal).toBe(signal);expect(options?.body).toBeUndefined();
  expect(new Headers(options?.headers).get("If-Match")).toBe('"7"');expect(new Headers(options?.headers).get("Authorization")).toBe("Bearer token");
});

it("gửi đúng scope, cursor và Bearer cho nhóm/counts/chi tiết/các lần/delivery", async () => {
  const fetcher = vi.fn<typeof fetch>().mockImplementation(async () => Response.json({items:[],next_cursor:null}));
  vi.stubGlobal("fetch", fetcher);
  const client = new ApiClient({baseUrl:"/api/v1",getAccessToken:()=>"token"});
  const signal = new AbortController().signal;
  const filters = {camera_id:"cam",roi_id:"roi",event_type:"intrusion" as const,chip:"high" as const};
  await client.listEventGroups(filters, "next cursor", signal);
  await client.getEventGroupCounts(filters, signal);
  await client.getEventGroup("group/id", signal);
  await client.listEventGroupOccurrences("group/id", null, signal);
  await client.listEventDeliveries("event/id", "next", signal);
  const urls = fetcher.mock.calls.map(([url]) => new URL(String(url),"http://localhost"));
  expect(urls[0].pathname).toBe("/api/v1/events/groups");
  expect(urls[0].searchParams.get("cursor")).toBe("next cursor");
  expect(urls[0].searchParams.get("chip")).toBe("high");
  expect(urls[1].pathname).toBe("/api/v1/events/counts");
  expect(urls[1].searchParams.has("chip")).toBe(false);
  expect(urls[1].searchParams.get("camera_id")).toBe("cam");
  expect(urls[2].pathname).toBe("/api/v1/events/groups/group%2Fid");
  expect(urls[3].pathname).toBe("/api/v1/events/groups/group%2Fid/events");
  expect(urls[4].pathname).toBe("/api/v1/events/event%2Fid/deliveries");
  for (const [, init] of fetcher.mock.calls) {
    expect(new Headers(init?.headers).get("Authorization")).toBe("Bearer token");
    expect(init?.signal).toBe(signal);
  }
});

it("giữ operation/revision/số pending và tải media dưới dạng Blob", async () => {
  const fetcher = vi.fn<typeof fetch>().mockImplementation(async () => Response.json({}));
  vi.stubGlobal("fetch", fetcher);
  const client = new ApiClient({baseUrl:"/api/v1",getAccessToken:()=>null});
  const signal = new AbortController().signal;
  const body = {operation_id:"op",expected_revision:3,expected_pending_count:100,handling_status:"false_alarm" as const,note:"Đã kiểm tra"};
  await client.updateEventGroup("g", body, signal);
  expect(fetcher.mock.calls[0]?.[1]?.method).toBe("PATCH");
  expect(JSON.parse(String(fetcher.mock.calls[0]?.[1]?.body))).toEqual(body);
  await client.listEventGroups({}, null, signal);
  await client.getEventGroupCounts({}, signal);
  await client.listEventGroupOccurrences("g", "cursor", signal);
  await client.listEventDeliveries("e", null, signal);
  expect(await client.getEventFullSnapshot("e", signal)).toBeInstanceOf(Blob);
  expect(await client.getEventClip("e", signal)).toBeInstanceOf(Blob);
  expect(new Headers(fetcher.mock.calls[5]?.[1]?.headers).get("Accept")).toBe("image/jpeg");
  expect(new Headers(fetcher.mock.calls[6]?.[1]?.headers).get("Accept")).toBe("video/mp4");
  expect(fetcher.mock.calls[2]?.[0]).toBe("/api/v1/events/counts");
});

it("keeps existing camera/event/media APIs and SSE cursor headers",async()=>{
  const fetcher=vi.fn<typeof fetch>().mockImplementation(async()=>Response.json({}));vi.stubGlobal("fetch",fetcher);
  const client=new ApiClient({baseUrl:"/api/v1",getAccessToken:()=>"token"});const signal=new AbortController().signal;
  await client.getCamera("cam/id",signal);await client.listEvents(signal);await client.listCameraEvents("cam/id",signal);
  await client.openEventStream("",signal);await client.openEventStream("3-0",signal);await client.getEvent("event/id",signal);
  expect(await client.getEventSnapshot("event/id",signal)).toBeInstanceOf(Blob);await client.updateEventHandling("event/id","resolved",null,signal);
  expect(fetcher.mock.calls.map(([url])=>url)).toEqual(["/api/v1/cameras/cam%2Fid","/api/v1/events","/api/v1/events?camera_id=cam%2Fid&limit=100","/api/v1/events/stream","/api/v1/events/stream","/api/v1/events/event%2Fid","/api/v1/events/event%2Fid/snapshot","/api/v1/events/event%2Fid/handling"]);
  expect(new Headers(fetcher.mock.calls[3][1]?.headers).has("Last-Event-ID")).toBe(false);
  expect(new Headers(fetcher.mock.calls[4][1]?.headers).get("Last-Event-ID")).toBe("3-0");
  expect(JSON.parse(String(fetcher.mock.calls[7][1]?.body))).toEqual({handling_status:"resolved",note:null});
});
it("effective config and CAS use exact v2 fields; legacy signature remains available",async()=>{
  const fetcher=vi.fn<typeof fetch>().mockImplementation(async()=>Response.json({}));vi.stubGlobal("fetch",fetcher);
  const client=new ApiClient({baseUrl:"/api/v1",getAccessToken:()=>"token"});const signal=new AbortController().signal;
  await client.getEffectiveConfig(signal);await client.createConfigRevisionV2({scope:"global",scope_public_id:null},{risk:{levels_by_event_type:{intrusion:"LOW"}}},7,signal);
  expect(fetcher.mock.calls[0][0]).toBe("/api/v1/config-revisions/effective?scope=global");
  expect(JSON.parse(String(fetcher.mock.calls[1][1]?.body))).toEqual({scope:"global",scope_public_id:null,config_version:"2.0.0",expected_revision:7,config:{risk:{levels_by_event_type:{intrusion:"LOW"}}}});
  await client.createConfigRevision({scope:"global",scope_public_id:null},{timing:{debounce_seconds:1}},signal);
  expect(JSON.parse(String(fetcher.mock.calls[2][1]?.body)).config_version).toBe("1.1.0");
});
