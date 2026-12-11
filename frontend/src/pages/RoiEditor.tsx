import { useEffect, useRef, useState, type FormEvent, type MouseEvent } from "react";

import { apiClient, ApiError, type CameraRoi, type ManagedRoi, type ObjectGroup, type RoiRule } from "../api/client";
import { cameraMessages } from "../i18n/cameraMessages";
import { countLabel } from "../i18n/liveMessages";
import { useLocale } from "../i18n/LocaleContext";
import { roiGroupLabels, roiRuleLabels, settingsMessages } from "../i18n/settingsMessages";

type Point = [number, number];
type Space = CameraRoi["coordinate_space"];
const emptySpace: Space = { width: 1, height: 1, mode: "normalized" };

export const ruleLabels = roiRuleLabels.vi;
type RoiError = "invalidCoordinates" | "missingName" | "invalidPolygon" | "missingGroups" | "invalidDwell" |
  "duplicateName" | "saveFailed";

function hasArea(points: Point[]) {
  const distinct = new Set(points.map(([x, y]) => `${x},${y}`));
  if (distinct.size < 3 || distinct.size !== points.length) return false;
  return points.reduce((sum, [x, y], index) => {
    const [nextX, nextY] = points[(index + 1) % points.length];
    return sum + x * nextY - y * nextX;
  }, 0) !== 0;
}

function useReferenceFrame(cameraId: string) {
  const [frame, setFrame] = useState<{ url: string; space: Space } | null>(null);
  const [message, setMessage] = useState<"frameLoading" | "frameEmpty" | "frameFailed">("frameLoading");
  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    let url: string | undefined;
    async function load() {
      try {
        const metadata = await apiClient.getLiveFrame(cameraId, signal);
        if (signal.aborted) return;
        if (!metadata) {
          setMessage("frameEmpty");
          return;
        }
        const image = await apiClient.getLiveImage(cameraId, metadata.frame_sequence, signal);
        if (signal.aborted) return;
        url = URL.createObjectURL(image);
        setFrame({ url, space: { ...metadata.source, mode: "normalized" } });
      } catch {
        if (!signal.aborted) setMessage("frameFailed");
      }
    }
    void load();
    return () => {
      controller.abort();
      if (url) URL.revokeObjectURL(url);
    };
  }, [cameraId]);
  return { frame, message };
}

interface Props {
  cameraId: string;
  roi?: ManagedRoi;
  initialRule?: RoiRule;
  onSaved: (roi: ManagedRoi) => void;
  onCancel: () => void;
}

