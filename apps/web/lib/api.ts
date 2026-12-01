import { resolveApiBaseUrl } from "./config";
import type {
  AtomItem,
  CheckInResult,
  DashboardData,
  LifestyleSlotItem,
  ManualCapturePayload,
  ManualCaptureResult,
  SwapResult,
} from "./types";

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
      const errBody = (await res.json()) as { detail?: string };
      if (errBody.detail) {
        detail = errBody.detail;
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
