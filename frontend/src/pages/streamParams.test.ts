import { describe, expect, it } from "vitest";

import {
  buildStreamUrl,
  parseStreamCameraIds,
  parseStreamSlots,
  resolveStreamSlots,
  stepStreamCameraId,
} from "./streamParams";

const makeCam = (id: string) => ({
  public_id: id,
  name: `CAM ${id}`,
  source_type: "file" as const,
  enabled: true,
  health_status: "unknown" as const,
});

describe("streamParams", () => {
  it("chuẩn hóa số ô Stream hợp lệ và mặc định về 8", () => {
    expect(parseStreamSlots("1")).toBe(1);
    expect(parseStreamSlots("4")).toBe(4);
    expect(parseStreamSlots("8")).toBe(8);
    expect(parseStreamSlots(null)).toBe(8);
    expect(parseStreamSlots("99")).toBe(8);
  });

  it("lọc trùng, bỏ khoảng trắng và giới hạn danh sách camera từ query", () => {
    expect(parseStreamCameraIds(null, 4)).toEqual([]);
    expect(parseStreamCameraIds("", 4)).toEqual([]);
    expect(parseStreamCameraIds(" cam1 , , cam2 , cam1 , cam3 , cam4 , cam5 ", 4)).toEqual([
      "cam1",
      "cam2",
      "cam3",
      "cam4",
    ]);
  });

  it("lấp ô trống bằng null để hiển thị X khi thiếu camera hoặc chọn ít hơn số ô", () => {
    const cams = [makeCam("a"), makeCam("b"), makeCam("c"), makeCam("d"), makeCam("e"), makeCam("f")];

    const autoEight = resolveStreamSlots(cams, 8, null);
    expect(autoEight.map((item) => item?.public_id ?? null)).toEqual(["a", "b", "c", "d", "e", "f", null, null]);

    const explicitFour = resolveStreamSlots(cams, 4, ["f", "missing", "b"]);
    expect(explicitFour.map((item) => item?.public_id ?? null)).toEqual(["f", "b", null, null]);

    const autoOne = resolveStreamSlots(cams, 1, null);
    expect(autoOne.map((item) => item?.public_id ?? null)).toEqual(["a"]);
  });

  it("tạo đúng URL /stream với hoặc không có danh sách camera", () => {
    expect(buildStreamUrl(8)).toBe("/stream?slots=8");
    expect(buildStreamUrl(1, ["cam-1"])).toBe("/stream?slots=1&cameras=cam-1");
    expect(buildStreamUrl(4, ["c1", "c3"])).toBe("/stream?slots=4&cameras=c1%2Cc3");
  });

  it("chuyển camera Trước/Sau theo vòng tròn và xử lý biên/rỗng", () => {
    const cams = [makeCam("a"), makeCam("b"), makeCam("c")];

    expect(stepStreamCameraId([], null, 1)).toBeNull();
    expect(stepStreamCameraId([makeCam("only")], "only", -1)).toBeNull();

    expect(stepStreamCameraId(cams, "a", 1)).toBe("b");
    expect(stepStreamCameraId(cams, "c", 1)).toBe("a");
    expect(stepStreamCameraId(cams, "a", -1)).toBe("c");
    expect(stepStreamCameraId(cams, "b", -1)).toBe("a");

    expect(stepStreamCameraId(cams, null, 1)).toBe("a");
    expect(stepStreamCameraId(cams, "missing", -1)).toBe("c");
  });
});

