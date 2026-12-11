import { useEffect, useRef } from "react";

import type { ManagedRoi, LiveFrameMetadata } from "../api/client";
import { liveMessages } from "../i18n/liveMessages";
import type { Locale } from "../i18n/messages";
import { roiContains } from "./roiGeometry";
import { objectLabel, zoneDisplayName } from "./displayIdentity";
import { behaviorLabel } from "../behaviors/types";
import type { LiveDisplayPrefs } from "../detection/types";
import {
  ALERT_KIND_HIGHLIGHT_LEVEL,
  BEHAVIOR_BADGE_COLORS,
  maxHighlightLevel,
  ROI_RULE_COLORS,
  TRACK_HIGHLIGHT_COLORS,
  type TrackHighlightLevel,
} from "../theme/detectionColors";

type OverlayLabel = {
  text: string; x: number; y: number; background: string; color: string;
  fontSize?: number;
  connector?: { x: number; y: number; color: string };
};
type LabelRect = { x: number; y: number; w: number; h: number };

function drawLabels(context: CanvasRenderingContext2D, labels: OverlayLabel[], width: number, height: number,
  fontSize: number, padding: number) {
  const placed: Array<{ label: OverlayLabel; rect: LabelRect }> = [];
  const gap = 3;
  const rowOffsets = [0, -1, 1, -2, 2, -3, 3];
  const clamp = (position: number, limit: number) => Math.max(0, Math.min(position, limit));
  for (const label of labels) {
    const labelFontSize = label.fontSize ?? fontSize;
    context.font = `600 ${labelFontSize}px sans-serif`;
    const labelHeight = Math.min(height, labelFontSize + padding * 2);
    const labelWidth = Math.min(width, context.measureText(label.text).width + padding * 2);
    const x = clamp(label.x, width - labelWidth);
    const y = clamp(label.y, height - labelHeight);
    const columns = [...new Set([x, clamp(x + labelWidth + gap, width - labelWidth), clamp(x - labelWidth - gap, width - labelWidth)])];
    const rows = [...new Set(rowOffsets.map(offset => clamp(y + offset * (labelHeight + gap), height - labelHeight)))];
    const rect = rows.flatMap(top => columns.map(left => ({ x: left, y: top, w: labelWidth, h: labelHeight })))
      .find(next => placed.every(({ rect: occupied }) => (
        next.x + next.w <= occupied.x || occupied.x + occupied.w <= next.x
        || next.y + next.h <= occupied.y || occupied.y + occupied.h <= next.y
      )));
    if (!rect) continue;
    placed.push({ label, rect });
    if (label.connector && (rect.x !== x || rect.y !== y)) {
      // Draw connectors before badges so a connector never crosses rendered text.
      const target = label.connector;
      context.strokeStyle = target.color;
      context.beginPath();
      context.moveTo(target.x, target.y);
      context.lineTo(clamp(target.x - rect.x, rect.w) + rect.x, clamp(target.y - rect.y, rect.h) + rect.y);
      context.stroke();
    }
  }

  context.textBaseline = "middle";
  for (const { label, rect } of placed) {
    context.font = `600 ${label.fontSize ?? fontSize}px sans-serif`;
    context.fillStyle = label.background;
    context.fillRect(rect.x, rect.y, rect.w, rect.h);
    context.fillStyle = label.color;
    context.fillText(label.text, rect.x + padding, rect.y + rect.h / 2, Math.max(1, rect.w - padding * 2));
  }
  context.textBaseline = "alphabetic";
}

