import type {TenderOutcome} from "./tenderOutcome";
export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type TenderStatus = "draft" | "open" | "reveal" | "awarded" | "completed" | "cancelled";

export type Tender = {
  id: number;
  title: string;
  description: string;
  qualification_requirements?: string;
  integrity_policy?: boolean;
  outcome?: TenderOutcome | null;
  category: string;
  budget_lovelace: number;
  bidding_end: string;
  reveal_end: string;
  status: TenderStatus;
  escrow_tx?: string | null;
  midnight_contract?: string | null;
  winner_payout_key?: string | null;
  winning_bid?: number | null;
  minimum_bid_lovelace?: number;
  escrow_version?: number;
  creator_id?: number | null;
  assigned_auditor_id?: number | null;
};

export type Milestone = {
  position: number;
  amount_lovelace: number;
  status: "pending" | "approved" | "released";
  release_tx?: string | null;
  auditor_approved_at?: string | null;
  review_note?: string | null;
  review_requested_at?: string | null;
};

export type Bid = {
  bidder_key: string;
  commitment: string;
  revealed_amount?: number | null;
  revealed_at?: string | null;
};

export type TenderDocument = {
  id: number;
  filename: string;
  size_bytes: number;
  sha256: string;
};

export type NewTender = {
  title: string;
  description: string;
  qualification_requirements?: string;
  category: string;
  budget_lovelace: number;
  bidding_end: string;
  reveal_end: string;
  milestones: { amount_lovelace: number }[];
  auto_publish?: boolean;
};

export class ApiError extends Error {
  constructor(message: string, public readonly status: number) { super(message); this.name = "ApiError"; }
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const token = typeof window !== "undefined" ? sessionStorage.getItem("cleantender_token") : null;
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...((init?.headers as Record<string, string>) ?? {}),
  };
  // A network outage must not look like an empty marketplace or hang indefinitely.
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      ...init, headers, cache: "no-store", signal: init?.signal ?? AbortSignal.timeout(30000),
    });
  } catch (error) {
    if (init?.signal?.aborted) throw error;
    const readOnly = !init?.method || init.method.toUpperCase() === "GET";
    throw new Error(readOnly
      ? "Cannot reach CleanTender API. Check the backend and retry."
      : "Request outcome unknown. Refresh the record before retrying; it may already have been accepted.");
  }
  if (!res.ok) {
    if(res.status===401&&token&&typeof window!=="undefined"&&sessionStorage.getItem("cleantender_token")===token){
      for(const key of ["cleantender_token","cleantender_user","cleantender_wallet"])sessionStorage.removeItem(key);
      window.location.replace("/login");
    }
    let message = res.statusText;
    try {
      const body = await res.json();
      message = body?.error?.message ?? body?.detail ?? message;
    } catch {}
    throw new ApiError(typeof message === "string" ? message : JSON.stringify(message), res.status);
  }
  return res.json() as Promise<T>;
}

export const listTenders = (filters: { creatorId?: number; assignedAuditorId?:number; status?: TenderStatus; includeDrafts?: boolean; includeOutcomes?: boolean; limit?: number; offset?: number; query?: string; phase?: string; sort?: string; category?: string } = {}) => {
  const params = new URLSearchParams({limit:String(filters.limit ?? 200)});
  if(filters.offset)params.set("offset",String(filters.offset));
  if(filters.query)params.set("q",filters.query);
  if(filters.phase)params.set("phase",filters.phase);
  if(filters.category)params.set("category",filters.category);
  if(filters.sort)params.set("sort",filters.sort);
  if(filters.assignedAuditorId)params.set("assigned_auditor_id",String(filters.assignedAuditorId));
  if(filters.creatorId)params.set("creator_id",String(filters.creatorId));
  if(filters.status)params.set("status",filters.status);
  if(filters.includeDrafts)params.set("include_drafts","true");
  if(filters.includeOutcomes)params.set("include_outcomes","true");
  return request<Tender[]>(`/tenders?${params}`);
};
export const getTender = (id: number) => request<Tender>(`/tenders/${id}`);
export const listMilestones = (id: number) => request<Milestone[]>(`/tenders/${id}/milestones`);
export const listBids = (id: number, offset=0, limit=50) => request<Bid[]>(`/tenders/${id}/bids?offset=${offset}&limit=${limit}`);
export const listDocuments = (id: number) => request<TenderDocument[]>(`/tenders/${id}/documents`);
export const createTender = (data: NewTender) =>
  request<Tender>("/tenders", { method: "POST", body: JSON.stringify(data) });
