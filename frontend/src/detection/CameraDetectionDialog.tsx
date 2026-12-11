import { useEffect, useRef, useState, type KeyboardEvent as ReactKeyboardEvent } from "react";
import {
  ApiError,
  type LiveFrameMetadata,
  type ManagedRoi,
  type UserRole,
} from "../api/client";
import { useLocale } from "../i18n/LocaleContext";
import { detectionMessages } from "../i18n/detectionMessages";
import { DisplaySettingsTab } from "./DisplaySettingsTab";
import { RuleScopeSubView } from "./RuleScopeSubView";
import { getCameraDetectionSettings, patchCameraDetectionSettings } from "./detectionApi";
import {
  VISIBLE_RULE_ORDER,
  buildDetectionPatch,
  createDraftRules,
  describeWorkerStatus,
  evaluateRuleSummary,
  hasInvalidScheduleInputs,
  hasInvalidThresholdInputs,
  isRoiCapableRule,
  isValidThresholdSeconds,
  type DraftRulesState,
} from "./detectionDraft";
import "./detectionPanel.css";
import type {
  CameraDetectionSettings,
  LiveDisplayPrefs,
  RoiCapableRuleKey,
} from "./types";

export interface CameraDetectionDialogProps {
  open: boolean;
  cameraId: string;
  cameraName: string;
  userRole: UserRole;
  liveFrame?: { url: string | null; metadata: LiveFrameMetadata | null; rois: ManagedRoi[] };
  displayPrefs: LiveDisplayPrefs;
  onDisplayPrefsCommit: (next: LiveDisplayPrefs) => void;
  onClose: () => void;
  onSaved: (updated: CameraDetectionSettings) => void;
  onNavigateToRois: (targetUrl: string) => void;
  triggerElement?: HTMLElement | null;
}

