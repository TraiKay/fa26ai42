import { afterEach, expect, it, vi } from "vitest";
import { ApiClient } from "./client";
import { alertKey } from "../alerts/individualTypes";

afterEach(() => vi.unstubAllGlobals());
function setup() {
  const fetcher = vi.fn<typeof fetch>().mockImplementation(async () => Response.json({ items: [], next_cursor: null }));
  vi.stubGlobal("fetch", fetcher);
  return { fetcher, client: new ApiClient({ baseUrl: "/api/v1", getAccessToken: () => "token" }), signal: new AbortController().signal };
}
it("requests individual feed and global counts with exact scope and source-aware keys", async () => {
  const { fetcher, client, signal } = setup();
  const filters = { source: "security_event" as const, camera_id: "cam", roi_id: "roi", kind: "intrusion" as const,
    status: "ended" as const, handling_status: "resolved" as const, risk_level: "HIGH" as const,
    camera_session_id: "session", include_hidden: true, from_time: "2026-11-29T00:00:00Z", to_time: "2026-11-30T00:00:00Z", chip: "all" as const, limit: 100 };
  await client.listAlerts(filters, "signed cursor", signal);
  await client.getAlertCounts(filters, signal);
  await client.listAlerts({}, null, signal);
  const urls = fetcher.mock.calls.map(([url]) => new URL(String(url), "http://localhost"));
  expect(urls[0].pathname).toBe("/api/v1/alerts");
  expect(Object.fromEntries(urls[0].searchParams)).toEqual({ ...filters, include_hidden: "true", limit: "100", cursor: "signed cursor" });
  expect(urls[1].pathname).toBe("/api/v1/alerts/counts");
  expect(urls[1].searchParams.has("chip")).toBe(false);
  expect(urls[1].searchParams.has("limit")).toBe(false);
  expect(urls[1].searchParams.get("camera_session_id")).toBe("session");
  expect(urls[2].searchParams.get("limit")).toBe("50");
  expect(alertKey({ subject_type: "security_event", subject_id: "same" })).not.toBe(alertKey({ subject_type: "behavior_occurrence", subject_id: "same" }));
  for (const [, init] of fetcher.mock.calls) {
    expect(new Headers(init?.headers).get("Authorization")).toBe("Bearer token");
    expect(init?.signal).toBe(signal);
  }
});
it("deletes only the original event UUID and sends the revision precondition without parsing 204", async () => {
  const { fetcher, client, signal } = setup();
  fetcher.mockResolvedValueOnce(new Response(null, { status: 204 }));
  await expect(client.deleteEvent("event/id", 8, signal)).resolves.toBeUndefined();
  expect(fetcher.mock.calls[0][0]).toBe("/api/v1/events/event%2Fid");
  expect(fetcher.mock.calls[0][1]?.method).toBe("DELETE");
  expect(new Headers(fetcher.mock.calls[0][1]?.headers).get("If-Match")).toBe('"8"');
});
it("loads separate subject delivery and handling audit with full UUIDs and cursors", async () => {
  const { fetcher, client, signal } = setup();
  await client.listBehaviorDeliveries("occurrence/id", "next cursor", signal);
  await client.listBehaviorDeliveries("occurrence/id", null, signal);
  await client.listEventHandlingTransitions("event/id", signal);
  await client.listBehaviorHandlingTransitions("occurrence/id", signal);
  expect(fetcher.mock.calls.map(([url]) => url)).toEqual([
    "/api/v1/behavior-occurrences/occurrence%2Fid/deliveries?limit=50&cursor=next+cursor",
    "/api/v1/behavior-occurrences/occurrence%2Fid/deliveries?limit=50",
    "/api/v1/events/event%2Fid/handling-transitions", "/api/v1/behavior-occurrences/occurrence%2Fid/handling-transitions",
  ]);
});
it("allows explicit config3 writes while keeping legacy call signatures", async () => {
  const { fetcher, client, signal } = setup();
  await client.createConfigRevisionV2({ scope: "global", scope_public_id: null }, {}, 4, signal, "3.0.0");
  await client.saveBehaviorConfig({ scope: "camera", scope_public_id: "cam" }, { enabled: true }, 2, signal, "3.0.0");
  expect(fetcher.mock.calls.map(([, init]) => JSON.parse(String(init?.body)).config_version)).toEqual(["3.0.0", "3.0.0"]);
});
it("omits absent filters, preserves explicit false visibility, and supports unfiltered counts", async () => {
  const { fetcher, client, signal } = setup();
  await client.getAlertCounts({}, signal);
  await client.getAlertCounts({ kind: undefined, include_hidden: false }, signal);
  expect(fetcher.mock.calls.map(([url]) => url)).toEqual(["/api/v1/alerts/counts", "/api/v1/alerts/counts?include_hidden=false"]);
});
