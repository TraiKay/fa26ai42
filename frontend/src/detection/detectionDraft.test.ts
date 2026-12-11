import { describe, expect, it } from "vitest";
import type { ManagedRoi } from "../api/client";
import {
  buildDetectionPatch,
  createDraftRules,
  describeWorkerStatus,
  evaluateRuleSummary,
  hasInvalidScheduleInputs,
  hasInvalidThresholdInputs,
  isRoiCapableRule,
  isValidScheduleSlot,
  isValidThresholdSeconds,
} from "./detectionDraft";
import type { CameraDetectionSettings } from "./types";

const makeRoi = (
  id: string,
  ruleType: ManagedRoi["rule_type"],
  enabled = true,
  forbidden: ManagedRoi["groups_forbidden"] = [],
): ManagedRoi => ({
  public_id: id,
  name: `Vùng ${id}`,
  rule_type: ruleType,
  enabled,
  coordinate_space: { width: 1, height: 1, mode: "normalized" },
  polygon: [
    [0, 0],
    [1, 0],
    [1, 1],
  ],
  groups_watched: ["people"],
  groups_forbidden: forbidden,
  rule_parameters: {},
});

export function sampleDetectionSettings(
  overrides: Partial<CameraDetectionSettings> = {},
): CameraDetectionSettings {
  return {
    camera_id: "cam-1",
    camera_name: "Cổng chính",
    current_revision: 3,
    config_version: "3.1.0",
    context_checksum: "b".repeat(64),
    worker_status: {
      status: "applied",
      applied_policy_checksum: "c".repeat(64),
      desired_policy_checksum: "c".repeat(64),
      camera_session_id: "sess-1",
      frame_sequence: 10,
      reported_at: "2026-11-30T00:00:00Z",
      error_code: null,
    },
    rules: {
      intrusion: {
        enabled: true,
        mode: "selected_rois",
        selected_roi_ids: ["r1"],
        full_frame_roi_id: null,
        available_rois: [makeRoi("r1", "intrusion")],
        full_frame_parameters: { groups_watched: ["people"] },
        ready: true,
        status: "active",
        reason: null,
      },
      restricted: {
        enabled: true,
        mode: "selected_rois",
        selected_roi_ids: ["r2"],
        full_frame_roi_id: null,
        available_rois: [makeRoi("r2", "restricted", true, ["four_wheelers"])],
        full_frame_parameters: {},
        ready: true,
        status: "active",
        reason: null,
      },
      loitering: {
        enabled: true,
        mode: "selected_rois",
        selected_roi_ids: ["r3"],
        full_frame_roi_id: null,
        available_rois: [makeRoi("r3", "loitering")],
        full_frame_parameters: {},
        ready: true,
        status: "active",
        reason: null,
      },
      person_near_moto: {
        enabled: true,
        mode: "selected_rois",
        selected_roi_ids: ["r1"],
        full_frame_roi_id: null,
        available_rois: [makeRoi("r1", "intrusion")],
        full_frame_parameters: {},
        ready: true,
        status: "outside_schedule",
        reason: "Ngoài khung giờ",
      },
      long_presence: {
        enabled: true,
        threshold_seconds: 60,
        ready: true,
        status: "active",
        reason: null,
      },
      gathering: {
        enabled: false,
        threshold_seconds: 90,
        ready: true,
        status: "disabled",
        reason: null,
      },
    },
    ...overrides,
  };
}

