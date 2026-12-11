import { useEffect, useRef, useState } from "react";
import { apiClient, type SecurityEvent } from "../api/client";
import { alertMessages } from "../i18n/alertMessages";
import type { Locale } from "../i18n/messages";
import { EvidenceImage } from "./Evidence";

export function GroupThumbnail({
  eventId,
  subjectType = "security_event",
  locale = "vi",
}: {
  eventId: string;
  subjectType?: "security_event" | "behavior_occurrence";
  locale?: Locale;
}) {
  const ref = useRef<HTMLSpanElement>(null);
  const [visible, setVisible] = useState(false);
  const [event, setEvent] = useState<SecurityEvent>();
  const [behaviorUrl, setBehaviorUrl] = useState<{ id: string; url: string }>();

  useEffect(() => {
    if (typeof IntersectionObserver === "undefined") {
      setVisible(true);
      return;
    }
    const observer = new IntersectionObserver((entries) => {
      if (entries.some((entry) => entry.isIntersecting)) {
        setVisible(true);
        observer.disconnect();
      }
    });
    observer.observe(ref.current!);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    if (!visible || subjectType !== "security_event") return;
    const controller = new AbortController();
    void apiClient
      .getEvent(eventId, controller.signal)
      .then((item) => {
        if (!controller.signal.aborted) setEvent(item);
      })
      .catch(() => {});
    return () => controller.abort();
  }, [eventId, subjectType, visible]);

  useEffect(() => {
    if (!visible || subjectType !== "behavior_occurrence") return;
    const controller = new AbortController();
    let objectUrl: string | undefined;
    void apiClient
      .getBehaviorMedia(eventId, "snapshot", controller.signal)
      .then((blob) => {
        if (!controller.signal.aborted) {
          objectUrl = URL.createObjectURL(blob);
          setBehaviorUrl({ id: eventId, url: objectUrl });
        }
      })
      .catch(() => {});
    return () => {
      controller.abort();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [eventId, subjectType, visible]);

  if (subjectType === "behavior_occurrence") {
    return (
      <span className="alert-row-visual" ref={ref} aria-hidden="true">
        {behaviorUrl?.id === eventId ? (
          <div className="alert-evidence is-thumbnail">
            <img src={behaviorUrl.url} alt="" />
          </div>
        ) : (
          <span className="alert-thumb-placeholder">{alertMessages[locale].image}</span>
        )}
      </span>
    );
  }

  return (
    <span className="alert-row-visual" ref={ref} aria-hidden="true">
      {event?.event_id === eventId ? (
        <EvidenceImage
          eventId={eventId}
          evidence={event.metadata?.attributes?.evidence}
          cropPath={event.snapshot_path}
          thumbnail
          locale={locale}
        />
      ) : (
        <span className="alert-thumb-placeholder">{alertMessages[locale].image}</span>
      )}
    </span>
  );
}
