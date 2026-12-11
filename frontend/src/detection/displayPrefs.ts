import type { LiveDisplayPrefs } from "./types";

export const MIN_LABEL_FONT_CSS_PX = 10;
export const MAX_LABEL_FONT_CSS_PX = 24;

export const DEFAULT_DISPLAY_PREFS: Readonly<LiveDisplayPrefs> = {
  show_track_label: true,
  show_bounding_boxes: true,
  font_size_css_px: null,
};

export function displayPrefsStorageKey(userPublicId: string | null | undefined, cameraId: string): string {
  return `fa26ai42:live-overlay:v1:${userPublicId || "anonymous"}:${cameraId}`;
}

export function normalizeDisplayPrefs(raw: unknown): LiveDisplayPrefs {
  if (!raw || typeof raw !== "object") return { ...DEFAULT_DISPLAY_PREFS };
  const record = raw as Record<string, unknown>;
  const font = record.font_size_css_px;
  const validFont =
    typeof font === "number" &&
    Number.isFinite(font) &&
    font >= MIN_LABEL_FONT_CSS_PX &&
    font <= MAX_LABEL_FONT_CSS_PX
      ? Math.round(font)
      : null;
  return {
    show_track_label: typeof record.show_track_label === "boolean" ? record.show_track_label : true,
    show_bounding_boxes: typeof record.show_bounding_boxes === "boolean" ? record.show_bounding_boxes : true,
    font_size_css_px: validFont,
  };
}

export function readDisplayPrefs(
  userPublicId: string | null | undefined,
  cameraId: string,
): LiveDisplayPrefs {
  if (!cameraId) return { ...DEFAULT_DISPLAY_PREFS };
  try {
    const raw = localStorage.getItem(displayPrefsStorageKey(userPublicId, cameraId));
    if (!raw) return { ...DEFAULT_DISPLAY_PREFS };
    return normalizeDisplayPrefs(JSON.parse(raw));
  } catch {
    return { ...DEFAULT_DISPLAY_PREFS };
  }
}

export function writeDisplayPrefs(
  userPublicId: string | null | undefined,
  cameraId: string,
  prefs: LiveDisplayPrefs,
): LiveDisplayPrefs {
  const normalized = normalizeDisplayPrefs(prefs);
  if (!cameraId) return normalized;
  try {
    localStorage.setItem(displayPrefsStorageKey(userPublicId, cameraId), JSON.stringify(normalized));
  } catch {
    // Ignore storage quota or private mode blocks so UI preview remains responsive.
  }
  return normalized;
}

