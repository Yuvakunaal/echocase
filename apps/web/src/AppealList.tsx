import { ArrowRight } from "lucide-react"
import { Card } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { day, type Appeal, type User } from "./api"
import { advice, CaseState } from "./status"
import { useLoad } from "./useLoad"

export function AppealList({ user, onSignedOut }: { user: User; onSignedOut: () => void }) {
  const { data, error } = useLoad<Appeal[]>("/v1/appeals", user, onSignedOut)
  return (
    <>
      <h1 tabIndex={-1} data-page-heading>Appeals</h1>
      <p>Refunds that were refused. Open one to see why, and what to do.</p>
      {error && <p role="alert" className="text-blocked">{error}</p>}
      {!data && !error && <Skeleton className="h-48 w-full" />}
      {data && (
        <Card className="overflow-x-auto py-0">
          <Table className="text-sm">
            <TableHeader>
              <TableRow>
                <TableHead className="pl-4">Appeal</TableHead>
                <TableHead>Refused on</TableHead>
                <TableHead>What the rules say now</TableHead>
                <TableHead>Where it stands</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.map((appeal) => (
                <TableRow key={appeal.decision_id}>
                  <TableCell className="pl-4">
                    <a
                      href={`#/appeals/${appeal.decision_id}`}
                      className="inline-flex min-h-11 items-center gap-1.5 font-semibold text-primary underline-offset-4 hover:underline"
                    >
                      Open <span className="font-mono">{appeal.decision_id}</span>
                      <ArrowRight aria-hidden className="size-4" />
                    </a>
                    <span className="block capitalize">{appeal.product}</span>
                  </TableCell>
                  <TableCell>{day(appeal.refused_at)}</TableCell>
                  <TableCell>{advice(appeal)}</TableCell>
                  <TableCell><CaseState appeal={appeal} /></TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Card>
      )}
    </>
  )
}
