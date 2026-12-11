import { useState } from "react";
import type { ObjectGroup } from "../api/client";
import { useLocale } from "../i18n/LocaleContext";
import { detectionMessages } from "../i18n/detectionMessages";
import {
  ALL_GROUPS,
  isValidScheduleSlot,
  isValidThresholdSeconds,
  type DraftRulesState,
  type NearMotoConfigDraft,
} from "./detectionDraft";
import type { DetectionLocaleMessages } from "../i18n/detectionMessages";
import type { CameraDetectionSettings, RoiCapableRuleKey } from "./types";

interface Props {
  ruleKey: RoiCapableRuleKey;
  cameraId: string;
  readOnly: boolean;
  settings: CameraDetectionSettings;
  draft: DraftRulesState;
  onChangeDraft: (updater: (prev: DraftRulesState) => DraftRulesState) => void;
  onBack: () => void;
  onNavigateToRois: (targetUrl: string) => void;
}

function toggleItem<T>(list: T[], item: T): T[] {
  return list.includes(item) ? list.filter((x) => x !== item) : [...list, item];
}

function readRoiNearMotoConfig(
  nearDraft: DraftRulesState["person_near_moto"],
  roiId: string,
): NearMotoConfigDraft {
  return (
    nearDraft.roi_configs[roiId] ?? {
      enabled: false,
      always_on: false,
      confirm_seconds: nearDraft.confirm_seconds,
      schedules: [],
    }
  );
}

interface NearMotoControlsProps {
  title?: string;
  value: NearMotoConfigDraft;
  ruleEnabled: boolean;
  enableLabel: string;
  warningText: string;
  scopeLabel: string;
  disabled: boolean;
  m: DetectionLocaleMessages;
  onChange: (updater: (prev: NearMotoConfigDraft) => NearMotoConfigDraft) => void;
}

