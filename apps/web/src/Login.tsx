import { BookOpen, UserCheck } from "lucide-react"
import { useState } from "react"
import { Card } from "@/components/ui/card"
import { request, type User } from "./api"
import { Logo } from "./Logo"

const PEOPLE = [
  { id: "reviewer", icon: UserCheck, title: "Support reviewer", text: "Look at appeals and approve or reject them." },
  { id: "owner", icon: BookOpen, title: "Lesson owner", text: "Approves lessons. Can look at appeals, but not decide them." },
]

export function Login({ onUser }: { onUser: (user: User) => void }) {
  const [error, setError] = useState("")

  async function signIn(id: string) {
    try {
      onUser(await request<User>("/v1/login", null, { user: id }))
    } catch (problem) {
      setError((problem as Error).message)
    }
  }

  return (
    <main className="mx-auto flex min-h-svh max-w-xl flex-col justify-center gap-6 p-6">
      <div>
        <h1 className="flex items-center gap-3">
          <Logo className="size-11" />EchoCase
        </h1>
        <p className="mt-2">
          A shop refused a customer’s refund. EchoCase checks whether that was a mistake, and a
          person decides what happens next.
        </p>
      </div>
      <h2>Who are you?</h2>
      {PEOPLE.map(({ id, icon: Icon, title, text }) => (
        <button key={id} onClick={() => signIn(id)} className="cursor-pointer rounded-lg text-left">
          <Card className="flex-row items-center gap-4 px-4 hover:border-primary">
            <Icon aria-hidden className="size-6 shrink-0 text-primary" />
            <span>
              <span className="block font-semibold">{title}</span>
              <span className="block text-muted-foreground">{text}</span>
            </span>
          </Card>
        </button>
      ))}
      {error && <p role="alert" className="text-blocked">{error}</p>}
      <p className="text-sm text-muted-foreground">
        Demo sign-in: no password. Every order and customer here is made up.
      </p>
    </main>
  )
}
