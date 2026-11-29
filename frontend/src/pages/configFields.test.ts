import { describe, expect, it } from "vitest";

import { buildOverrides } from "./configFields";

describe("Ghi đè cấu hình có cấu trúc", () => {
  it("xóa ghi đè khỏi đúng nhánh và giữ giá trị cũ không liên quan", () => {
    const base = { timing: { debounce_seconds: 1 }, association: { person_moto: { enabled: true } }, video: { fps: 12 } };
    expect(buildOverrides(base, {
      "timing.debounce_seconds": "", "association.person_moto.enabled": "", "media.clip_enabled": "false"
    })).toEqual({ config: { video: { fps: 12 }, media: { clip_enabled: false } } });
    expect(base.timing.debounce_seconds).toBe(1);
    expect(base.association.person_moto.enabled).toBe(true);
  });

  it("tạo nhánh hợp lệ khi trường cũ có giá trị sai kiểu", () => {
    expect(buildOverrides({ association: { person_moto: ["cũ"] } }, {
      "association.person_moto.enabled": "true"
    })).toEqual({ config: { association: { person_moto: { enabled: true } } } });
  });

  it("từ chối xóa mục ghi đè cuối cùng vì API không nhận revision rỗng", () => {
    expect(buildOverrides({ timing: { debounce_seconds: 1 } }, { "timing.debounce_seconds": "" }))
      .toHaveProperty("error", "Revision cần ít nhất một mục ghi đè.");
  });

  it.each([
    ["timing.debounce_seconds", "1e309", "Chống nhiễu"],
    ["timing.debounce_seconds", "-1", "Chống nhiễu"],
    ["timing.update_interval_seconds", "0", "Khoảng cập nhật"],
    ["detector.confidence_threshold", "1.1", "Ngưỡng độ tin cậy"],
    ["risk.base_scores.intrusion", "15.5", "Điểm xâm nhập"]
  ])("từ chối %s = %s", (path, value, label) => {
    expect(buildOverrides({}, { [path]: value })).toHaveProperty("error", expect.stringContaining(label));
  });

  it("từ chối cặp ngưỡng theo dõi sai thứ tự", () => {
    expect(buildOverrides({ tracker: { track_high_threshold: 0.4 } }, { "tracker.track_low_threshold": "0.6" }))
      .toHaveProperty("error", "Ngưỡng theo dõi thấp không được vượt ngưỡng cao.");
  });

  it("từ chối cặp độ trễ kết nối sai thứ tự và chấp nhận khi bằng nhau", () => {
    const base = { video: { reconnect_max_delay_seconds: 4 } };
    expect(buildOverrides(base, { "video.reconnect_initial_delay_seconds": "5" }))
      .toHaveProperty("error", "Độ trễ kết nối ban đầu không được vượt độ trễ tối đa.");
    expect(buildOverrides(base, { "video.reconnect_initial_delay_seconds": "4" }))
      .toEqual({ config: { video: { reconnect_max_delay_seconds: 4, reconnect_initial_delay_seconds: 4 } } });
  });
});
