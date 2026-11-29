import { useEffect, useRef, useState, type FormEvent } from "react";

import {
  apiClient, ApiError, type AlertChannel, type AlertChannelChange, type AlertChannelType,
  type AlertDeliveryPage,
} from "../api/client";
import { cameraMessages } from "../i18n/cameraMessages";
import { deliveryLabels } from "../i18n/eventMessages";
import { countLabel } from "../i18n/liveMessages";
import { useLocale } from "../i18n/LocaleContext";
import { settingsMessages } from "../i18n/settingsMessages";
import { eventTime } from "./displayIdentity";

const channelLabels: Record<AlertChannelType, string> = {
  dashboard: "Dashboard", telegram: "Telegram", email: "Gmail SMTP",
};
const channelDeliveryLabels = {
  vi: { ...deliveryLabels.vi, rate_limited: settingsMessages.vi.channel.quota },
  en: { ...deliveryLabels.en, rate_limited: settingsMessages.en.channel.quota }
};

type Panel =
  | { mode: "create" }
  | { mode: "edit" | "test" | "history"; channel: AlertChannel };

function ChannelEditor({ channel, busy, onSave, onClose }: {
  channel?: AlertChannel;
  busy: boolean;
  onSave: (change: AlertChannelChange) => void;
  onClose: () => void;
}) {
  const { locale } = useLocale();
  const text = settingsMessages[locale].channel;
  const controls = cameraMessages[locale];
  const [invalid, setInvalid] = useState(false);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const name = String(data.get("name")).trim();
    if (!name) {
      setInvalid(true);
      return;
    }
    setInvalid(false);
    const change: AlertChannelChange = { name, enabled: data.has("enabled") };
    if (!channel) change.channel_type = data.get("type") as AlertChannelType;
    onSave(change);
  }

  return <form className="camera-editor" onSubmit={submit}>
    <h2>{channel ? `${text.editTitle} ${channel.name}` : text.addTitle}</h2>
    {invalid && <p role="alert">{text.missingName}</p>}
    <fieldset disabled={busy}>
      <label>{text.name}<input name="name" defaultValue={channel?.name} maxLength={200} /></label>
      {channel ? <p>{text.type} {channelLabels[channel.channel_type]}</p> : (
        <label>{text.type}<select name="type">
          {Object.entries(channelLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select></label>
      )}
      <label><input name="enabled" type="checkbox" defaultChecked={channel?.enabled ?? true} /> {text.enable}</label>
      <div className="event-actions">
        <button type="submit" className="primary-button">{text.save}</button>
        <button type="button" className="secondary-button" onClick={onClose}>{controls.cancel}</button>
      </div>
    </fieldset>
  </form>;
}

function DeliveryHistory({ channel, onClose }: { channel: AlertChannel; onClose: () => void }) {
  const { locale } = useLocale();
  const text = settingsMessages[locale].channel;
  const [request, setRequest] = useState<{ before: string | null }>({ before: null });
  const [page, setPage] = useState<AlertDeliveryPage | null | false>(null);
  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    void apiClient.listAlertDeliveries(channel.public_id, request.before, signal).then((data) => {
      if (!signal.aborted) setPage(data);
    }).catch(() => {
      if (!signal.aborted) setPage(false);
    });
    return () => controller.abort();
  }, [channel.public_id, request]);

  function load(before: string | null) {
    setPage(null);
    setRequest({ before });
  }

  return <section aria-label={text.deliveryHistory}>
    <h2>{text.historyOf} {channel.name}</h2>
    <div className="event-actions">
      <button type="button" className="secondary-button" onClick={() => load(null)}>{text.reloadHistory}</button>
      <button type="button" className="secondary-button" onClick={onClose}>{text.closeHistory}</button>
    </div>
    {page === null && <p role="status">{text.historyLoading}</p>}
    {page === false && <p role="alert">{text.historyFailed}</p>}
    {page && (page.items.length === 0 ? <p>{text.historyEmpty}</p> : (
      <ul className="camera-list" aria-label={text.deliveries}>
        {page.items.map((delivery) => (
          <li key={delivery.delivery_ref}>
            <strong>{delivery.event_id ? <a href={`/events?event=${encodeURIComponent(delivery.event_id)}`}>{text.event} {delivery.event_id}</a>
              : delivery.occurrence_id ? <a href={`/events?view=behaviors&occurrence=${encodeURIComponent(delivery.occurrence_id)}`}>{locale === "vi" ? "Hành vi" : "Behavior"} {delivery.occurrence_id}</a>
              : text.testDelivery}</strong>
            <span>{channelDeliveryLabels[locale][delivery.status]} · {countLabel(delivery.attempt_count, "attempt", locale)}</span>
            <time dateTime={delivery.created_at}>{eventTime(delivery.created_at, locale)}</time>
            {delivery.last_error_code && <span>{text.resultCode} {delivery.last_error_code}</span>}
          </li>
        ))}
      </ul>
    ))}
    {page && page.next_cursor !== null && <button type="button" className="secondary-button"
      onClick={() => load(page.next_cursor)}>{text.older}</button>}
  </section>;
}

