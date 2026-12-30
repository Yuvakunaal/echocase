import { ArrowRight, Download, Printer } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { request, type Case, type User } from "./api"
import { useLoad } from "./useLoad"

export function ReportList({ user, onSignedOut }: { user: User; onSignedOut: () => void }) {
  const { data, error } = useLoad<{ case: string }[]>("/v1/reports", user, onSignedOut)
  return (
    <>
      <h1 tabIndex={-1} data-page-heading>Audit reports</h1>
      <p>One written record per case: what happened, what the rules found, and the evidence. All made up.</p>
      {error && <p role="alert" className="text-blocked">{error}</p>}
      {!data && !error && <Skeleton className="h-48 w-full" />}
      <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {data?.map((report) => (
          <li key={report.case}>
            <a href={`#/reports/${report.case}`} className="block rounded-lg">
              <Card className="flex-row items-center justify-between px-4 hover:border-primary">
                <span className="font-semibold">Report <span className="font-mono">D-{report.case}</span></span>
                <ArrowRight aria-hidden className="size-5 text-primary" />
              </Card>
            </a>
          </li>
        ))}
      </ul>
    </>
  )
}

/** The reports use only headings, bullet lists and plain lines. */
function Text({ markdown }: { markdown: string }) {
  const clean = (line: string) => line.replace(/`/g, "")
  const blocks: React.ReactNode[] = []
  let items: string[] = []
  const flush = (key: number) => {
    if (items.length) {
      blocks.push(<ul key={`l${key}`} className="list-disc space-y-1 pl-5">{items.map((t, i) => <li key={i} className="break-words">{t}</li>)}</ul>)
      items = []
    }
  }
  markdown.split("\n").forEach((line, i) => {
    if (line.startsWith("- ")) return void items.push(clean(line.slice(2)))
    flush(i)
    if (line.startsWith("## ")) blocks.push(<h2 key={i} className="pt-2">{clean(line.slice(3))}</h2>)
    else if (line.startsWith("# ")) blocks.push(<h1 key={i} tabIndex={-1} data-page-heading>{clean(line.slice(2))}</h1>)
    else if (line.trim()) blocks.push(<p key={i}>{clean(line)}</p>)
  })
  flush(-1)
  return <>{blocks}</>
}

export function Report({ id, user, onSignedOut }: { id: string; user: User; onSignedOut: () => void }) {
  const { data, error } = useLoad<{ case: string; markdown: string }>(`/v1/reports/${id}`, user, onSignedOut)

  // The report is a saved record. A decision made since then is shown above it.
  const { data: now } = useLoad<Case>(`/v1/appeals/D-${id}`, user, onSignedOut)

  async function download() {
    const record = await request(`/v1/appeals/D-${id}`, user)
    const link = document.createElement("a")
    link.href = URL.createObjectURL(new Blob([JSON.stringify(record, null, 2)], { type: "application/json" }))
    link.download = `echocase-D-${id}.json`
    link.click()
    URL.revokeObjectURL(link.href)
  }

  if (error) return <p role="alert" className="text-blocked">{error}</p>
  if (!data) return <Skeleton className="h-96 w-full" />
  return (
    <>
      <div className="flex flex-wrap gap-3 print:hidden">
        <Button className="h-11" onClick={() => print()}>
          <Printer aria-hidden className="size-5" />Print or save as PDF
        </Button>
        <Button variant="outline" className="h-11" onClick={download}>
          <Download aria-hidden className="size-5" />Download data (JSON)
        </Button>
      </div>
      <p className="font-medium">
        {now?.review ? `Decided after this report: ${now.review.action.replace("_", " ")}, by ${now.review.reviewer}. ` : ""}
        <a className="text-primary underline underline-offset-4 print:hidden" href={`#/appeals/D-${id}`}>Open the case screen</a>
      </p>
      <Card className="gap-2 px-5 print:border-0 print:shadow-none">
        <Text markdown={data.markdown} />
      </Card>
    </>
  )
}
