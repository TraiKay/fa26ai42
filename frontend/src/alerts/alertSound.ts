import { attentionConfig } from "./attentionConfig";

// Full group UUID, shared only within this browser tab to suppress navigation duplicates.
const lastPlayed=new Map<string,number>();
export const soundPreferenceKey="fa26ai42.alertSound";
export function readSoundPreference() {
  try {return localStorage.getItem(soundPreferenceKey) === "on";} catch {return false;}
}
export function saveSoundPreference(enabled:boolean) {
  try {localStorage.setItem(soundPreferenceKey,enabled ? "on" : "off");} catch { /* Private/storage-disabled browser: page-local choice still works. */ }
}
export class AlertSound {
  private context:AudioContext|undefined;
  async enable() {
    try {
      if(!window.AudioContext) return false;
      this.context ??= new AudioContext();
      await this.context.resume();
      return this.context.state === "running";
    } catch {return false;}
  }
  play(groupId:string) {
    const context=this.context;
    if(context?.state !== "running") return false;
    const now=Date.now();
    for(const [id,time] of lastPlayed) if(now-time>=attentionConfig.soundMinIntervalMs) lastPlayed.delete(id);
    if(lastPlayed.has(groupId)) return true;
    try {
      const oscillator=context.createOscillator(),gain=context.createGain();
      oscillator.connect(gain);gain.connect(context.destination);
      gain.gain.setValueAtTime(.12,context.currentTime);
      gain.gain.exponentialRampToValueAtTime(.001,context.currentTime+.18);
      oscillator.onended=()=>{oscillator.disconnect();gain.disconnect();};
      oscillator.start();oscillator.stop(context.currentTime+.2);
      lastPlayed.set(groupId,now);
      return true;
    } catch {return false;}
  }
  close() {
    void this.context?.close().catch(()=>{});
    this.context=undefined;
  }
}
