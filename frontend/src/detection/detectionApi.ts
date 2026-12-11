import { ApiError, resolveApiBaseUrl } from "../api/client";
import { readAccessToken } from "../auth/storage";
import type { CameraDetectionSettings, CameraDetectionSettingsPatch } from "./types";

async function readErrorDetail(response: Response): Promise<string> {
  const text = await response.text();
  if (!text) return `HTTP ${response.status}`;
  try {
    const parsed = JSON.parse(text) as { detail?: unknown };
    return typeof parsed.detail === "string" && parsed.detail ? parsed.detail : text;
  } catch {
    return text;
  }
}

async function requestDetectionJson<T>(path: string, init: RequestInit): Promise<T> {
  const token = readAccessToken();
  const baseUrl = resolveApiBaseUrl(import.meta.env.VITE_API_BASE_URL);
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;

  const response = await fetch(`${baseUrl}${path}`, { ...init, headers });
  if (!response.ok) {
    throw new ApiError(response.status, await readErrorDetail(response));
  }
  return (await response.json()) as T;
}

export function getCameraDetectionSettings(
  cameraId: string,
  signal?: AbortSignal,
): Promise<CameraDetectionSettings> {
  return requestDetectionJson<CameraDetectionSettings>(
    `/cameras/${encodeURIComponent(cameraId)}/detection-settings`,
    { method: "GET", signal, cache: "no-store" },
  );
}

export function patchCameraDetectionSettings(
  cameraId: string,
  body: CameraDetectionSettingsPatch,
  signal?: AbortSignal,
): Promise<CameraDetectionSettings> {
  return requestDetectionJson<CameraDetectionSettings>(
    `/cameras/${encodeURIComponent(cameraId)}/detection-settings`,
    { method: "PATCH", signal, body: JSON.stringify(body) },
  );
}

