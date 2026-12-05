import type { Analytics, AskResponse, BillDetail, Evidence, Health, Job, Sample } from "@/types/bill";

export const API_BASE = (process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, { cache: "no-store", ...init });
  } catch {
    throw new ApiError(`Cannot reach the backend at ${API_BASE}. Is it running? (see README: uvicorn app.main:app)`, 0);
  }
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      msg = body?.error?.message || body?.detail || msg;
    } catch {
      /* non-JSON error */
    }
    throw new ApiError(String(msg), res.status);
  }
  return res.json() as Promise<T>;
}

const json = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const api = {
  health: () => req<Health>("/api/health"),
  samples: () => req<Sample[]>("/api/samples"),
  loadSample: (dataset: string, billId: string) =>
    req<{ bill_id: string }>(`/api/samples/${dataset}/${encodeURIComponent(billId)}`, { method: "POST" }),
  upload: (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return req<{ bill_id: string; quality: Record<string, unknown> }>("/api/bills/upload", { method: "POST", body: fd });
  },
  process: (billId: string, fresh = false) =>
    req<Job>(`/api/bills/${encodeURIComponent(billId)}/process?fresh=${fresh}`, { method: "POST" }),
  job: (id: string) => req<Job>(`/api/jobs/${id}`),
  bill: (billId: string) => req<BillDetail>(`/api/bills/${encodeURIComponent(billId)}`),
  evidence: (billId: string) => req<Evidence>(`/api/bills/${encodeURIComponent(billId)}/evidence`),
  forecast: (billId: string) => req<{ answer: string }>(`/api/bills/${encodeURIComponent(billId)}/forecast`, { method: "POST" }),
  analytics: (billId: string) => req<Analytics>(`/api/bills/${encodeURIComponent(billId)}/analytics`),
  ask: (billId: string, question: string) => req<AskResponse>(`/api/bills/${encodeURIComponent(billId)}/ask`, json({ question })),
  batch: (fresh = false) => req<Job>("/api/batch/process", json({ dataset: "test", fresh })),
  exportStatus: () => req<{ valid: boolean; problems: string[]; files: Record<string, boolean> }>("/api/exports/status"),
  imageUrl: (billId: string) => `${API_BASE}/api/bills/${encodeURIComponent(billId)}/image`,
  exportUrl: (name: "level1" | "level2") => `${API_BASE}/api/exports/${name}`,
};

export async function pollJob(id: string, onUpdate: (j: Job) => void, intervalMs = 1500): Promise<Job> {
  for (;;) {
    const j = await api.job(id);
    onUpdate(j);
    if (j.status === "succeeded" || j.status === "failed") return j;
    await new Promise((r) => setTimeout(r, intervalMs));
  }
}

export const fmtPKR = (v: number | null | undefined) => {
  if (v === null || v === undefined) return "—";
  const s = Math.abs(v).toLocaleString("en-PK", { maximumFractionDigits: 2, minimumFractionDigits: Number.isInteger(v) ? 0 : 2 });
  return `${v < 0 ? "−" : ""}PKR ${s}`;
};

export const fmtNum = (v: number | null | undefined) =>
  v === null || v === undefined ? "—" : v.toLocaleString("en-PK", { maximumFractionDigits: 2 });

export const fmtMonth = (ym: string | null | undefined) => {
  if (!ym) return "—";
  const [y, m] = ym.split("-").map(Number);
  return new Date(y, m - 1, 1).toLocaleString("en-GB", { month: "short", year: "numeric" });
};

export const fmtDate = (iso: string | null | undefined) => {
  if (!iso) return "—";
  const d = new Date(iso + "T00:00:00");
  return d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
};
