import { createFileRoute } from "@tanstack/react-router"
import { useRouteLoaderData } from "@tanstack/react-router"
import { ChatInterface } from "@/components/chat/ChatInterface"
import { useProject } from "@/lib/hooks/useWorkspace"

export const Route = createFileRoute("/(app)/workspaces/$workspaceId/projects/$projectId/chat")({
  component: ChatPage,
  head: () => ({
    meta: [
      {
        title: "Chat - NexaAI Workspace",
      },
    ],
  }),
})

function ChatPage() {
  const { workspaceId, projectId } = useRouteLoaderData("/(app)/workspaces/$workspaceId/projects/$projectId") as {
    workspaceId: string
    projectId: string
  }
  const { project } = useProject(projectId)

  return (
    <div className="h-[calc(100vh-4rem)]">
      <ChatInterface projectId={projectId} />
    </div>
  )
}