import type { LiveFrameMetadata, ManagedRoi } from "../api/client";
import { useLocale } from "../i18n/LocaleContext";
import { detectionMessages } from "../i18n/detectionMessages";
import { LiveOverlay } from "../pages/LiveOverlay";
import { TRACK_HIGHLIGHT_COLORS } from "../theme/detectionColors";
import { MAX_LABEL_FONT_CSS_PX, MIN_LABEL_FONT_CSS_PX } from "./displayPrefs";
import type { LiveDisplayPrefs } from "./types";

interface Props {
  value: LiveDisplayPrefs;
  liveFrame?: { url: string | null; metadata: LiveFrameMetadata | null; rois: ManagedRoi[] };
  onChange: (next: LiveDisplayPrefs) => void;
}

const PREVIEW_ROI_BASE: Omit<ManagedRoi, "name"> = {
  public_id: "preview-roi",
  rule_type: "intrusion",
  enabled: true,
  coordinate_space: { width: 1, height: 1, mode: "normalized" },
  polygon: [
    [0.08, 0.14],
    [0.92, 0.14],
    [0.92, 0.88],
    [0.08, 0.88],
  ],
  groups_watched: ["people"],
  groups_forbidden: [],
  rule_parameters: {},
};

const PREVIEW_METADATA: LiveFrameMetadata = {
  camera_session_id: "preview-session",
  frame_sequence: 1,
  captured_at: "2026-11-30T00:00:00Z",
  source: { width: 640, height: 360 },
  objects: [
    {
      canonical_track_id: "preview:7",
      class_name: "person",
      semantic_class: null,
      group: "people",
      foot_point: { x: 240, y: 270 },
      bbox: { x1: 180, y1: 110, x2: 295, y2: 270 },
    },
  ],
  behaviors: [
    {
      occurrence_id: "preview-beh",
      kind: "long_presence",
      people_count: 1,
      person_track_ids: ["preview:7"],
      vehicle_track_id: null,
      bbox: { x1: 180, y1: 110, x2: 295, y2: 270 },
      observed_duration_ms: 45000,
    },
  ],
};

export function DisplaySettingsTab({ value, liveFrame, onChange }: Props) {
  const { locale } = useLocale();
  const d = detectionMessages[locale].display;
  const previewMeta = liveFrame?.metadata ?? PREVIEW_METADATA;
  const previewRois = liveFrame?.metadata
    ? liveFrame.rois
    : [{ ...PREVIEW_ROI_BASE, name: d.sampleRoiName }];
  const customFont = value.font_size_css_px !== null;

  return (
    <div className="det-display-grid">
      <div className="det-display-controls">
        <div className="det-field-group">
          <label>
            <input
              type="checkbox"
              checked={value.show_track_label}
              onChange={(e) => onChange({ ...value, show_track_label: e.target.checked })}
            />{" "}
            {d.showTrackLabel}
          </label>
          <label>
            <input
              type="checkbox"
              checked={value.show_bounding_boxes}
              onChange={(e) => onChange({ ...value, show_bounding_boxes: e.target.checked })}
            />{" "}
            {d.showBoundingBoxes}
          </label>
        </div>

        <div className="det-field-group">
          <strong>{d.fontSizeTitle}</strong>
          <label>
            <input
              type="radio"
              name="det-font-mode"
              checked={!customFont}
              onChange={() => onChange({ ...value, font_size_css_px: null })}
            />{" "}
            {d.fontAuto}
          </label>
          <label>
            <input
              type="radio"
              name="det-font-mode"
              checked={customFont}
              onChange={() => onChange({ ...value, font_size_css_px: 14 })}
            />{" "}
            {d.fontFixed}
          </label>
          {customFont && (
            <label>
              {d.fontValueLabel}{" "}
              <input
                type="number"
                min={MIN_LABEL_FONT_CSS_PX}
                max={MAX_LABEL_FONT_CSS_PX}
                step={1}
                value={value.font_size_css_px!}
                onChange={(e) => {
                  const parsed = Math.round(Number(e.target.value));
                  const clamped = Math.max(
                    MIN_LABEL_FONT_CSS_PX,
                    Math.min(MAX_LABEL_FONT_CSS_PX, parsed || MIN_LABEL_FONT_CSS_PX),
                  );
                  onChange({ ...value, font_size_css_px: clamped });
                }}
              />
            </label>
          )}
        </div>

        <div className="det-banner">{d.banner}</div>
      </div>

      <div className="det-preview-box">
        <strong>{d.previewTitle}</strong>
        <div className="det-preview-stage" aria-label={d.previewAria}>
          {liveFrame?.url && <img src={liveFrame.url} alt={d.previewAlt} />}
          <LiveOverlay metadata={previewMeta} rois={previewRois} locale={locale} displayPrefs={value} />
        </div>
        <div className="det-color-legend" aria-label={d.legendAria}>
          <span className="det-legend-item">
            <span className="det-legend-dot" style={{ backgroundColor: TRACK_HIGHLIGHT_COLORS.normal }} aria-hidden="true" />
            {d.legendNormal}
          </span>
          <span className="det-legend-item">
            <span className="det-legend-dot" style={{ backgroundColor: TRACK_HIGHLIGHT_COLORS.warning }} aria-hidden="true" />
            {d.legendWarning}
          </span>
          <span className="det-legend-item">
            <span className="det-legend-dot" style={{ backgroundColor: TRACK_HIGHLIGHT_COLORS.violation }} aria-hidden="true" />
            {d.legendViolation}
          </span>
        </div>
        <small>{d.previewNote}</small>
      </div>
    </div>
  );
}
