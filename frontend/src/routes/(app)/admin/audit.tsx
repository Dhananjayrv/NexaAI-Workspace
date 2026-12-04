import { createFileRoute } from "@tanstack/react-router"
import { Search, Filter, Download, Loader2, Activity, User, Building2, FileText, Key, Trash2, Edit2, Shield } from "lucide-react"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Badge } from "@/components/ui/badge"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { useState } from "react"
import { cn, formatRelativeTime } from "@/lib/utils"

type AuditLog = {
  id: string
  user_id?: string
  workspace_id?: string
  project_id?: string
  action: string
  resource_type: string
  resource_id?: string
  details: Record<string, any>
  ip_address?: string
  user_agent?: string
  created_at: string
}

const mockAuditLogs: AuditLog[] = [
  {
    id: "1",
    user_id: "user-1",
    workspace_id: "ws-1",
    action: "Created workspace",
    resource_type: "Workspace",
    resource_id: "ws-1",
    details: { name: "My Workspace" },
    ip_address: "192.168.1.1",
    user_agent: "Mozilla/5.0...",
    created_at: new Date(Date.now() - 5 * 60 * 1000).toISOString(),
  },
  {
    id: "2",
    user_id: "user-2",
    workspace_id: "ws-1",
    project_id: "proj-1",
    action: "Created project",
    resource_type: "Project",
    resource_id: "proj-1",
    details: { name: "AI Project" },
    ip_address: "192.168.1.2",
    user_agent: "Mozilla/5.0...",
    created_at: new Date(Date.now() - 15 * 60 * 1000).toISOString(),
  },
  {
    id: "3",
    user_id: "user-1",
    workspace_id: "ws-1",
    project_id: "proj-1",
    action: "Uploaded file",
    resource_type: "File",
    resource_id: "file-1",
    details: { filename: "document.pdf", size: 1024000 },
    ip_address: "192.168.1.1",
    user_agent: "Mozilla/5.0...",
    created_at: new Date(Date.now() - 30 * 60 * 1000).toISOString(),
  },
  {
    id: "4",
    user_id: "user-2",
    workspace_id: "ws-1",
    project_id: "proj-1",
    action: "Started chat",
    resource_type: "Conversation",
    resource_id: "conv-1",
    details: { model: "gpt-4o" },
    ip_address: "192.168.1.2",
    user_agent: "Mozilla/5.0...",
    created_at: new Date(Date.now() - 60 * 60 * 1000).toISOString(),
  },
  {
    id: "5",
    user_id: "user-3",
    workspace_id: "ws-2",
    action: "Invited member",
    resource_type: "WorkspaceMember",
    resource_id: "member-1",
    details: { email: "newuser@example.com", role: "member" },
    ip_address: "192.168.1.3",
    user_agent: "Mozilla/5.0...",
    created_at: new Date(Date.now() - 2 * 60 * 60 * 1000).toISOString(),
  },
  {
    id: "6",
    user_id: "user-1",
    workspace_id: "ws-1",
    project_id: "proj-1",
    action: "Deleted file",
    resource_type: "File",
    resource_id: "file-2",
    details: { filename: "old.docx" },
    ip_address: "192.168.1.1",
    user_agent: "Mozilla/5.0...",
    created_at: new Date(Date.now() - 3 * 60 * 60 * 1000).toISOString(),
  },
  {
    id: "7",
    user_id: "user-4",
    workspace_id: "ws-3",
    action: "Created API key",
    resource_type: "APIKey",
    resource_id: "key-1",
    details: { name: "Production Key" },
    ip_address: "192.168.1.4",
    user_agent: "Mozilla/5.0...",
    created_at: new Date(Date.now() - 5 * 60 * 60 * 1000).toISOString(),
  },
  {
    id: "8",
    user_id: "user-2",
    workspace_id: "ws-1",
    project_id: "proj-1",
    action: "Updated project settings",
    resource_type: "Project",
    resource_id: "proj-1",
    details: { setting: "default_model", value: "claude-3.5-sonnet" },
    ip_address: "192.168.1.2",
    user_agent: "Mozilla/5.0...",
    created_at: new Date(Date.now() - 12 * 60 * 60 * 1000).toISOString(),
  },
]

