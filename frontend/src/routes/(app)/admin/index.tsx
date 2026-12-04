import { createFileRoute } from "@tanstack/react-router"
import { Users, Building2, Activity, Server, TrendingUp, AlertTriangle, CheckCircle, Loader2 } from "lucide-react"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { cn, formatNumber, formatRelativeTime } from "@/lib/utils"
import { useAuth } from "@/lib/auth"
import { UsersService, WorkspacesService } from "@/client"
import { useQuery } from "@tanstack/react-query"

export const Route = createFileRoute("/(app)/admin/")({
  component: AdminDashboard,
  head: () => ({
    meta: [
      {
        title: "Admin Dashboard - NexaAI Workspace",
      },
    ],
  }),
})

function AdminDashboard() {
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const { data: users } = useQuery({
    queryKey: ["adminUsers"],
    queryFn: async () => {
      const response = await UsersService.readUsers({ query: { skip: 0, limit: 100 } })
      return response.data.data
    },
  })

  const { data: workspaces } = useQuery({
    queryKey: ["adminWorkspaces"],
    queryFn: async () => {
      const response = await WorkspacesService.readWorkspaces({ query: { skip: 0, limit: 100 } })
      return response.data.data
    },
  })

  const stats = [
    {
      title: "Total Users",
      value: users?.length ?? 0,
      icon: Users,
      color: "text-blue-500",
      bg: "bg-blue-500/10",
    },
    {
      title: "Active Workspaces",
      value: workspaces?.filter((w: any) => w.is_active).length ?? 0,
      icon: Building2,
      color: "text-green-500",
      bg: "bg-green-500/10",
    },
    {
      title: "Total Workspaces",
      value: workspaces?.length ?? 0,
      icon: Building2,
      color: "text-purple-500",
      bg: "bg-purple-500/10",
    },
    {
      title: "System Health",
      value: "Healthy",
      icon: CheckCircle,
      color: "text-green-500",
      bg: "bg-green-500/10",
    },
  ]

  const recentUsers = users?.slice(0, 5) ?? []
  const recentWorkspaces = workspaces?.slice(0, 5) ?? []

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-bold tracking-tight">Admin Dashboard</h1>
        <p className="text-muted-foreground mt-1">
          System overview and administrative controls
        </p>
      </div>

      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
        {stats.map((stat) => (
          <Card key={stat.title}>
            <CardContent className="flex items-center justify-between p-6">
              <div>
                <p className="text-sm font-medium text-muted-foreground">{stat.title}</p>
                <p className="text-3xl font-bold tracking-tight">{typeof stat.value === "number" ? formatNumber(stat.value) : stat.value}</p>
              </div>
              <div className={cn("w-12 h-12 rounded-xl flex items-center justify-center", stat.bg)}>
                <stat.icon className={cn("h-6 w-6", stat.color)} />
              </div>
            </CardContent>
          </Card>
        ))}
      </div>

      <Tabs defaultValue="users" className="space-y-6">
        <TabsList>
          <TabsTrigger value="users">
            <Users className="h-4 w-4 mr-2" />
            Users
          </TabsTrigger>
          <TabsTrigger value="workspaces">
            <Building2 className="h-4 w-4 mr-2" />
            Workspaces
          </TabsTrigger>
          <TabsTrigger value="audit">
            <Activity className="h-4 w-4 mr-2" />
            Audit Logs
          </TabsTrigger>
          <TabsTrigger value="system">
            <Server className="h-4 w-4 mr-2" />
            System Health
          </TabsTrigger>
        </TabsList>

        <TabsContent value="users">
          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <CardTitle>Recent Users</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="space-y-3">
                {recentUsers.length === 0 ? (
                  <div className="text-center py-8 text-muted-foreground">
                    <Users className="h-12 w-12 mx-auto mb-4 opacity-50" />
                    <p className="text-sm">No users found</p>
                  </div>
                ) : (
                  recentUsers.map((user: any) => (
                    <div key={user.id} className="flex items-center gap-4 p-3 rounded-lg border border-border hover:bg-accent/50">
                      <div className="w-10 h-10 rounded-full bg-primary/10 flex items-center justify-center text-primary font-medium flex-shrink-0">
                        {user.full_name?.charAt(0) ?? user.email.charAt(0).toUpperCase()}
                      </div>
                      <div className="flex-1 min-w-0">
                        <p className="font-medium truncate">{user.full_name ?? user.email}</p>
                        <p className="text-sm text-muted-foreground truncate">{user.email}</p>
                      </div>
                      <div className="flex items-center gap-3 text-sm text-muted-foreground">
                        <span className={cn("px-2 py-0.5 rounded-full text-xs", user.is_active ? "bg-green-100 text-green-700" : "bg-gray-100 text-gray-700")}>
                          {user.is_active ? "Active" : "Inactive"}
                        </span>
                        {user.is_superuser && (
                          <span className="px-2 py-0.5 rounded-full text-xs bg-purple-100 text-purple-700">
                            Admin
                          </span>
                        )}
                        <span>Joined {formatRelativeTime(user.created_at)}</span>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="workspaces">
          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <CardTitle>Recent Workspaces</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="space-y-3">
                {recentWorkspaces.length === 0 ? (
                  <div className="text-center py-8 text-muted-foreground">
                    <Building2 className="h-12 w-12 mx-auto mb-4 opacity-50" />
                    <p className="text-sm">No workspaces found</p>
                  </div>
                ) : (
                  recentWorkspaces.map((ws: any) => (
                    <div key={ws.id} className="flex items-center gap-4 p-3 rounded-lg border border-border hover:bg-accent/50">
                      <div className="w-10 h-10 rounded-lg bg-green-500/10 flex items-center justify-center flex-shrink-0">
                        <Building2 className="h-5 w-5 text-green-500" />
                      </div>
                      <div className="flex-1 min-w-0">
                        <p className="font-medium truncate">{ws.name}</p>
                        <p className="text-sm text-muted-foreground">
                          {ws.member_count} members · {ws.project_count} projects
                        </p>
                      </div>
                      <div className="flex items-center gap-3 text-sm text-muted-foreground">
                        <span className={cn("px-2 py-0.5 rounded-full text-xs", ws.is_active ? "bg-green-100 text-green-700" : "bg-gray-100 text-gray-700")}>
                          {ws.is_active ? "Active" : "Inactive"}
                        </span>
                        <span>Created {formatRelativeTime(ws.created_at)}</span>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="audit">
          <Card>
            <CardHeader>
              <CardTitle>Audit Logs</CardTitle>
              <p className="text-sm text-muted-foreground">System audit trail (mock data)</p>
            </CardHeader>
            <CardContent>
              <div className="space-y-3">
                {[
                  { action: "User created", user: "admin@example.com", resource: "User", time: new Date(Date.now() - 5 * 60 * 1000) },
                  { action: "Workspace created", user: "user@example.com", resource: "Workspace", time: new Date(Date.now() - 15 * 60 * 1000) },
                  { action: "Project deleted", user: "user@example.com", resource: "Project", time: new Date(Date.now() - 30 * 60 * 1000) },
                  { action: "API key created", user: "user@example.com", resource: "API Key", time: new Date(Date.now() - 60 * 60 * 1000) },
                  { action: "Settings updated", user: "admin@example.com", resource: "Workspace", time: new Date(Date.now() - 2 * 60 * 60 * 1000) },
                ].map((log, i) => (
                  <div key={i} className="flex items-center gap-4 p-3 rounded-lg border border-border">
                    <div className="w-2 h-2 rounded-full bg-primary"></div>
                    <div className="flex-1 min-w-0">
                      <p className="font-medium">{log.action}</p>
                      <p className="text-sm text-muted-foreground">
                        {log.user} · {log.resource}
                      </p>
                    </div>
                    <span className="text-sm text-muted-foreground">{formatRelativeTime(log.time)}</span>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="system">
          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>System Services</CardTitle>
              </CardHeader>
              <CardContent>
                <div className="space-y-3">
                  {[
                    { name: "API Server", status: "healthy", latency: 45 },
                    { name: "Database", status: "healthy", latency: 12 },
                    { name: "Redis Cache", status: "healthy", latency: 3 },
                    { name: "Vector DB", status: "healthy", latency: 28 },
                    { name: "File Storage", status: "healthy", latency: 67 },
                    { name: "Email Service", status: "degraded", latency: 234 },
                  ].map((service) => (
                    <div key={service.name} className="flex items-center justify-between p-3 rounded-lg border border-border">
                      <div className="flex items-center gap-3">
                        <div className={cn("w-2 h-2 rounded-full", service.status === "healthy" ? "bg-green-500" : "bg-yellow-500")} />
                        <span className="font-medium">{service.name}</span>
                      </div>
                      <div className="flex items-center gap-4 text-sm text-muted-foreground">
                        <span className={cn("px-2 py-0.5 rounded-full text-xs", service.status === "healthy" ? "bg-green-100 text-green-700" : "bg-yellow-100 text-yellow-700")}>
                          {service.status}
                        </span>
                        <span>{service.latency}ms</span>
                      </div>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>System Metrics</CardTitle>
              </CardHeader>
              <CardContent>
                <div className="space-y-4">
                  {[
                    { label: "CPU Usage", value: "23%", icon: TrendingUp, color: "text-blue-500" },
                    { label: "Memory Usage", value: "67%", icon: TrendingUp, color: "text-green-500" },
                    { label: "Disk Usage", value: "45%", icon: TrendingUp, color: "text-orange-500" },
                    { label: "Network I/O", value: "1.2 MB/s", icon: TrendingUp, color: "text-purple-500" },
                    { label: "Active Connections", value: "1,234", icon: TrendingUp, color: "text-cyan-500" },
                    { label: "Requests/min", value: "456", icon: TrendingUp, color: "text-pink-500" },
                  ].map((metric) => (
                    <div key={metric.label} className="flex items-center justify-between p-3 rounded-lg border border-border">
                      <div className="flex items-center gap-3">
                        <metric.icon className={cn("h-5 w-5", metric.color)} />
                        <span>{metric.label}</span>
                      </div>
                      <span className="font-mono text-lg font-medium">{metric.value}</span>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          </div>
        </TabsContent>
      </Tabs>
    </div>
  )
}

import { useCustomToast } from "@/hooks/useCustomToast"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"