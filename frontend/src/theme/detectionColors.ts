import type { AlertKind } from "../alerts/individualTypes";

export type TrackHighlightLevel = "normal" | "warning" | "violation";

export const TRACK_HIGHLIGHT_RANK: Record<TrackHighlightLevel, number> = {
  normal: 0,
  warning: 1,
  violation: 2,
};

export const TRACK_HIGHLIGHT_COLORS: Record<TrackHighlightLevel, string> = {
  normal: "#67f5c2",
  warning: "#ffd34f",
  violation: "#c62839",
};

export const BEHAVIOR_BADGE_COLORS = {
  background: "#ffd34f",
  text: "#18202d",
} as const;

export const ALERT_KIND_HIGHLIGHT_LEVEL: Record<AlertKind, TrackHighlightLevel> = {
  intrusion: "violation",
  restricted: "violation",
  loitering: "warning",
  long_presence: "warning",
  person_near_moto: "warning",
  gathering: "warning",
};

export const ROI_RULE_COLORS: Record<string, string> = {
  intrusion: "#2b7bd8",
  restricted: "#b5307a",
  loitering: "#12857f",
  behavior_only: "#ffd34f",
};

export function maxHighlightLevel(
  current: TrackHighlightLevel | undefined,
  candidate: TrackHighlightLevel | undefined,
): TrackHighlightLevel {
  const left = current ?? "normal";
  const right = candidate ?? "normal";
  return TRACK_HIGHLIGHT_RANK[right] > TRACK_HIGHLIGHT_RANK[left] ? right : left;
}
