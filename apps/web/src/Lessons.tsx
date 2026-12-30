import { BookOpen, Check, CircleCheck, CircleMinus, Clock, X } from "lucide-react"
import { useState } from "react"
import {
  AlertDialog, AlertDialogCancel, AlertDialogContent, AlertDialogDescription,
  AlertDialogFooter, AlertDialogHeader, AlertDialogTitle, AlertDialogTrigger,
} from "@/components/ui/alert-dialog"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader } from "@/components/ui/card"
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty"
import { Skeleton } from "@/components/ui/skeleton"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { day, request, type Lesson, type User } from "./api"
import { useLoad } from "./useLoad"
import { ACTION } from "./words"

const EXAMPLE: Record<string, string> = {
  original: "The keyboard case itself: its parcel is lost",
  already_refunded: "Already refunded",
  refund_pending: "A refund is still being processed",
  replacement_open: "A replacement is on the way",
  in_transit_only: "Parcel only in transit",
  delivered_sibling_lost: "Claimed item arrived, the other parcel was lost",
  carrier_conflict: "Carrier records disagree",
}
const DO_NOT_USE: Record<string, string> = {
  PREVIOUS_SETTLEMENT: "it was already refunded",
  PENDING_REFUND: "a refund is still being processed",
  OPEN_REPLACEMENT: "a replacement is open",
  CONFLICTING_EVIDENCE: "the carrier records disagree",
}

function DecideLesson({ lesson, approve, user, onDone }: { lesson: Lesson; approve: boolean; user: User; onDone: () => void }) {
  const [open, setOpen] = useState(false)
  const [error, setError] = useState("")
  const word = approve ? "Approve" : "Reject"
  const Icon = approve ? Check : X

  async function confirm() {
    try {
      await request(`/v1/lessons/${lesson.lesson_id}/decide`, user, {
        version: lesson.version, content_hash: lesson.content_hash, approve,
      })
      setOpen(false)
      onDone()
    } catch (problem) {
      setError((problem as Error).message)
    }
  }

  return (
    <AlertDialog open={open} onOpenChange={setOpen}>
      <AlertDialogTrigger asChild>
        <Button variant={approve ? "default" : "outline"} className="h-11">
          <Icon aria-hidden className="size-5" />
          {word} lesson
        </Button>
      </AlertDialogTrigger>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>{word} version {lesson.version} of {lesson.lesson_id}?</AlertDialogTitle>
          <AlertDialogDescription>
            {lesson.title}. This decision is for this exact text and cannot be edited. It does not publish anything.
          </AlertDialogDescription>
        </AlertDialogHeader>
        {error && <p role="alert" className="text-blocked">{error}</p>}
        <AlertDialogFooter>
          <AlertDialogCancel className="h-11">Cancel</AlertDialogCancel>
          <Button className="h-11" onClick={confirm}>Yes, {word.toLowerCase()} it</Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}

function state(lesson: Lesson) {
  if (!lesson.approval) return { words: "Waiting for the lesson owner", icon: Clock, color: "text-pending" }
  if (!lesson.approval.approved) return { words: "Rejected", icon: X, color: "text-blocked" }
  if (lesson.unusable) return { words: `Approved, but cannot be used: ${lesson.unusable}`, icon: CircleMinus, color: "text-blocked" }
  return { words: "Approved", icon: CircleCheck, color: "text-verified" }
}

export function Lessons({ user, onSignedOut }: { user: User; onSignedOut: () => void }) {
  const { data, error, reload } = useLoad<Lesson[]>("/v1/lessons", user, onSignedOut)
  return (
    <>
      <h1 tabIndex={-1} data-page-heading>Lesson: what was learned</h1>
      <p>A lesson is advice for the next case. A person must approve it, and the refund rules still decide every case.</p>
      {error && <p role="alert" className="text-blocked">{error}</p>}
      {!data && !error && <Skeleton className="h-96 w-full" />}
      {data?.length === 0 && (
        <Empty>
          <EmptyHeader>
            <EmptyTitle>No lesson yet</EmptyTitle>
            <EmptyDescription>Start the app with scripts/start.py to load the saved one.</EmptyDescription>
          </EmptyHeader>
        </Empty>
      )}
      {data?.map((lesson) => {
        const { words, icon: Icon, color } = state(lesson)
        return (
          <Card key={lesson.lesson_id}>
            <CardHeader className="gap-2">
              <p className="flex items-center gap-1.5 text-sm text-muted-foreground">
                <BookOpen aria-hidden className="size-5" />
                <span className="font-mono">{lesson.lesson_id}</span> version {lesson.version}
              </p>
              <h2 className="text-xl">{lesson.title}</h2>
              <p className={`flex items-center gap-1.5 font-medium ${color}`}>
                <Icon aria-hidden className="size-5" />
                {words}
              </p>
            </CardHeader>
            <CardContent className="space-y-4">
              <p>{lesson.rule}</p>
              <dl className="grid gap-x-4 gap-y-1 sm:grid-cols-[auto_1fr]">
                <dt className="text-muted-foreground">Only for</dt>
                <dd>Refund policy {lesson.policy}{lesson.several_parcels_only && ", orders with several parcels"}</dd>
                <dt className="text-muted-foreground">Do not use when</dt>
                <dd>{lesson.exclusions.map((e) => DO_NOT_USE[e] ?? e).join("; ")}</dd>
                <dt className="text-muted-foreground">Check again by</dt>
                <dd>{day(lesson.expires_on)}</dd>
                <dt className="text-muted-foreground">Shared with other agents</dt>
                <dd>{lesson.published ? "Yes, published and checked" : "No. Publishing is a separate step, not done from this screen"}</dd>
                {lesson.approval && (
                  <>
                    <dt className="text-muted-foreground">Decided by</dt>
                    <dd>{lesson.approval.approver}, {day(lesson.approval.decided_at)}</dd>
                  </>
                )}
              </dl>
              <div>
                <h3 className="font-semibold">Tricky examples it was tested on</h3>
                <Table className="text-sm">
                  <TableHeader>
                    <TableRow>
                      <TableHead>Example</TableHead>
                      <TableHead>What the rules say</TableHead>
                      <TableHead>Does the lesson apply?</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {lesson.examples.map((row) => (
                      <TableRow key={row.variant}>
                        <TableCell className="whitespace-normal">{EXAMPLE[row.variant] ?? row.variant}</TableCell>
                        <TableCell className="whitespace-normal">{ACTION[row.observed]}</TableCell>
                        <TableCell>
                          <span className="inline-flex items-center gap-1">
                            {row.lesson_applies ? <Check aria-hidden className="size-4" /> : <CircleMinus aria-hidden className="size-4" />}
                            {row.lesson_applies ? "Yes" : "No"}
                          </span>
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
              {lesson.can_decide ? (
                <div className="flex flex-wrap gap-3">
                  <DecideLesson lesson={lesson} approve user={user} onDone={reload} />
                  <DecideLesson lesson={lesson} approve={false} user={user} onDone={reload} />
                </div>
              ) : (
                !lesson.approval && <p className="text-muted-foreground">Only the lesson owner can approve this. Use “Change person”.</p>
              )}
            </CardContent>
          </Card>
        )
      })}
    </>
  )
}
