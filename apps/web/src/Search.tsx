import { BookOpen, FileText, Search as Glass } from "lucide-react"
import { useEffect, useState } from "react"
import { Button } from "@/components/ui/button"
import { Command, CommandDialog, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from "@/components/ui/command"
import { request, type Appeal, type Lesson, type ReplayData, type User } from "./api"

type Found = { cases: string[]; lessons: Lesson[] }

export function Search({ user }: { user: User }) {
  const [open, setOpen] = useState(false)
  const [found, setFound] = useState<Found>({ cases: [], lessons: [] })

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key.toLowerCase() === "k" && (event.metaKey || event.ctrlKey)) {
        event.preventDefault()
        setOpen((was) => !was)
      }
    }
    addEventListener("keydown", onKey)
    return () => removeEventListener("keydown", onKey)
  }, [])

  useEffect(() => {
    if (!open) return
    Promise.all([
      request<Appeal[]>("/v1/appeals", user),
      request<ReplayData>("/v1/replay", user),
      request<Lesson[]>("/v1/lessons", user),
    ])
      .then(([appeals, replay, lessons]) =>
        setFound({ cases: [...appeals, ...(replay.available ? replay.rows : [])].map((c) => c.decision_id), lessons }),
      )
      .catch(() => setFound({ cases: [], lessons: [] }))
  }, [open, user])

  function go(hash: string) {
    setOpen(false)
    location.hash = hash
  }

  return (
    <>
      <Button variant="outline" className="h-11" onClick={() => setOpen(true)}>
        <Glass aria-hidden className="size-5" />
        Search <kbd className="hidden text-xs text-muted-foreground sm:inline">⌘K</kbd>
      </Button>
      <CommandDialog open={open} onOpenChange={setOpen} title="Search" description="Open a case or a lesson">
        <Command>
          <CommandInput placeholder="Type a case number, like D-104" />
          <CommandList>
            <CommandEmpty>Nothing found.</CommandEmpty>
            <CommandGroup heading="Lessons">
              {found.lessons.map((l) => (
                <CommandItem key={l.lesson_id} value={`${l.lesson_id} ${l.title}`} onSelect={() => go("#/lessons")}>
                  <BookOpen aria-hidden />{l.lesson_id}: {l.title}
                </CommandItem>
              ))}
            </CommandGroup>
            <CommandGroup heading="Cases">
              {found.cases.map((id) => (
                <CommandItem key={id} value={id} onSelect={() => go(`#/appeals/${id}`)}>
                  <FileText aria-hidden />{id}
                </CommandItem>
              ))}
            </CommandGroup>
          </CommandList>
        </Command>
      </CommandDialog>
    </>
  )
}
