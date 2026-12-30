import { ArrowRight, CircleAlert } from "lucide-react"
import { Card } from "@/components/ui/card"
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty"
import { Input } from "@/components/ui/input"
import { Progress } from "@/components/ui/progress"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { rupees, type ReplayData, type User } from "./api"
import { useLoad } from "./useLoad"
import { ACTION, GROUP } from "./words"

export function NotRun() {
  return (
    <Empty>
      <EmptyHeader>
        <EmptyTitle>The review has not been run on this computer</EmptyTitle>
        <EmptyDescription>Start the app with scripts/start.py and it runs by itself.</EmptyDescription>
      </EmptyHeader>
    </Empty>
  )
}

export function Replay({ query, user, onSignedOut }: { query: URLSearchParams; user: User; onSignedOut: () => void }) {
  const { data, error } = useLoad<ReplayData>("/v1/replay", user, onSignedOut)
  const show = query.get("show") ?? "all"
  const text = query.get("q") ?? ""

  // Filters live in the address, so they are still there after opening a case and going back.
  function filter(name: string, value: string) {
    const next = new URLSearchParams(query)
    if (value && value !== "all") next.set(name, value)
    else next.delete(name)
    history.replaceState(null, "", `#/replay?${next}`)
    dispatchEvent(new HashChangeEvent("hashchange"))
  }

  if (error) return <p role="alert" className="text-blocked">{error}</p>
  if (!data) return <Skeleton className="h-96 w-full" />
  const heading = <h1 tabIndex={-1} data-page-heading>Replay: were other refusals wrong too?</h1>
  if (!data.available) return <>{heading}<NotRun /></>

  const shown = data.rows.filter(
    (row) =>
      (show === "all" || (show === "person" ? row.needs_person : (row.group ?? "none") === show)) &&
      `${row.decision_id} ${row.product}`.toLowerCase().includes(text.toLowerCase()),
  )

  return (
    <>
      {heading}
      <p>
        Every old refusal is checked twice by the same rules: with what was known then, and with today’s records.
        All of these are made-up cases.
      </p>
      <div>
        <p className="font-medium">
          {data.done} of {data.to_do} replayed{data.complete ? "" : `, ${data.to_do - data.done} still to do`}
        </p>
        <Progress value={(100 * data.done) / data.to_do} aria-label="Replayed cases" />
      </div>
      <div className="flex flex-wrap items-end gap-3">
        <label className="grid gap-1 text-sm font-medium">
          Show
          <Select value={show} onValueChange={(value) => filter("show", value)}>
            <SelectTrigger className="!h-11 w-64 bg-card">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All cases</SelectItem>
              <SelectItem value="mistake">{GROUP.mistake}</SelectItem>
              <SelectItem value="correct_refusal">{GROUP.correct_refusal}</SelectItem>
              <SelectItem value="unclear">{GROUP.unclear}</SelectItem>
              <SelectItem value="none">{GROUP.none}</SelectItem>
              <SelectItem value="person">Needs a person to check</SelectItem>
            </SelectContent>
          </Select>
        </label>
        <label className="grid gap-1 text-sm font-medium">
          Find a case or item
          <Input className="h-11 w-56 bg-card" value={text} onChange={(e) => filter("q", e.target.value)} placeholder="D-H02" />
        </label>
        <p role="status" className="pb-2 text-muted-foreground">{shown.length} shown</p>
      </div>
      {shown.length === 0 ? (
        <Empty>
          <EmptyHeader>
            <EmptyTitle>No cases match</EmptyTitle>
            <EmptyDescription>Change the filter or clear the search box.</EmptyDescription>
          </EmptyHeader>
        </Empty>
      ) : (
        <Card className="py-0">
          <Table className="text-sm">
            <TableHeader>
              <TableRow>
                <TableHead className="pl-4">Case</TableHead>
                <TableHead>Result</TableHead>
                <TableHead>With what was known then</TableHead>
                <TableHead>With today’s records</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {shown.map((row) => (
                <TableRow key={row.decision_id}>
                  <TableCell className="pl-4">
                    <a href={`#/appeals/${row.decision_id}`} className="inline-flex min-h-11 items-center gap-1.5 font-mono font-semibold text-primary underline-offset-4 hover:underline">
                      {row.decision_id}
                      <ArrowRight aria-hidden className="size-4" />
                    </a>
                  </TableCell>
                  <TableCell className="whitespace-normal">
                    <span className="font-medium">{GROUP[row.group ?? "none"]}</span>
                    {row.needs_person && (
                      <span className="flex items-center gap-1 text-pending">
                        <CircleAlert aria-hidden className="size-4" /> Needs a person
                      </span>
                    )}
                    {row.decided && <span className="block text-verified">Decided by a person</span>}
                  </TableCell>
                  <TableCell className="whitespace-normal">{ACTION[row.then]}</TableCell>
                  <TableCell className="whitespace-normal">
                    {ACTION[row.now]}
                    {row.amount_paise > 0 && ` (${rupees(row.amount_paise)})`}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Card>
      )}
    </>
  )
}
