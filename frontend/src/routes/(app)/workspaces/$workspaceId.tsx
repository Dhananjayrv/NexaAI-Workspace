import { createFileRoute, Outlet } from "@tanstack/react-router"
import { useWorkspaces } from "@/lib/hooks/useWorkspace"

export const Route = createFileRoute("/(app)/workspaces/$workspaceId")({
  component: WorkspaceLayout,
  beforeLoad: async ({ context }) => {
    const { workspaces } = useWorkspaces()
    const workspace = workspaces.find((w) => w.id === context.workspaceId)
    if (!workspace) {
      throw new Error("Workspace not found")
    }
  },
})

function WorkspaceLayout() {
  return <Outlet />
}