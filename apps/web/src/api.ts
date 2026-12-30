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
