import { alertMessages } from "../i18n/alertMessages";
import type { Locale } from "../i18n/messages";
import { recordName } from "../pages/displayIdentity";
import type { IndividualAttentionSignal, useIndividualAttention } from "./useIndividualAttention";

export function IndividualAttentionControls({attention, onOpen, locale = "vi"}: {
  attention: ReturnType<typeof useIndividualAttention>;
  onOpen: (signal: IndividualAttentionSignal) => void;
  locale?: Locale;
}) {
  const text = alertMessages[locale];
  return <div className="alert-attention-controls" aria-label={text.attention}>
    <button type="button" className="secondary-button" aria-pressed={attention.soundEnabled}
      onClick={() => void attention.toggleSound()}>{attention.soundEnabled ? text.soundOff : text.soundOn}</button>
    <div className="alert-attention-message" aria-live="polite" aria-atomic="true">
      {attention.notice ? <button type="button" className="alert-new-critical"
        title={recordName(attention.notice.item.camera_name, attention.notice.item.camera_id, "Camera")}
        onClick={() => { onOpen(attention.notice!); attention.clearNotice(); }}>{text.critical}</button>
        : <small>{attention.soundFailed ? text.soundFailed : attention.soundEnabled ? text.soundEnabled
          : attention.soundWanted ? text.soundWanted : text.soundDisabled}</small>}
    </div>
  </div>;
}
