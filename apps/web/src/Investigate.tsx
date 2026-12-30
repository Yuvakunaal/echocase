// Runs a new AI investigation of this case. It always says the cost and asks first.
import { Check, Circle, LoaderCircle, Play } from "lucide-react"
import { useEffect, useState } from "react"
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader } from "@/components/ui/card"
import { request, rupees, type Investigation, type User } from "./api"
import { useLoad } from "./useLoad"
import { ACTION } from "./words"

const STEP = {
  investigator: "Look for the mistake",
  policy_analyst: "Check which policy applies",
  challenger: "Test against near-miss cases (no AI)",
  learning_agent: "Draft a lesson",
}
const MISTAKE: Record<string, string> = {
  ORDER_STATUS_USED_FOR_ITEM: "The whole order’s status was used instead of the item’s parcel.",
  REFUND_IGNORED: "An earlier refund was not considered.",
  IN_TRANSIT_TREATED_AS_DELIVERED: "A parcel still on the way was treated as delivered.",
  NONE: "The AI found no mistake.",
  UNCERTAIN: "The AI could not tell.",
}
const OUTCOME = {
  drafted: "A new draft lesson passed the checks.",
  needs_revision: "The draft lesson did not pass the checks.",
  human_review: "Stopped early: a person needs to look. No lesson was drafted.",
}

export function Investigate({ id, user, onSignedOut }: { id: string; user: User; onSignedOut: () => void }) {
  const path = `/v1/appeals/${id}/investigation`
  const { data, error, reload, setData } = useLoad<Investigation>(path, user, onSignedOut)
  const [refused, setRefused] = useState("")
  const run = data?.run
  const running = run?.state === "running"

  useEffect(() => {
    if (!running) return
    const timer = setInterval(() => void reload(), 1000)
    return () => clearInterval(timer)
  }, [running, reload])

  async function start() {
    setRefused("")
    try {
      setData(await request<Investigation>(path, user, { confirm: true }))
    } catch (problem) {
      setRefused((problem as Error).message)
      await reload()
    }
  }

  if (error) return <p role="alert" className="text-blocked">{error}</p>
  if (!data) return null

  const result = run?.result
  const current = running ? run.steps.find((s) => !s.done)?.role : null

  return (
    <Card>
      <CardHeader className="gap-1">
        <h2>Ask the AI to investigate again</h2>
        <p className="text-sm text-muted-foreground">
          This makes a new draft only. It does not change the report, the saved lesson or any decision.
        </p>
      </CardHeader>
      <CardContent className="space-y-3">
        {data.why_not ? (
          <p className="text-pending">{data.why_not}</p>
        ) : user.role !== "reviewer" ? (
          <p className="text-muted-foreground">Only a support reviewer can run this.</p>
        ) : (
          <AlertDialog>
            <AlertDialogTrigger asChild>
              <Button variant="outline" className="h-11 text-base" disabled={!data.can_start}>
                <Play aria-hidden className="size-5" />Run investigation
              </Button>
            </AlertDialogTrigger>
            <AlertDialogContent>
              <AlertDialogHeader>
                <AlertDialogTitle>Run a real investigation?</AlertDialogTitle>
                <AlertDialogDescription>
                  This sends made-up case records to Google’s Gemini. It normally uses {data.requests_normal} requests
                  and never more than {data.requests_max}. It does not try again if it fails.
                </AlertDialogDescription>
              </AlertDialogHeader>
              <AlertDialogFooter>
                <AlertDialogCancel className="h-11">Cancel</AlertDialogCancel>
                <AlertDialogAction className="h-11" onClick={start}>Yes, run it</AlertDialogAction>
              </AlertDialogFooter>
            </AlertDialogContent>
          </AlertDialog>
        )}
        {refused && <p role="alert" className="text-blocked">{refused}</p>}
        {run && (
          <div aria-live="polite" className="space-y-3">
            <ol className="space-y-1">
              {run.steps.map((step) => {
                const Icon = step.done ? Check : step.role === current ? LoaderCircle : Circle
                return (
                  <li key={step.role} className="flex items-center gap-2">
                    <Icon aria-hidden className={`size-4 ${step.done ? "text-verified" : "text-muted-foreground"} ${step.role === current ? "motion-safe:animate-spin" : ""}`} />
                    {STEP[step.role]}
                    <span className="sr-only">{step.done ? "done" : step.role === current ? "running" : "not run"}</span>
                  </li>
                )
              })}
            </ol>
            <p className="text-sm text-muted-foreground">Gemini requests used: {run.requests_used}</p>
            {run.state === "failed" && (
              <p role="alert" className="break-words text-blocked">It stopped, and was not tried again. {run.error}</p>
            )}
            {result && (
              <div className="space-y-2 rounded-lg border p-3">
                <p className="font-medium">{OUTCOME[result.status]}</p>
                <p>The rules say: {ACTION[result.action]}, {rupees(result.amount_paise)}.</p>
                <p className="text-sm text-pending">The words below were written by the AI and can be wrong.</p>
                <p>{MISTAKE[result.mistake]}</p>
                <p>{result.explanation}</p>
                {result.lesson && (
                  <p><span className="font-medium">{result.lesson.title}.</span> {result.lesson.rule}</p>
                )}
                {result.problems.map((problem) => <p key={problem} className="text-blocked">{problem}</p>)}
              </div>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  )
}
