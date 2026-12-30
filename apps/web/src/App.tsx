import { Database, Inbox, LogOut } from "lucide-react"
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
} from "@/components/ui/sidebar"
import { TooltipProvider } from "@/components/ui/tooltip"
import type { User } from "./api"
import { AppealList } from "./AppealList"
import { CasePage } from "./CasePage"
import { Login } from "./Login"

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

  if (!user) return <Login onUser={signIn} />

  const id = hash.match(/^#\/appeals\/([\w-]+)$/)?.[1]

  return (
    <TooltipProvider>
      <SidebarProvider style={{ "--sidebar-width": "13rem" } as React.CSSProperties}>
        <Sidebar>
          <SidebarHeader className="px-4 py-3 text-xl font-semibold">EchoCase</SidebarHeader>
          <SidebarContent className="px-2">
            <SidebarMenu>
              <SidebarMenuItem>
                <SidebarMenuButton asChild isActive className="h-11 text-base">
                  <a href="#/"><Inbox aria-hidden className="size-5" />Appeals</a>
                </SidebarMenuButton>
              </SidebarMenuItem>
            </SidebarMenu>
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
        <SidebarInset>
          <header className="flex flex-wrap items-center gap-3 border-b bg-card px-4 py-2">
            <SidebarTrigger className="size-11" />
            <Breadcrumb>
              <BreadcrumbList>
                <BreadcrumbItem>
                  {id ? <BreadcrumbLink href="#/">Appeals</BreadcrumbLink> : <BreadcrumbPage>Appeals</BreadcrumbPage>}
                </BreadcrumbItem>
                {id && (
                  <>
                    <BreadcrumbSeparator />
                    <BreadcrumbItem><BreadcrumbPage className="font-mono">{id}</BreadcrumbPage></BreadcrumbItem>
                  </>
                )}
              </BreadcrumbList>
            </Breadcrumb>
            <Badge variant="outline" className="ml-auto gap-1.5 border-pending text-pending">
              <Database aria-hidden />Made-up data · saved records
            </Badge>
          </header>
          <div className="mx-auto w-full max-w-6xl space-y-4 p-4 md:p-6">
            {id ? <CasePage key={id} id={id} user={user} onSignedOut={signOut} /> : <AppealList user={user} onSignedOut={signOut} />}
          </div>
        </SidebarInset>
      </SidebarProvider>
    </TooltipProvider>
  )
}
