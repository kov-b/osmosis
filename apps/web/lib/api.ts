import { resolveApiBaseUrl } from "./config";
import type {
  AssistMode,
  AtomItem,
  CascadingDeleteReceipt,
  CheckInResult,
  ConflictResolution,
  DashboardData,
  GraphExplorerData,
  IngestionJobSnapshot,
  LifestyleSlotItem,
  ManualCapturePayload,
  ManualCaptureResult,
  PrimitiveType,
  SwapResult,
  TriageDecisionResult,
  UrlCaptureAccepted,
  UserDataExportBundle,
} from "./types";

export function getJobStreamUrl(jobId: string): string {
  return `${apiBase()}/v1/jobs/${jobId}/stream`;
}

function apiBase(): string {
  return resolveApiBaseUrl(process.env.NEXT_PUBLIC_API_BASE_URL);
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${apiBase()}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
    cache: "no-store",
  });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const errBody = (await res.json()) as {
        detail?: string | Array<{ msg?: string }>;
      };
      if (typeof errBody.detail === "string" && errBody.detail.trim()) {
        detail = errBody.detail;
      } else if (Array.isArray(errBody.detail) && errBody.detail.length > 0) {
        detail = errBody.detail
          .map((item) => item.msg ?? JSON.stringify(item))
          .join("; ");
      }
    } catch {
      // keep status fallback
    }
    throw new Error(detail);
  }
  return (await res.json()) as T;
}

export function fetchDashboard(): Promise<DashboardData> {
  return requestJson<DashboardData>("/v1/lifestyle/dashboard");
}

export function submitManualCapture(
  payload: ManualCapturePayload
): Promise<ManualCaptureResult> {
  return requestJson<ManualCaptureResult>("/v1/lifestyle/captures/manual", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function submitCheckIn(
  atomId: string,
  completed: boolean
): Promise<CheckInResult> {
  return requestJson<CheckInResult>(`/v1/lifestyle/atoms/${atomId}/check-in`, {
    method: "POST",
    body: JSON.stringify({ completed }),
  });
}

export function promoteIncubatorAtom(atomId: string): Promise<AtomItem> {
  return requestJson<AtomItem>(`/v1/lifestyle/atoms/${atomId}/promote`, {
    method: "POST",
  });
}

export function submitHabitSwap(
  activeAtomId: string,
  incubatorAtomId: string
): Promise<SwapResult> {
  return requestJson<SwapResult>("/v1/lifestyle/swap", {
    method: "POST",
    body: JSON.stringify({
      active_atom_id: activeAtomId,
      incubator_atom_id: incubatorAtomId,
    }),
  });
}

export function updateSlotCapacity(
  slotKey: string,
  maxActiveCapacity: number
): Promise<LifestyleSlotItem> {
  return requestJson<LifestyleSlotItem>(
    `/v1/lifestyle/slots/${slotKey}/capacity`,
    {
      method: "PATCH",
      body: JSON.stringify({ max_active_capacity: maxActiveCapacity }),
    }
  );
}

export function submitSocialUrl(url: string): Promise<UrlCaptureAccepted> {
  return requestJson<UrlCaptureAccepted>("/v1/captures/url", {
    method: "POST",
    body: JSON.stringify({ url }),
  });
}

export function submitTextExcerpt(text: string): Promise<UrlCaptureAccepted> {
  return requestJson<UrlCaptureAccepted>("/v1/captures/text", {
    method: "POST",
    body: JSON.stringify({ text }),
  });
}

export function submitUserAssist(
  jobId: string,
  assistedText: string,
  assistMode: AssistMode
): Promise<IngestionJobSnapshot> {
  return requestJson<IngestionJobSnapshot>(`/v1/jobs/${jobId}/assist`, {
    method: "POST",
    body: JSON.stringify({
      assisted_text: assistedText,
      assist_mode: assistMode,
    }),
  });
}

export function submitJobTriage(
  jobId: string,
  payload: {
    action: "approve" | "reject";
    conflict_resolution?: ConflictResolution;
    title?: string;
    claim_summary?: string;
    anchor_cue?: string;
    domain_slug?: string;
    slot_key?: string;
    primitive_type?: PrimitiveType;
  }
): Promise<TriageDecisionResult> {
  return requestJson<TriageDecisionResult>(`/v1/jobs/${jobId}/triage`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchRelationshipGraph(): Promise<GraphExplorerData> {
  return requestJson<GraphExplorerData>("/v1/lifestyle/graph");
}

export function fetchUserDataExport(): Promise<UserDataExportBundle> {
  return requestJson<UserDataExportBundle>("/v1/lifestyle/export");
}

export function triggerCascadingDelete(): Promise<CascadingDeleteReceipt> {
  return requestJson<CascadingDeleteReceipt>("/v1/lifestyle/data", {
    method: "DELETE",
  });
}
