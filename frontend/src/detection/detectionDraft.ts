import type { ObjectGroup } from "../api/client";
import { detectionMessages } from "../i18n/detectionMessages";
import type { Locale } from "../i18n/messages";
import type {
  CameraDetectionSettings,
  CameraDetectionSettingsPatch,
  CameraRulePatch,
  DetectionRuleKey,
  DetectionRuleMode,
  NearMotoRoiConfig,
  NearMotoScheduleSlot,
  RoiCapableRuleKey,
  RoiRuleView,
  WorkerApplyStatus,
} from "./types";

export interface NearMotoConfigDraft {
  enabled: boolean;
  always_on: boolean;
  confirm_seconds: number | null;
  schedules: NearMotoScheduleSlot[];
}

export interface CameraWideRuleDraft {
  enabled: boolean;
  threshold_seconds: number | null;
}

export interface DraftRulesState {
  intrusion: {
    enabled: boolean;
    mode: DetectionRuleMode;
    selected_roi_ids: string[];
    groups_watched: ObjectGroup[];
  };
  restricted: {
    enabled: boolean;
    mode: DetectionRuleMode;
    selected_roi_ids: string[];
    groups_forbidden: ObjectGroup[];
  };
  loitering: {
    enabled: boolean;
    mode: DetectionRuleMode;
    selected_roi_ids: string[];
    groups_watched: ObjectGroup[];
    dwell_seconds: number;
  };
  person_near_moto: {
    enabled: boolean;
    mode: DetectionRuleMode;
    selected_roi_ids: string[];
    near_moto_enabled: boolean;
    always_on: boolean;
    confirm_seconds: number | null;
    schedules: NearMotoScheduleSlot[];
    roi_configs: Record<string, NearMotoConfigDraft>;
  };
  long_presence: CameraWideRuleDraft;
  gathering: CameraWideRuleDraft;
}

export const ALL_GROUPS: readonly ObjectGroup[] = ["people", "two_wheelers", "four_wheelers"];
export const ROI_RULE_ORDER: readonly RoiCapableRuleKey[] = [
  "intrusion",
  "restricted",
  "loitering",
  "person_near_moto",
];
export const ALL_RULE_ORDER: readonly DetectionRuleKey[] = [
  "intrusion",
  "restricted",
  "loitering",
  "long_presence",
  "person_near_moto",
  "gathering",
];

export const VISIBLE_RULE_ORDER: readonly DetectionRuleKey[] = ALL_RULE_ORDER.filter(
  (rule) => rule !== "gathering",
);

export function isRoiCapableRule(rule: DetectionRuleKey): rule is RoiCapableRuleKey {
  return rule !== "long_presence" && rule !== "gathering";
}

export function isValidThresholdSeconds(value: number | null): value is number {
  return value !== null && Number.isFinite(value) && value > 0 && value <= 86400;
}

export function isValidScheduleSlot(slot: NearMotoScheduleSlot): boolean {
  return slot.days.length > 0 && Boolean(slot.start) && Boolean(slot.end) && slot.start !== slot.end;
}

export function hasInvalidNearMotoConfig(config: NearMotoConfigDraft): boolean {
  if (!isValidThresholdSeconds(config.confirm_seconds)) return true;
  return !config.always_on && config.schedules.some((slot) => !isValidScheduleSlot(slot));
}

export function hasInvalidThresholdInputs(draft: DraftRulesState): boolean {
  if (!isValidThresholdSeconds(draft.long_presence.threshold_seconds)) {
    return true;
  }
  const near = draft.person_near_moto;
  if (near.mode === "full_frame") {
    return !isValidThresholdSeconds(near.confirm_seconds);
  }
  return near.selected_roi_ids.some((roiId) => {
    const cfg = near.roi_configs[roiId];
    return cfg ? !isValidThresholdSeconds(cfg.confirm_seconds) : false;
  });
}

export function hasInvalidScheduleInputs(draft: DraftRulesState): boolean {
  const near = draft.person_near_moto;
  if (near.mode === "full_frame") {
    return !near.always_on && near.schedules.some((slot) => !isValidScheduleSlot(slot));
  }
  return near.selected_roi_ids.some((roiId) => {
    const cfg = near.roi_configs[roiId];
    return cfg ? !cfg.always_on && cfg.schedules.some((slot) => !isValidScheduleSlot(slot)) : false;
  });
}

function cloneSchedules(schedules: NearMotoScheduleSlot[]): NearMotoScheduleSlot[] {
  return schedules.map((slot) => ({
    days: [...slot.days],
    start: slot.start,
    end: slot.end,
  }));
}