export const publishTender = (id: number, escrow_tx?: string, midnight_contract?: string) =>
  request<Tender>(`/tenders/${id}/publish`, {
    method: "POST",
    body: JSON.stringify({ escrow_tx, midnight_contract }),
  });

export type AdminOverview = {
  health: {
    database: string;
    cardano_preprod: string;
    midnight_indexer: string;
    worker_interval_sec: number;
  };
  stats: {
    total_tenders: number;
    open_tenders: number;
    awarded_tenders: number;
    completed_tenders: number;
    total_bids: number;
    total_escrow_ada: number;
  };
  relay_jobs: {
    id: number;
    tender_id: number;
    status: string;
    attempts: number;
    last_error: string | null;
    tx_hash: string | null;
    updated_at: string | null;
  }[];
  events: {
    id: number;
    chain: string;
    event_type: string;
    tender_id: number | null;
    tx_hash: string | null;
    payload: Record<string, unknown>;
    observed_at: string | null;
  }[];
  users: {
    id: number;
    email: string;
    full_name: string;
    role: string;
    organization: string | null;
    created_at: string | null;
  }[];
};

export const getAdminOverview = () => request<AdminOverview>("/admin/overview");

export type NewBid = {
  bidder_key: string;
  commitment?: string;
  bid_amount?: number;
};

export const submitBid = (tenderId: number, data: NewBid) =>
  request<Bid>(`/tenders/${tenderId}/bids`, {
    method: "POST",
    body: JSON.stringify(data),
  });

export const approveMilestone = (tenderId: number, position: number) =>
  request<Milestone>(`/tenders/${tenderId}/milestones/${position}/approve`, {
    method: "POST",
  });

export const releaseMilestone = (tenderId: number, position: number, release_tx: string) =>
  request<Milestone>(`/tenders/${tenderId}/milestones/${position}/released`, {
    method: "POST",
    body: JSON.stringify({ release_tx }),
  });

export const auditMilestone = (tenderId: number, position: number) => request<Milestone>(`/tenders/${tenderId}/milestones/${position}/audit`, { method: "POST" });

export const updateTender = (id: number, data: Omit<NewTender,"auto_publish">) => request<Tender>(`/tenders/${id}`, {method:"PATCH",body:JSON.stringify(data)});

export async function uploadTenderDocument(id: number, file: File): Promise<TenderDocument> {
  const data = new FormData(); data.append("file",file);
  const token = sessionStorage.getItem("cleantender_token");
  const res = await fetch(`${API_URL}/tenders/${id}/documents`, {method:"POST",body:data,headers:token?{Authorization:`Bearer ${token}`}:{}});
  if (!res.ok) { const body = await res.json().catch(()=>null); throw new Error(body?.error?.message ?? `Upload failed (${res.status})`); }
  return res.json();
}

export const authHeaders = (): Record<string,string> => {const token=typeof window!=="undefined"?sessionStorage.getItem("cleantender_token"):null;return token?{Authorization:`Bearer ${token}`}:{}};
export const refreshTender = () => window.dispatchEvent(new Event("cleantender:refresh-tender"));
export async function downloadDocument(id:number,filename:string){const res=await fetch(`${API_URL}/documents/${id}/download`,{headers:authHeaders()});if(!res.ok)throw new Error(`Download failed (${res.status})`);const url=URL.createObjectURL(await res.blob());const a=document.createElement("a");a.href=url;a.download=filename;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
