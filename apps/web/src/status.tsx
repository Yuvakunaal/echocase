// Every status is an icon and words together, never colour alone.
import { CircleAlert, CircleCheck, CircleHelp, CircleX, Clock, Truck } from "lucide-react"
import type { Appeal, Status } from "./api"
import { rupees } from "./api"

const PARCEL = {
  delivered: { words: "Delivered", icon: CircleCheck, color: "text-verified border-verified" },
  lost: { words: "Lost by the carrier", icon: CircleX, color: "text-blocked border-blocked" },
  in_transit: { words: "Still on the way", icon: Truck, color: "text-pending border-pending" },
  conflict: { words: "Records disagree", icon: CircleAlert, color: "text-pending border-pending" },
  no_scan: { words: "No tracking yet", icon: CircleHelp, color: "text-pending border-pending" },
} satisfies Record<Status, unknown>

export function ParcelStatus({ status }: { status: Status }) {
  const { words, icon: Icon, color } = PARCEL[status]
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-1 font-medium ${color}`}>
      <Icon aria-hidden className="size-5" />
      {words}
    </span>
  )
}

export function caseState(appeal: Appeal) {
  if (appeal.review) {
    const words = {
      approve: "Refund approved",
      reject: "Refund rejected",
      request_evidence: "Waiting for evidence",
    }[appeal.review.action]
    return { words, icon: CircleCheck, color: "text-verified" }
  }
  if (appeal.allowed_actions.includes("approve"))
    return { words: "Waiting for a person", icon: Clock, color: "text-pending" }
  if (appeal.allowed_actions.includes("request_evidence"))
    return { words: "Needs more evidence", icon: CircleHelp, color: "text-pending" }
  return { words: "Nothing to approve", icon: CircleCheck, color: "text-muted-foreground" }
}

export function advice(appeal: Appeal) {
  const { action, amount_paise } = appeal.now
  if (action === "RECOMMEND_REVIEW") return `Refund ${rupees(amount_paise)} for the ${appeal.product}`
  if (action === "REQUEST_EVIDENCE") return "Ask for more evidence first"
  if (action === "BLOCK_DUPLICATE") return "Do not refund again"
  if (action === "UPHOLD_DENIAL") return "Keep the refusal"
  return "A person needs to look at this"
}

export function CaseState({ appeal }: { appeal: Appeal }) {
  const { words, icon: Icon, color } = caseState(appeal)
  return (
    <span className={`inline-flex items-center gap-1.5 font-medium ${color}`}>
      <Icon aria-hidden className="size-5 shrink-0" />
      {words}
    </span>
  )
}