export function LiveOverlay({ metadata, rois, locale = "vi", confirmedIntrusions, trackHighlights, displayPrefs }: {
  metadata: LiveFrameMetadata; rois: ManagedRoi[]; locale?: Locale;
  confirmedIntrusions?: ReadonlySet<string>;
  trackHighlights?: ReadonlyMap<string, TrackHighlightLevel>;
  displayPrefs?: LiveDisplayPrefs;
}) {
  const text = liveMessages[locale];
  const canvas = useRef<HTMLCanvasElement>(null);
  const history = useRef<{ session: string; sequence: number; tracks: Map<string, Array<[number, number]>> }>({
    session: "", sequence: -1, tracks: new Map()
  });
  const { width, height } = metadata.source;

  useEffect(() => {
    const context = canvas.current?.getContext("2d");
    if (!context) return;
    context.clearRect(0, 0, width, height);
    context.lineWidth = Math.max(2, width / 480);
    const scale = Math.min((canvas.current!.clientWidth || width) / width, (canvas.current!.clientHeight || height) / height);
    const ordinaryFontSize = Math.max(14, 13 / scale);
    const compactLabels = confirmedIntrusions !== undefined;
    const stickyActive = trackHighlights !== undefined || compactLabels;
    const fontSize = compactLabels ? Math.max(10 / scale, ordinaryFontSize * 0.8) : ordinaryFontSize;
    const padding = compactLabels ? 3.2 : 4;
    context.font = `600 ${fontSize}px sans-serif`;
    const showTrackLabel = displayPrefs ? displayPrefs.show_track_label : true;
    const showBoundingBoxes = displayPrefs ? displayPrefs.show_bounding_boxes : true;
    const trackLabelFontSize = displayPrefs?.font_size_css_px != null
      ? Math.max(10 / scale, displayPrefs.font_size_css_px / scale)
      : fontSize;
    const identityLabels: OverlayLabel[] = [];
    const behaviorLabels: OverlayLabel[] = [];
    const zoneLabels: OverlayLabel[] = [];
    for (const roi of rois) {
      if (!roi.enabled) continue;
      context.strokeStyle = ROI_RULE_COLORS[roi.rule_type];
      context.fillStyle = ROI_RULE_COLORS[roi.rule_type];
      const { mode, width: roiWidth, height: roiHeight } = roi.coordinate_space;
      const scaleX = mode === "normalized" ? width : width / roiWidth;
      const scaleY = mode === "normalized" ? height : height / roiHeight;
      // The ROI API guarantees a polygon with at least three vertices.
      const [[firstX, firstY], ...vertices] = roi.polygon;
      context.beginPath();
      context.moveTo(firstX * scaleX, firstY * scaleY);
      for (const [x, y] of vertices) context.lineTo(x * scaleX, y * scaleY);
      context.closePath();
      context.stroke();
      zoneLabels.push({
        text: zoneDisplayName(roi.name, roi.public_id, locale),
        x: firstX * scaleX, y: firstY * scaleY - fontSize - padding * 2,
        color: "#ffffff", background: "#18202d",
      });
    }

    if (history.current.session !== metadata.camera_session_id) {
      history.current = { session: metadata.camera_session_id, sequence: -1, tracks: new Map() };
    }
    const visible = new Set(metadata.objects.map((object) => object.canonical_track_id));
    const highlighted = new Set<string>();
    for (const item of metadata.behaviors ?? []) {
      const {x1,y1,x2,y2} = item.bbox;
      context.strokeStyle = TRACK_HIGHLIGHT_COLORS.warning;
      context.lineWidth = Math.max(4, width / 240);
      if (showBoundingBoxes) context.strokeRect(x1,y1,x2-x1,y2-y1);
      context.lineWidth = Math.max(2,width / 480);
      behaviorLabels.push({
        text: behaviorLabel(item, locale),
        x: x1, y: y2 + 4,
        background: BEHAVIOR_BADGE_COLORS.background,
        color: BEHAVIOR_BADGE_COLORS.text,
        connector: { x: x1, y: y2, color: TRACK_HIGHLIGHT_COLORS.warning },
      });
      for (const personId of item.person_track_ids) highlighted.add(personId);
      if (item.vehicle_track_id) highlighted.add(item.vehicle_track_id);
    }
    for (const id of history.current.tracks.keys()) {
      if (!visible.has(id)) history.current.tracks.delete(id);
    }
    const objects = [...metadata.objects].sort((a, b) => a.canonical_track_id.localeCompare(b.canonical_track_id));
    for (const object of objects) {
      const { x1, y1, x2, y2 } = object.bbox;
      const point = object.foot_point;
      const match = rois.find((roi) => roi.enabled
        && (roi.rule_type === "restricted" ? roi.groups_forbidden : roi.groups_watched).includes(object.group)
        && roiContains(roi, point, width, height));
      const sameSession = object.canonical_track_id.startsWith(metadata.camera_session_id + ":");
      const stickyLevel = sameSession
        ? maxHighlightLevel(
            trackHighlights?.get(object.canonical_track_id),
            confirmedIntrusions?.has(object.canonical_track_id) ? "violation" : undefined,
          )
        : "normal";
      const matchedRule = stickyActive ? undefined : match?.rule_type;
      const matchedLevel = matchedRule ? ALERT_KIND_HIGHLIGHT_LEVEL[matchedRule] : undefined;
      const behaviorLevel = highlighted.has(object.canonical_track_id) ? "warning" : undefined;
      const color = TRACK_HIGHLIGHT_COLORS[
        maxHighlightLevel(stickyLevel, maxHighlightLevel(matchedLevel, behaviorLevel))
      ];
      context.strokeStyle = color;
      context.fillStyle = color;
      const trail = history.current.tracks.get(object.canonical_track_id) ?? [];
      if (history.current.sequence !== metadata.frame_sequence) {
        trail.push([point.x, point.y]);
        if (trail.length > 20) trail.shift();
        history.current.tracks.set(object.canonical_track_id, trail);
      }
      context.beginPath();
      trail.forEach(([x, y], index) => {
        if (index === 0) context.moveTo(x, y);
        else context.lineTo(x, y);
      });
      context.stroke();
      if (showBoundingBoxes) context.strokeRect(x1, y1, x2 - x1, y2 - y1);
      if (showTrackLabel) identityLabels.push({
        text: objectLabel(object.semantic_class ?? object.class_name, object.canonical_track_id, locale),
        x: x1, y: y1 - trackLabelFontSize - padding * 2, background: "#18202d", color: "#ffffff",
        fontSize: trackLabelFontSize,
        connector: { x: x1, y: y1, color },
      });
      if (match) zoneLabels.push({
        text: `${text.insideRoi} · ${zoneDisplayName(match.name, match.public_id, locale)}`,
        x: x1, y: y2 + 4, background: "#18202d", color: "#ffffff",
      });
    }
    drawLabels(context, [...identityLabels, ...behaviorLabels, ...zoneLabels], width, height, fontSize, padding);
    history.current.sequence = metadata.frame_sequence;
  }, [
    metadata, rois, width, height, locale, text, confirmedIntrusions, trackHighlights,
    displayPrefs?.show_track_label, displayPrefs?.show_bounding_boxes, displayPrefs?.font_size_css_px,
  ]);

  return <canvas ref={canvas} className="live-camera-overlay" width={width} height={height}
    aria-label={text.overlay} />;
}