function NearMotoControls({
  title,
  value,
  ruleEnabled,
  enableLabel,
  warningText,
  scopeLabel,
  disabled,
  m,
  onChange,
}: NearMotoControlsProps) {
  const s = m.scope;
  const confirmValid = isValidThresholdSeconds(value.confirm_seconds);

  return (
    <div className="det-near-moto-box">
      {title && <strong>{title}</strong>}
      {ruleEnabled && (!value.enabled || (!value.always_on && value.schedules.length === 0)) && (
        <div className="det-banner" data-tone="warn" role="status">
          {warningText}
        </div>
      )}
      <div className="det-field-row">
        <label>
          <input
            type="checkbox"
            checked={value.enabled}
            disabled={disabled}
            onChange={(e) => onChange((prev) => ({ ...prev, enabled: e.target.checked }))}
          />{" "}
          {enableLabel}
        </label>
        <label>
          <input
            type="checkbox"
            checked={value.always_on}
            disabled={disabled}
            onChange={(e) => onChange((prev) => ({ ...prev, always_on: e.target.checked }))}
          />{" "}
          {s.nearMotoAlwaysOn}
        </label>
      </div>
      <label className="det-threshold-field">
        <span>{s.nearMotoConfirmLabel}</span>
        <input
          type="number"
          className="det-threshold-input"
          min={0.1}
          max={86400}
          step="any"
          aria-label={s.nearMotoConfirmAria(scopeLabel)}
          aria-invalid={!confirmValid}
          disabled={disabled}
          value={value.confirm_seconds ?? ""}
          onChange={(e) => {
            const raw = e.target.value;
            const nextVal = raw === "" ? null : Number(raw);
            onChange((prev) => ({ ...prev, confirm_seconds: nextVal }));
          }}
        />
      </label>
      {!confirmValid && (
        <p className="det-rule-reason" data-tone="danger" role="alert">
          {m.thresholdInvalidError}
        </p>
      )}

      {value.always_on ? (
        <div className="det-banner" role="status">
          {s.nearMotoAlwaysOnNote}
        </div>
      ) : (
        <>
          <div className="det-schedule-list">
            {value.schedules.map((slot, index) => {
              const slotValid = isValidScheduleSlot(slot);
              return (
                <div key={index} className="det-schedule-slot">
                  <div className="det-day-pills">
                    {m.dayOptions.map(({ day, label }) => (
                      <label key={day} className="det-day-pill">
                        <input
                          type="checkbox"
                          checked={slot.days.includes(day)}
                          disabled={disabled}
                          onChange={() =>
                            onChange((prev) => ({
                              ...prev,
                              schedules: prev.schedules.map((slotItem, idx) =>
                                idx === index
                                  ? {
                                      ...slotItem,
                                      days: toggleItem(slotItem.days, day).sort((a, b) => a - b),
                                    }
                                  : slotItem,
                              ),
                            }))
                          }
                        />
                        {label}
                      </label>
                    ))}
                  </div>
                  <div className="det-field-row">
                    <label>
                      {s.scheduleFrom}{" "}
                      <input
                        type="time"
                        aria-label={s.scheduleStartAria(index + 1)}
                        disabled={disabled}
                        value={slot.start}
                        onChange={(e) =>
                          onChange((prev) => ({
                            ...prev,
                            schedules: prev.schedules.map((slotItem, idx) =>
                              idx === index ? { ...slotItem, start: e.target.value } : slotItem,
                            ),
                          }))
                        }
                      />
                    </label>
                    <label>
                      {s.scheduleTo}{" "}
                      <input
                        type="time"
                        aria-label={s.scheduleEndAria(index + 1)}
                        disabled={disabled}
                        value={slot.end}
                        onChange={(e) =>
                          onChange((prev) => ({
                            ...prev,
                            schedules: prev.schedules.map((slotItem, idx) =>
                              idx === index ? { ...slotItem, end: e.target.value } : slotItem,
                            ),
                          }))
                        }
                      />
                    </label>
                    {!disabled && (
                      <button
                        type="button"
                        className="secondary-button"
                        onClick={() =>
                          onChange((prev) => ({
                            ...prev,
                            schedules: prev.schedules.filter((_, idx) => idx !== index),
                          }))
                        }
                      >
                        {s.removeSchedule}
                      </button>
                    )}
                  </div>
                  {!slotValid && (
                    <p className="det-rule-reason" data-tone="danger" role="alert">
                      {s.invalidScheduleSlot}
                    </p>
                  )}
                </div>
              );
            })}
          </div>
          {!disabled && (
            <div>
              <button
                type="button"
                className="secondary-button"
                onClick={() =>
                  onChange((prev) => ({
                    ...prev,
                    schedules: [
                      ...prev.schedules,
                      { days: [1, 2, 3, 4, 5], start: "08:00", end: "17:30" },
                    ],
                  }))
                }
              >
                {s.addSchedule}
              </button>
            </div>
          )}
        </>
      )}
    </div>
  );
}

