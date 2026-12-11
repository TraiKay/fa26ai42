import { useEffect, useRef, useState } from "react";
import { Link, useInRouterContext, useSearchParams } from "react-router-dom";

import { apiClient, type CameraSummary, type ManagedRoi, type RoiRule } from "../api/client";
import { cameraMessages } from "../i18n/cameraMessages";
import { countLabel, liveMessages } from "../i18n/liveMessages";
import { useLocale } from "../i18n/LocaleContext";
import { roiRuleLabels, settingsMessages } from "../i18n/settingsMessages";
import { RoiEditor } from "./RoiEditor";

type Editor = "create" | { mode: "edit" | "remove"; roi: ManagedRoi };

function CameraRois({
  cameraId,
  setEditing,
  initialRule,
  initialRoiId,
}: {
  cameraId: string;
  setEditing: (editing: boolean) => void;
  initialRule?: RoiRule;
  initialRoiId?: string | null;
}) {
  const { locale } = useLocale();
  const text = settingsMessages[locale].roi;
  const controls = cameraMessages[locale];
  const [rois, setRois] = useState<ManagedRoi[] | null | false>(null);
  const [revision, setRevision] = useState(0);
  const [editor, setEditor] = useState<Editor | null>(null);
  const [removing, setRemoving] = useState(false);
  const [removeFailed, setRemoveFailed] = useState(false);
  const removal = useRef<AbortController>(null);
  const preopenedRoi = useRef<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    void apiClient.listCameraRois(cameraId, signal).then((available) => {
      if (signal.aborted) return;
      setRois(available);
      if (initialRoiId && preopenedRoi.current !== initialRoiId) {
        const match = available.find((item) => item.public_id === initialRoiId);
        if (match) {
          preopenedRoi.current = initialRoiId;
          setEditor({ mode: "edit", roi: match });
          setEditing(true);
        }
      }
    }).catch(() => {
      if (!signal.aborted) setRois(false);
    });
    return () => controller.abort();
  }, [cameraId, revision, initialRoiId, setEditing]);
  useEffect(() => () => removal.current?.abort(), []);

  function showEditor(next: Editor | null) {
    setEditor(next);
    setEditing(next !== null);
    setRemoveFailed(false);
  }

  async function remove(roi: ManagedRoi, current: ManagedRoi[]) {
    const controller = new AbortController();
    removal.current = controller;
    const { signal } = controller;
    setRemoving(true);
    setRemoveFailed(false);
    try {
      await apiClient.removeRoi(roi.public_id, signal);
      if (signal.aborted) return;
      setRois(current.filter((item) => item.public_id !== roi.public_id));
      showEditor(null);
    } catch {
      if (!signal.aborted) setRemoveFailed(true);
    } finally {
      if (!signal.aborted) setRemoving(false);
    }
  }

  return <>
    <div className="event-actions">
      <button type="button" className="secondary-button" disabled={!rois || editor !== null}
        onClick={() => showEditor("create")}>{text.add}</button>
      <button type="button" className="secondary-button" disabled={rois === null || editor !== null}
        onClick={() => { setRois(null); setRevision((value) => value + 1); }}>{controls.reload}</button>
    </div>
    {rois === null && <p role="status">{text.loading}</p>}
    {rois === false && <p role="alert">{text.loadFailed}</p>}
    {rois && (rois.length === 0 ? <p>{text.empty}</p> : (
      <ul className="camera-list" aria-label={text.list}>
        {rois.map((roi) => (
          <li key={roi.public_id}>
            <strong>{roi.name}</strong>
            <span>{roiRuleLabels[locale][roi.rule_type]} · {countLabel(roi.polygon.length, "vertex", locale)}</span>
            <span>{roi.enabled ? controls.enabled : controls.disabled}</span>
            <div className="event-actions">
              <button type="button" className="secondary-button" disabled={editor !== null}
                aria-label={`${controls.edit} ${roi.name}`} onClick={() => showEditor({ mode: "edit", roi })}>{controls.edit}</button>
              <button type="button" className="secondary-button" disabled={editor !== null}
                aria-label={`${controls.remove} ${roi.name}`} onClick={() => showEditor({ mode: "remove", roi })}>{controls.remove}</button>
            </div>
          </li>
        ))}
      </ul>
    ))}
    {rois && editor && (editor !== "create" && editor.mode === "remove" ? (
      <section aria-label={text.removeTitle}>
        <h2>{controls.remove} {editor.roi.name}?</h2>
        <p>{text.removeInfo}</p>
        {removeFailed && <p role="alert">{text.removeFailed}</p>}
        <div className="event-actions">
          <button type="button" className="primary-button" disabled={removing}
            onClick={() => void remove(editor.roi, rois)}>{controls.confirmRemove}</button>
          <button type="button" className="secondary-button" disabled={removing}
            onClick={() => showEditor(null)}>{controls.cancel}</button>
        </div>
      </section>
    ) : (
      <RoiEditor cameraId={cameraId} roi={editor === "create" ? undefined : editor.roi}
        initialRule={initialRule}
        onCancel={() => showEditor(null)} onSaved={(saved) => {
          setRois(editor === "create" ? [...rois, saved] :
            rois.map((item) => item.public_id === saved.public_id ? saved : item));
          showEditor(null);
        }} />
    ))}
  </>;
}

