import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  ApiError,
  apiClient,
  type StorageCleanupMode,
  type StoragePolicy,
  type StorageRecentMediaItem,
  type StorageStatsResponse,
} from "../api/client";
import { HardDriveIcon, RefreshIcon, TrashIcon } from "../components/Icons";
import { behaviorNames } from "../behaviors/types";
import { useLocale } from "../i18n/LocaleContext";
import { alertEventLabels } from "../i18n/alertMessages";
import { formatStorageBytes, storageMessages } from "../i18n/storageMessages";

function itemLabel(item: StorageRecentMediaItem, locale: "vi" | "en"): string {
  const evLabels = alertEventLabels[locale] as Record<string, string>;
  const behLabels = behaviorNames[locale] as Record<string, string>;
  return evLabels[item.kind] ?? behLabels[item.kind] ?? item.kind;
}

export function StorageAdminPage() {
  const { locale } = useLocale();
  const text = storageMessages[locale];
  const [stats, setStats] = useState<StorageStatsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadFailed, setLoadFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [statusMessage, setStatusMessage] = useState("");
  const [errorMessage, setErrorMessage] = useState("");

  const [policyDraft, setPolicyDraft] = useState<Omit<StoragePolicy, "delete_all_enabled"> | null>(null);
  const [showManualWipe, setShowManualWipe] = useState(false);
  const [wipeIncludeSnapshots, setWipeIncludeSnapshots] = useState(false);
  const [wipePassword, setWipePassword] = useState("");

  const load = useCallback(() => setAttempt((value) => value + 1), []);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setLoadFailed(false);
    void apiClient
      .getStorageStats(controller.signal)
      .then((response) => {
        if (controller.signal.aborted) return;
        setStats(response);
        const { delete_all_enabled: _flag, ...rest } = response.policy;
        setPolicyDraft(rest);
        setLoading(false);
      })
      .catch(() => {
        if (controller.signal.aborted) return;
        setLoadFailed(true);
        setLoading(false);
      });
    return () => controller.abort();
  }, [attempt]);

  async function copyMediaPath() {
    setErrorMessage("");
    try {
      await navigator.clipboard.writeText(stats!.media_root);
      setStatusMessage(text.pathCopied);
    } catch {
      setErrorMessage(stats!.media_root);
    }
  }

  async function toggleDeleteAll() {
    setBusy(true);
    setStatusMessage("");
    setErrorMessage("");
    try {
      const next = await apiClient.updateStorageSettings({
        delete_all_enabled: !stats!.policy.delete_all_enabled,
      });
      setStats((current) => current && { ...current, policy: next });
      setStatusMessage(text.policySaved);
    } catch {
      setErrorMessage(text.policyFailed);
    } finally {
      setBusy(false);
    }
  }

  async function savePolicy(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setStatusMessage("");
    setErrorMessage("");
    try {
      const next = await apiClient.updateStorageSettings(policyDraft!);
      setStats((current) => current && { ...current, policy: next });
      setStatusMessage(text.policySaved);
    } catch {
      setErrorMessage(text.policyFailed);
    } finally {
      setBusy(false);
    }
  }

  async function runCleanup(mode: StorageCleanupMode, dryRun: boolean, password?: string) {
    setBusy(true);
    setStatusMessage("");
    setErrorMessage("");
    try {
      const result = await apiClient.runStorageCleanup({
        mode,
        dry_run: dryRun,
        ...(password !== undefined ? { password } : {}),
      });
      setStatusMessage(
        text.cleanupDone(
          result.dry_run,
          result.mode,
          result.deleted_files,
          result.deleted_directories,
          formatStorageBytes(result.freed_bytes),
          result.deleted_db_events + result.deleted_db_behaviors,
        ),
      );
      if (!dryRun) {
        setShowManualWipe(false);
        setWipePassword("");
        setWipeIncludeSnapshots(false);
        load();
      }
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        setErrorMessage(text.invalidPassword);
      } else {
        setErrorMessage(text.cleanupFailed);
      }
    } finally {
      setBusy(false);
    }
  }

  async function deleteSingleItem(item: StorageRecentMediaItem) {
    setBusy(true);
    setStatusMessage("");
    setErrorMessage("");
    try {
      const result = await apiClient.deleteSubjectMedia(item.subject_type, item.subject_id, false);
      setStatusMessage(
        text.cleanupDone(false, "wipe_videos", result.deleted_files, result.deleted_directories, formatStorageBytes(result.freed_bytes), 0),
      );
      load();
    } catch {
      setErrorMessage(text.singleDeleteFailed);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="page-section storage-admin-page">
      <div className="live-page-heading">
        <div>
          <h1 className="icon-label-button">
            <HardDriveIcon size={20} />
            <span>{text.title}</span>
          </h1>
          <p>{text.subtitle}</p>
        </div>
        <button type="button" className="secondary-button icon-label-button" disabled={loading || busy} onClick={load}>
          <RefreshIcon size={15} />
          <span>{text.reload}</span>
        </button>
      </div>

      {statusMessage && <p role="status" className="storage-banner-ok">{statusMessage}</p>}
      {errorMessage && <p role="alert">{errorMessage}</p>}
      {loading && <p role="status">{text.loading}</p>}
      {loadFailed && <p role="alert">{text.loadFailed}</p>}

      {stats && policyDraft && (
        <div className="storage-sections">
          <section className="storage-card">
            <h2>{text.mediaPathLabel}</h2>
            <div className="storage-path-row">
              <code>{stats.media_root}</code>
              <button type="button" className="secondary-button" onClick={() => void copyMediaPath()}>
                {text.copyPath}
              </button>
            </div>
            <p className="muted">
              {text.protectedLabel}: <code>{stats.protected_directories.join(", ")}</code>
            </p>
            <div className="storage-metrics-grid">
              <div className="storage-metric-tile">
                <span>{text.eventsArea}</span>
                <strong>{formatStorageBytes(stats.storage.events_bytes)}</strong>
                <small>{stats.storage.events_files} {text.filesUnit}</small>
              </div>
              <div className="storage-metric-tile">
                <span>{text.behaviorsArea}</span>
                <strong>{formatStorageBytes(stats.storage.behaviors_bytes)}</strong>
                <small>{stats.storage.behaviors_files} {text.filesUnit}</small>
              </div>
              <div className="storage-metric-tile">
                <span>{text.roiCacheArea}</span>
                <strong>{formatStorageBytes(stats.storage.roi_cache_bytes)}</strong>
                <small>{stats.storage.roi_cache_files} {text.filesUnit}</small>
              </div>
              <div className="storage-metric-tile">
                <span>{text.orphansArea}</span>
                <strong>{formatStorageBytes(stats.storage.orphan_bytes)}</strong>
                <small>{stats.storage.orphan_directories_count} {text.dirsUnit}</small>
              </div>
            </div>
            <h3>{text.dbSummaryTitle}</h3>
            <p className="storage-db-summary">
              <span>{text.dbEvents}: <strong>{stats.database.events}</strong></span>
              <span> · {text.dbEventsHidden}: <strong>{stats.database.events_hidden}</strong></span>
              <span> · {text.dbBehaviors}: <strong>{stats.database.behavior_occurrences}</strong></span>
              <span> · {text.dbEvidence}: <strong>{stats.database.event_evidence}</strong></span>
              <span> · {text.dbDeliveries}: <strong>{stats.database.deliveries}</strong></span>
            </p>
          </section>

          <section className="storage-card">
            <h2>{text.deleteAllCardTitle}</h2>
            <p>{text.deleteAllCardHelp}</p>
            <div className="storage-switch-row">
              <button
                type="button"
                role="switch"
                aria-checked={stats.policy.delete_all_enabled}
                className={stats.policy.delete_all_enabled ? "danger-button" : "secondary-button"}
                disabled={busy}
                onClick={() => void toggleDeleteAll()}
              >
                {text.deleteAllToggleLabel}: <strong>{stats.policy.delete_all_enabled ? text.stateOn : text.stateOff}</strong>
              </button>
            </div>
          </section>

          <section className="storage-card">
            <h2>{text.cleanupTitle}</h2>
            <div className="event-actions">
              <button type="button" className="secondary-button" disabled={busy} onClick={() => void runCleanup("orphans", true)}>
                {text.dryRunOrphans}
              </button>
              <button type="button" className="secondary-button" disabled={busy} onClick={() => void runCleanup("orphans", false)}>
                {text.runOrphans}
              </button>
              <button type="button" className="secondary-button" disabled={busy} onClick={() => void runCleanup("retention", true)}>
                {text.dryRunRetention}
              </button>
              <button type="button" className="primary-button" disabled={busy} onClick={() => void runCleanup("retention", false)}>
                {text.runRetention}
              </button>
              <button
                type="button"
                className="danger-button icon-label-button"
                disabled={busy}
                onClick={() => {
                  setShowManualWipe((current) => !current);
                  setWipePassword("");
                }}
              >
                <TrashIcon size={15} />
                <span>{text.manualWipeOpen}</span>
              </button>
            </div>
            {showManualWipe && (
              <form
                className="storage-wipe-box"
                onSubmit={(event) => {
                  event.preventDefault();
                  void runCleanup(
                    wipeIncludeSnapshots ? "wipe_videos_and_snapshots" : "wipe_videos",
                    false,
                    wipePassword,
                  );
                }}
              >
                <p>{text.manualWipeHelp}</p>
                <label className="storage-checkbox">
                  <input
                    type="checkbox"
                    checked={wipeIncludeSnapshots}
                    onChange={(event) => setWipeIncludeSnapshots(event.target.checked)}
                  />
                  <span>{text.includeSnapshotsLabel}</span>
                </label>
                <label className="storage-password-field">
                  <span>{text.adminPasswordLabel}</span>
                  <input
                    type="password"
                    required
                    value={wipePassword}
                    placeholder={text.adminPasswordPlaceholder}
                    autoComplete="current-password"
                    onChange={(event) => setWipePassword(event.target.value)}
                  />
                </label>
                <div className="alert-confirm-actions">
                  <button
                    type="button"
                    className="secondary-button"
                    disabled={busy}
                    onClick={() => {
                      setShowManualWipe(false);
                      setWipePassword("");
                    }}
                  >
                    {text.cancel}
                  </button>
                  <button type="submit" className="danger-button" disabled={busy || !wipePassword}>
                    {busy ? text.busy : text.confirmManualWipe}
                  </button>
                </div>
              </form>
            )}
          </section>

          <form className="storage-card" onSubmit={(event) => void savePolicy(event)}>
            <h2>{text.policyTitle}</h2>
            <label className="storage-checkbox">
              <input
                type="checkbox"
                checked={policyDraft.auto_cleanup_enabled}
                onChange={(event) =>
                  setPolicyDraft({ ...policyDraft, auto_cleanup_enabled: event.target.checked })
                }
              />
              <span>{text.autoCleanup}</span>
            </label>
            <label className="storage-checkbox">
              <input
                type="checkbox"
                checked={policyDraft.preserve_unhandled}
                onChange={(event) =>
                  setPolicyDraft({ ...policyDraft, preserve_unhandled: event.target.checked })
                }
              />
              <span>{text.preserveUnhandled}</span>
            </label>
            <div className="config-fields">
              <label>
                <span>{text.clipRetentionDays}</span>
                <input
                  type="number"
                  min={1}
                  max={3650}
                  value={policyDraft.clip_retention_days}
                  onChange={(event) =>
                    setPolicyDraft({ ...policyDraft, clip_retention_days: Math.max(1, Number(event.target.value) || 1) })
                  }
                />
              </label>
              <label>
                <span>{text.snapshotRetentionDays}</span>
                <input
                  type="number"
                  min={1}
                  max={3650}
                  value={policyDraft.snapshot_retention_days}
                  onChange={(event) =>
                    setPolicyDraft({ ...policyDraft, snapshot_retention_days: Math.max(1, Number(event.target.value) || 1) })
                  }
                />
              </label>
              <label>
                <span>{text.historyRetentionDays}</span>
                <input
                  type="number"
                  min={1}
                  max={3650}
                  value={policyDraft.history_retention_days}
                  onChange={(event) =>
                    setPolicyDraft({ ...policyDraft, history_retention_days: Math.max(1, Number(event.target.value) || 1) })
                  }
                />
              </label>
              <label>
                <span>{text.mediaMaxGb}</span>
                <input
                  type="number"
                  min={0.5}
                  max={10000}
                  step="0.5"
                  value={policyDraft.media_max_gb}
                  onChange={(event) =>
                    setPolicyDraft({ ...policyDraft, media_max_gb: Math.max(0.5, Number(event.target.value) || 0.5) })
                  }
                />
              </label>
              <label>
                <span>{text.cleanupIntervalMinutes}</span>
                <input
                  type="number"
                  min={1}
                  max={10080}
                  value={policyDraft.cleanup_interval_minutes}
                  onChange={(event) =>
                    setPolicyDraft({ ...policyDraft, cleanup_interval_minutes: Math.max(1, Number(event.target.value) || 1) })
                  }
                />
              </label>
            </div>
            <div className="event-actions">
              <button type="submit" className="primary-button" disabled={busy}>
                {busy ? text.savingPolicy : text.savePolicy}
              </button>
            </div>
          </form>

          <section className="storage-card">
            <h2>{text.recentTitle}</h2>
            {!stats.recent_items.length ? (
              <p>{text.recentEmpty}</p>
            ) : (
              <div className="storage-table-wrap">
                <table className="storage-recent-table">
                  <thead>
                    <tr>
                      <th>{text.colKind}</th>
                      <th>{text.colCamera}</th>
                      <th>{text.colTime}</th>
                      <th>{text.colMedia}</th>
                      <th>{text.colSize}</th>
                      <th>{text.colAction}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {stats.recent_items.map((item) => (
                      <tr key={`${item.subject_type}:${item.subject_id}`}>
                        <td>{itemLabel(item, locale)}</td>
                        <td>{item.camera_name}</td>
                        <td>{new Date(item.started_at).toLocaleString(locale, { timeZone: "Asia/Saigon" })}</td>
                        <td>
                          {item.has_clip && <span className="status-pill">{text.hasClipTag}</span>}{" "}
                          {item.has_snapshot && <span className="status-pill">{text.hasSnapshotTag}</span>}
                        </td>
                        <td>{formatStorageBytes(item.size_bytes)}</td>
                        <td>
                          <button
                            type="button"
                            className="secondary-button"
                            disabled={busy || !item.has_clip}
                            onClick={() => void deleteSingleItem(item)}
                          >
                            {text.deleteSingleClip}
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </div>
      )}
    </section>
  );
}
