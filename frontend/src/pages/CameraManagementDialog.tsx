import { useEffect, useId, useRef, useState, type FormEvent } from "react";

import { ApiError, apiClient, type CameraChange, type ManagedCamera } from "../api/client";
import { cameraMessages, type CameraMessage } from "../i18n/cameraMessages";
import { useLocale } from "../i18n/LocaleContext";

export type CameraPanel = "manage" | "create";
type Editor = { mode: "manage" } | { mode: "create"; direct?: true } | { mode: "edit" | "remove"; camera: ManagedCamera };
type CameraText = typeof cameraMessages.vi;

function sourceError(sourceType: ManagedCamera["source_type"], source: string): CameraMessage | null {
  if (sourceType === "file") {
    return /[:]/.test(source) || /^[\\/]/.test(source) || source.split(/[\\/]/).includes("..")
      ? "invalidFile" : null;
  }
  try {
    const url = new URL(source);
    if (!["rtsp:", "rtsps:"].includes(url.protocol) || !url.hostname) return "invalidRtsp";
    return url.username || url.password ? "rtspCredentials" : null;
  } catch {
    return "invalidRtsp";
  }
}

function CameraEditor({ camera, cameraText, busy, onSave, onCancel }: {
  camera?: ManagedCamera;
  cameraText: CameraText;
  busy: boolean;
  onSave: (change: CameraChange) => void;
  onCancel: () => void;
}) {
  const [validation, setValidation] = useState<CameraMessage | null>(null);
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const name = String(fields.get("name")).trim();
    const sourceType = fields.get("sourceType") as ManagedCamera["source_type"];
    const source = String(fields.get("sourceUri")).trim();
    const secret = String(fields.get("secretRef")).trim();
    const clearSecret = fields.has("clearSecret");
    if (!name) return setValidation("missingName");
    if (sourceType !== camera?.source_type && !source) return setValidation("missingSource");
    const problem = source ? sourceError(sourceType, source) : null;
    if (problem) return setValidation(problem);
    if (secret && !/^[A-Z][A-Z0-9_]*$/.test(secret)) return setValidation("invalidSecret");
    if (clearSecret && secret) return setValidation("conflictingSecret");
    const change: CameraChange = { name, enabled: fields.has("enabled") };
    if (sourceType !== camera?.source_type) change.source_type = sourceType;
    if (source) change.source_uri = source;
    if (secret) change.secret_ref = secret;
    if (clearSecret) change.secret_ref = null;
    setValidation(null);
    onSave(change);
  }

  return (
    <form onSubmit={submit} className="camera-editor" autoComplete="off">
      {validation && <p role="alert">{cameraText[validation]}</p>}
      <fieldset disabled={busy}>
        <label>{cameraText.name}<input name="name" data-camera-focus defaultValue={camera?.name} maxLength={200} /></label>
        <label>{cameraText.sourceType}
          <select name="sourceType" defaultValue={camera?.source_type ?? "rtsp"}>
            <option value="rtsp">RTSP</option><option value="file">{cameraText.videoFile}</option>
          </select>
        </label>
        <label>{cameraText.source}<input name="sourceUri" maxLength={2048} /></label>
        <p>{cameraText.sourceHint}{camera && ` ${cameraText.editSourceHint}`}</p>
        <details className="camera-advanced">
          <summary>{cameraText.advanced}</summary>
          <label>{cameraText.secret}<input name="secretRef" maxLength={200} /></label>
          <p>{cameraText.secretHint}</p>
          {camera && <label><input name="clearSecret" type="checkbox" /> {cameraText.clearSecret}</label>}
        </details>
        <label><input name="enabled" type="checkbox" defaultChecked={camera?.enabled ?? true} /> {cameraText.enabledField}</label>
        <div className="event-actions">
          <button type="submit" className="primary-button">{cameraText.save}</button>
          <button type="button" className="secondary-button" onClick={onCancel}>{cameraText.cancel}</button>
        </div>
      </fieldset>
    </form>
  );
}

interface CameraManagementProps {
  initialPanel: CameraPanel;
  cameras: ManagedCamera[] | null;
  activeIds: ReadonlySet<string>;
  loadState: "loading" | "ready" | "error";
  refreshRequired: boolean;
  onReload: () => void;
  onRequireRefresh: () => void;
  onSaved: (camera: ManagedCamera) => void;
  onRemoved: (id: string) => void;
  onClose: () => void;
}

