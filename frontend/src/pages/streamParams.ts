import type { ManagedCamera } from "../api/client";

export type StreamSlots = 1 | 4 | 8;

export const STREAM_WINDOW_NAME = "fa26ai42-stream";

export function parseStreamSlots(raw: string | null): StreamSlots {
  if (raw === "1") return 1;
  if (raw === "4") return 4;
  return 8;
}

export function parseStreamCameraIds(raw: string | null, limit: number): string[] {
  if (!raw) return [];
  const seen = new Set<string>();
  const result: string[] = [];
  for (const part of raw.split(",")) {
    const trimmed = part.trim();
    if (!trimmed || seen.has(trimmed)) continue;
    seen.add(trimmed);
    result.push(trimmed);
    if (result.length >= limit) break;
  }
  return result;
}

export function resolveStreamSlots(
  enabledCameras: ManagedCamera[],
  slots: StreamSlots,
  explicitIds: string[] | null,
): Array<ManagedCamera | null> {
  const byId = new Map(enabledCameras.map((camera) => [camera.public_id, camera]));
  const picked = explicitIds !== null
    ? explicitIds.map((id) => byId.get(id)).filter((camera): camera is ManagedCamera => Boolean(camera)).slice(0, slots)
    : enabledCameras.slice(0, slots);
  return Array.from({ length: slots }, (_, index) => picked[index] ?? null);
}

export function buildStreamUrl(slots: StreamSlots, cameraIds?: string[]): string {
  const params = new URLSearchParams({ slots: String(slots) });
  if (cameraIds && cameraIds.length > 0) {
    params.set("cameras", cameraIds.join(","));
  }
  return `/stream?${params.toString()}`;
}

export function stepStreamCameraId(
  cameras: ManagedCamera[],
  currentId: string | null,
  step: -1 | 1,
): string | null {
  if (cameras.length <= 1) return null;
  const index = currentId ? cameras.findIndex((camera) => camera.public_id === currentId) : -1;
  if (index === -1) return cameras[step === 1 ? 0 : cameras.length - 1].public_id;
  return cameras[(index + step + cameras.length) % cameras.length].public_id;
}

