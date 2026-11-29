import { useEffect, useRef, useState } from "react";

import { ApiError, apiClient, type HandlingAction, type SecurityEvent } from "../api/client";

import { EventIdentifiers, useEventIdentity } from "./EventIdentity";
import { eventTime } from "./displayIdentity";
import { EventEvidence } from "../alerts/Evidence";
import { alertEventLabels, alertMessages, alertRiskLabels } from "../i18n/alertMessages";
import { eventHandlingLabels, eventMessages } from "../i18n/eventMessages";
import { liveMessages } from "../i18n/liveMessages";
import type { Locale } from "../i18n/messages";
const transitions: Record<SecurityEvent["handling_status"], HandlingAction[]> = {
  new: ["acknowledged", "resolved", "false_alarm", "dismissed"],
  acknowledged: ["resolved", "false_alarm", "dismissed"],
  resolved: [],
  dismissed: [],
  false_alarm: []
};
function EventSnapshot({ eventId, locale }: { eventId: string; locale: Locale }) {
  const text = eventMessages[locale];
  const [url, setUrl] = useState<string>();
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    let objectUrl: string | undefined;
    void apiClient.getEventSnapshot(eventId, signal).then((blob) => {
      if (signal.aborted) return;
      objectUrl = URL.createObjectURL(blob);
      setUrl(objectUrl);
    }).catch(() => {
      if (!signal.aborted) setFailed(true);
    });
    return () => {
      controller.abort();
      if (objectUrl !== undefined) URL.revokeObjectURL(objectUrl);
    };
  }, [eventId]);

  if (failed) return <p>{text.snapshotError}</p>;
  if (url === undefined) return <p>{text.snapshotLoading}</p>;
  return <img className="event-snapshot" src={url} alt={text.snapshotAlt} onError={() => setFailed(true)} />;
}

function EventFacts({ event, locale }: { event: SecurityEvent; locale: Locale }) {
  const identity = useEventIdentity(event, locale);
  const text = eventMessages[locale];
  const handling = event.handling_status === "dismissed" ? text.dismissedState : eventHandlingLabels[locale][event.handling_status];
  return <dl className="event-facts">
    <dt>{text.eventCode}</dt><dd>{identity.code}</dd>
    <dt>{text.started}</dt><dd><time dateTime={event.started_at}>{eventTime(event.started_at, locale)}</time></dd>
    <dt>{liveMessages[locale].camera}</dt><dd>{identity.camera}</dd>
    <dt>{text.roi}</dt><dd>{identity.roi}</dd>
    <dt>{text.object}</dt><dd>{identity.object}</dd>
    <dt>{text.risk}</dt><dd className="risk-badge" data-risk={event.risk_level}>{alertRiskLabels[locale][event.risk_level]}</dd>
    <dt>{text.lifecycle}</dt><dd>{text[event.status]}</dd>
    <dt>{text.handling}</dt><dd>{handling}</dd>
    {event.handling_note && <><dt>{text.savedNote}</dt><dd>{event.handling_note}</dd></>}
  </dl>;
}

export function EventDetail({ id, onUpdate, locale = "vi" }: { id: string; onUpdate: (event: SecurityEvent) => void; locale?: Locale }) {
  const text = eventMessages[locale];
  const alertText = alertMessages[locale];
  const actions: Record<HandlingAction, string> = {
    acknowledged: text.acknowledge, resolved: text.resolve, dismissed: text.dismiss, false_alarm: alertText.falseAlarm
  };
  const [event, setEvent] = useState<SecurityEvent | null>(null);
  const [note, setNote] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [error, setError] = useState<"detailError"|"detailConflict"|"detailUncertain">();
  const [saving, setSaving] = useState(false);
  const patch = useRef<AbortController | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    void apiClient.getEvent(id, signal).then((item) => {
      if (signal.aborted) return;
      setEvent(item);
      onUpdate(item);
    }).catch(() => {
      if (!signal.aborted) setError("detailError");
    });
    return () => {
      controller.abort();
      patch.current?.abort();
    };
  }, [id, attempt, onUpdate]);

  function reload() {
    setError(undefined);
    setEvent(null);
    setAttempt((value) => value + 1);
  }

  async function save(status: HandlingAction) {
    const controller = new AbortController();
    patch.current = controller;
    const { signal } = controller;
    setSaving(true);
    try {
      const updated = await apiClient.updateEventHandling(id, status, note.trim() || null, signal);
      if (signal.aborted) return;
      setEvent(updated);
      setNote("");
      onUpdate(updated);
    } catch (caught) {
      if (signal.aborted) return;
      setError(caught instanceof ApiError && caught.status === 409
        ? "detailConflict" : "detailUncertain");
    } finally {
      if (!signal.aborted) setSaving(false);
    }
  }

  return (
    <section className="event-detail" aria-label={text.detail}>
      <h2>{text.detail}</h2>
      {error && (
        <>
          <p role="alert">{text[error]}</p>
          <button type="button" className="secondary-button" onClick={reload}>{text.reloadDetail}</button>
        </>
      )}
      {event === null && !error && <p role="status">{text.detailLoading}</p>}
      {event && (
        <>
          <h3>{alertEventLabels[locale][event.event_type]}</h3>
          <EventFacts event={event} locale={locale} />
          <EventIdentifiers event={event} locale={locale} />
          <h3>{text.snapshot}</h3>
          {event.snapshot_path
            ? event.metadata?.attributes?.evidence ? <EventEvidence event={event} locale={locale}/> : <EventSnapshot key={event.snapshot_path} eventId={event.event_id} locale={locale}/>
            : <p>{text.snapshotMissing}</p>}
          {transitions[event.handling_status].length === 0 ? <p>{text.terminal}</p> : (
            <fieldset disabled={saving || Boolean(error)}>
              <legend>{text.handleEvent}</legend>
              <label className="event-note">
                {alertText.note}
                <textarea value={note} maxLength={2000} rows={3}
                  onChange={(input) => setNote(input.target.value)} />
              </label>
              <div className="event-actions">
                {transitions[event.handling_status].map((status) => (
                  <button type="button" key={status} className="secondary-button"
                    onClick={() => void save(status)}>{actions[status]}</button>
                ))}
              </div>
            </fieldset>
          )}
          {saving && <p role="status">{alertText.savingStatus}</p>}
        </>
      )}
    </section>
  );
}

