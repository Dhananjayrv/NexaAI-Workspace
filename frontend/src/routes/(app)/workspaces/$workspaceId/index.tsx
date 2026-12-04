import { createFileRoute } from "@tanstack/react-router"
import { useRouteLoaderData } from "@tanstack/react-router"
import { LayoutDashboard, FolderKanban, MessageSquare, Users, BarChart3, TrendingUp, FileText, Key, Plus } from "lucide-react"
import { Link } from "@tanstack/react-router"
import { useWorkspaces, useProjects } from "@/lib/hooks/useWorkspace"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { cn, formatNumber } from "@/lib/utils"
import type { WorkspacePublic, ProjectPublic } from "@/types/workspace"

export const Route = createFileRoute("/(app)/workspaces/$workspaceId/")({
  component: Dashboard,
  head: () => ({
    meta: [
      {
        title: "Dashboard - NexaAI Workspace",
      },
    ],
  }),
})

function Dashboard() {
  const { workspaceId } = useRouteLoaderData("/(app)/workspaces/$workspaceId") as { workspaceId: string }
  const { workspace } = useWorkspaces()
  const { projects, isLoading: projectsLoading } = useProjects(workspaceId)

  const currentWorkspace = workspace as WorkspacePublic | undefined
  const projectList = projects as ProjectPublic[]

  const stats = [
    {
      title: "Projects",
      value: projectList.length,
      icon: FolderKanban,
      color: "text-blue-500",
      bg: "bg-blue-500/10",
      href: `/(app)/workspaces/${workspaceId}/projects`,
    },
    {
      title: "Conversations",
      value: projectList.reduce((acc, p) => acc + p.conversation_count, 0),
      icon: MessageSquare,
      color: "text-green-500",
      bg: "bg-green-500/10",
      href: `#`,
    },
    {
      title: "Files",
      value: projectList.reduce((acc, p) => acc + p.file_count, 0),
      icon: FileText,
      color: "text-purple-500",
      bg: "bg-purple-500/10",
      href: `#`,
    },
    {
      title: "API Keys",
      value: projectList.reduce((acc, p) => acc + p.api_key_count, 0),
      icon: Key,
      color: "text-orange-500",
      bg: "bg-orange-500/10",
      href: `/(app)/workspaces/${workspaceId}/api-keys`,
    },
  ]

  const recentProjects = projectList.slice(0, 5)

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-bold tracking-tight">
          {currentWorkspace?.name ?? "Workspace"} Dashboard
        </h1>
        <p className="text-muted-foreground mt-1">
          Overview of your workspace activity and projects
        </p>
      </div>

      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
        {stats.map((stat) => (
          <Card key={stat.title}>
            <CardContent className="flex items-center justify-between p-6">
              <div>
                <p className="text-sm font-medium text-muted-foreground">{stat.title}</p>
                <p className="text-3xl font-bold tracking-tight">{formatNumber(stat.value)}</p>
              </div>
              <div className={cn("w-12 h-12 rounded-xl flex items-center justify-center", stat.bg)}>
                <stat.icon className={cn("h-6 w-6", stat.color)} />
              </div>
            </CardContent>
          </Card>
        ))}
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle>Recent Projects</CardTitle>
            <Link
              to={`/(app)/workspaces/${workspaceId}/projects`}
              className="text-sm text-primary hover:underline"
            >
              View all
            </Link>
          </CardHeader>
          <CardContent>
            {projectsLoading ? (
              <div className="space-y-4">
                {[1, 2, 3].map((i) => (
                  <div key={i} className="h-16 animate-pulse bg-muted rounded-lg" />
                ))}
              </div>
            ) : projectList.length === 0 ? (
              <div className="text-center py-8 text-muted-foreground">
                <FolderKanban className="h-12 w-12 mx-auto mb-4 opacity-50" />
                <p className="text-sm">No projects yet</p>
                <Link
                  to={`/(app)/workspaces/${workspaceId}/projects/new`}
                  className="text-primary hover:underline text-sm mt-2 inline-block"
                >
                  Create your first project
                </Link>
              </div>
            ) : (
              <div className="space-y-4">
                {recentProjects.map((project) => (
                  <Link
                    key={project.id}
                    to={`/(app)/workspaces/${workspaceId}/projects/${project.id}`}
                    className="flex items-center gap-4 p-3 rounded-lg hover:bg-accent transition-colors"
                  >
                    <div className="w-10 h-10 rounded-lg bg-primary/10 flex items-center justify-center flex-shrink-0">
                      <FolderKanban className="h-5 w-5 text-primary" />
                    </div>
                    <div className="flex-1 min-w-0">
                      <p className="font-medium truncate">{project.name}</p>
                      <p className="text-sm text-muted-foreground">
                        {project.file_count} files · {project.conversation_count} chats
                      </p>
                    </div>
                    <TrendingUp className="h-4 w-4 text-muted-foreground" />
                  </Link>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle>Quick Actions</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="grid gap-3 sm:grid-cols-2">
              <Link
                to={`/(app)/workspaces/${workspaceId}/projects/new`}
                className="flex items-center gap-3 p-4 rounded-lg border border-border hover:bg-accent transition-colors"
              >
                <div className="w-10 h-10 rounded-lg bg-green-500/10 flex items-center justify-center">
                  <Plus className="h-5 w-5 text-green-500" />
                </div>
                <div>
                  <p className="font-medium">New Project</p>
                  <p className="text-sm text-muted-foreground">Create a new project</p>
                </div>
              </Link>

              <Link
                to={`/(app)/workspaces/${workspaceId}/projects/${projectList[0]?.id}/chat`}
                className="flex items-center gap-3 p-4 rounded-lg border border-border hover:bg-accent transition-colors"
              >
                <div className="w-10 h-10 rounded-lg bg-blue-500/10 flex items-center justify-center">
                  <MessageSquare className="h-5 w-5 text-blue-500" />
                </div>
                <div>
                  <p className="font-medium">Start Chat</p>
                  <p className="text-sm text-muted-foreground">Chat with AI assistant</p>
                </div>
              </Link>

              <Link
                to={`/(app)/workspaces/${workspaceId}/settings`}
                className="flex items-center gap-3 p-4 rounded-lg border border-border hover:bg-accent transition-colors"
              >
                <div className="w-10 h-10 rounded-lg bg-purple-500/10 flex items-center justify-center">
                  <Users className="h-5 w-5 text-purple-500" />
                </div>
                <div>
                  <p className="font-medium">Manage Members</p>
                  <p className="text-sm text-muted-foreground">Invite team members</p>
                </div>
              </Link>

              <Link
                to={`/(app)/workspaces/${workspaceId}/usage`}
                className="flex items-center gap-3 p-4 rounded-lg border border-border hover:bg-accent transition-colors"
              >
                <div className="w-10 h-10 rounded-lg bg-orange-500/10 flex items-center justify-center">
                  <BarChart3 className="h-5 w-5 text-orange-500" />
                </div>
                <div>
                  <p className="font-medium">View Usage</p>
                  <p className="text-sm text-muted-foreground">Monitor your limits</p>
                </div>
              </Link>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  )
}