import { expect, it } from "vitest";
import { eventCode, eventTime, objectLabel, recordName, systemFullFrameZoneLabel, trackId, trackSession, zoneDisplayName } from "./displayIdentity";

it("giữ hậu tố canonical ID qua thay đổi class và thứ tự detection", () => {
  for (const [type, label] of Object.entries({person:"Người",moto:"Xe máy",car:"Ô tô",truck:"Xe tải",
    bus:"Xe buýt",person_moto:"Người trên xe máy",unknown:"Đối tượng"})) {
    expect(objectLabel(type,"session-uuid:8")).toBe(`${label} · ID 8`);
  }
  expect(["session:12","session:3"].reverse().map(trackId)).toEqual(["3","12"]);
  expect(trackId("legacy-8")).toBe("legacy-8");
  expect(trackSession("session-uuid:8")).toBe("session-uuid");
  expect(trackSession("8")).toBe("Không được cung cấp");
});

it("tên dự phòng và mã sự kiện là hàm của ID gốc, giải quyết tiền tố trùng", () => {
  expect(recordName(" CAM 05 · Sân trước ","uuid","Camera")).toBe("CAM 05 · Sân trước");
  expect(recordName(undefined,"12345678-abcd","Camera")).toBe("Camera · 5678abcd");
  expect(recordName(" ","12345678-abcd","Vùng")).toBe("Vùng · 5678abcd");
  const ids=["e48982bd-1111","e48982bd-2222","aaaa0000-3333"];
  expect(eventCode(ids[0],ids)).toBe("SK-e48982bd-1");
  expect(eventCode(ids[1],ids)).toBe("SK-e48982bd-2");
  expect(eventCode(ids[2],ids)).toBe("SK-aaaa0000");
  expect(eventCode("short",["short","shorter"])).toBe("SK-short");
  expect(eventTime("2026-11-23T20:46:00")).toBe("20:46:00 · 23/11/2026");
  expect(systemFullFrameZoneLabel("__system__:full_frame:person_near_moto")).toBe("Toàn khung hình");
  expect(systemFullFrameZoneLabel("  __system__:full_frame:intrusion ", "en")).toBe("Full frame");
  expect(systemFullFrameZoneLabel("Cổng chính")).toBeNull();
  expect(systemFullFrameZoneLabel(null)).toBeNull();
  expect(zoneDisplayName("__system__:full_frame:person_near_moto", "12345678-abcd")).toBe("Toàn khung hình");
  expect(zoneDisplayName("__system__:full_frame:person_near_moto", "12345678-abcd", "en")).toBe("Full frame");
  expect(zoneDisplayName("Cổng chính", "12345678-abcd", "en")).toBe("Cổng chính");
  expect(zoneDisplayName(null, "12345678-abcd", "en")).toBe("Zone · 5678abcd");
  expect(zoneDisplayName(undefined, "12345678-abcd")).toBe("Vùng · 5678abcd");
});