export function createDraftRules(settings: CameraDetectionSettings): DraftRulesState {
  const { intrusion, restricted, loitering, person_near_moto, long_presence, gathering } = settings.rules;
  const near = person_near_moto.full_frame_parameters.near_moto;
  return {
    intrusion: {
      enabled: intrusion.enabled,
      mode: intrusion.mode,
      selected_roi_ids: [...intrusion.selected_roi_ids],
      groups_watched: [...(intrusion.full_frame_parameters.groups_watched ?? ["people"])],
    },
    restricted: {
      enabled: restricted.enabled,
      mode: restricted.mode,
      selected_roi_ids: [...restricted.selected_roi_ids],
      groups_forbidden: [...(restricted.full_frame_parameters.groups_forbidden ?? [])],
    },
    loitering: {
      enabled: loitering.enabled,
      mode: loitering.mode,
      selected_roi_ids: [...loitering.selected_roi_ids],
      groups_watched: [...(loitering.full_frame_parameters.groups_watched ?? ["people"])],
      dwell_seconds: loitering.full_frame_parameters.dwell_seconds ?? 30,
    },
    person_near_moto: {
      enabled: person_near_moto.enabled,
      mode: person_near_moto.mode,
      selected_roi_ids: [...person_near_moto.selected_roi_ids],
      near_moto_enabled: Boolean(near?.enabled),
      always_on: Boolean(near?.always_on),
      confirm_seconds: near?.confirm_seconds ?? 5,
      schedules: cloneSchedules(near?.schedules ?? []),
      roi_configs: Object.fromEntries(
        person_near_moto.available_rois
          .filter((roi) => roi.near_moto !== undefined)
          .map((roi) => {
            const nm = roi.near_moto!;
            return [
              roi.public_id,
              {
                enabled: nm.enabled,
                always_on: nm.always_on,
                confirm_seconds: nm.confirm_seconds,
                schedules: cloneSchedules(nm.schedules),
              },
            ];
          }),
      ),
    },
    long_presence: {
      enabled: long_presence.enabled,
      threshold_seconds: long_presence.threshold_seconds,
    },
    gathering: {
      enabled: gathering.enabled,
      threshold_seconds: gathering.threshold_seconds,
    },
  };
}

export function describeWorkerStatus(
  status: WorkerApplyStatus,
  locale: Locale = "vi",
): {
  label: string;
  tone: "ok" | "warn" | "danger" | "neutral";
} {
  const labels = detectionMessages[locale].workerStatus;
  switch (status) {
    case "applied":
      return { label: labels.applied, tone: "ok" };
    case "pending":
    case "stale":
      return { label: labels[status], tone: "warn" };
    case "failed":
      return { label: labels.failed, tone: "danger" };
    default:
      return { label: labels.unknown, tone: "neutral" };
  }
}

export interface RuleStatusSummary {
  label: string;
  tone: "ok" | "warn" | "danger" | "neutral";
  reason: string | null;
  scopeSummary: string;
}

function resolveServerReason(rule: RoiRuleView, locale: Locale): string | null {
  return rule.reason_code ? detectionMessages[locale].reasonCodes[rule.reason_code] : rule.reason;
}

