import type { ConfigOverrides } from "../api/client";

type NumberField = {
  kind: "number"; path: string; label: string; min: number; max?: number; integer?: boolean; positive?: boolean;
};
type BooleanField = { kind: "boolean"; path: string; label: string };
type Field = NumberField | BooleanField;

function numeric(path: string, label: string, options: Partial<Omit<NumberField, "kind" | "path" | "label">> = {}): NumberField {
  return { path, label, kind: "number", min: 0, ...options };
}

function toggle(path: string, label: string): BooleanField {
  return { path, label, kind: "boolean" };
}

const ratio = { max: 1 };
const points = { integer: true, max: 100 };
const frames = { integer: true, min: 1 };
const positive = { positive: true };
const orderedPairs = [
  ["tracker.track_low_threshold", "tracker.track_high_threshold", "Ngưỡng theo dõi thấp không được vượt ngưỡng cao."],
  ["video.reconnect_initial_delay_seconds", "video.reconnect_max_delay_seconds",
    "Độ trễ kết nối ban đầu không được vượt độ trễ tối đa."]
] as const;

export const configSections: Array<{ label: string; fields: Field[] }> = [
  { label: "Thời gian sự kiện", fields: [
    numeric("timing.debounce_seconds", "Chống nhiễu (giây)"),
    numeric("timing.end_grace_seconds", "Chờ trước khi kết thúc (giây)"),
    numeric("timing.cooldown_seconds", "Chờ trước sự kiện tiếp theo (giây)"),
    numeric("timing.update_interval_seconds", "Khoảng cập nhật sự kiện (giây)", positive)
  ] },
  { label: "Luật và điểm rủi ro", fields: [
    numeric("rules.loitering.duration_seconds", "Thời gian hiện diện mặc định (giây)", positive),
    numeric("risk.base_scores.intrusion", "Điểm xâm nhập", points),
    numeric("risk.base_scores.restricted", "Điểm vi phạm vùng cấm", points),
    numeric("risk.base_scores.loitering", "Điểm hiện diện quá lâu", points),
    numeric("risk.duration_bonus.after_seconds", "Thời gian bắt đầu cộng điểm (giây)"),
    numeric("risk.duration_bonus.points", "Điểm cộng theo thời lượng", points)
  ] },
  { label: "Bằng chứng", fields: [
    toggle("media.snapshot_enabled", "Lưu ảnh bằng chứng"),
    toggle("media.clip_enabled", "Lưu video bằng chứng"),
    numeric("media.pre_event_seconds", "Thời lượng trước sự kiện (giây)"),
    numeric("media.post_event_seconds", "Thời lượng sau sự kiện (giây)")
  ] },
  { label: "Phát hiện và theo dõi", fields: [
    numeric("detector.confidence_threshold", "Ngưỡng độ tin cậy", ratio),
    numeric("detector.iou_threshold", "Ngưỡng IoU phát hiện", ratio),
    numeric("tracker.track_high_threshold", "Ngưỡng theo dõi cao", ratio),
    numeric("tracker.track_low_threshold", "Ngưỡng theo dõi thấp", ratio),
    numeric("tracker.new_track_threshold", "Ngưỡng tạo track mới", ratio),
    numeric("tracker.match_threshold", "Ngưỡng ghép track", ratio),
    numeric("tracker.track_buffer_frames", "Bộ đệm track (khung hình)", frames),
    numeric("tracker.class_vote_window", "Cửa sổ bỏ phiếu lớp (khung hình)", frames),
    numeric("tracker.id_recovery_window_frames", "Cửa sổ khôi phục ID (khung hình)", { integer: true }),
    numeric("tracker.id_recovery_iou_threshold", "Ngưỡng IoU khôi phục ID", ratio),
    numeric("tracker.id_recovery_distance_pixels", "Khoảng cách khôi phục ID (pixel)")
  ] },
  { label: "Ghép người và xe máy", fields: [
    toggle("association.person_moto.enabled", "Ghép người và xe máy"),
    numeric("association.person_moto.max_distance_pixels", "Khoảng cách ghép tối đa (pixel)"),
    numeric("association.person_moto.minimum_overlap_ratio", "Tỷ lệ chồng lấp tối thiểu", ratio),
    numeric("association.person_moto.confirmation_frames", "Xác nhận ghép (khung hình)", frames),
    numeric("association.person_moto.release_frames", "Chờ tách (khung hình)", frames)
  ] },
  { label: "Kết nối video", fields: [
    toggle("video.reconnect_enabled", "Tự kết nối lại"),
    numeric("video.reconnect_initial_delay_seconds", "Độ trễ kết nối lại ban đầu (giây)", positive),
    numeric("video.reconnect_max_delay_seconds", "Độ trễ kết nối lại tối đa (giây)", positive),
    numeric("video.reconnect_backoff_multiplier", "Hệ số tăng độ trễ", { min: 1 })
  ] }
];

function asRecord(value: unknown): ConfigOverrides {
  return value && typeof value === "object" && !Array.isArray(value) ? value as ConfigOverrides : {};
}

function readValue(config: ConfigOverrides, path: string): unknown {
  return path.split(".").reduce<unknown>((parent, part) => asRecord(parent)[part], config);
}

export function fieldValue(config: ConfigOverrides, field: Field): string {
  const value = readValue(config, field.path);
  return typeof value === field.kind ? String(value) : "";
}

function updateValue(config: ConfigOverrides, [key, ...rest]: string[], value: number | boolean | undefined) {
  if (rest.length) {
    const child = asRecord(config[key]);
    const next = { ...child };
    updateValue(next, rest, value);
    if (Object.keys(next).length) config[key] = next;
    else delete config[key];
  } else if (value === undefined) {
    delete config[key];
  } else {
    config[key] = value;
  }
}

export function buildOverrides(base: ConfigOverrides, changes: Record<string, string>):
  { config: ConfigOverrides } | { error: string } {
  const config = { ...base };
  for (const { fields } of configSections) {
    for (const field of fields) {
      const raw = changes[field.path];
      if (raw === undefined) continue;
      let value: number | boolean | undefined;
      if (raw !== "") {
        if (field.kind === "boolean") {
          value = raw === "true";
        } else {
          value = Number(raw);
          if (!Number.isFinite(value) || value < field.min || (field.positive && value === 0) ||
              (field.max !== undefined && value > field.max) || (field.integer && !Number.isSafeInteger(value))) {
            return { error: `Giá trị không hợp lệ cho “${field.label}”.` };
          }
        }
      }
      updateValue(config, field.path.split("."), value);
    }
  }
  if (Object.keys(config).length === 0) return { error: "Revision cần ít nhất một mục ghi đè." };
  for (const [lowerPath, upperPath, error] of orderedPairs) {
    const lower = readValue(config, lowerPath);
    const upper = readValue(config, upperPath);
    if (typeof lower === "number" && typeof upper === "number" && lower > upper) return { error };
  }
  return { config };
}