export function AlertAdminPage() {
  const { locale } = useLocale();
  const { channel: text, common } = settingsMessages[locale];
  const controls = cameraMessages[locale];
  const [channels, setChannels] = useState<AlertChannel[] | null | false>(null);
  const [panel, setPanel] = useState<Panel>();
  const [attempt, setAttempt] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<"disabled" | "duplicate" | "uncertain">();
  const [queued, setQueued] = useState(false);
  const mutation = useRef<AbortController>(null);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    void apiClient.listAlertChannels(signal).then((data) => {
      if (!signal.aborted) setChannels(data);
    }).catch(() => {
      if (!signal.aborted) setChannels(false);
    });
    return () => {
      controller.abort();
      mutation.current?.abort();
    };
  }, [attempt]);

  function open(next?: Panel) {
    setError(undefined);
    setQueued(false);
    setPanel(next);
  }

  async function mutate<T>(conflict: "disabled" | "duplicate", operation: (signal: AbortSignal) => Promise<T>, onSuccess: (result: T) => void) {
    const controller = new AbortController();
    mutation.current = controller;
    const { signal } = controller;
    setError(undefined);
    setBusy(true);
    try {
      const result = await operation(signal);
      if (!signal.aborted) onSuccess(result);
    } catch (caught) {
      if (!signal.aborted) {
        setError(caught instanceof ApiError && caught.status === 409 ? conflict : "uncertain");
        setPanel(undefined);
      }
    } finally {
      if (!signal.aborted) setBusy(false);
    }
  }

  return <section className="page-section">
    <p className="eyebrow">{common.admin}</p>
    <h1>{text.title}</h1>
    <p>{text.setup}</p>
    <div className="event-actions">
      <button type="button" className="secondary-button" disabled={busy || !channels}
        onClick={() => open({ mode: "create" })}>{text.add}</button>
      <button type="button" className="secondary-button" disabled={busy || channels === null}
        onClick={() => { open(); setChannels(null); setAttempt((value) => value + 1); }}>{controls.reload}</button>
    </div>
    {channels === null && <p role="status">{text.loading}</p>}
    {channels === false && <p role="alert">{text.loadFailed}</p>}
    {busy && <p role="status">{text.busy}</p>}
    {queued && <p role="status">{text.testQueued}</p>}
    {error && <p role="alert">{text[error]}</p>}
    {channels && (channels.length === 0 ? <p>{text.empty}</p> : (
      <ul className="camera-list" aria-label={text.list}>
        {channels.map((channel) => <li key={channel.public_id}>
          <strong>{channel.name}</strong>
          <span>{channelLabels[channel.channel_type]} · {channel.enabled ? controls.enabled : controls.disabled}</span>
          <div className="event-actions">
            <button type="button" className="secondary-button" disabled={busy}
              aria-label={`${controls.edit} ${channel.name}`} onClick={() => open({ mode: "edit", channel })}>{controls.edit}</button>
            <button type="button" className="secondary-button" disabled={busy || !channel.enabled}
              aria-label={`${text.test} ${channel.name}`} onClick={() => open({ mode: "test", channel })}>{text.test}</button>
            <button type="button" className="secondary-button" disabled={busy}
              aria-label={`${text.history} ${channel.name}`} onClick={() => open({ mode: "history", channel })}>{text.history}</button>
          </div>
        </li>)}
      </ul>
    ))}
    {panel?.mode === "history" && <DeliveryHistory key={panel.channel.public_id}
      channel={panel.channel} onClose={() => open()} />}
    {panel?.mode === "test" && <section aria-label={text.confirmTest}>
      <h2>{text.testVia} {panel.channel.name}?</h2>
      <p>{text.testBody}</p>
      <div className="event-actions">
        <button type="button" className="primary-button" disabled={busy}
          onClick={() => void mutate("disabled", (signal) => apiClient.queueAlertTest(panel.channel.public_id, signal), () => {
            open({ mode: "history", channel: panel.channel });
            setQueued(true);
          })}>{text.confirmTest}</button>
        <button type="button" className="secondary-button" disabled={busy} onClick={() => open()}>{controls.cancel}</button>
      </div>
    </section>}
    {channels && panel && (panel.mode === "create" || panel.mode === "edit") && (
      <ChannelEditor key={panel.mode === "edit" ? panel.channel.public_id : "new"}
        channel={panel.mode === "edit" ? panel.channel : undefined} busy={busy} onClose={() => open()}
        onSave={(change) => {
          const id = panel.mode === "edit" ? panel.channel.public_id : undefined;
          void mutate("duplicate", (signal) => apiClient.saveAlertChannel(id, change, signal), (saved) => {
            setChannels(id ? channels.map((channel) => channel.public_id === id ? saved : channel) : [...channels, saved]);
            open();
          });
        }} />
    )}
  </section>;
}