export function evaluateRuleSummary(
  ruleKey: DetectionRuleKey,
  draft: DraftRulesState,
  serverSettings: CameraDetectionSettings,
  locale: Locale = "vi",
): RuleStatusSummary {
  const m = detectionMessages[locale];
  if (!isRoiCapableRule(ruleKey)) {
    const camRule = draft[ruleKey];
    if (!isValidThresholdSeconds(camRule.threshold_seconds)) {
      return {
        label: m.ruleStatusLabels.unconfigured,
        tone: "warn",
        reason: m.thresholdInvalidError,
        scopeSummary: m.scopeCameraWide(null),
      };
    }
    return {
      label: camRule.enabled ? m.ruleStatusLabels.active : m.ruleStatusLabels.disabled,
      tone: camRule.enabled ? "ok" : "neutral",
      reason: null,
      scopeSummary: m.scopeCameraWide(camRule.threshold_seconds),
    };
  }

  const ruleDraft = draft[ruleKey];
  const serverRule = serverSettings.rules[ruleKey];
  const scopeSummary =
    ruleDraft.mode === "full_frame"
      ? ruleKey === "person_near_moto"
        ? m.scopeNearMotoFullFrame(
            draft.person_near_moto.confirm_seconds,
            draft.person_near_moto.always_on,
          )
        : m.scopeFullFrame
      : m.scopeSelectedRois(ruleDraft.selected_roi_ids.length);

  if (!ruleDraft.enabled) {
    return { label: m.ruleStatusLabels.disabled, tone: "neutral", reason: null, scopeSummary };
  }

  if (ruleDraft.mode === "full_frame") {
    if (ruleKey === "intrusion" && draft.intrusion.groups_watched.length === 0) {
      return {
        label: m.ruleStatusLabels.unconfigured,
        tone: "warn",
        reason: m.clientReasons.intrusionFullFrameMissingGroups,
        scopeSummary,
      };
    }
    if (ruleKey === "restricted" && draft.restricted.groups_forbidden.length === 0) {
      return {
        label: m.ruleStatusLabels.unconfigured,
        tone: "warn",
        reason: m.reasonCodes.restricted_full_frame_missing_groups,
        scopeSummary,
      };
    }
    if (
      ruleKey === "loitering" &&
      (draft.loitering.groups_watched.length === 0 ||
        !Number.isFinite(draft.loitering.dwell_seconds) ||
        draft.loitering.dwell_seconds <= 0)
    ) {
      return {
        label: m.ruleStatusLabels.unconfigured,
        tone: "warn",
        reason: m.clientReasons.loiteringFullFrameInvalid,
        scopeSummary,
      };
    }
    if (ruleKey === "person_near_moto") {
      const near = draft.person_near_moto;
      if (
        hasInvalidNearMotoConfig({
          enabled: near.near_moto_enabled,
          always_on: near.always_on,
          confirm_seconds: near.confirm_seconds,
          schedules: near.schedules,
        })
      ) {
        return {
          label: m.ruleStatusLabels.unconfigured,
          tone: "warn",
          reason: m.nearMotoInvalidError,
          scopeSummary,
        };
      }
      if (!near.near_moto_enabled || (!near.always_on && near.schedules.length === 0)) {
        return {
          label: m.ruleStatusLabels.unconfigured,
          tone: "warn",
          reason: m.reasonCodes.near_moto_full_frame_unconfigured,
          scopeSummary,
        };
      }
    }
    if (
      serverRule.mode === "full_frame" &&
      serverRule.status === "outside_schedule" &&
      !(ruleKey === "person_near_moto" && draft.person_near_moto.always_on)
    ) {
      return {
        label: m.ruleStatusLabels.outside_schedule,
        tone: "warn",
        reason: resolveServerReason(serverRule, locale),
        scopeSummary,
      };
    }
    return { label: m.ruleStatusLabels.active, tone: "ok", reason: null, scopeSummary };
  }

  if (ruleDraft.selected_roi_ids.length === 0) {
    return {
      label: m.ruleStatusLabels.unconfigured,
      tone: "warn",
      reason: m.reasonCodes.roi_none_selected,
      scopeSummary,
    };
  }
  const byId = new Map(serverRule.available_rois.map((item) => [item.public_id, item]));
  const picked = ruleDraft.selected_roi_ids.map((id) => byId.get(id));
  if (picked.some((item) => !item || !item.enabled)) {
    return {
      label: m.ruleStatusLabels.unconfigured,
      tone: "warn",
      reason: m.reasonCodes.roi_missing_or_disabled,
      scopeSummary,
    };
  }
  if (ruleKey === "restricted" && picked.some((item) => item!.groups_forbidden.length === 0)) {
    return {
      label: m.ruleStatusLabels.unconfigured,
      tone: "warn",
      reason: m.reasonCodes.restricted_roi_missing_groups,
      scopeSummary,
    };
  }
  let selectedRoiConfigs: NearMotoConfigDraft[] = [];
  if (ruleKey === "person_near_moto") {
    selectedRoiConfigs = picked
      .map((item) => draft.person_near_moto.roi_configs[item!.public_id])
      .filter((cfg): cfg is NearMotoConfigDraft => Boolean(cfg));
    if (selectedRoiConfigs.some((cfg) => hasInvalidNearMotoConfig(cfg))) {
      return {
        label: m.ruleStatusLabels.unconfigured,
        tone: "warn",
        reason: m.nearMotoInvalidError,
        scopeSummary,
      };
    }
    if (selectedRoiConfigs.some((cfg) => !cfg.enabled || (!cfg.always_on && cfg.schedules.length === 0))) {
      return {
        label: m.ruleStatusLabels.unconfigured,
        tone: "warn",
        reason: m.reasonCodes.near_moto_roi_unconfigured,
        scopeSummary,
      };
    }
  }
  const hasAlwaysOnSelected =
    ruleKey === "person_near_moto" &&
    selectedRoiConfigs.length > 0 &&
    selectedRoiConfigs.every((cfg) => cfg.always_on);
  if (
    serverRule.mode === "selected_rois" &&
    JSON.stringify(serverRule.selected_roi_ids) === JSON.stringify(ruleDraft.selected_roi_ids) &&
    !hasAlwaysOnSelected
  ) {
    if (serverRule.status === "unconfigured") {
      return {
        label: m.ruleStatusLabels.unconfigured,
        tone: "warn",
        reason: resolveServerReason(serverRule, locale),
        scopeSummary,
      };
    }
    if (serverRule.status === "outside_schedule") {
      return {
        label: m.ruleStatusLabels.outside_schedule,
        tone: "warn",
        reason: resolveServerReason(serverRule, locale),
        scopeSummary,
      };
    }
  }
  return { label: m.ruleStatusLabels.active, tone: "ok", reason: null, scopeSummary };
}