const actions = [
  "Created workspace",
  "Updated workspace",
  "Deleted workspace",
  "Created project",
  "Updated project",
  "Deleted project",
  "Uploaded file",
  "Deleted file",
  "Started chat",
  "Invited member",
  "Removed member",
  "Updated member role",
  "Created API key",
  "Deleted API key",
  "Updated settings",
]

const resourceTypes = [
  "Workspace",
  "Project",
  "File",
  "Conversation",
  "WorkspaceMember",
  "APIKey",
  "User",
  "Settings",
]

export const Route = createFileRoute("/(app)/admin/audit")({
  component: AdminAudit,
  head: () => ({
    meta: [
      {
        title: "Audit Logs - NexaAI Workspace",
      },
    ],
  }),
})

function AdminAudit() {
  const [searchQuery, setSearchQuery] = useState("")
  const [actionFilter, setActionFilter] = useState<string>("")
  const [resourceFilter, setResourceFilter] = useState<string>("")
  const [dateFilter, setDateFilter] = useState<string>("all")

  const filteredLogs = mockAuditLogs.filter((log) => {
    const matchesSearch =
      log.action.toLowerCase().includes(searchQuery.toLowerCase()) ||
      log.resource_type.toLowerCase().includes(searchQuery.toLowerCase()) ||
      log.user_id?.toLowerCase().includes(searchQuery.toLowerCase()) ||
      JSON.stringify(log.details).toLowerCase().includes(searchQuery.toLowerCase())

    const matchesAction = !actionFilter || log.action === actionFilter
    const matchesResource = !resourceFilter || log.resource_type === resourceFilter

    let matchesDate = true
    if (dateFilter !== "all") {
      const logDate = new Date(log.created_at)
      const now = new Date()
      if (dateFilter === "today") {
        matchesDate = logDate.toDateString() === now.toDateString()
      } else if (dateFilter === "week") {
        const weekAgo = new Date(now.getTime() - 7 * 24 * 60 * 60 * 1000)
        matchesDate = logDate >= weekAgo
      } else if (dateFilter === "month") {
        const monthAgo = new Date(now.getTime() - 30 * 24 * 60 * 60 * 1000)
        matchesDate = logDate >= monthAgo
      }
    }

    return matchesSearch && matchesAction && matchesResource && matchesDate
  })

  const getActionIcon = (action: string) => {
    if (action.includes("Created")) return <Activity className="h-4 w-4 text-green-500" />
    if (action.includes("Updated") || action.includes("Edited")) return <Edit2 className="h-4 w-4 text-blue-500" />
    if (action.includes("Deleted") || action.includes("Removed")) return <Trash2 className="h-4 w-4 text-red-500" />
    if (action.includes("Invited")) return <User className="h-4 w-4 text-purple-500" />
    if (action.includes("API key")) return <Key className="h-4 w-4 text-orange-500" />
    if (action.includes("file")) return <FileText className="h-4 w-4 text-cyan-500" />
    if (action.includes("chat")) return <Activity className="h-4 w-4 text-pink-500" />
    if (action.includes("workspace")) return <Building2 className="h-4 w-4 text-green-500" />
    if (action.includes("settings")) return <Shield className="h-4 w-4 text-gray-500" />
    return <Activity className="h-4 w-4 text-gray-500" />
  }

  const getResourceBadge = (resource: string) => {
    const colors: Record<string, string> = {
      Workspace: "bg-green-100 text-green-700",
      Project: "bg-blue-100 text-blue-700",
      File: "bg-cyan-100 text-cyan-700",
      Conversation: "bg-pink-100 text-pink-700",
      WorkspaceMember: "bg-purple-100 text-purple-700",
      APIKey: "bg-orange-100 text-orange-700",
      User: "bg-gray-100 text-gray-700",
      Settings: "bg-slate-100 text-slate-700",
    }
    return colors[resource] ?? "bg-gray-100 text-gray-700"
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Audit Logs</h1>
          <p className="text-muted-foreground mt-1">
            System audit trail and activity monitoring
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="outline">
            <Download className="h-4 w-4 mr-2" />
            Export CSV
          </Button>
        </div>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Filters</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 md:grid-cols-4">
          <div className="relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
            <Input
              placeholder="Search logs..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="pl-9"
            />
          </div>

          <Select value={actionFilter} onValueChange={setActionFilter}>
            <SelectTrigger>
              <SelectValue placeholder="Filter by action" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="">All Actions</SelectItem>
              {actions.map((action) => (
                <SelectItem key={action} value={action}>{action}</SelectItem>
              ))}
            </SelectContent>
          </Select>

          <Select value={resourceFilter} onValueChange={setResourceFilter}>
            <SelectTrigger>
              <SelectValue placeholder="Filter by resource" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="">All Resources</SelectItem>
              {resourceTypes.map((resource) => (
                <SelectItem key={resource} value={resource}>{resource}</SelectItem>
              ))}
            </SelectContent>
          </Select>

          <Select value={dateFilter} onValueChange={setDateFilter}>
            <SelectTrigger>
              <SelectValue placeholder="Time range" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All Time</SelectItem>
              <SelectItem value="today">Today</SelectItem>
              <SelectItem value="week">Last 7 Days</SelectItem>
              <SelectItem value="month">Last 30 Days</SelectItem>
            </SelectContent>
          </Select>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Audit Logs ({filteredLogs.length})</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead>
                <tr className="border-b text-left text-sm text-muted-foreground">
                  <th className="pb-3 font-medium w-12">Action</th>
                  <th className="pb-3 font-medium">Resource</th>
                  <th className="pb-3 font-medium">User</th>
                  <th className="pb-3 font-medium">Workspace</th>
                  <th className="pb-3 font-medium">Details</th>
                  <th className="pb-3 font-medium">IP Address</th>
                  <th className="pb-3 font-medium">Time</th>
                </tr>
              </thead>
              <tbody>
                {filteredLogs.map((log) => (
                  <tr key={log.id} className="border-b hover:bg-accent/50">
                    <td className="py-3">
                      <div className="flex items-center gap-2">
                        {getActionIcon(log.action)}
                        <span className="font-medium">{log.action}</span>
                      </div>
                    </td>
                    <td className="py-3">
                      <Badge variant="secondary" className={cn("gap-1", getResourceBadge(log.resource_type))}>
                        {log.resource_type}
                      </Badge>
                    </td>
                    <td className="py-3">
                      <div className="flex items-center gap-2">
                        <div className="w-6 h-6 rounded-full bg-primary/10 flex items-center justify-center text-primary text-xs">
                          {log.user_id?.charAt(0).toUpperCase()}
                        </div>
                        <span className="text-sm">{log.user_id}</span>
                      </div>
                    </td>
                    <td className="py-3 text-sm text-muted-foreground">
                      {log.workspace_id ?? "—"}
                    </td>
                    <td className="py-3">
                      <div className="text-sm text-muted-foreground max-w-xs truncate">
                        {Object.entries(log.details)
                          .map(([k, v]) => `${k}: ${String(v)}`)
                          .join(", ")}
                      </div>
                    </td>
                    <td className="py-3 text-sm text-muted-foreground font-mono">
                      {log.ip_address ?? "—"}
                    </td>
                    <td className="py-3 text-sm text-muted-foreground">
                      {formatRelativeTime(log.created_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {filteredLogs.length === 0 && (
            <div className="text-center py-12">
              <Activity className="h-12 w-12 mx-auto mb-4 text-muted-foreground/50" />
              <h3 className="text-lg font-medium mb-2">No audit logs found</h3>
              <p className="text-muted-foreground">Try adjusting your filters</p>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  )
}