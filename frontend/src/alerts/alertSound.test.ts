import { afterEach, expect, it, vi } from "vitest";
import { AlertSound,readSoundPreference,saveSoundPreference } from "./alertSound";

afterEach(()=>{vi.unstubAllGlobals();vi.useRealTimers();});
it("requires explicit activation, rate limits each full group ID and releases audio resources",async()=>{
  vi.useFakeTimers();vi.setSystemTime(100000);
  const oscillator={connect:vi.fn(),start:vi.fn(),stop:vi.fn(),disconnect:vi.fn(),onended:null as null|(()=>void)};
  const gain={connect:vi.fn(),disconnect:vi.fn(),gain:{setValueAtTime:vi.fn(),exponentialRampToValueAtTime:vi.fn()}};
  const context={state:"running",currentTime:0,destination:{},resume:vi.fn(),close:vi.fn().mockResolvedValue(undefined),
    createOscillator:()=>oscillator,createGain:()=>gain};
  const construct=vi.fn(function(){return context;});vi.stubGlobal("AudioContext",construct);
  const sound=new AlertSound();expect(sound.play("group-rate-a")).toBe(false);expect(construct).not.toHaveBeenCalled();
  expect(await sound.enable()).toBe(true);
  expect(sound.play("group-rate-a")).toBe(true);
  expect(sound.play("group-rate-a")).toBe(true);expect(oscillator.start).toHaveBeenCalledTimes(1);
  expect(sound.play("group-rate-b")).toBe(true);expect(oscillator.start).toHaveBeenCalledTimes(2);
  await vi.advanceTimersByTimeAsync(5000);sound.play("group-rate-a");expect(oscillator.start).toHaveBeenCalledTimes(3);
  oscillator.onended!();expect(gain.disconnect).toHaveBeenCalled();
  sound.close();expect(context.close).toHaveBeenCalled();
});
it("handles unsupported and browser-blocked audio without throwing",async()=>{
  vi.stubGlobal("AudioContext",undefined);const sound=new AlertSound();expect(await sound.enable()).toBe(false);sound.close();
  vi.stubGlobal("AudioContext",vi.fn(function(){throw Error("blocked");}));expect(await sound.enable()).toBe(false);
});
it("storage and suspended/failed playback remain safe; close rejection is consumed",async()=>{
  const read=vi.spyOn(Storage.prototype,"getItem").mockImplementation(()=>{throw Error();});expect(readSoundPreference()).toBe(false);read.mockRestore();
  const write=vi.spyOn(Storage.prototype,"setItem").mockImplementation(()=>{throw Error();});saveSoundPreference(true);write.mockRestore();
  const context={state:"suspended",resume:vi.fn().mockResolvedValue(undefined),close:vi.fn().mockRejectedValue(new Error()),createOscillator:()=>{throw Error();}};
  vi.stubGlobal("AudioContext",vi.fn(function(){return context;}));const sound=new AlertSound();expect(await sound.enable()).toBe(false);
  expect(sound.play("blocked")).toBe(false);context.state="running";expect(sound.play("failed")).toBe(false);sound.close();await Promise.resolve();
});

it("persists the explicit off preference without enabling playback",()=>{
  saveSoundPreference(false);
  expect(localStorage.getItem("fa26ai42.alertSound")).toBe("off");
  expect(readSoundPreference()).toBe(false);
});
