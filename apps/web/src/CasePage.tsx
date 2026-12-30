import { ArrowDown, CircleAlert, Package } from "lucide-react"
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "@/components/ui/accordion"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { day, rupees, type Case, type Parcel, type User } from "./api"
import { Decide } from "./Decide"
import { Investigate } from "./Investigate"
import { advice, CaseState, ParcelStatus } from "./status"
import { useLoad } from "./useLoad"

const names = (parcel: Parcel) => parcel.items.map((i) => i.product).join(", ")
const SCAN = { delivered: "Delivered", lost: "Reported lost", in_transit: "On the way", conflict: "Records disagree", no_scan: "No scan" }

/** The one thing a reader must not miss, in one sentence. */
function headline(data: Case) {
  const claimed = data.parcels.filter((p) => p.claimed)
  if (claimed.length === 1 && data.order_status === "delivered" && claimed[0].status !== "delivered") {
    const what = {
      lost: "was lost",
      in_transit: "is still on the way",
      conflict: "has records that disagree",
      no_scan: "has no tracking",
    }[claimed[0].status]
    return `The order says “delivered”, but the ${data.product}’s parcel ${what}.`
  }
  return null
}

function ParcelCard({ parcel }: { parcel: Parcel }) {
  return (
    <Card className={parcel.claimed ? "border-2 border-primary" : ""}>
      <CardHeader className="gap-2">
        {parcel.claimed && <Badge className="w-fit">Claimed item</Badge>}
        <h2 className="capitalize">
          <span className="flex items-center gap-1.5 text-sm font-normal text-muted-foreground">
            <Package aria-hidden className="size-5" />
            Parcel {parcel.number}
          </span>
          {names(parcel)}
        </h2>
        <div><ParcelStatus status={parcel.status} /></div>
      </CardHeader>
      <CardContent>
        <h3 className="text-sm font-medium text-muted-foreground">Carrier tracking</h3>
        {parcel.events.length === 0 && <p>No scans yet.</p>}
        <ol className="mt-1 space-y-1">
          {parcel.events.map((event) => (
            <li key={event.id}>
              <span className="font-medium">{SCAN[event.status]}</span> on {day(event.at)}
              {event.after_refusal && <span className="block text-sm text-pending">This arrived after the refusal.</span>}
            </li>
          ))}
        </ol>
        <p className="mt-2 font-mono text-xs text-muted-foreground">{parcel.parcel_id}</p>
      </CardContent>
    </Card>
  )
}

export function CasePage({ id, user, onSignedOut }: { id: string; user: User; onSignedOut: () => void }) {
  const { data, error, reload, setData } = useLoad<Case>(`/v1/appeals/${id}`, user, onSignedOut)
  function toDecision() {
    const card = document.getElementById("decision")
    card?.scrollIntoView({ block: "start" })
    card?.focus()
  }

  if (error) return <p role="alert" className="text-blocked">{error}</p>
  if (!data) return <Skeleton className="h-96 w-full" />

  const alert = headline(data)
  const canDecide = user.role === "reviewer"

  return (
    <>
      <div>
        <h1 tabIndex={-1} data-page-heading className="outline-none">
          Appeal <span className="font-mono">{data.decision_id}</span>: <span className="capitalize">{data.product}</span>
        </h1>
        <p>
          Order {data.order_id}. The customer paid {rupees(data.paid_paise)}. The refund was refused on {day(data.refused_at)}.
        </p>
      </div>
      {alert && (
        <Alert className="border-blocked text-blocked">
          <CircleAlert aria-hidden />
          <AlertTitle className="text-base">{alert}</AlertTitle>
          {data.parcels.length > 1 && (
            <AlertDescription className="text-foreground">
              Each parcel is tracked on its own. Another parcel arriving says nothing about this one.
            </AlertDescription>
          )}
        </Alert>
      )}
      <div className="grid items-start gap-4 lg:grid-cols-[1fr_18rem]">
        <div className="space-y-4">
          <div className="grid gap-4 md:grid-cols-2">
            {data.parcels.map((parcel) => <ParcelCard key={parcel.parcel_id} parcel={parcel} />)}
          </div>
          <Card>
            <CardHeader><h2>What happened</h2></CardHeader>
            <CardContent>
              <ul className="list-disc space-y-1 pl-5">
                {data.story.map((line) => <li key={line}>{line}</li>)}
              </ul>
              <Accordion type="single" collapsible className="mt-3">
                <AccordionItem value="records">
                  <AccordionTrigger className="min-h-11">Show the original records</AccordionTrigger>
                  <AccordionContent>
                    <ul className="space-y-1 font-mono text-sm">
                      <li>Order {data.order_id}: status “{data.order_status}”</li>
                      {data.parcels.flatMap((p) => p.events.map((e) => (
                        <li key={e.id}>{e.id}: {e.status}, received {day(e.at)}</li>
                      )))}
                      {data.refunds.map((r) => <li key={r.id}>{r.id}: {r.status} refund of {rupees(r.amount_paise)}</li>)}
                    </ul>
                  </AccordionContent>
                </AccordionItem>
              </Accordion>
            </CardContent>
          </Card>
          {id === "D-104" && <Investigate id={id} user={user} onSignedOut={onSignedOut} />}
        </div>
        <Card id="decision" tabIndex={-1} className="scroll-mt-4">
          <CardHeader className="gap-2">
            <p className="text-sm text-muted-foreground">What the rules recommend</p>
            <h2 className="text-xl">{advice(data)}</h2>
            <CaseState appeal={data} />
          </CardHeader>
          <CardContent className="space-y-3">
            <p>{data.now.explanation}</p>
            {data.needs_person && <p className="text-pending">{data.needs_person}</p>}
            {data.review ? (
              <div className="rounded-lg border border-verified p-3">
                <p className="font-medium">Decided by: {data.review.reviewer}, {day(data.review.decided_at)}</p>
                <p>Reason: {data.review.reason}</p>
                <p className="text-sm text-muted-foreground">No money has been sent.</p>
              </div>
            ) : data.allowed_actions.length === 0 ? (
              <p className="text-muted-foreground">There is nothing to approve.</p>
            ) : canDecide ? (
              <>
                {data.allowed_actions.map((action) => (
                  <Decide key={action} action={action} data={data} user={user} onDone={setData} reload={reload} />
                ))}
                <p className="text-sm text-muted-foreground">Your decision is recorded. No money is sent.</p>
              </>
            ) : (
              <p className="text-muted-foreground">Only a support reviewer can decide this.</p>
            )}
          </CardContent>
        </Card>
      </div>
      {canDecide && data.allowed_actions.length > 0 && (
        <div className="sticky bottom-0 -mx-4 border-t bg-card p-3 lg:hidden">
          <Button className="h-11 w-full text-base" onClick={toDecision}>
            <ArrowDown aria-hidden className="size-5" />Go to your decision
          </Button>
        </div>
      )}
    </>
  )
}
