import type { DedupGroupList, DecisionPayload } from "../types/duplicates";

const BASE = (import.meta.env?.VITE_API_BASE as string | undefined) ?? "";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json", "X-Actor": "web-reviewer" },
    ...init,
  });
  if (!resp.ok) {
    let detail: unknown = null;
    try {
      detail = await resp.json();
    } catch {
      /* ignore */
    }
    throw new Error(`HTTP ${resp.status}: ${JSON.stringify(detail)}`);
  }
  return (await resp.json()) as T;
}

export function getDedupGroups(
  batchId: string,
  filters: { level?: number; decided?: boolean } = {},
): Promise<DedupGroupList> {
  const params = new URLSearchParams();
  if (filters.level != null) params.set("level", String(filters.level));
  if (filters.decided != null) params.set("decided", String(filters.decided));
  const qs = params.toString();
  return request<DedupGroupList>(
    `/api/imports/${batchId}/dedup-groups${qs ? `?${qs}` : ""}`,
  );
}

export function putDecision(
  batchId: string,
  groupId: string,
  payload: DecisionPayload,
): Promise<unknown> {
  return request(
    `/api/imports/${batchId}/dedup-groups/${groupId}/decision`,
    { method: "PUT", body: JSON.stringify(payload) },
  );
}