export function RuleScopeSubView({
  ruleKey,
  cameraId,
  readOnly,
  settings,
  draft,
  onChangeDraft,
  onBack,
  onNavigateToRois,
}: Props) {
  const { locale } = useLocale();
  const m = detectionMessages[locale];
  const s = m.scope;
  const [search, setSearch] = useState("");
  const ruleDraft = draft[ruleKey];
  const ruleLabel = m.ruleLabels[ruleKey];
  const availableRois = settings.rules[ruleKey].available_rois;
  const filteredRois = availableRois.filter((roi) =>
    roi.name.toLowerCase().includes(search.trim().toLowerCase()),
  );

  const returnTo = encodeURIComponent(`/live?camera=${cameraId}`);
  const roiTargetRule = ruleKey === "person_near_moto" ? "intrusion" : ruleKey;
  const drawRoiUrl = `/admin/rois?camera=${encodeURIComponent(cameraId)}&rule=${roiTargetRule}&returnTo=${returnTo}`;

  function setMode(mode: "full_frame" | "selected_rois") {
    onChangeDraft((prev) => ({
      ...prev,
      [ruleKey]: { ...prev[ruleKey], mode },
    }));
  }

  function updateGroups(field: "groups_watched" | "groups_forbidden", group: ObjectGroup) {
    onChangeDraft((prev) => {
      if (field === "groups_forbidden") {
        return {
          ...prev,
          restricted: {
            ...prev.restricted,
            groups_forbidden: toggleItem(prev.restricted.groups_forbidden, group),
          },
        };
      }
      if (ruleKey === "intrusion") {
        return {
          ...prev,
          intrusion: {
            ...prev.intrusion,
            groups_watched: toggleItem(prev.intrusion.groups_watched, group),
          },
        };
      }
      return {
        ...prev,
        loitering: {
          ...prev.loitering,
          groups_watched: toggleItem(prev.loitering.groups_watched, group),
        },
      };
    });
  }

  return (
    <section aria-label={s.ariaLabel(ruleLabel)}>
      <div className="det-scope-header">
        <div className="det-field-row">
          <button type="button" className="secondary-button" onClick={onBack}>
            {s.backToList}
          </button>
          <strong>{ruleLabel}</strong>
        </div>
        {!readOnly && (
          <button
            type="button"
            className="secondary-button"
            onClick={() => onNavigateToRois(drawRoiUrl)}
          >
            {s.drawEditRoi}
          </button>
        )}
      </div>

      <div className="det-scope-modes" role="radiogroup" aria-label={s.modesAria}>
        <label className="det-mode-choice" data-selected={ruleDraft.mode === "full_frame"}>
          <input
            type="radio"
            name={`scope-mode-${ruleKey}`}
            checked={ruleDraft.mode === "full_frame"}
            disabled={readOnly}
            onChange={() => setMode("full_frame")}
          />
          <span>
            <strong>{s.fullFrameTitle}</strong>
            <br />
            <small>{s.fullFrameDesc}</small>
          </span>
        </label>
        <label className="det-mode-choice" data-selected={ruleDraft.mode === "selected_rois"}>
          <input
            type="radio"
            name={`scope-mode-${ruleKey}`}
            checked={ruleDraft.mode === "selected_rois"}
            disabled={readOnly}
            onChange={() => setMode("selected_rois")}
          />
          <span>
            <strong>{s.selectedRoisTitle}</strong>
            <br />
            <small>{s.selectedRoisDesc}</small>
          </span>
        </label>
      </div>

      {ruleDraft.mode === "selected_rois" ? (
        <div className="det-field-group">
          <div className="det-roi-toolbar">
            <input
              type="search"
              className="det-roi-search"
              aria-label={s.searchRoiAria}
              placeholder={s.searchRoiPlaceholder}
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            <span>{m.scopeSelectedRois(ruleDraft.selected_roi_ids.length)}</span>
          </div>
          {availableRois.length === 0 ? (
            <div className="det-banner" data-tone="warn">
              {s.emptyRoiList}
            </div>
          ) : (
            <div
              className="det-roi-list"
              data-has-inline-config={ruleKey === "person_near_moto" ? "true" : undefined}
            >
              {filteredRois.length === 0 ? (
                <p>{s.noMatchingRoi(search)}</p>
              ) : (
                filteredRois.map((roi) => {
                  const checked = ruleDraft.selected_roi_ids.includes(roi.public_id);
                  const roiCfg = readRoiNearMotoConfig(draft.person_near_moto, roi.public_id);
                  return (
                    <div key={roi.public_id} className="det-roi-entry">
                      <div className="det-roi-row">
                        <label>
                          <input
                            type="checkbox"
                            checked={checked}
                            disabled={readOnly}
                            onChange={() =>
                              onChangeDraft((prev) => ({
                                ...prev,
                                [ruleKey]: {
                                  ...prev[ruleKey],
                                  selected_roi_ids: toggleItem(
                                    prev[ruleKey].selected_roi_ids,
                                    roi.public_id,
                                  ),
                                },
                              }))
                            }
                          />
                          <span>
                            <strong>{roi.name}</strong>
                            {!roi.enabled && s.roiDisabledSuffix}
                          </span>
                        </label>
                        {!readOnly && (
                          <button
                            type="button"
                            className="secondary-button"
                            onClick={() =>
                              onNavigateToRois(
                                `/admin/rois?camera=${encodeURIComponent(cameraId)}&roi=${encodeURIComponent(roi.public_id)}&returnTo=${returnTo}`,
                              )
                            }
                          >
                            {s.editRoi}
                          </button>
                        )}
                      </div>
                      {ruleKey === "person_near_moto" && checked && (
                        <div className="det-roi-inline-near-moto">
                          <NearMotoControls
                            title={s.nearMotoRoiTitle}
                            value={roiCfg}
                            ruleEnabled={draft.person_near_moto.enabled}
                            enableLabel={s.nearMotoRoiEnable}
                            warningText={s.nearMotoRoiWarning}
                            scopeLabel={roi.name}
                            disabled={readOnly}
                            m={m}
                            onChange={(updater) =>
                              onChangeDraft((prev) => {
                                const current = readRoiNearMotoConfig(
                                  prev.person_near_moto,
                                  roi.public_id,
                                );
                                return {
                                  ...prev,
                                  person_near_moto: {
                                    ...prev.person_near_moto,
                                    roi_configs: {
                                      ...prev.person_near_moto.roi_configs,
                                      [roi.public_id]: updater(current),
                                    },
                                  },
                                };
                              })
                            }
                          />
                        </div>
                      )}
                    </div>
                  );
                })
              )}
            </div>
          )}
        </div>
      ) : (
        <div className="det-field-group">
          {ruleKey === "intrusion" && (
            <>
              <strong>{s.watchedGroups}</strong>
              <div className="det-field-row">
                {ALL_GROUPS.map((group) => (
                  <label key={group}>
                    <input
                      type="checkbox"
                      checked={draft.intrusion.groups_watched.includes(group)}
                      disabled={readOnly}
                      onChange={() => updateGroups("groups_watched", group)}
                    />{" "}
                    {m.groupLabels[group]}
                  </label>
                ))}
              </div>
            </>
          )}

          {ruleKey === "restricted" && (
            <>
              <strong>{s.forbiddenGroups}</strong>
              {draft.restricted.enabled && draft.restricted.groups_forbidden.length === 0 && (
                <div className="det-banner" data-tone="warn" role="status">
                  {s.restrictedWarning}
                </div>
              )}
              <div className="det-field-row">
                {ALL_GROUPS.map((group) => (
                  <label key={group}>
                    <input
                      type="checkbox"
                      checked={draft.restricted.groups_forbidden.includes(group)}
                      disabled={readOnly}
                      onChange={() => updateGroups("groups_forbidden", group)}
                    />{" "}
                    {m.groupLabels[group]}
                  </label>
                ))}
              </div>
            </>
          )}

          {ruleKey === "loitering" && (
            <>
              <strong>{s.loiteringTitle}</strong>
              <div className="det-field-row">
                {ALL_GROUPS.map((group) => (
                  <label key={group}>
                    <input
                      type="checkbox"
                      checked={draft.loitering.groups_watched.includes(group)}
                      disabled={readOnly}
                      onChange={() => updateGroups("groups_watched", group)}
                    />{" "}
                    {m.groupLabels[group]}
                  </label>
                ))}
              </div>
              <label>
                {s.loiteringDwell}{" "}
                <input
                  type="number"
                  min={1}
                  max={86400}
                  step="any"
                  disabled={readOnly}
                  value={draft.loitering.dwell_seconds}
                  onChange={(e) => {
                    const val = Number(e.target.value) || 0;
                    onChangeDraft((prev) => ({
                      ...prev,
                      loitering: {
                        ...prev.loitering,
                        dwell_seconds: val,
                      },
                    }));
                  }}
                />
              </label>
            </>
          )}

          {ruleKey === "person_near_moto" && (
            <NearMotoControls
              title={s.nearMotoTitle}
              value={{
                enabled: draft.person_near_moto.near_moto_enabled,
                always_on: draft.person_near_moto.always_on,
                confirm_seconds: draft.person_near_moto.confirm_seconds,
                schedules: draft.person_near_moto.schedules,
              }}
              ruleEnabled={draft.person_near_moto.enabled}
              enableLabel={s.nearMotoEnable}
              warningText={s.nearMotoWarning}
              scopeLabel={s.fullFrameTitle}
              disabled={readOnly}
              m={m}
              onChange={(updater) =>
                onChangeDraft((prev) => {
                  const next = updater({
                    enabled: prev.person_near_moto.near_moto_enabled,
                    always_on: prev.person_near_moto.always_on,
                    confirm_seconds: prev.person_near_moto.confirm_seconds,
                    schedules: prev.person_near_moto.schedules,
                  });
                  return {
                    ...prev,
                    person_near_moto: {
                      ...prev.person_near_moto,
                      near_moto_enabled: next.enabled,
                      always_on: next.always_on,
                      confirm_seconds: next.confirm_seconds,
                      schedules: next.schedules,
                    },
                  };
                })
              }
            />
          )}
        </div>
      )}
    </section>
  );
}
