import type { Locale } from "../i18n/messages";

const objectNames: Record<Locale, ReadonlyMap<string, string>> = {
  vi: new Map([
    ["person", "Người"], ["moto", "Xe máy"], ["car", "Ô tô"], ["truck", "Xe tải"], ["bus", "Xe buýt"],
    ["person_moto", "Người trên xe máy"]
  ]),
  en: new Map([
    ["person", "Person"], ["moto", "Motorcycle"], ["car", "Car"], ["truck", "Truck"], ["bus", "Bus"],
    ["person_moto", "Motorcycle rider"]
  ])
};
const defaultObjectName = { vi: "Đối tượng", en: "Object" };

export function trackId(canonical: string): string {
  return canonical.slice(canonical.lastIndexOf(":") + 1);
}

export function trackSession(canonical: string): string {
  const separator = canonical.lastIndexOf(":");
  return separator < 0 ? "Không được cung cấp" : canonical.slice(0, separator);
}

export function objectLabel(className: string, canonical: string, locale: Locale = "vi"): string {
  return `${objectNames[locale].get(className) ?? defaultObjectName[locale]} · ID ${trackId(canonical)}`;
}

const SYSTEM_FULL_FRAME_ROI_PREFIX = "__system__:full_frame:";
const FULL_FRAME_LABELS: Record<Locale, string> = {
  vi: "Toàn khung hình",
  en: "Full frame"
};

export function systemFullFrameZoneLabel(name: string | null | undefined, locale: Locale = "vi"): string | null {
  return name?.trim().startsWith(SYSTEM_FULL_FRAME_ROI_PREFIX) ? FULL_FRAME_LABELS[locale] : null;
}

export function recordName(name: string | undefined, id: string, kind: string): string {
  return name?.trim() || `${kind} · ${id.replaceAll("-", "").slice(-8)}`;
}

export function zoneDisplayName(name: string | null | undefined, id: string, locale: Locale = "vi"): string {
  return systemFullFrameZoneLabel(name, locale) ?? recordName(name ?? undefined, id, locale === "vi" ? "Vùng" : "Zone");
}

export function eventCode(id: string, knownIds: string[]): string {
  let length = Math.min(8, id.length);
  while (length < id.length && knownIds.some((other) => other !== id && other.startsWith(id.slice(0, length)))) {
    length++;
  }
  return `SK-${id.slice(0, length)}`;
}

function dateFormats(region: string) {
  return {
    time: new Intl.DateTimeFormat(region, { hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23" }),
    day: new Intl.DateTimeFormat(region, { day: "2-digit", month: "2-digit", year: "numeric" })
  };
}
const formats = { vi: dateFormats("vi-VN"), en: dateFormats("en-US") };

export function eventClock(value: string, locale: Locale) {
  const date = new Date(value);
  return formats[locale].time.format(date);
}

export function eventTime(value: string, locale: Locale = "vi") {
  const date = new Date(value);
  const { time, day } = formats[locale];
  return `${time.format(date)} · ${day.format(date)}`;
}
