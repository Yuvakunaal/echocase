// The only way the page talks to the server. No keys or database address live in this code.

export type User = { token: string; role: "reviewer" | "policy_owner"; name: string }
export type Action = "approve" | "reject" | "request_evidence"
export type Status = "lost" | "delivered" | "in_transit" | "conflict" | "no_scan"
export type Result = {
  action: string
  amount_paise: number
  explanation: string
  rule: number
  policy_version: number | null
}
export type Review = {
  action: Action
  reason: string
  reviewer: string
  amount_paise: number
  decided_at: string
}
export type Parcel = {
  parcel_id: string
  number: number
  status: Status
  claimed: boolean
  items: { product: string; units: number | null }[]
  events: { id: string; status: Status; at: string; after_refusal: boolean }[]
}
export type Appeal = {
  decision_id: string
  order_id: string
  product: string
  refused_at: string
  now: Result
  review: Review | null
  allowed_actions: Action[]
}
export type Case = Appeal & {
  order_status: string
  paid_paise: number
  parcels: Parcel[]
  story: string[]
  refunds: { id: string; status: string; amount_paise: number }[]
  needs_person: string | null
  version: string
}

export type Investigation = {
  requests_normal: number
  requests_max: number
  why_not: string | null
  can_start: boolean
  run: null | {
    run_id: string
    state: "running" | "finished" | "failed"
    error: string | null
    requests_used: number
    steps: { role: "investigator" | "policy_analyst" | "challenger" | "learning_agent"; done: boolean }[]
    result: null | {
      status: "drafted" | "needs_revision" | "human_review"
      mistake: string
      explanation: string
      action: string
      amount_paise: number
      lesson: { title: string; rule: string; expires_on: string } | null
      problems: string[]
    }
  }
}

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

export async function request<T>(path: string, user?: User | null, body?: unknown): Promise<T> {
  let response: Response
  try {
    response = await fetch(path, {
      method: body ? "POST" : "GET",
      headers: {
        ...(body ? { "Content-Type": "application/json" } : {}),
        ...(user ? { Authorization: `Bearer ${user.token}` } : {}),
      },
      body: body ? JSON.stringify(body) : undefined,
    })
  } catch {
    throw new ApiError(0, "The EchoCase server is not running.")
  }
  const data = await response.json().catch(() => null)
  if (!response.ok) {
    const detail = typeof data?.detail === "string" ? data.detail : "Something went wrong."
    throw new ApiError(response.status, detail)
  }
  return data as T
}

export const rupees = (paise: number) =>
  "₹" + (paise / 100).toLocaleString("en-IN", { maximumFractionDigits: 2 })

export const day = (iso: string) =>
  new Date(iso).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone: "Asia/Kolkata",
  })

export type ReplayRow = {
  decision_id: string
  product: string
  group: string | null
  then: string
  now: string
  amount_paise: number
  needs_person: string | null
  open_new_review: boolean
  decided: Action | null
}
export type ReplayData =
  | { available: false }
  | {
      available: true
      searched: number
      to_do: number
      done: number
      complete: boolean
      reviewed: number
      groups: Record<"mistake" | "correct_refusal" | "unclear", number>
      outstanding_paise: number
      rows: ReplayRow[]
    }
export type Lesson = {
  lesson_id: string
  version: number
  content_hash: string
  title: string
  rule: string
  policy: string
  exclusions: string[]
  several_parcels_only: boolean
  expires_on: string
  approval: { approver: string; approved: boolean; decided_at: string } | null
  unusable: string | null
  published: boolean
  can_decide: boolean
  examples: { variant: string; observed: string; lesson_applies: boolean }[]
}
