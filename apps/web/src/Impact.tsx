import { Share2 } from "lucide-react"
import { lazy, Suspense, useMemo, useState } from "react"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { rupees, type ReplayData, type User } from "./api"
import { NotRun } from "./Replay"
import { useLoad } from "./useLoad"
import { GROUP } from "./words"

const BarChart = lazy(() => import("./BarChart"))
const Picture = lazy(() => import("./Picture"))
const GROUPS = ["mistake", "correct_refusal", "unclear"] as const

export function Impact({ user, onSignedOut }: { user: User; onSignedOut: () => void }) {
  const { data, error } = useLoad<ReplayData>("/v1/replay", user, onSignedOut)
  const [picture, setPicture] = useState(false)
  const found = data?.available ? data : null
  const labels = useMemo(() => GROUPS.map((g) => GROUP[g]), [])
  const values = useMemo(() => (found ? GROUPS.map((g) => found.groups[g]) : []), [found])

  if (error) return <p role="alert" className="text-blocked">{error}</p>
  if (!data) return <Skeleton className="h-96 w-full" />
  const heading = <h1 tabIndex={-1} data-page-heading>Impact: how many customers are affected?</h1>
  if (!found) return <>{heading}<NotRun /></>

  const numbers = [
    { label: "New reviews to open", value: found.rows.filter((r) => r.open_new_review).length, href: "#/replay" },
    { label: "Recommended for refund review", value: rupees(found.outstanding_paise), href: "#/replay?show=mistake" },
    { label: "Cases a person must check", value: found.rows.filter((r) => r.needs_person).length, href: "#/replay?show=person" },
  ]

  return (
    <>
      {heading}
      <p>
        {found.searched} old refusals were searched and {found.reviewed} were counted. These are made-up cases: they
        show the system works, not how often real shops get it wrong.
      </p>
      <div className="grid gap-4 md:grid-cols-3">
        {numbers.map((n) => (
          <a key={n.label} href={n.href} className="rounded-lg">
            <Card className="h-full px-4 hover:border-primary">
              <p className="text-3xl font-semibold">{n.value}</p>
              <p>{n.label}</p>
            </Card>
          </a>
        ))}
      </div>
      <Card>
        <CardHeader><h2>Of the {found.reviewed} counted cases</h2></CardHeader>
        <CardContent className="grid items-center gap-4 md:grid-cols-2">
          <Suspense fallback={<Skeleton className="h-52 w-full" />}>
            <BarChart labels={labels} values={values} />
          </Suspense>
          <Table className="text-sm">
            <TableHeader>
              <TableRow><TableHead>Result</TableHead><TableHead>Cases</TableHead></TableRow>
            </TableHeader>
            <TableBody>
              {GROUPS.map((g) => (
                <TableRow key={g}>
                  <TableCell>
                    <a className="inline-flex min-h-11 items-center text-primary underline underline-offset-4" href={`#/replay?show=${g}`}>{GROUP[g]}</a>
                  </TableCell>
                  <TableCell>{found.groups[g]} of {found.reviewed}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
      <Button variant="outline" className="h-11" aria-expanded={picture} onClick={() => setPicture(!picture)}>
        <Share2 aria-hidden className="size-5" />
        {picture ? "Hide the picture" : "Show the cases as a picture"}
      </Button>
      {picture && (
        <>
          <p className="text-sm text-muted-foreground">The same cases are listed on the Replay screen.</p>
          <Suspense fallback={<Skeleton className="h-96 w-full" />}>
            <Picture data={found} />
          </Suspense>
        </>
      )}
    </>
  )
}
