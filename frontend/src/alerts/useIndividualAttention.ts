import { useCallback, useEffect, useRef, useState } from "react";
import { AlertSound, readSoundPreference, saveSoundPreference } from "./alertSound";
import { attentionConfig } from "./attentionConfig";
import { alertKey, type AlertItem } from "./individualTypes";
import { useAlerts } from "./useAlerts";

export interface IndividualAttentionSignal { item: AlertItem }

/** Hydration is silent; new persisted subjects are signalled once per page lifetime. */
export class IndividualAttentionTracker {
  private hydrated = false;
  private seen = new Set<string>();

  reconcile(items: AlertItem[], _asOf: string): AlertItem[] {
    const initial = !this.hydrated;
    this.hydrated = true;
    const fresh: AlertItem[] = [];
    for (const item of items) {
      const key = alertKey(item);
      if (this.seen.has(key)) continue;
      this.seen.add(key);
      if (!initial && !item.hidden &&
          (item.handling_status === "new" || item.handling_status === "acknowledged") &&
          (item.risk_level === "HIGH" || item.risk_level === "CRITICAL")) fresh.push(item);
    }
    return fresh;
  }
}

export function useIndividualAttention(cameraIds?: string[]) {
  const feed = useAlerts({ chip: "high" }, true);
  const tracker = useRef(new IndividualAttentionTracker());
  const [notice, setNotice] = useState<IndividualAttentionSignal>();
  const [pulses, setPulses] = useState<Record<string, IndividualAttentionSignal>>({});
  const [soundEnabled, setSoundEnabled] = useState(false);
  const [soundWanted, setSoundWanted] = useState(readSoundPreference);
  const [soundFailed, setSoundFailed] = useState(false);
  const audio = useRef<AlertSound | null>(null);
  const timers = useRef(new Set<number>());
  const mounted = useRef(false);
  const allowed = useRef(cameraIds); allowed.current = cameraIds;

  useEffect(() => {
    mounted.current = true;
    audio.current = new AlertSound();
    return () => {
      mounted.current = false;
      audio.current?.close();
      for (const timer of timers.current) window.clearTimeout(timer);
      timers.current.clear();
    };
  }, []);

  useEffect(() => {
    if (!feed.items || !feed.counts) return;
    for (const item of tracker.current.reconcile(feed.items, feed.counts.as_of)) {
      if (allowed.current && !allowed.current.includes(item.camera_id)) continue;
      const signal = { item };
      setPulses(previous => ({ ...previous, [item.camera_id]: signal }));
      const timer = window.setTimeout(() => {
        timers.current.delete(timer);
        setPulses(previous => {
          if (previous[item.camera_id]?.item.subject_id !== item.subject_id ||
              previous[item.camera_id]?.item.subject_type !== item.subject_type) return previous;
          const next = { ...previous }; delete next[item.camera_id]; return next;
        });
      }, attentionConfig.flashMs);
      timers.current.add(timer);
      if (item.risk_level === "CRITICAL") setNotice(signal);
      if (soundEnabled && !audio.current?.play(alertKey(item))) {
        setSoundFailed(true); setSoundEnabled(false);
      }
    }
    setNotice(previous => previous && !feed.items!.some(item => alertKey(item) === alertKey(previous.item)) ? undefined : previous);
  }, [feed.items, feed.counts, soundEnabled]);

  const toggleSound = useCallback(async () => {
    const wanted = !soundEnabled;
    setSoundWanted(wanted); saveSoundPreference(wanted); setSoundFailed(false);
    if (!wanted) { audio.current?.close(); setSoundEnabled(false); return; }
    const success = await audio.current!.enable();
    if (!mounted.current) return;
    setSoundEnabled(success); setSoundFailed(!success);
  }, [soundEnabled]);

  return { notice, pulses, soundEnabled, soundWanted, soundFailed, toggleSound,
    clearNotice: () => setNotice(undefined) };
}
