import { createFileRoute, Outlet } from "@tanstack/react-router"
import { useProject } from "@/lib/hooks/useWorkspace"

export const Route = createFileRoute("/(app)/workspaces/$workspaceId/projects/$projectId")({
  component: ProjectLayout,
  beforeLoad: async ({ context }) => {
    const { project } = useProject(context.projectId)
    if (!project) {
      throw new Error("Project not found")
    }
  },
})

function ProjectLayout() {
  return <Outlet />
}