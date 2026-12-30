import { BookOpen, Database, FileText, History, Inbox, LogOut, Share2 } from "lucide-react"
import { useCallback, useEffect, useState } from "react"
import { Badge } from "@/components/ui/badge"
import { Breadcrumb, BreadcrumbItem, BreadcrumbLink, BreadcrumbList, BreadcrumbPage, BreadcrumbSeparator } from "@/components/ui/breadcrumb"
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarHeader,
  SidebarInset,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarProvider,
  SidebarTrigger,
  useSidebar,
} from "@/components/ui/sidebar"
import { TooltipProvider } from "@/components/ui/tooltip"
import type { User } from "./api"
import { AppealList } from "./AppealList"
import { CasePage } from "./CasePage"
import { Impact } from "./Impact"
import { Lessons } from "./Lessons"
import { Login } from "./Login"
import { Logo } from "./Logo"
import { Replay } from "./Replay"
import { Report, ReportList } from "./Reports"
import { Search } from "./Search"

const SCREENS = [
  { path: "", label: "Appeals", icon: Inbox },
  { path: "replay", label: "Replay", icon: History },
  { path: "impact", label: "Impact", icon: Share2 },
  { path: "lessons", label: "Lesson", icon: BookOpen },
  { path: "reports", label: "Audit reports", icon: FileText },
]

const saved = () => JSON.parse(sessionStorage.getItem("user") ?? "null") as User | null

export default function App() {
  const [user, setUser] = useState<User | null>(saved)
  const [hash, setHash] = useState(location.hash)

  useEffect(() => {
    const onChange = () => setHash(location.hash)
    addEventListener("hashchange", onChange)
    return () => removeEventListener("hashchange", onChange)
  }, [])

  const signIn = useCallback((next: User | null) => {
    if (next) sessionStorage.setItem("user", JSON.stringify(next))
    else sessionStorage.removeItem("user")
    setUser(next)
  }, [])
  const signOut = useCallback(() => signIn(null), [signIn])

  // A new page starts with the keyboard at the top, not on the link that was used.
  const route = hash.split("?")[0]
  useEffect(() => {
    ;(document.activeElement as HTMLElement | null)?.blur()
    scrollTo(0, 0)
  }, [route])

  if (!user) return <Login onUser={signIn} />

  const [path, search] = hash.replace(/^#\/?/, "").split("?")
  const [section, id] = path.split("/")
  // A replayed case was opened from the Replay screen, so lead back there.
  const under = section === "appeals" && id?.startsWith("D-H") ? "replay" : section === "appeals" ? "" : section
  const screen = SCREENS.find((s) => s.path === under) ?? SCREENS[0]
  const props = { user, onSignedOut: signOut }

  const page =
    section === "appeals" && id ? <CasePage key={id} id={id} {...props} />
    : section === "replay" ? <Replay query={new URLSearchParams(search)} {...props} />
    : section === "impact" ? <Impact {...props} />
    : section === "lessons" ? <Lessons {...props} />
    : section === "reports" ? (id ? <Report key={id} id={id} {...props} /> : <ReportList {...props} />)
    : <AppealList {...props} />

  return (
    <TooltipProvider>
      <SidebarProvider style={{ "--sidebar-width": "13rem" } as React.CSSProperties}>
        <Sidebar className="print:hidden">
          <SidebarHeader className="px-4 py-3">
            <a href="#/" className="flex items-center gap-2.5 text-xl font-semibold tracking-tight">
              <Logo />EchoCase
            </a>
          </SidebarHeader>
          <SidebarContent className="px-2">
            <Menu current={screen.path} />
          </SidebarContent>
          <SidebarFooter className="px-2 pb-3">
            <p className="px-2 text-sm">Signed in as <strong>{user.name}</strong></p>
            <SidebarMenu>
              <SidebarMenuItem>
                <SidebarMenuButton className="h-11" onClick={signOut}>
                  <LogOut aria-hidden className="size-5" />Change person
                </SidebarMenuButton>
              </SidebarMenuItem>
            </SidebarMenu>
          </SidebarFooter>
        </Sidebar>
        <SidebarInset className="min-w-0">
          <header className="flex flex-wrap items-center gap-3 border-b bg-card px-4 py-2 print:hidden">
            <SidebarTrigger className="size-11" />
            <Breadcrumb>
              <BreadcrumbList>
                <BreadcrumbItem>
                  {id ? <BreadcrumbLink href={`#/${screen.path}`}>{screen.label}</BreadcrumbLink> : <BreadcrumbPage>{screen.label}</BreadcrumbPage>}
                </BreadcrumbItem>
                {id && (
                  <>
                    <BreadcrumbSeparator />
                    <BreadcrumbItem><BreadcrumbPage className="font-mono">{id}</BreadcrumbPage></BreadcrumbItem>
                  </>
                )}
              </BreadcrumbList>
            </Breadcrumb>
            <div className="ml-auto flex flex-wrap items-center gap-2">
              <Badge variant="outline" className="gap-1.5 border-pending text-pending">
                <Database aria-hidden />Made-up data · saved records
              </Badge>
              <Search user={user} />
            </div>
          </header>
          <div className="mx-auto w-full max-w-6xl space-y-4 p-4 md:p-6">{page}</div>
        </SidebarInset>
      </SidebarProvider>
    </TooltipProvider>
  )
}

function Menu({ current }: { current: string }) {
  const { setOpenMobile } = useSidebar()
  return (
    <SidebarMenu>
      {SCREENS.map(({ path, label, icon: Icon }) => (
        <SidebarMenuItem key={path}>
          <SidebarMenuButton asChild isActive={path === current} className="h-11 text-base">
            <a href={`#/${path}`} aria-current={path === current ? "page" : undefined} onClick={() => setOpenMobile(false)}>
              <Icon aria-hidden className="size-5" />{label}
            </a>
          </SidebarMenuButton>
        </SidebarMenuItem>
      ))}
    </SidebarMenu>
  )
}
