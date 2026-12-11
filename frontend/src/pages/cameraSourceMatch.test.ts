import { describe, expect, it } from "vitest";

import { matchCameraVideoPath } from "./cameraSourceMatch";

describe("matchCameraVideoPath", () => {
  const serverFiles = [
    "bussiness-test/xam-nhap/1796874882080_cam.mp4",
    "samples/gate.mp4",
  ];

  it("trả rỗng khi chuỗi trống hoặc chỉ chứa khoảng trắng", () => {
    expect(matchCameraVideoPath("   ")).toEqual({ normalized: "", autoMatched: false });
    expect(matchCameraVideoPath('  ""  ')).toEqual({ normalized: "", autoMatched: false });
  });

  it("tự tách tiền tố Windows/quotes/Linux media root và khớp danh sách máy chủ", () => {
    expect(
      matchCameraVideoPath(
        '"D:\\thinh\\backup\\reuse_project\\media\\bussiness-test\\xam-nhap\\1796874882080_cam.mp4"',
        serverFiles,
      ),
    ).toEqual({
      normalized: "bussiness-test/xam-nhap/1796874882080_cam.mp4",
      autoMatched: true,
    });

    expect(
      matchCameraVideoPath(
        "'C:\\custom\\folder\\Bussiness-Test\\Xam-Nhap\\1796874882080_cam.mp4'",
        serverFiles,
      ),
    ).toEqual({
      normalized: "bussiness-test/xam-nhap/1796874882080_cam.mp4",
      autoMatched: true,
    });

    expect(
      matchCameraVideoPath("bussiness-test/xam-nhap/1796874882080_cam.mp4", serverFiles),
    ).toEqual({
      normalized: "bussiness-test/xam-nhap/1796874882080_cam.mp4",
      autoMatched: false,
    });
  });

  it("xử lý các tiền tố media root khi danh sách rỗng hoặc tên mới chưa có trên server", () => {
    expect(
      matchCameraVideoPath("/workspace/media/main-business-20261129/bussiness-test/xam-nhap/new.mp4"),
    ).toEqual({
      normalized: "bussiness-test/xam-nhap/new.mp4",
      autoMatched: true,
    });

    expect(
      matchCameraVideoPath("D:\\proj\\media\\main-business-20261129\\bussiness-test\\tu-tap\\a.mp4"),
    ).toEqual({
      normalized: "bussiness-test/tu-tap/a.mp4",
      autoMatched: true,
    });

    expect(
      matchCameraVideoPath("//fileserver/share/media/samples/new.mp4"),
    ).toEqual({
      normalized: "samples/new.mp4",
      autoMatched: true,
    });

    expect(matchCameraVideoPath("videos\\demo.mp4")).toEqual({
      normalized: "videos/demo.mp4",
      autoMatched: true,
    });
    expect(matchCameraVideoPath("videos/demo.mp4")).toEqual({
      normalized: "videos/demo.mp4",
      autoMatched: false,
    });
  });

  it("giữ nguyên đường dẫn ngoài thư mục media hoặc traversal để validation từ chối", () => {
    expect(matchCameraVideoPath("C:/video.mp4")).toEqual({
      normalized: "C:/video.mp4",
      autoMatched: false,
    });
    expect(matchCameraVideoPath("/video.mp4")).toEqual({
      normalized: "/video.mp4",
      autoMatched: false,
    });
    expect(matchCameraVideoPath("D:\\proj\\media\\..\\secret.mp4")).toEqual({
      normalized: "D:/proj/media/../secret.mp4",
      autoMatched: false,
    });
  });
});

