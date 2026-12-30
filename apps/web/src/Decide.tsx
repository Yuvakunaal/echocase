// The only place a decision is made. It always asks for a reason, and it never sends money.
import { Check, FileSearch, X } from "lucide-react"
import { useState } from "react"
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog"
import { Button } from "@/components/ui/button"
import { Field, FieldDescription, FieldLabel } from "@/components/ui/field"
import { Textarea } from "@/components/ui/textarea"
import { ApiError, day, request, rupees, type Action, type Case, type User } from "./api"

const BUTTONS = {
  approve: { label: "Approve refund", title: "Approve this refund?", icon: Check, variant: "default" },
  reject: { label: "Reject refund", title: "Reject this refund?", icon: X, variant: "outline" },
  request_evidence: { label: "Ask for more evidence", title: "Ask for more evidence?", icon: FileSearch, variant: "default" },
} as const

type Props = { action: Action; data: Case; user: User; onDone: (next: Case) => void; reload: () => Promise<void> }

export function Decide({ action, data, user, onDone, reload }: Props) {
  const { label, title, icon: Icon, variant } = BUTTONS[action]
  const [open, setOpen] = useState(false)
  const [reason, setReason] = useState("") // kept if the records change, so nothing is lost
  const [key, setKey] = useState("")
  const [error, setError] = useState("")
  const [stale, setStale] = useState(false)
  const [busy, setBusy] = useState(false)
  const scans = data.parcels.flatMap((p) => p.events.map((e) => e.at)).sort()

  function change(next: boolean) {
    setOpen(next)
    if (next) {
      setKey(crypto.randomUUID()) // one key per opening: a double click records once
      setError("")
      setStale(false)
    }
  }

  async function confirm() {
    setBusy(true)
    try {
      const next = await request<Case>(`/v1/reviews/${data.decision_id}/resolve`, user, {
        action,
        reason,
        key,
        expected_version: data.version,
      })
      setOpen(false)
      onDone(next)
    } catch (problem) {
      setError((problem as Error).message)
      setStale(problem instanceof ApiError && problem.status === 409)
    }
    setBusy(false)
  }

  async function refresh() {
    await reload()
    setStale(false)
    setError("")
  }

  return (
    <AlertDialog open={open} onOpenChange={change}>
      <AlertDialogTrigger asChild>
        <Button variant={variant} className="h-11 w-full text-base">
          <Icon aria-hidden className="size-5" />
          {label}
        </Button>
      </AlertDialogTrigger>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>{title}</AlertDialogTitle>
          <AlertDialogDescription>
            This writes down your decision. No money is sent.
          </AlertDialogDescription>
        </AlertDialogHeader>
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
          <dt className="text-muted-foreground">Item</dt>
          <dd className="capitalize">{data.product}</dd>
          <dt className="text-muted-foreground">Amount</dt>
          <dd>{rupees(data.now.amount_paise)}</dd>
          <dt className="text-muted-foreground">Rules used</dt>
          <dd>{data.now.policy_version ? `Refund policy P-03, version ${data.now.policy_version}` : "No policy version applied"}</dd>
          <dt className="text-muted-foreground">Latest tracking</dt>
          <dd>{scans.length ? day(scans[scans.length - 1]) : "None"}</dd>
        </dl>
        <Field>
          <FieldLabel htmlFor={`reason-${action}`}>Why? (required)</FieldLabel>
          <Textarea id={`reason-${action}`} value={reason} maxLength={500} onChange={(e) => setReason(e.target.value)} />
          <FieldDescription>One sentence is enough.</FieldDescription>
        </Field>
        {error && <p role="alert" className="text-blocked">{error}</p>}
        <AlertDialogFooter>
          <AlertDialogCancel className="h-11">Cancel</AlertDialogCancel>
          {stale ? (
            <Button className="h-11" onClick={refresh}>Load the latest records</Button>
          ) : (
            <Button className="h-11" disabled={!reason.trim() || busy} onClick={confirm}>
              Yes, {label.toLowerCase()}
            </Button>
          )}
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}
