import type { Locale } from "./messages";

const vi = {
  dashboard: "Bảng điều khiển",
  layout: "Bố cục camera",
  all: "Full · Tất cả camera",
  camera: "Camera",
  cameraConfig: "Cấu hình camera",
  streamButton: "Stream",
  cameraGroup: "Nhóm camera",
  refreshFrame: "Làm mới ảnh",
  retry: "Thử lại",
  emptyCameras: "Chưa có camera để giám sát.",
  waiting: "đang chờ suất xử lý. Hệ thống chạy tối đa",
  loading: "Đang tải khung hình…",
  empty: "Camera chưa có khung hình.",
  error: "Không tải được khung hình. Hệ thống sẽ tự thử lại.",
  ready: "",
  stale: "Đang hiển thị ảnh trước đó. Hệ thống sẽ tự thử lại.",
  roiError: "Không tải được vùng giám sát. Hệ thống sẽ tự thử lại.",
  newSession: "Phiên tracking mới",
  frameAlt: "Khung hình mới nhất",
  frameTime: "Khung hình lúc",
  openDetails: "Mở chi tiết",
  viewCamera: "Xem",
  activity: "Hoạt động camera",
  overlay: "Khung theo dõi và vùng giám sát",
  insideRoi: "Trong ROI",
  zone: "Vùng"
};

const en: Record<keyof typeof vi, string> = {
  dashboard: "Dashboard",
  layout: "Camera layout",
  all: "Full · All cameras",
  camera: "Camera",
  cameraConfig: "Camera config",
  streamButton: "Stream",
  cameraGroup: "Camera group",
  refreshFrame: "Refresh frames",
  retry: "Retry",
  emptyCameras: "No cameras are available for monitoring.",
  waiting: "waiting for capacity. The system supports up to",
  loading: "Loading frame…",
  empty: "This camera has no frame yet.",
  error: "Could not load the frame. Retrying automatically.",
  ready: "",
  stale: "Showing the previous frame. Retrying automatically.",
  roiError: "Could not load monitoring zones. Retrying automatically.",
  newSession: "New tracking session",
  frameAlt: "Latest frame",
  frameTime: "Frame captured at",
  openDetails: "Open details for",
  viewCamera: "View",
  activity: "Camera activity",
  overlay: "Tracking boxes and monitoring zones",
  insideRoi: "Inside ROI",
  zone: "Zone"
};

export const liveMessages = { vi, en };

const countUnits = {
  camera: { vi: ["camera", "camera"], en: ["camera", "cameras"] },
  object: { vi: ["đối tượng", "đối tượng"], en: ["object", "objects"] },
  zone: { vi: ["vùng giám sát", "vùng giám sát"], en: ["monitoring zone", "monitoring zones"] },
  group: { vi: ["nhóm", "nhóm"], en: ["group", "groups"] },
  otherGroup: { vi: ["nhóm khác", "nhóm khác"], en: ["other group", "other groups"] },
  occurrence: { vi: ["lần", "lần"], en: ["occurrence", "occurrences"] },
  attempt: { vi: ["lần thử", "lần thử"], en: ["attempt", "attempts"] },
  vertex: { vi: ["đỉnh", "đỉnh"], en: ["vertex", "vertices"] }
};

export function countLabel(count: number | null, unit: keyof typeof countUnits, locale: Locale, groupDigits = false) {
  const value = count === null ? "—" : groupDigits ? count.toLocaleString(locale) : count;
  return `${value} ${countUnits[unit][locale][count === 1 ? 0 : 1]}`;
}