function parseRuleParam(raw: string | null): RoiRule | undefined {
  return raw === "intrusion" || raw === "restricted" || raw === "loitering" ? raw : undefined;
}

function RoiAdminView({ search, inRouter }: { search: string; inRouter: boolean }) {
  const params = new URLSearchParams(search);
  const requestedCamera = params.get("camera");
  const initialRule = parseRuleParam(params.get("rule"));
  const initialRoiId = params.get("roi");
  const rawReturnTo = params.get("returnTo");
  const safeReturnTo = inRouter && rawReturnTo && rawReturnTo.startsWith("/live") ? rawReturnTo : null;

  const { locale } = useLocale();
  const { common, roi: text } = settingsMessages[locale];
  const controls = cameraMessages[locale];
  const liveText = liveMessages[locale];
  const [cameras, setCameras] = useState<CameraSummary[] | null | false>(null);
  const [attempt, setAttempt] = useState(0);
  const [cameraId, setCameraId] = useState("");
  const [editing, setEditing] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    void apiClient.listCameras(signal).then((available) => {
      if (signal.aborted) return;
      setCameras(available);
      const preferred = requestedCamera && available.some((item) => item.public_id === requestedCamera)
        ? requestedCamera
        : available[0]?.public_id ?? "";
      setCameraId(preferred);
    }).catch(() => {
      if (!signal.aborted) setCameras(false);
    });
    return () => controller.abort();
  }, [attempt, requestedCamera]);

  return <section className="page-section">
    <p className="eyebrow">{common.admin}</p>
    <h1>{text.title}</h1>
    {cameras === null && <p role="status">{controls.loading}</p>}
    {cameras === false && <>
      <p role="alert">{controls.loadFailed}</p>
      <button type="button" className="secondary-button"
        onClick={() => { setCameras(null); setAttempt((value) => value + 1); }}>{liveText.retry}</button>
    </>}
    {cameras && (cameras.length === 0 ? <p>{text.needCamera}</p> : (
      <>
        <div className="live-camera-controls">
          <label>{liveText.camera}
            <select value={cameraId} disabled={editing} onChange={(event) => setCameraId(event.target.value)}>
              {cameras.map((camera) => (
                <option key={camera.public_id} value={camera.public_id}>{camera.name}</option>
              ))}
            </select>
          </label>
          {safeReturnTo && (
            <Link className="secondary-button" to={safeReturnTo}>{text.backToLive}</Link>
          )}
        </div>
        <CameraRois
          key={cameraId}
          cameraId={cameraId}
          setEditing={setEditing}
          initialRule={initialRule}
          initialRoiId={initialRoiId}
        />
      </>
    ))}
  </section>;
}

function RoiAdminRouterAdapter() {
  const [searchParams] = useSearchParams();
  const query = searchParams.toString();
  return <RoiAdminView search={query ? `?${query}` : ""} inRouter={true} />;
}

export function RoiAdminPage() {
  return useInRouterContext() ? <RoiAdminRouterAdapter /> : <RoiAdminView search="" inRouter={false} />;
}