export function RoiEditor({ cameraId, roi, initialRule, onSaved, onCancel }: Props) {
  const { locale } = useLocale();
  const text = settingsMessages[locale].roi;
  const [name, setName] = useState(roi?.name ?? "");
  const [rule, setRule] = useState<RoiRule>(roi?.rule_type ?? initialRule ?? "intrusion");
  const [groups, setGroups] = useState<ObjectGroup[]>(
    (roi?.rule_type === "restricted" ? roi.groups_forbidden : roi?.groups_watched) ?? []
  );
  const [dwell, setDwell] = useState(String(roi?.rule_parameters.dwell_seconds ?? ""));
  const [enabled, setEnabled] = useState(roi?.enabled ?? true);
  const [points, setPoints] = useState<Point[]>(roi?.polygon ?? []);
  const [error, setError] = useState<RoiError>();
  const [saving, setSaving] = useState(false);
  const request = useRef<AbortController>(null);
  const xInput = useRef<HTMLInputElement>(null);
  const yInput = useRef<HTMLInputElement>(null);
  const { frame, message } = useReferenceFrame(cameraId);
  const space = roi?.coordinate_space ?? frame?.space ?? emptySpace;
  const maxX = space.mode === "pixel" ? space.width : 1;
  const maxY = space.mode === "pixel" ? space.height : 1;
  const aspect = frame?.space ?? space;
  const plottedPoints = points.map(([x, y]) => `${x / maxX * 100},${y / maxY * 100}`).join(" ");

  useEffect(() => () => request.current?.abort(), []);

  function addPoint(x: number, y: number) {
    if (![x, y].every((value) => Number.isFinite(value) && value >= 0 && value <= 1)) {
      setError("invalidCoordinates");
      return;
    }
    setPoints((current) => [...current, [x * maxX, y * maxY]]);
    setError(undefined);
  }

  function draw(event: MouseEvent<SVGSVGElement>) {
    if (saving) return;
    const { left, top, width, height } = event.currentTarget.getBoundingClientRect();
    const x = Math.round((event.clientX - left) / width * 10000) / 10000;
    const y = Math.round((event.clientY - top) / height * 10000) / 10000;
    addPoint(x, y);
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!name.trim()) {
      setError("missingName");
      return;
    }
    if (points !== roi?.polygon && !hasArea(points)) {
      setError("invalidPolygon");
      return;
    }
    if (groups.length === 0) {
      setError("missingGroups");
      return;
    }
    const seconds = Number(dwell);
    if (rule === "loitering" && !(Number.isFinite(seconds) && seconds > 0)) {
      setError("invalidDwell");
      return;
    }
    const unchangedRule = roi?.rule_type === rule;
    const parameters = unchangedRule ? { ...roi.rule_parameters } : {};
    if (rule === "loitering") parameters.dwell_seconds = seconds;
    const controller = new AbortController();
    request.current = controller;
    const { signal } = controller;
    setError(undefined);
    setSaving(true);
    try {
      const saved = await apiClient.saveRoi(cameraId, roi?.public_id, {
        name: name.trim(),
        rule_type: rule,
        polygon: points,
        coordinate_space: space,
        groups_watched: rule === "restricted" ? (unchangedRule ? roi.groups_watched : []) : groups,
        groups_forbidden: rule === "restricted" ? groups :
          (rule === "loitering" && unchangedRule ? roi.groups_forbidden : []),
        rule_parameters: parameters,
        enabled
      }, signal);
      if (!signal.aborted) onSaved(saved);
    } catch (caught) {
      if (!signal.aborted) {
        setError(caught instanceof ApiError && caught.status === 409 ? "duplicateName" : "saveFailed");
      }
    } finally {
      if (!signal.aborted) setSaving(false);
    }
  }

  return <form className="camera-editor roi-editor" onSubmit={(event) => void save(event)}>
    <h2>{roi ? `${text.editTitle} ${roi.name}` : text.addTitle}</h2>
    <fieldset disabled={saving}>
      <legend>{text.info}</legend>
      <label>{text.name} <input value={name} maxLength={200} onChange={(event) => setName(event.target.value)} /></label>
      <label>{text.rule}
        <select value={rule} onChange={(event) => {
          const next = event.target.value as RoiRule;
          setRule(next);
          setGroups([]);
          setDwell("");
        }}>
          {Object.entries(roiRuleLabels[locale]).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
      </label>
      <fieldset>
        <legend>{rule === "restricted" ? text.forbidden : text.watched}</legend>
        {(Object.entries(roiGroupLabels[locale]) as Array<[ObjectGroup, string]>).map(([group, label]) => (
          <label key={group}>
            <input type="checkbox" checked={groups.includes(group)} onChange={(event) => {
              const checked = event.target.checked;
              setGroups((current) => checked ? [...current, group] : current.filter((item) => item !== group));
            }} /> {label}
          </label>
        ))}
      </fieldset>
      {rule === "loitering" && <label>{text.dwell}
        <input type="number" step="any" value={dwell} onChange={(event) => setDwell(event.target.value)} />
      </label>}
      <label><input type="checkbox" checked={enabled} onChange={(event) => setEnabled(event.target.checked)} />
        {" "}{text.enable}
      </label>
    </fieldset>
    <fieldset disabled={saving}>
      <legend>{text.polygon}</legend>
      <p>{text.drawingHelp}</p>
      {!frame && <p role="status">{text[message]}</p>}
      <svg className="roi-drawing" data-rule={rule} aria-label={text.drawing} role="img"
        viewBox="0 0 100 100" preserveAspectRatio="none" style={{ aspectRatio: `${aspect.width} / ${aspect.height}` }}
        onClick={draw}>
        {frame && <image href={frame.url} width="100" height="100" preserveAspectRatio="none" />}
        {points.length >= 3 ? <polygon points={plottedPoints} /> : <polyline points={plottedPoints} />}
        {points.map(([x, y], index) => <circle key={index} cx={x / maxX * 100} cy={y / maxY * 100} r="0.7" />)}
      </svg>
      <div className="roi-coordinates">
        <label>X (%) <input type="number" step="any" ref={xInput} /></label>
        <label>Y (%) <input type="number" step="any" ref={yInput} /></label>
        <button type="button" className="secondary-button"
          onClick={() => addPoint(xInput.current!.valueAsNumber / 100, yInput.current!.valueAsNumber / 100)}>
          {text.addVertex}
        </button>
      </div>
      <output>{countLabel(points.length, "vertex", locale)} {text.inDrawing}</output>
      <div className="event-actions">
        <button type="button" className="secondary-button" disabled={!points.length}
          onClick={() => setPoints((current) => current.slice(0, -1))}>{text.undoVertex}</button>
        <button type="button" className="secondary-button" disabled={!points.length}
          onClick={() => setPoints([])}>{text.clearVertices}</button>
      </div>
    </fieldset>
    {error && <p role="alert">{text[error]}</p>}
    <div className="event-actions">
      <button type="submit" className="primary-button" disabled={saving}>{text.save}</button>
      <button type="button" className="secondary-button" disabled={saving} onClick={onCancel}>{cameraMessages[locale].cancel}</button>
    </div>
  </form>;
}
