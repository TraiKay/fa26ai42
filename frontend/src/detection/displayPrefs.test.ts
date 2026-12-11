import { afterEach, describe, expect, it, vi } from "vitest";
import {
  DEFAULT_DISPLAY_PREFS,
  MAX_LABEL_FONT_CSS_PX,
  MIN_LABEL_FONT_CSS_PX,
  displayPrefsStorageKey,
  normalizeDisplayPrefs,
  readDisplayPrefs,
  writeDisplayPrefs,
} from "./displayPrefs";

afterEach(() => {
  localStorage.clear();
  vi.restoreAllMocks();
});

describe("displayPrefs", () => {
  it("builds per-user per-camera storage keys and handles missing ids", () => {
    expect(displayPrefsStorageKey("user-1", "cam-1")).toBe("fa26ai42:live-overlay:v1:user-1:cam-1");
    expect(displayPrefsStorageKey(undefined, "cam-2")).toBe("fa26ai42:live-overlay:v1:anonymous:cam-2");
    expect(readDisplayPrefs("user-1", "")).toEqual(DEFAULT_DISPLAY_PREFS);
  });

  it("validates bounds and falls back cleanly on corrupt data", () => {
    expect(normalizeDisplayPrefs(null)).toEqual(DEFAULT_DISPLAY_PREFS);
    expect(normalizeDisplayPrefs("bad")).toEqual(DEFAULT_DISPLAY_PREFS);
    expect(
      normalizeDisplayPrefs({
        show_track_label: "nope",
        show_bounding_boxes: false,
        font_size_css_px: MIN_LABEL_FONT_CSS_PX - 1,
      }),
    ).toEqual({
      show_track_label: true,
      show_bounding_boxes: false,
      font_size_css_px: null,
    });
    expect(
      normalizeDisplayPrefs({
        show_track_label: false,
        show_bounding_boxes: "invalid",
        font_size_css_px: MAX_LABEL_FONT_CSS_PX + 5,
      }),
    ).toEqual({
      show_track_label: false,
      show_bounding_boxes: true,
      font_size_css_px: null,
    });
    expect(
      normalizeDisplayPrefs({
        show_track_label: false,
        show_bounding_boxes: false,
        font_size_css_px: 15.6,
      }),
    ).toEqual({
      show_track_label: false,
      show_bounding_boxes: false,
      font_size_css_px: 16,
    });

    localStorage.setItem(displayPrefsStorageKey("u1", "c1"), "{broken json");
    expect(readDisplayPrefs("u1", "c1")).toEqual(DEFAULT_DISPLAY_PREFS);
  });

  it("writes and reads normalized prefs per camera and survives setItem failure", () => {
    const written = writeDisplayPrefs("u1", "c1", {
      show_track_label: false,
      show_bounding_boxes: true,
      font_size_css_px: 14,
    });
    expect(written).toEqual({
      show_track_label: false,
      show_bounding_boxes: true,
      font_size_css_px: 14,
    });
    expect(readDisplayPrefs("u1", "c1")).toEqual(written);
    expect(readDisplayPrefs("u1", "c2")).toEqual(DEFAULT_DISPLAY_PREFS);

    expect(writeDisplayPrefs("u1", "", written)).toEqual(written);

    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("QuotaExceededError");
    });
    expect(
      writeDisplayPrefs("u1", "c1", {
        show_track_label: true,
        show_bounding_boxes: false,
        font_size_css_px: 18,
      }),
    ).toEqual({
      show_track_label: true,
      show_bounding_boxes: false,
      font_size_css_px: 18,
    });
  });
});

