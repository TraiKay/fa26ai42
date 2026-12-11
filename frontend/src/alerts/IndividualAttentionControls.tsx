import { alertMessages } from "../i18n/alertMessages";
import { BellIcon, VolumeOffIcon, VolumeOnIcon } from "../components/Icons";
import type { Locale } from "../i18n/messages";
import { recordName } from "../pages/displayIdentity";
import type { IndividualAttentionSignal, useIndividualAttention } from "./useIndividualAttention";

export function IndividualAttentionControls({attention, onOpen, locale = "vi"}: {
  attention: ReturnType<typeof useIndividualAttention>;
  onOpen: (signal: IndividualAttentionSignal) => void;
  locale?: Locale;
}) {
  const text = alertMessages[locale];
  const soundLabel = attention.soundEnabled ? text.soundOff : text.soundOn;
  return <div className="alert-attention-controls" aria-label={text.attention}>
    <button
      type="button"
      className="secondary-button icon-only-button"
      aria-pressed={attention.soundEnabled}
      aria-label={soundLabel}
      data-tooltip={soundLabel}
      onClick={() => void attention.toggleSound()}
    >
      {attention.soundEnabled ? <VolumeOnIcon /> : <VolumeOffIcon />}
    </button>
    <div className="alert-attention-message" aria-live="polite" aria-atomic="true">
      {attention.notice ? (
        <button
          type="button"
          className="alert-new-critical icon-label-button"
          title={recordName(attention.notice.item.camera_name, attention.notice.item.camera_id, "Camera")}
          onClick={() => { onOpen(attention.notice!); attention.clearNotice(); }}
        >
          <BellIcon size={14} />
          <span>{text.critical}</span>
        </button>
      ) : attention.soundFailed ? (
        <small>{text.soundFailed}</small>
      ) : attention.soundWanted ? (
        <small>{text.soundWanted}</small>
      ) : null}
    </div>
  </div>;
}
