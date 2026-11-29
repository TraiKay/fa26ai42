import { expect, it } from "vitest";
import { buildOverrides, configSections } from "../pages/configFields";
import { configFieldLabel, configSectionLabel, configValidationText } from "./configPresentation";

it("covers all config field paths and section names without changing the registered schema", () => {
  for (const section of configSections) {
    expect(configSectionLabel(section.label, "en")).not.toBe(section.label);
    for (const field of section.fields) {
      expect(configFieldLabel(field, "en")).not.toBe(field.label);
    }
  }
  expect(configSectionLabel("Extension", "en")).toBe("Extension");
  expect(configFieldLabel({ kind: "boolean", path: "example.enabled", label: "Extension toggle" }, "en")).toBe("Extension toggle");
});

it("localizes invalid values, incompatible limits and future validation messages", () => {
  const cases = [
    [{ "timing.debounce_seconds": "-1" }, "Invalid value for “Debounce (seconds)”."],
    [{ "tracker.track_low_threshold": "0.8", "tracker.track_high_threshold": "0.5" }, "The low tracking threshold must be at most the high threshold."],
    [{ "video.reconnect_initial_delay_seconds": "30", "video.reconnect_max_delay_seconds": "10" }, "The initial reconnect delay must be at most the maximum delay."],
    [{}, "The revision must contain at least one override."]
  ] as const;
  for (const [changes, expected] of cases) {
    const result = buildOverrides({}, changes as Record<string, string>);
    expect("error" in result && configValidationText(result.error, "en")).toBe(expected);
  }
  expect(configValidationText("New validation code", "en")).toBe("Invalid configuration values.");
});
