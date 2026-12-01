export interface HarnessStatusMeta {
  readonly phase: "act-1-pre-production";
  readonly primaryModel: "gemini/gemini-4-carbon";
  readonly defaultMockAi: true;
  readonly apiBaseUrl: string;
}

const DEFAULT_API_BASE_URL = "http://127.0.0.1:8000";

export function resolveApiBaseUrl(rawUrl?: string): string {
  const trimmed = rawUrl?.trim();
  if (!trimmed) {
    return DEFAULT_API_BASE_URL;
  }
  return trimmed.replace(/\/+$/, "");
}

export function getHarnessStatusMeta(rawApiUrl?: string): HarnessStatusMeta {
  return {
    phase: "act-1-pre-production",
    primaryModel: "gemini/gemini-4-carbon",
    defaultMockAi: true,
    apiBaseUrl: resolveApiBaseUrl(rawApiUrl),
  };
}
