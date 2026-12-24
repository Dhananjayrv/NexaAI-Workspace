import { createFileRoute, Outlet } from "@tanstack/react-router"
import { useAuth } from "@/lib/auth"
import { useWorkspaces } from "@/lib/hooks/useWorkspace"
import { WorkspaceSwitcher } from "@/components/workspace/WorkspaceSwitcher"
import { AppSidebar } from "@/components/layout/AppSidebar"
import { Header } from "@/components/layout/Header"
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarHeader,
  SidebarInset,
  SidebarProvider,
  SidebarTrigger,
} from "@/components/ui/sidebar"
import type { WorkspacePublic } from "@/types/workspace"

export const Route = createFileRoute("/(app)/_layout")({
  component: AppLayout,
  beforeLoad: async () => {
    const { isAuthenticated } = useAuth()
    if (!isAuthenticated) {
      throw redirect({ to: "/login" })
    }
  },
})

function AppLayout() {
  const { user } = useAuth()
  const { workspaces, isLoading: workspacesLoading } = useWorkspaces()
  const router = useRouterState()
  const currentPath = router.location.pathname

  // Get current workspace from path
  const pathParts = currentPath.split("/")
  const currentWorkspaceId = pathParts[3] // /(app)/workspaces/[workspaceId]/...
  const currentWorkspace = workspaces.find((w) => w.id === currentWorkspaceId) ?? workspaces[0]

  return (
    <SidebarProvider>
      <Sidebar>
        <SidebarHeader className="px-4 py-4">
          <WorkspaceSwitcher
            currentWorkspace={currentWorkspace}
            onSelect={(workspaceId) => {}}
          />
        </SidebarHeader>
        <SidebarContent>
          <AppSidebar
            currentWorkspace={currentWorkspace}
            workspaces={workspaces}
            currentPath={currentPath}
          />
        </SidebarContent>
        <SidebarFooter className="px-4 py-4">
          <div className="text-xs text-muted-foreground text-center">
            NexaAI Workspace v1.0.0
          </div>
        </SidebarFooter>
      </Sidebar>
      <SidebarInset>
        <Header currentWorkspace={currentWorkspace} user={user} />
        <main className="flex-1 p-6 md:p-8">
          <div className="mx-auto max-w-7xl">
            <Outlet />
          </div>
        </main>
      </SidebarInset>
    </SidebarProvider>
  )
}

import { redirect, useRouterState } from "@tanstack/react-router"