function buildCameraRulePatch(
  current: CameraWideRuleDraft,
  initial: CameraWideRuleDraft,
): CameraRulePatch | undefined {
  const patch: CameraRulePatch = {};
  if (current.enabled !== initial.enabled) patch.enabled = current.enabled;
  if (current.threshold_seconds !== initial.threshold_seconds) {
    patch.threshold_seconds = current.threshold_seconds as number;
  }
  return Object.keys(patch).length > 0 ? patch : undefined;
}

function buildRoiNearMotoOverrides(
  current: Record<string, NearMotoConfigDraft>,
  initial: Record<string, NearMotoConfigDraft>,
): Record<string, Partial<NearMotoRoiConfig>> | undefined {
  const overrides: Record<string, Partial<NearMotoRoiConfig>> = {};
  for (const [roiId, cfg] of Object.entries(current)) {
    if (JSON.stringify(cfg) !== JSON.stringify(initial[roiId])) {
      overrides[roiId] = {
        enabled: cfg.enabled,
        always_on: cfg.always_on,
        confirm_seconds: cfg.confirm_seconds as number,
        schedules: cfg.schedules,
      };
    }
  }
  return Object.keys(overrides).length > 0 ? overrides : undefined;
}

export function buildDetectionPatch(
  settings: CameraDetectionSettings,
  draft: DraftRulesState,
  initial: DraftRulesState,
): CameraDetectionSettingsPatch {
  const changed = (key: DetectionRuleKey) =>
    JSON.stringify(draft[key]) !== JSON.stringify(initial[key]);

  const longPresencePatch = buildCameraRulePatch(draft.long_presence, initial.long_presence);
  const gatheringPatch = buildCameraRulePatch(draft.gathering, initial.gathering);

  return {
    expected_revision: settings.current_revision,
    expected_context_checksum: settings.context_checksum,
    rules: {
      ...(changed("intrusion")
        ? {
            intrusion: {
              enabled: draft.intrusion.enabled,
              mode: draft.intrusion.mode,
              roi_ids: draft.intrusion.mode === "full_frame" ? [] : draft.intrusion.selected_roi_ids,
              ...(draft.intrusion.mode === "full_frame"
                ? { full_frame_parameters: { groups_watched: draft.intrusion.groups_watched } }
                : {}),
            },
          }
        : {}),
      ...(changed("restricted")
        ? {
            restricted: {
              enabled: draft.restricted.enabled,
              mode: draft.restricted.mode,
              roi_ids:
                draft.restricted.mode === "full_frame" ? [] : draft.restricted.selected_roi_ids,
              ...(draft.restricted.mode === "full_frame"
                ? { full_frame_parameters: { groups_forbidden: draft.restricted.groups_forbidden } }
                : {}),
            },
          }
        : {}),
      ...(changed("loitering")
        ? {
            loitering: {
              enabled: draft.loitering.enabled,
              mode: draft.loitering.mode,
              roi_ids:
                draft.loitering.mode === "full_frame" ? [] : draft.loitering.selected_roi_ids,
              ...(draft.loitering.mode === "full_frame"
                ? {
                    full_frame_parameters: {
                      groups_watched: draft.loitering.groups_watched,
                      dwell_seconds: draft.loitering.dwell_seconds,
                    },
                  }
                : {}),
            },
          }
        : {}),
      ...(changed("person_near_moto")
        ? (() => {
            const roiNearMotoOverrides = buildRoiNearMotoOverrides(
              draft.person_near_moto.roi_configs,
              initial.person_near_moto.roi_configs,
            );
            return {
              person_near_moto: {
                enabled: draft.person_near_moto.enabled,
                mode: draft.person_near_moto.mode,
                roi_ids:
                  draft.person_near_moto.mode === "full_frame"
                    ? []
                    : draft.person_near_moto.selected_roi_ids,
                ...(draft.person_near_moto.mode === "full_frame"
                  ? {
                      full_frame_parameters: {
                        near_moto: {
                          enabled: draft.person_near_moto.near_moto_enabled,
                          always_on: draft.person_near_moto.always_on,
                          confirm_seconds: draft.person_near_moto.confirm_seconds as number,
                          schedules: draft.person_near_moto.schedules,
                        },
                      },
                    }
                  : {}),
                ...(roiNearMotoOverrides ? { roi_near_moto_overrides: roiNearMotoOverrides } : {}),
              },
            };
          })()
        : {}),
      ...(longPresencePatch ? { long_presence: longPresencePatch } : {}),
      ...(gatheringPatch ? { gathering: gatheringPatch } : {}),
    },
  };
}
