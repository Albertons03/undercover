export type ClaimStatus =
  "waiting" | "in_progress" | "waiting_for_sign_off" | "decided";

export interface ClaimSummary {
  claim_id: string;
  status: ClaimStatus;
  summary: string;
}

interface ClaimItem {
  description: string;
  category: string;
  amount_cents: number;
}

interface ClaimDocument {
  name: string;
  type: string;
  content: string;
}

interface PreviousClaim {
  claim_id: string;
  filed_on: string;
  summary: string;
  outcome: string;
  amount_paid_cents: number;
}

interface Calculation {
  items: {
    description: string;
    claimed_cents: number;
    eligible_cents: number;
  }[];
  offset_cents: number;
  deductible_cents: number;
  benefit_cap_cents: number;
  payout_cents: number;
}

export interface ClaimDetail {
  claim: ClaimSummary & {
    claim_type: string;
    policy_id: string;
    customer_id: string;
    submitted_on: string;
    incident_date: string;
    incident_location: string;
    story: string;
    amount_claimed_cents: number;
    items: ClaimItem[];
    documents: ClaimDocument[];
  };
  policy: {
    policy_id: string;
    plan: string;
    add_ons: string[];
    purchased_on: string;
    travelers: string[];
    trip: {
      destination: string;
      departs_on: string;
      returns_on: string;
      trip_cost_cents: number;
    };
  };
  customer: { customer_id: string; previous_claims: PreviousClaim[] };
  decision: {
    outcome: "approve" | "decline" | "refer";
    payout_cents: number;
    reason: string;
    explanation: string;
    policy_sections: string[];
    calculation: Calculation | null;
  } | null;
  sign_off_handler_id: string | null;
  payment: { amount_cents: number; handler_id: string | null } | null;
}

export interface ExecutionEvent {
  event_id: number;
  timestamp: string;
  kind:
    "start" | "tool_start" | "tool_result" | "decision" | "complete" | "error";
  operation: string;
  status: string;
}

export interface Handler {
  handler_id: string;
  name: string;
  can_approve_over_limit: boolean;
}

async function request<T>(path: string, init: RequestInit): Promise<T> {
  const response = await fetch(path, init);
  if (!response.ok) {
    throw new Error(`Request failed (${String(response.status)})`);
  }
  const data: unknown = await response.json();
  return data as T;
}

export function getJson<T>(path: string, signal: AbortSignal): Promise<T> {
  return request<T>(path, { signal });
}

export function postJson<T>(path: string, body: object): Promise<T> {
  return request<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export const statusLabel: Record<ClaimStatus, string> = {
  waiting: "Waiting",
  in_progress: "In progress",
  waiting_for_sign_off: "Waiting for sign-off",
  decided: "Decided",
};

export function money(cents: number): string {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
  }).format(cents / 100);
}

export function readable(value: string): string {
  return value.replaceAll("_", " ");
}