export function CameraManagementDialog({
  initialPanel, cameras, activeIds, loadState, refreshRequired, onReload, onRequireRefresh, onSaved, onRemoved, onClose
}: CameraManagementProps) {
  const { locale } = useLocale();
  const text = cameraMessages[locale];
  const titleId = useId();
  const dialog = useRef<HTMLDialogElement>(null);
  const mutation = useRef<AbortController | null>(null);
  const [editor, setEditor] = useState<Editor>(initialPanel === "create"
    ? { mode: "create", direct: true } : { mode: "manage" });
  const [error, setError] = useState<"duplicate" | "invalidChange" | null>(null);
  const [busy, setBusy] = useState(false);
  const locked = busy || refreshRequired || loadState !== "ready";

  useEffect(() => {
    const element = dialog.current!;
    element.showModal();
    return () => {
      mutation.current?.abort();
      element.close();
    };
  }, []);

  useEffect(() => {
    dialog.current!.querySelector<HTMLElement>("[data-camera-focus]")!.focus();
  }, [editor]);

  function open(next: Editor) {
    setError(null);
    setEditor(next);
  }

  function dismiss() {
    dialog.current!.close();
    onClose();
  }

  function returnFromForm() {
    if (editor.mode === "create" && editor.direct) dismiss();
    else open({ mode: "manage" });
  }

  async function mutate<T>(operation: (signal: AbortSignal) => Promise<T>, afterSuccess: (result: T) => void) {
    if (locked || mutation.current) return;
    const controller = new AbortController();
    mutation.current = controller;
    setBusy(true);
    setError(null);
    try {
      const result = await operation(controller.signal);
      if (controller.signal.aborted) return;
      afterSuccess(result);
    } catch (caught) {
      if (controller.signal.aborted) return;
      if (caught instanceof ApiError && caught.status === 409) setError("duplicate");
      else if (caught instanceof ApiError && caught.status === 422) setError("invalidChange");
      else {
        onRequireRefresh();
        open({ mode: "manage" });
      }
    } finally {
      mutation.current = null;
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  let title: string = text.manage;
  if (editor.mode === "create") title = text.add;
  if (editor.mode === "edit") title = `${text.editTitle} · ${editor.camera.name}`;
  if (editor.mode === "remove") title = `${text.remove} ${editor.camera.name}?`;

  return (
    <dialog className="camera-dialog" aria-labelledby={titleId} ref={dialog} onCancel={(event) => {
      event.preventDefault();
      if (!mutation.current) dismiss();
    }}>
      <header className="camera-dialog-header">
        <h2 id={titleId} tabIndex={-1} data-camera-focus={editor.mode === "manage" ? "" : undefined}>{title}</h2>
        <button type="button" className="secondary-button" disabled={busy} onClick={dismiss}>{text.close}</button>
      </header>
      <div className="camera-dialog-body">
        {busy && <p role="status">{text.saving}</p>}
        {error && <p role="alert">{text[error]}</p>}
        {editor.mode === "manage" && (
          <>
            <p>{text.queueHelp}</p>
            <div className="event-actions">
              <button type="button" className="primary-button" disabled={locked} onClick={() => open({ mode: "create" })}>{text.add}</button>
              <button type="button" className="secondary-button" disabled={busy || loadState === "loading"} onClick={onReload}>{text.reload}</button>
            </div>
            {refreshRequired && <p role="alert">{text.uncertain}</p>}
            {loadState === "error" && <p role="alert">{text.loadFailed}</p>}
            {loadState === "loading" && <p role="status">{text.loading}</p>}
            {cameras?.length === 0 && <p>{text.empty}</p>}
            {!!cameras?.length && (
              <ul className="camera-list" aria-label={text.list}>
                {cameras.map((camera) => (
                  <li key={camera.public_id}>
                    <div>
                      <strong>{camera.name}</strong>
                      <span className="camera-row-description">
                        {camera.source_type === "rtsp" ? "RTSP" : text.videoFile} ·{" "}
                        {!camera.enabled ? text.disabled : activeIds.has(camera.public_id)
                          ? `${text.enabled} · ${text[camera.health_status]}` : text.queued}
                      </span>
                    </div>
                    <div className="event-actions">
                      <button type="button" className="secondary-button" disabled={locked}
                        aria-label={`${text.edit} ${camera.name}`} onClick={() => open({ mode: "edit", camera })}>{text.edit}</button>
                      <button type="button" className="secondary-button" disabled={locked}
                        aria-label={`${camera.enabled ? text.disable : text.enable} ${camera.name}`}
                        onClick={() => void mutate(
                          (signal) => apiClient.saveCamera(camera.public_id, { enabled: !camera.enabled }, signal),
                          onSaved
                        )}>{camera.enabled ? text.disable : text.enable}</button>
                      <button type="button" className="secondary-button camera-remove" disabled={locked}
                        aria-label={`${text.remove} ${camera.name}`} onClick={() => open({ mode: "remove", camera })}>{text.remove}</button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </>
        )}
        {(editor.mode === "create" || editor.mode === "edit") && (
          <CameraEditor camera={editor.mode === "edit" ? editor.camera : undefined} cameraText={text}
            busy={locked} onCancel={returnFromForm} onSave={(change) => void mutate(
              (signal) => editor.mode === "edit"
                ? apiClient.saveCamera(editor.camera.public_id, change, signal)
                : apiClient.saveCamera(undefined, change, signal),
              (saved) => { onSaved(saved); returnFromForm(); }
            )} />
        )}
        {editor.mode === "remove" && (
          <>
            <p>{text.removeExplanation}</p>
            <div className="event-actions">
              <button type="button" className="secondary-button" data-camera-focus disabled={busy} onClick={returnFromForm}>{text.cancel}</button>
              <button type="button" className="danger-button" disabled={locked} onClick={() => void mutate(
                (signal) => apiClient.removeCamera(editor.camera.public_id, signal),
                () => { onRemoved(editor.camera.public_id); returnFromForm(); }
              )}>{text.confirmRemove}</button>
            </div>
          </>
        )}
      </div>
    </dialog>
  );
}
