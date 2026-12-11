import { useEffect, useId, useRef, useState } from "react";

import type { ManagedCamera } from "../api/client";
import { useLocale } from "../i18n/LocaleContext";
import { streamMessages } from "../i18n/streamMessages";

export type StreamCameraPickerProps = {
  cameras: ManagedCamera[];
  initialSelectedIds: string[];
  maxSelections: 4 | 8;
  confirmLabel: string;
  onConfirm: (selectedIds: string[]) => void;
  onCancel: () => void;
};

export function StreamCameraPicker({
  cameras,
  initialSelectedIds,
  maxSelections,
  confirmLabel,
  onConfirm,
  onCancel,
}: StreamCameraPickerProps) {
  const { locale } = useLocale();
  const text = streamMessages[locale];
  const titleId = useId();
  const firstCheckboxRef = useRef<HTMLInputElement>(null);
  const [selectedIds, setSelectedIds] = useState<string[]>(() => {
    const valid = new Set(cameras.map((camera) => camera.public_id));
    return initialSelectedIds.filter((id) => valid.has(id)).slice(0, maxSelections);
  });

  useEffect(() => {
    firstCheckboxRef.current?.focus();
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        onCancel();
      }
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [onCancel]);

  function toggleCamera(cameraId: string) {
    setSelectedIds((current) => (
      current.includes(cameraId)
        ? current.filter((id) => id !== cameraId)
        : [...current, cameraId].slice(0, maxSelections)
    ));
  }

  const atLimit = selectedIds.length >= maxSelections;

  return (
    <div
      className="stream-picker-backdrop"
      role="presentation"
      onClick={(event) => {
        if (event.target === event.currentTarget) {
          onCancel();
        }
      }}
    >
      <div className="stream-picker-dialog" role="dialog" aria-modal="true" aria-labelledby={titleId}>
        <div className="stream-picker-header">
          <h2 id={titleId}>{maxSelections === 4 ? text.pickerTitle4 : text.pickerTitle8}</h2>
          <p className="stream-picker-summary">
            {text.selectedSummary(selectedIds.length, maxSelections)} · {text.pickerHint}
          </p>
        </div>
        <div className="stream-picker-list">
          {cameras.map((camera, index) => {
            const checked = selectedIds.includes(camera.public_id);
            return (
              <label className="stream-picker-item" key={camera.public_id}>
                <input
                  ref={index === 0 ? firstCheckboxRef : undefined}
                  type="checkbox"
                  checked={checked}
                  disabled={!checked && atLimit}
                  onChange={() => toggleCamera(camera.public_id)}
                />
                <span>{camera.name}</span>
              </label>
            );
          })}
        </div>
        {atLimit && (
          <p className="stream-picker-limit" role="status">
            {text.pickerLimitReached}
          </p>
        )}
        <div className="stream-picker-footer">
          <button type="button" className="secondary-button" onClick={onCancel}>
            {text.cancel}
          </button>
          <button
            type="button"
            className="primary-button"
            disabled={selectedIds.length === 0}
            onClick={() => onConfirm(selectedIds)}
          >
            {confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}