export function CameraDetectionDialog({
  open,
  cameraId,
  cameraName,
  userRole,
  liveFrame,
  displayPrefs,
  onDisplayPrefsCommit,
  onClose,
  onSaved,
  onNavigateToRois,
  triggerElement,
}: CameraDetectionDialogProps) {
  const { locale } = useLocale();
  const m = detectionMessages[locale];
  const readOnly = userRole !== "admin";
  const dialogRef = useRef<HTMLDivElement>(null);
  const previousOpen = useRef(false);
  const saveController = useRef<AbortController | null>(null);

  const [activeTab, setActiveTab] = useState<"rules" | "display">("rules");
  const [scopeRule, setScopeRule] = useState<RoiCapableRuleKey | null>(null);
  const [reloadCount, setReloadCount] = useState(0);
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [settings, setSettings] = useState<CameraDetectionSettings | null>(null);
  const [initialRules, setInitialRules] = useState<DraftRulesState | null>(null);
  const [draftRules, setDraftRules] = useState<DraftRulesState | null>(null);

  const [initialDisplay, setInitialDisplay] = useState<LiveDisplayPrefs>(displayPrefs);
  const [draftDisplay, setDraftDisplay] = useState<LiveDisplayPrefs>(displayPrefs);

  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [noticeMsg, setNoticeMsg] = useState<string | null>(null);
  const [confirmDiscard, setConfirmDiscard] = useState(false);

  const rulesDirty = Boolean(
    !readOnly && draftRules && initialRules && JSON.stringify(draftRules) !== JSON.stringify(initialRules),
  );
  const invalidThreshold = Boolean(
    !readOnly && draftRules && hasInvalidThresholdInputs(draftRules),
  );
  const invalidSchedule = Boolean(
    !readOnly && draftRules && hasInvalidScheduleInputs(draftRules),
  );
  const hasInvalidInputs = invalidThreshold || invalidSchedule;
  const displayDirty = JSON.stringify(draftDisplay) !== JSON.stringify(initialDisplay);
  const isDirty = rulesDirty || displayDirty;

  useEffect(() => {
    if (!open) {
      if (previousOpen.current && triggerElement && triggerElement.isConnected) {
        triggerElement.focus();
      }
      previousOpen.current = false;
      return;
    }
    previousOpen.current = true;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    dialogRef.current?.focus();
    return () => {
      document.body.style.overflow = prevOverflow;
    };
  }, [open, triggerElement]);

  useEffect(() => {
    if (!open) return;
    setActiveTab("rules");
    setScopeRule(null);
    setConfirmDiscard(false);
    setErrorMsg(null);
    setNoticeMsg(null);
  }, [open, cameraId]);

  useEffect(() => {
    if (!open) return;
    setInitialDisplay(displayPrefs);
    setDraftDisplay(displayPrefs);
  }, [
    open,
    cameraId,
    displayPrefs.show_track_label,
    displayPrefs.show_bounding_boxes,
    displayPrefs.font_size_css_px,
  ]);

  useEffect(() => {
    if (!open || !cameraId) return;
    const controller = new AbortController();
    setLoading(true);
    setLoadError(null);
    void getCameraDetectionSettings(cameraId, controller.signal)
      .then((data) => {
        if (controller.signal.aborted) return;
        const freshDraft = createDraftRules(data);
        setSettings(data);
        setInitialRules(freshDraft);
        setDraftRules(freshDraft);
        setLoading(false);
      })
      .catch((caught) => {
        if (controller.signal.aborted) return;
        setLoading(false);
        setLoadError(
          caught instanceof ApiError ? caught.message : detectionMessages[locale].loadFailedDefault,
        );
      });
    return () => controller.abort();
  }, [open, cameraId, reloadCount]);

  useEffect(() => () => saveController.current?.abort(), []);

  if (!open) return null;

  function requestClose() {
    if (saving) return;
    if (isDirty) {
      setConfirmDiscard(true);
      return;
    }
    onClose();
  }

  function handleKeyDown(event: ReactKeyboardEvent<HTMLDivElement>) {
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      requestClose();
      return;
    }
    if (event.key !== "Tab") return;
    const focusables = Array.from(
      dialogRef.current!.querySelectorAll<HTMLElement>(
        'button:not(:disabled), [href], input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex]:not([tabindex="-1"])',
      ),
    );
    const first = focusables[0];
    const last = focusables[focusables.length - 1];
    if (event.shiftKey && (document.activeElement === first || document.activeElement === dialogRef.current)) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  }

  function resetDrafts() {
    setDraftRules(initialRules);
    setDraftDisplay(initialDisplay);
    setConfirmDiscard(false);
    setErrorMsg(null);
    setNoticeMsg(m.discardedNotice);
  }

  async function reconcileAfterFailure(previousRev: number, wasConflict: boolean, message: string) {
    try {
      const fresh = await getCameraDetectionSettings(cameraId);
      setSettings(fresh);
      const freshRules = createDraftRules(fresh);
      setInitialRules(freshRules);
      if (wasConflict || fresh.current_revision > previousRev) {
        setDraftRules(freshRules);
        setNoticeMsg(m.reconcileUpdated(fresh.current_revision));
        setErrorMsg(message);
      } else {
        setNoticeMsg(m.reconcileUnchanged(fresh.current_revision));
        setErrorMsg(message);
      }
    } catch {
      setErrorMsg(m.reconcileFailed(message));
    }
  }

  async function handleSave() {
    setErrorMsg(null);
    setNoticeMsg(null);
    setConfirmDiscard(false);

    if (readOnly) {
      onDisplayPrefsCommit(draftDisplay);
      setInitialDisplay(draftDisplay);
      setNoticeMsg(m.displaySavedNotice);
      return;
    }

    if (rulesDirty && settings) {
      saveController.current?.abort();
      const controller = new AbortController();
      saveController.current = controller;
      setSaving(true);
      const sentRev = settings.current_revision;
      try {
        const updated = await patchCameraDetectionSettings(
          cameraId,
          buildDetectionPatch(settings, draftRules!, initialRules!),
          controller.signal,
        );
        if (controller.signal.aborted) return;
        const savedRules = createDraftRules(updated);
        setSettings(updated);
        setInitialRules(savedRules);
        setDraftRules(savedRules);
        if (displayDirty) {
          onDisplayPrefsCommit(draftDisplay);
          setInitialDisplay(draftDisplay);
        }
        onSaved(updated);
        setNoticeMsg(m.cameraSavedNotice(updated.current_revision));
      } catch (caught) {
        if (controller.signal.aborted) return;
        if (caught instanceof ApiError && caught.status === 409) {
          await reconcileAfterFailure(sentRev, true, m.conflictError);
        } else if (caught instanceof ApiError && caught.status === 422) {
          setErrorMsg(caught.message);
        } else {
          await reconcileAfterFailure(
            sentRev,
            false,
            caught instanceof ApiError ? caught.message : m.networkError,
          );
        }
      } finally {
        if (!controller.signal.aborted) setSaving(false);
      }
      return;
    }

    onDisplayPrefsCommit(draftDisplay);
    setInitialDisplay(draftDisplay);
    setNoticeMsg(m.displaySavedNotice);
  }

  const workerBadge = settings ? describeWorkerStatus(settings.worker_status.status, locale) : null;

  return (
    <div
      className="det-modal-backdrop"
      role="presentation"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) requestClose();
      }}
    >
      <div
        ref={dialogRef}
        className="det-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="det-modal-title"
        tabIndex={-1}
        onKeyDown={handleKeyDown}
      >
        <header className="det-modal-header">
          <div className="det-modal-title-group">
            <h2 id="det-modal-title">{m.dialogTitle(settings?.camera_name ?? cameraName)}</h2>
            <div className="det-status-strip">
              <span className="det-pill">
                {settings ? m.savedRevision(settings.current_revision) : m.loadingStatus}
              </span>
              {workerBadge && (
                <span className="det-pill" data-tone={workerBadge.tone}>
                  {workerBadge.label}
                </span>
              )}
              {readOnly && <span className="det-pill">{m.readOnlyPill}</span>}
            </div>
          </div>
          <button
            type="button"
            className="secondary-button det-close-btn"
            aria-label={m.closeAriaLabel}
            onClick={requestClose}
          >
            ×
          </button>
        </header>

        <div className="det-tabs" role="tablist" aria-label={m.tabsAriaLabel}>
          <button
            type="button"
            role="tab"
            className="det-tab-btn"
            aria-selected={activeTab === "rules"}
            onClick={() => setActiveTab("rules")}
          >
            {m.tabRules}
          </button>
          <button
            type="button"
            role="tab"
            className="det-tab-btn"
            aria-selected={activeTab === "display"}
            onClick={() => setActiveTab("display")}
          >
            {m.tabDisplay}
          </button>
        </div>

        <div className="det-modal-body">
          {errorMsg && (
            <div className="det-banner" data-tone="danger" role="alert">
              {errorMsg}
            </div>
          )}
          {noticeMsg && (
            <div className="det-banner" role="status">
              {noticeMsg}
            </div>
          )}

          {activeTab === "display" ? (
            <DisplaySettingsTab
              value={draftDisplay}
              liveFrame={liveFrame}
              onChange={(next) => {
                setDraftDisplay(next);
                setNoticeMsg(null);
              }}
            />
          ) : loading && !draftRules ? (
            <p role="status">{m.loadingRules}</p>
          ) : loadError && !draftRules ? (
            <div className="det-banner" data-tone="danger" role="alert">
              <p>{loadError}</p>
              <button
                type="button"
                className="secondary-button"
                onClick={() => setReloadCount((c) => c + 1)}
              >
                {m.reload}
              </button>
            </div>
          ) : draftRules && settings ? (
            scopeRule ? (
              <RuleScopeSubView
                ruleKey={scopeRule}
                cameraId={cameraId}
                readOnly={readOnly}
                settings={settings}
                draft={draftRules}
                onChangeDraft={(updater) => {
                  setDraftRules((prev) => updater(prev!));
                  setNoticeMsg(null);
                }}
                onBack={() => setScopeRule(null)}
                onNavigateToRois={onNavigateToRois}
              />
            ) : (
              <>
                {readOnly && <div className="det-banner">{m.readOnlyBanner}</div>}
                <div className="det-rules-grid">
                  {VISIBLE_RULE_ORDER.map((ruleKey) => {
                    const summary = evaluateRuleSummary(ruleKey, draftRules, settings, locale);
                    const enabled = draftRules[ruleKey].enabled;
                    const label = m.ruleLabels[ruleKey];
                    const isCameraWide = !isRoiCapableRule(ruleKey);
                    const thresholdValue = isCameraWide ? draftRules[ruleKey].threshold_seconds : null;
                    const thresholdValid = isValidThresholdSeconds(thresholdValue);
                    return (
                      <article
                        key={ruleKey}
                        className="det-rule-card"
                        data-disabled={!enabled ? "true" : "false"}
                      >
                        <div className="det-rule-top">
                          <h3 className="det-rule-title">{label}</h3>
                          <label className="det-switch-label">
                            <input
                              type="checkbox"
                              role="switch"
                              aria-label={m.switchAriaLabel(label)}
                              checked={enabled}
                              disabled={readOnly || saving}
                              onChange={(e) => {
                                const checked = e.target.checked;
                                setDraftRules((prev) => ({
                                  ...prev!,
                                  [ruleKey]: { ...prev![ruleKey], enabled: checked },
                                }));
                                setNoticeMsg(null);
                              }}
                            />
                            <span>{enabled ? m.on : m.off}</span>
                          </label>
                        </div>

                        <div className="det-rule-meta">
                          <span className="det-pill" data-tone={summary.tone}>
                            {summary.label}
                          </span>
                          <span>{summary.scopeSummary}</span>
                        </div>

                        {summary.reason && (
                          <p
                            className="det-rule-reason"
                            data-tone={isCameraWide && !thresholdValid ? "danger" : undefined}
                            role={isCameraWide && !thresholdValid ? "alert" : undefined}
                          >
                            {summary.reason}
                          </p>
                        )}

                        <div className="det-rule-footer">
                          {isRoiCapableRule(ruleKey) ? (
                            <button
                              type="button"
                              className="secondary-button"
                              onClick={() => setScopeRule(ruleKey)}
                            >
                              {m.configureScope}
                            </button>
                          ) : (
                            <label className="det-threshold-field">
                              <span>{m.thresholdLabel}</span>
                              <input
                                type="number"
                                className="det-threshold-input"
                                min={0.1}
                                max={86400}
                                step="any"
                                aria-label={m.thresholdInputAria(label)}
                                aria-invalid={!thresholdValid}
                                disabled={readOnly || saving}
                                value={thresholdValue ?? ""}
                                onChange={(e) => {
                                  const raw = e.target.value;
                                  const nextVal = raw === "" ? null : Number(raw);
                                  setDraftRules((prev) => ({
                                    ...prev!,
                                    [ruleKey]: {
                                      ...prev![ruleKey],
                                      threshold_seconds: nextVal,
                                    },
                                  }));
                                  setNoticeMsg(null);
                                }}
                              />
                            </label>
                          )}
                        </div>
                      </article>
                    );
                  })}
                </div>
              </>
            )
          ) : null}
        </div>

        <footer className="det-modal-footer">
          {confirmDiscard && (
            <div className="det-confirm-strip" role="alert">
              <span>{m.discardPrompt}</span>
              <div className="det-footer-actions">
                <button
                  type="button"
                  className="secondary-button"
                  onClick={() => setConfirmDiscard(false)}
                >
                  {m.continueEditing}
                </button>
                <button type="button" className="primary-button" onClick={onClose}>
                  {m.discardChanges}
                </button>
              </div>
            </div>
          )}

          <div className="det-footer-bar">
            <span className="det-footer-status">
              {saving
                ? m.footerSaving
                : invalidThreshold
                  ? m.footerInvalidThreshold
                  : invalidSchedule
                    ? m.footerInvalidSchedule
                    : isDirty
                      ? m.footerDirty
                      : m.footerClean}
            </span>
            <div className="det-footer-actions">
              <button
                type="button"
                className="secondary-button"
                disabled={saving || !isDirty}
                onClick={resetDrafts}
              >
                {m.cancelChanges}
              </button>
              <button
                type="button"
                className="primary-button"
                disabled={saving || !isDirty || hasInvalidInputs}
                onClick={() => void handleSave()}
              >
                {readOnly ? m.saveDisplay : m.saveCamera}
              </button>
            </div>
          </div>
        </footer>
      </div>
    </div>
  );
}
