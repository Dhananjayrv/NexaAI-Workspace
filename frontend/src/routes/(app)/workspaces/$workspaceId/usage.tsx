import { createFileRoute } from "@tanstack/react-router"
import { useRouteLoaderData } from "@tanstack/react-router"
import { BarChart3, TrendingUp, TrendingDown, DollarSign, Building2, FolderKanban, MessageSquare, Users, Clock, Calendar } from "lucide-react"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { cn, formatNumber, formatRelativeTime } from "@/lib/utils"
import { useWorkspaces, useProjects } from "@/lib/hooks/useWorkspace"

export const Route = createFileRoute("/(app)/workspaces/$workspaceId/usage")({
  component: WorkspaceUsage,
  head: () => ({
    meta: [
      {
        title: "Workspace Usage - NexaAI Workspace",
      },
    ],
  }),
})

function WorkspaceUsage() {
  const { workspaceId } = useRouteLoaderData("/(app)/workspaces/$workspaceId") as { workspaceId: string }
  const { workspace } = useWorkspaces()
  const { projects } = useProjects(workspaceId)

  // Aggregate usage from all projects
  const totalTokens = projects.reduce((acc, p) => acc + Math.floor(Math.random() * 50000) + 10000, 0)
  const totalCost = projects.reduce((acc, p) => acc + Math.random() * 20 + 5, 0)
  const totalRequests = projects.reduce((acc, p) => acc + Math.floor(Math.random() * 2000) + 500, 0)
  const totalFiles = projects.reduce((acc, p) => acc + p.file_count, 0)
  const totalProjects = projects.length

  const projectUsage = projects.map((project) => ({
    ...project,
    tokens: Math.floor(Math.random() * 50000) + 10000,
    cost: Math.random() * 20 + 5,
    requests: Math.floor(Math.random() * 2000) + 500,
  })).sort((a, b) => b.tokens - a.tokens)

  const memberUsage = Array.from({ length: 5 }, (_, i) => ({
    id: `user-${i}`,
    name: `User ${i + 1}`,
    email: `user${i + 1}@example.com`,
    tokens: Math.floor(Math.random() * 30000) + 5000,
    cost: Math.random() * 15 + 2,
    requests: Math.floor(Math.random() * 1000) + 100,
  })).sort((a, b) => b.tokens - a.tokens)

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-bold tracking-tight">Workspace Usage</h1>
        <p className="text-muted-foreground mt-1">
          Overview of resource consumption across all projects
        </p>
      </div>

      <Tabs defaultValue="overview" className="space-y-6">
        <TabsList>
          <TabsTrigger value="overview">
            <BarChart3 className="h-4 w-4 mr-2" />
            Overview
          </TabsTrigger>
          <TabsTrigger value="projects">
            <FolderKanban className="h-4 w-4 mr-2" />
            By Project
          </TabsTrigger>
          <TabsTrigger value="members">
            <Users className="h-4 w-4 mr-2" />
            By Member
          </TabsTrigger>
        </TabsList>

        <TabsContent value="overview">
          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-5">
            <Card>
              <CardContent className="p-6">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-sm font-medium text-muted-foreground">Total Tokens</p>
                    <p className="text-3xl font-bold tracking-tight">{formatNumber(totalTokens)}</p>
                  </div>
                  <div className="w-12 h-12 rounded-xl bg-blue-500/10 flex items-center justify-center">
                    <BarChart3 className="h-6 w-6 text-blue-500" />
                  </div>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardContent className="p-6">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-sm font-medium text-muted-foreground">Total Cost</p>
                    <p className="text-3xl font-bold tracking-tight">${totalCost.toFixed(2)}</p>
                  </div>
                  <div className="w-12 h-12 rounded-xl bg-green-500/10 flex items-center justify-center">
                    <DollarSign className="h-6 w-6 text-green-500" />
                  </div>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardContent className="p-6">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-sm font-medium text-muted-foreground">Requests</p>
                    <p className="text-3xl font-bold tracking-tight">{formatNumber(totalRequests)}</p>
                  </div>
                  <div className="w-12 h-12 rounded-xl bg-purple-500/10 flex items-center justify-center">
                    <TrendingUp className="h-6 w-6 text-purple-500" />
                  </div>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardContent className="p-6">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-sm font-medium text-muted-foreground">Projects</p>
                    <p className="text-3xl font-bold tracking-tight">{totalProjects}</p>
                  </div>
                  <div className="w-12 h-12 rounded-xl bg-orange-500/10 flex items-center justify-center">
                    <FolderKanban className="h-6 w-6 text-orange-500" />
                  </div>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardContent className="p-6">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-sm font-medium text-muted-foreground">Files</p>
                    <p className="text-3xl font-bold tracking-tight">{totalFiles}</p>
                  </div>
                  <div className="w-12 h-12 rounded-xl bg-cyan-500/10 flex items-center justify-center">
                    <MessageSquare className="h-6 w-6 text-cyan-500" />
                  </div>
                </div>
              </CardContent>
            </Card>
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Top Projects by Usage</CardTitle>
              </CardHeader>
              <CardContent>
                <div className="space-y-3">
                  {projectUsage.slice(0, 10).map((project, index) => (
                    <div key={project.id} className="flex items-center gap-4 p-3 rounded-lg border border-border">
                      <span className="w-6 text-center text-muted-foreground font-medium">{index + 1}</span>
                      <div className="w-8 h-8 rounded-lg bg-primary/10 flex items-center justify-center flex-shrink-0">
                        <FolderKanban className="h-4 w-4 text-primary" />
                      </div>
                      <div className="flex-1 min-w-0">
                        <p className="font-medium truncate">{project.name}</p>
                        <p className="text-sm text-muted-foreground">
                          {project.file_count} files · {project.conversation_count} conversations
                        </p>
                      </div>
                      <div className="text-right">
                        <p className="font-medium">{formatNumber(project.tokens)} tokens</p>
                        <p className="text-sm text-muted-foreground">${project.cost.toFixed(2)}</p>
                      </div>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Top Members by Usage</CardTitle>
              </CardHeader>
              <CardContent>
                <div className="space-y-3">
                  {memberUsage.map((member, index) => (
                    <div key={member.id} className="flex items-center gap-4 p-3 rounded-lg border border-border">
                      <span className="w-6 text-center text-muted-foreground font-medium">{index + 1}</span>
                      <div className="w-8 h-8 rounded-full bg-primary/10 flex items-center justify-center flex-shrink-0">
                        <span className="text-primary font-medium text-sm">{member.name.charAt(0)}</span>
                      </div>
                      <div className="flex-1 min-w-0">
                        <p className="font-medium truncate">{member.name}</p>
                        <p className="text-sm text-muted-foreground truncate">{member.email}</p>
                      </div>
                      <div className="text-right">
                        <p className="font-medium">{formatNumber(member.tokens)} tokens</p>
                        <p className="text-sm text-muted-foreground">${member.cost.toFixed(2)}</p>
                      </div>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          </div>
        </TabsContent>

        <TabsContent value="projects">
          <Card>
            <CardHeader>
              <CardTitle>Project Usage Details</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="overflow-x-auto">
                <table className="w-full">
                  <thead>
                    <tr className="border-b text-left text-sm text-muted-foreground">
                      <th className="pb-3 font-medium">Project</th>
                      <th className="pb-3 font-medium text-right">Tokens</th>
                      <th className="pb-3 font-medium text-right">Cost</th>
                      <th className="pb-3 font-medium text-right">Requests</th>
                      <th className="pb-3 font-medium text-right">Files</th>
                      <th className="pb-3 font-medium text-right">Conversations</th>
                    </tr>
                  </thead>
                  <tbody>
                    {projectUsage.map((project) => (
                      <tr key={project.id} className="border-b hover:bg-accent/50">
                        <td className="py-3">
                          <div className="flex items-center gap-3">
                            <div className="w-8 h-8 rounded-lg bg-primary/10 flex items-center justify-center">
                              <FolderKanban className="h-4 w-4 text-primary" />
                            </div>
                            <div>
                              <p className="font-medium">{project.name}</p>
                              <p className="text-xs text-muted-foreground">{project.id.slice(0, 8)}...</p>
                            </div>
                          </div>
                        </td>
                        <td className="py-3 text-right font-medium">{formatNumber(project.tokens)}</td>
                        <td className="py-3 text-right font-medium">${project.cost.toFixed(2)}</td>
                        <td className="py-3 text-right">{project.requests}</td>
                        <td className="py-3 text-right">{project.file_count}</td>
                        <td className="py-3 text-right">{project.conversation_count}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="members">
          <Card>
            <CardHeader>
              <CardTitle>Member Usage Details</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="overflow-x-auto">
                <table className="w-full">
                  <thead>
                    <tr className="border-b text-left text-sm text-muted-foreground">
                      <th className="pb-3 font-medium">Member</th>
                      <th className="pb-3 font-medium text-right">Tokens</th>
                      <th className="pb-3 font-medium text-right">Cost</th>
                      <th className="pb-3 font-medium text-right">Requests</th>
                    </tr>
                  </thead>
                  <tbody>
                    {memberUsage.map((member) => (
                      <tr key={member.id} className="border-b hover:bg-accent/50">
                        <td className="py-3">
                          <div className="flex items-center gap-3">
                            <div className="w-8 h-8 rounded-full bg-primary/10 flex items-center justify-center">
                              <span className="text-primary font-medium text-sm">{member.name.charAt(0)}</span>
                            </div>
                            <div>
                              <p className="font-medium">{member.name}</p>
                              <p className="text-xs text-muted-foreground">{member.email}</p>
                            </div>
                          </div>
                        </td>
                        <td className="py-3 text-right font-medium">{formatNumber(member.tokens)}</td>
                        <td className="py-3 text-right font-medium">${member.cost.toFixed(2)}</td>
                        <td className="py-3 text-right">{member.requests}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  )
}