describe("detectionDraft", () => {
  it("describes all worker status variants", () => {
    expect(describeWorkerStatus("applied").tone).toBe("ok");
    expect(describeWorkerStatus("pending").tone).toBe("warn");
    expect(describeWorkerStatus("stale").tone).toBe("warn");
    expect(describeWorkerStatus("failed").tone).toBe("danger");
    expect(describeWorkerStatus("unknown").tone).toBe("neutral");
  });

  it("evaluates camera-wide, full-frame and selected-roi rules accurately", () => {
    const base = sampleDetectionSettings();
    const draft = createDraftRules(base);
    expect(isRoiCapableRule("intrusion")).toBe(true);
    expect(isRoiCapableRule("long_presence")).toBe(false);

    expect(evaluateRuleSummary("long_presence", draft, base).label).toBe("Đang bật");
    expect(evaluateRuleSummary("gathering", draft, base).label).toBe("Đang tắt");
    expect(evaluateRuleSummary("person_near_moto", draft, base).label).toBe("Ngoài khung giờ");

    // Server unconfigured state when unchanged selected_rois
    const unconfBase = sampleDetectionSettings({
      rules: {
        ...base.rules,
        person_near_moto: {
          ...base.rules.person_near_moto,
          status: "unconfigured",
          reason: "ROI thiếu lịch",
        },
      },
    });
    expect(evaluateRuleSummary("person_near_moto", createDraftRules(unconfBase), unconfBase).label).toBe(
      "Chưa cấu hình",
    );

    // Disabled rule
    draft.intrusion.enabled = false;
    expect(evaluateRuleSummary("intrusion", draft, base).label).toBe("Đang tắt");

    // Selected ROIs validation edges
    draft.intrusion.enabled = true;
    draft.intrusion.selected_roi_ids = [];
    expect(evaluateRuleSummary("intrusion", draft, base).label).toBe("Chưa cấu hình");

    const disabledBase = sampleDetectionSettings({
      rules: {
        ...base.rules,
        intrusion: {
          ...base.rules.intrusion,
          available_rois: [makeRoi("r1", "intrusion", false)],
        },
        restricted: {
          ...base.rules.restricted,
          available_rois: [makeRoi("r2", "restricted", true, [])],
        },
      },
    });
    const d2 = createDraftRules(disabledBase);
    expect(evaluateRuleSummary("intrusion", d2, disabledBase).label).toBe("Chưa cấu hình");
    expect(evaluateRuleSummary("restricted", d2, disabledBase).label).toBe("Chưa cấu hình");

    // Full-frame checks
    draft.intrusion.mode = "full_frame";
    draft.intrusion.groups_watched = [];
    expect(evaluateRuleSummary("intrusion", draft, base).label).toBe("Chưa cấu hình");
    draft.intrusion.groups_watched = ["people"];
    expect(evaluateRuleSummary("intrusion", draft, base).label).toBe("Đang bật");

    draft.restricted.mode = "full_frame";
    draft.restricted.groups_forbidden = [];
    expect(evaluateRuleSummary("restricted", draft, base).label).toBe("Chưa cấu hình");

    draft.loitering.mode = "full_frame";
    draft.loitering.dwell_seconds = 0;
    expect(evaluateRuleSummary("loitering", draft, base).label).toBe("Chưa cấu hình");

    draft.person_near_moto.mode = "full_frame";
    draft.person_near_moto.near_moto_enabled = false;
    expect(evaluateRuleSummary("person_near_moto", draft, base).label).toBe("Chưa cấu hình");

    const ffOutside = sampleDetectionSettings({
      rules: {
        ...base.rules,
        person_near_moto: {
          ...base.rules.person_near_moto,
          mode: "full_frame",
          status: "outside_schedule",
          reason: "Ngoài giờ",
          full_frame_parameters: {
            near_moto: {
              enabled: true,
              always_on: false,
              schedules: [{ days: [1], start: "08:00", end: "17:00" }],
              distance_ratio: 0.4,
              confirm_seconds: 2,
              parked_seconds: 3,
              max_motion_ratio: 0.02,
            },
          },
        },
      },
    });
    expect(
      evaluateRuleSummary("person_near_moto", createDraftRules(ffOutside), ffOutside).label,
    ).toBe("Ngoài khung giờ");

    // Empty intrusion full_frame_parameters falls back to ["people"]; modified selected_roi_ids re-evaluates to active
    const fallbackBase = sampleDetectionSettings({
      rules: {
        ...base.rules,
        intrusion: { ...base.rules.intrusion, full_frame_parameters: {} },
        person_near_moto: {
          ...base.rules.person_near_moto,
          mode: "selected_rois",
          selected_roi_ids: ["r1"],
          available_rois: [makeRoi("r1", "intrusion"), makeRoi("r4", "intrusion")],
          status: "active",
        },
      },
    });
    const d3 = createDraftRules(fallbackBase);
    expect(d3.intrusion.groups_watched).toEqual(["people"]);
    expect(evaluateRuleSummary("person_near_moto", d3, fallbackBase).label).toBe("Đang bật");
    d3.person_near_moto.selected_roi_ids = ["r4"];
    expect(evaluateRuleSummary("person_near_moto", d3, fallbackBase).label).toBe("Đang bật");
  });

  it("serializes only changed rules across full_frame and selected_rois modes", () => {
    const base = sampleDetectionSettings();
    const initial = createDraftRules(base);
    const draft = createDraftRules(base);
    draft.intrusion.mode = "full_frame";
    draft.restricted.mode = "full_frame";
    draft.restricted.groups_forbidden = ["four_wheelers"];
    draft.loitering.mode = "full_frame";
    draft.loitering.dwell_seconds = 45;
    draft.person_near_moto.mode = "full_frame";
    draft.person_near_moto.near_moto_enabled = true;
    draft.person_near_moto.schedules = [{ days: [1, 2], start: "08:00", end: "18:00" }];
    draft.long_presence.enabled = false;
    draft.gathering.enabled = true;

    const patchFull = buildDetectionPatch(base, draft, initial);
    expect(patchFull.expected_revision).toBe(3);
    expect(patchFull.rules.intrusion?.roi_ids).toEqual([]);
    expect(patchFull.rules.restricted?.full_frame_parameters?.groups_forbidden).toEqual(["four_wheelers"]);
    expect(patchFull.rules.loitering?.full_frame_parameters?.dwell_seconds).toBe(45);
    expect(patchFull.rules.person_near_moto?.full_frame_parameters?.near_moto?.schedules).toHaveLength(1);
    expect(patchFull.rules.long_presence).toEqual({ enabled: false });
    expect(patchFull.rules.gathering).toEqual({ enabled: true });

    const selDraft = createDraftRules(base);
    selDraft.intrusion.enabled = false;
    selDraft.restricted.enabled = false;
    selDraft.loitering.enabled = false;
    selDraft.person_near_moto.enabled = false;
    const patchSelected = buildDetectionPatch(base, selDraft, initial);
    expect(patchSelected.rules.intrusion?.roi_ids).toEqual(["r1"]);
    expect(patchSelected.rules.intrusion?.full_frame_parameters).toBeUndefined();
    expect(patchSelected.rules.long_presence).toBeUndefined();
    expect(patchSelected.rules.gathering).toBeUndefined();

    const unchanged = buildDetectionPatch(base, createDraftRules(base), initial);
    expect(unchanged.rules).toEqual({});

    // Threshold-only & combined differential PATCH on long_presence / gathering
    const threshDraft = createDraftRules(base);
    threshDraft.long_presence.threshold_seconds = 45.5;
    threshDraft.gathering.enabled = true;
    threshDraft.gathering.threshold_seconds = 120.25;
    const threshPatch = buildDetectionPatch(base, threshDraft, initial);
    expect(threshPatch.rules.long_presence).toEqual({ threshold_seconds: 45.5 });
    expect(threshPatch.rules.gathering).toEqual({ enabled: true, threshold_seconds: 120.25 });
  });

  it("validates thresholds, translates worker/rule statuses and reason_code in EN and VI", () => {
    expect(isValidThresholdSeconds(0.1)).toBe(true);
    expect(isValidThresholdSeconds(86400)).toBe(true);
    expect(isValidThresholdSeconds(null)).toBe(false);
    expect(isValidThresholdSeconds(Number.NaN)).toBe(false);
    expect(isValidThresholdSeconds(0)).toBe(false);
    expect(isValidThresholdSeconds(86400.1)).toBe(false);

    expect(describeWorkerStatus("applied", "en").label).toBe("AI applied");
    expect(describeWorkerStatus("pending", "en").label).toBe("Pending AI apply");
    expect(describeWorkerStatus("stale", "en").label).toContain("stale");
    expect(describeWorkerStatus("failed", "en").label).toBe("AI rejected config");
    expect(describeWorkerStatus("unknown", "en").label).toBe("AI status: unknown");

    const base = sampleDetectionSettings();
    const draft = createDraftRules(base);
    expect(evaluateRuleSummary("intrusion", draft, base, "en").scopeSummary).toBe("1 ROI selected");
    draft.intrusion.selected_roi_ids = ["r1", "r2"];
    expect(evaluateRuleSummary("intrusion", draft, base, "en").scopeSummary).toBe("2 ROIs selected");

    draft.long_presence.threshold_seconds = 0;
    const invalidLpVi = evaluateRuleSummary("long_presence", draft, base, "vi");
    const invalidLpEn = evaluateRuleSummary("long_presence", draft, base, "en");
    expect(invalidLpVi.label).toBe("Chưa cấu hình");
    expect(invalidLpVi.scopeSummary).toBe("Toàn camera");
    expect(invalidLpEn.label).toBe("Unconfigured");
    expect(invalidLpEn.scopeSummary).toBe("Camera-wide");

    const codedBase = sampleDetectionSettings({
      rules: {
        ...base.rules,
        person_near_moto: {
          ...base.rules.person_near_moto,
          status: "outside_schedule",
          reason: "Đang ngoài khung giờ hoạt động",
          reason_code: "outside_schedule",
        },
        restricted: {
          ...base.rules.restricted,
          status: "unconfigured",
          reason: "ROI thiếu nhóm cấm",
          reason_code: "restricted_roi_missing_groups",
          available_rois: [makeRoi("r2", "restricted", true, ["four_wheelers"])],
        },
      },
    });
    const codedDraft = createDraftRules(codedBase);
    expect(evaluateRuleSummary("person_near_moto", codedDraft, codedBase, "en").reason).toBe(
      "Currently outside active schedule windows.",
    );
    expect(evaluateRuleSummary("restricted", codedDraft, codedBase, "en").reason).toBe(
      "A selected restricted ROI has no forbidden groups.",
    );
  });

  it("handles person_near_moto always_on, confirm_seconds, invalid schedules, and roi_near_moto_overrides", () => {
    const base = sampleDetectionSettings();
    const nmBase = sampleDetectionSettings({
      rules: {
        ...base.rules,
        person_near_moto: {
          ...base.rules.person_near_moto,
          mode: "selected_rois",
          selected_roi_ids: ["r1"],
          status: "outside_schedule",
          available_rois: [
            {
              ...makeRoi("r1", "intrusion"),
              near_moto: {
                enabled: true,
                always_on: false,
                confirm_seconds: 5,
                schedules: [{ days: [1], start: "08:00", end: "17:00" }],
              },
            },
            {
              ...makeRoi("r2", "intrusion"),
              near_moto: {
                enabled: false,
                always_on: false,
                confirm_seconds: 5,
                schedules: [],
              },
            },
          ],
          full_frame_parameters: {
            near_moto: {
              enabled: true,
              always_on: false,
              confirm_seconds: 5,
              schedules: [{ days: [1], start: "08:00", end: "17:00" }],
              distance_ratio: 0.04,
              parked_seconds: 3,
              max_motion_ratio: 0.015,
            },
          },
        },
      },
    });

    const draft = createDraftRules(nmBase);
    expect(draft.person_near_moto.confirm_seconds).toBe(5);
    expect(draft.person_near_moto.always_on).toBe(false);
    expect(hasInvalidThresholdInputs(draft)).toBe(false);
    expect(hasInvalidScheduleInputs(draft)).toBe(false);

    // Invalid schedule slot & invalid confirm_seconds in selected_rois
    expect(isValidScheduleSlot({ days: [], start: "08:00", end: "17:00" })).toBe(false);
    expect(isValidScheduleSlot({ days: [1], start: "08:00", end: "08:00" })).toBe(false);
    draft.person_near_moto.roi_configs.r1.schedules = [{ days: [1], start: "09:00", end: "09:00" }];
    expect(hasInvalidScheduleInputs(draft)).toBe(true);
    expect(evaluateRuleSummary("person_near_moto", draft, nmBase).label).toBe("Chưa cấu hình");

    draft.person_near_moto.roi_configs.r1.confirm_seconds = 0;
    expect(hasInvalidThresholdInputs(draft)).toBe(true);
    expect(evaluateRuleSummary("person_near_moto", draft, nmBase).label).toBe("Chưa cấu hình");

    // Selected unconfigured ROI r2 (enabled=false, and also enabled=true with always_on=false & empty schedules)
    draft.person_near_moto.selected_roi_ids = ["r2"];
    expect(evaluateRuleSummary("person_near_moto", draft, nmBase).label).toBe("Chưa cấu hình");
    draft.person_near_moto.roi_configs.r2.enabled = true;
    expect(evaluateRuleSummary("person_near_moto", draft, nmBase).label).toBe("Chưa cấu hình");
    draft.person_near_moto.selected_roi_ids = ["r1"];
    draft.person_near_moto.roi_configs.r1.confirm_seconds = 7.5;
    draft.person_near_moto.roi_configs.r1.schedules = [{ days: [1], start: "08:00", end: "17:00" }];
    draft.person_near_moto.roi_configs.r1.always_on = true;
    expect(evaluateRuleSummary("person_near_moto", draft, nmBase).label).toBe("Đang bật");

    // Leave r2 unchanged so diff skips unchanged ROI while emitting r1 override
    draft.person_near_moto.roi_configs.r2.enabled = false;
    const roiPatch = buildDetectionPatch(nmBase, draft, createDraftRules(nmBase));
    expect(roiPatch.rules.person_near_moto?.roi_near_moto_overrides).toEqual({
      r1: {
        enabled: true,
        always_on: true,
        confirm_seconds: 7.5,
        schedules: [{ days: [1], start: "08:00", end: "17:00" }],
      },
    });

    // Full-frame invalid confirm_seconds, invalid schedule, and always_on scopeSummary VI/EN
    draft.person_near_moto.mode = "full_frame";
    draft.person_near_moto.confirm_seconds = null;
    draft.person_near_moto.always_on = false;
    expect(evaluateRuleSummary("person_near_moto", draft, nmBase, "vi").scopeSummary).toBe("Toàn khung hình");
    expect(evaluateRuleSummary("person_near_moto", draft, nmBase, "en").scopeSummary).toBe("Full frame");
    draft.person_near_moto.always_on = true;
    expect(hasInvalidThresholdInputs(draft)).toBe(true);
    const ffNullVi = evaluateRuleSummary("person_near_moto", draft, nmBase, "vi");
    const ffNullEn = evaluateRuleSummary("person_near_moto", draft, nmBase, "en");
    expect(ffNullVi.label).toBe("Chưa cấu hình");
    expect(ffNullVi.scopeSummary).toBe("Toàn khung hình · 24/7");
    expect(ffNullEn.scopeSummary).toBe("Full frame · 24/7");

    draft.person_near_moto.confirm_seconds = 8;
    draft.person_near_moto.always_on = true;
    draft.person_near_moto.schedules = [];
    const ffAlwaysVi = evaluateRuleSummary("person_near_moto", draft, nmBase, "vi");
    const ffAlwaysEn = evaluateRuleSummary("person_near_moto", draft, nmBase, "en");
    expect(ffAlwaysVi.scopeSummary).toBe("Toàn khung hình · 8s · 24/7");
    expect(ffAlwaysEn.scopeSummary).toBe("Full frame · 8s · 24/7");
    expect(hasInvalidScheduleInputs(draft)).toBe(false);
    draft.person_near_moto.always_on = false;
    expect(evaluateRuleSummary("person_near_moto", draft, nmBase, "en").label).toBe("Unconfigured");
    draft.person_near_moto.schedules = [{ days: [], start: "08:00", end: "17:00" }];
    expect(hasInvalidScheduleInputs(draft)).toBe(true);

    const ffOutside = sampleDetectionSettings({
      rules: {
        ...base.rules,
        person_near_moto: {
          ...base.rules.person_near_moto,
          mode: "full_frame",
          status: "outside_schedule",
          full_frame_parameters: {
            near_moto: {
              enabled: true,
              always_on: false,
              confirm_seconds: 5,
              schedules: [{ days: [1], start: "08:00", end: "17:00" }],
              distance_ratio: 0.04,
              parked_seconds: 3,
              max_motion_ratio: 0.015,
            },
          },
        },
      },
    });
    const ffDraft = createDraftRules(ffOutside);
    ffDraft.person_near_moto.always_on = true;
    expect(evaluateRuleSummary("person_near_moto", ffDraft, ffOutside).label).toBe("Đang bật");
  });
});

