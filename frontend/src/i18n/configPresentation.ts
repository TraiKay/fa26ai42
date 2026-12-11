import type { Locale } from "./messages";
import { settingsMessages } from "./settingsMessages";
import { configSections } from "../pages/configFields";

type Section = (typeof configSections)[number];
type Field = Section["fields"][number];

const fieldLabels: Record<string, string> = {
  "timing.debounce_seconds": "Debounce (seconds)",
  "timing.end_grace_seconds": "End grace period (seconds)",
  "timing.cooldown_seconds": "Cooldown before the next event (seconds)",
  "timing.update_interval_seconds": "Event update interval (seconds)",
  "rules.loitering.duration_seconds": "Default dwell time (seconds)",
  "risk.base_scores.intrusion": "Intrusion score",
  "risk.base_scores.restricted": "Restricted-area violation score",
  "risk.base_scores.loitering": "Loitering score",
  "risk.duration_bonus.after_seconds": "Duration before bonus applies (seconds)",
  "risk.duration_bonus.points": "Duration bonus points",
  "media.snapshot_enabled": "Save evidence images",
  "media.clip_enabled": "Save evidence clips",
  "media.pre_event_seconds": "Pre-event duration (seconds)",
  "media.post_event_seconds": "Post-event duration (seconds)",
  "detector.confidence_threshold": "Confidence threshold",
  "detector.iou_threshold": "Detection IoU threshold",
  "tracker.track_high_threshold": "High tracking threshold",
  "tracker.track_low_threshold": "Low tracking threshold",
  "tracker.new_track_threshold": "New track threshold",
  "tracker.match_threshold": "Track matching threshold",
  "tracker.track_buffer_frames": "Track buffer (frames)",
  "tracker.class_vote_window": "Class voting window (frames)",
  "tracker.id_recovery_window_frames": "ID recovery window (frames)",
  "tracker.id_recovery_iou_threshold": "ID recovery IoU threshold",
  "tracker.id_recovery_distance_pixels": "ID recovery distance (pixels)",
  "association.person_moto.enabled": "Associate people with motorcycles",
  "association.person_moto.max_distance_pixels": "Maximum association distance (pixels)",
  "association.person_moto.minimum_overlap_ratio": "Minimum overlap ratio",
  "association.person_moto.confirmation_frames": "Association confirmation (frames)",
  "association.person_moto.release_frames": "Association release (frames)",
  "video.reconnect_enabled": "Reconnect automatically",
  "video.reconnect_initial_delay_seconds": "Initial reconnect delay (seconds)",
  "video.reconnect_max_delay_seconds": "Maximum reconnect delay (seconds)",
  "video.reconnect_backoff_multiplier": "Reconnect backoff multiplier"
};

const sectionLabels: Record<string, string> = {
  "Thời gian sự kiện": "Event timing",
  "Luật và điểm rủi ro": settingsMessages.en.config.rulesSection,
  "Bằng chứng": "Evidence",
  "Phát hiện và theo dõi": "Detection and tracking",
  "Ghép người và xe máy": "Person–motorcycle association",
  "Kết nối video": "Video connection"
};

export function configFieldLabel(field: Field, locale: Locale) {
  return locale === "vi" ? field.label : (fieldLabels[field.path] ?? field.label);
}

export function configSectionLabel(section: string, locale: Locale) {
  if (locale === "en") return sectionLabels[section] ?? section;
  return section === "Luật và điểm rủi ro" ? settingsMessages.vi.config.rulesSection : section;
}

// The existing override builder and its messages are used by the versioned configuration contract.
const validationLabels = new Map<string, string>([
  ["Revision cần ít nhất một mục ghi đè.", "The revision must contain at least one override."],
  ["Ngưỡng theo dõi thấp không được vượt ngưỡng cao.", "The low tracking threshold must be at most the high threshold."],
  ["Độ trễ kết nối ban đầu không được vượt độ trễ tối đa.", "The initial reconnect delay must be at most the maximum delay."],
  ...configSections.flatMap(({ fields }) => fields.map(field => [
    `Giá trị không hợp lệ cho “${field.label}”.`, `Invalid value for “${configFieldLabel(field, "en")}”.`
  ] as const))
]);

export function configValidationText(message: string, locale: Locale) {
  return locale === "vi" ? message : (validationLabels.get(message) ?? settingsMessages.en.config.invalidConfig);
}
