import { createFileRoute } from "@tanstack/react-router"
import { Search, MoreVertical, Trash2, Edit2, Building2, Users, Plus, Loader2 } from "lucide-react"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Badge } from "@/components/ui/badge"
import { WorkspacesService } from "@/client"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
  DialogTrigger,
} from "@/components/ui/dialog"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
  DropdownMenuSeparator,
} from "@/components/ui/dropdown-menu"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import { useState } from "react"
import { useCustomToast } from "@/hooks/useCustomToast"
import { cn, formatRelativeTime } from "@/lib/utils"
import { zodResolver } from "@hookform/resolvers/zod"
import { useForm } from "react-hook-form"
import { z } from "zod"

export const Route = createFileRoute("/(app)/admin/workspaces")({
  component: AdminWorkspaces,
  head: () => ({
    meta: [
      {
        title: "Workspace Management - NexaAI Workspace",
      },
    ],
  }),
})

function AdminWorkspaces() {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const [searchQuery, setSearchQuery] = useState("")
  const [editingWorkspace, setEditingWorkspace] = useState<any>(null)

  const { data: workspaces, isLoading } = useQuery({
    queryKey: ["adminWorkspaces"],
    queryFn: async () => {
      const response = await WorkspacesService.readWorkspaces({ query: { skip: 0, limit: 200 } })
      return response.data.data
    },
  })

  const createWorkspaceMutation = useMutation({
    mutationFn: (data: any) => WorkspacesService.createWorkspace({ body: data }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["adminWorkspaces"] })
      showSuccessToast("Workspace created successfully")
    },
    onError: () => showErrorToast("Failed to create workspace"),
  })

  const updateWorkspaceMutation = useMutation({
    mutationFn: ({ id, data }: { id: string; data: any }) => WorkspacesService.updateWorkspace({ id, body: data }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["adminWorkspaces"] })
      showSuccessToast("Workspace updated successfully")
      setEditingWorkspace(null)
    },
    onError: () => showErrorToast("Failed to update workspace"),
  })

  const deleteWorkspaceMutation = useMutation({
    mutationFn: (id: string) => WorkspacesService.deleteWorkspace({ id }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["adminWorkspaces"] })
      showSuccessToast("Workspace deleted successfully")
    },
    onError: () => showErrorToast("Failed to delete workspace"),
  })

  const filteredWorkspaces = workspaces?.filter((ws: any) =>
    ws.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
    ws.description?.toLowerCase().includes(searchQuery.toLowerCase())
  ) ?? []

  const workspaceSchema = z.object({
    name: z.string().min(1, { message: "Name is required" }),
    description: z.string().optional(),
    is_active: z.boolean().default(true),
  })

  const handleCreateWorkspace = (data: any) => {
    createWorkspaceMutation.mutate(data)
  }

  const handleUpdateWorkspace = (data: any) => {
    if (editingWorkspace) {
      updateWorkspaceMutation.mutate({ id: editingWorkspace.id, data })
    }
  }

  const handleDeleteWorkspace = (id: string) => {
    if (confirm("Are you sure you want to delete this workspace?")) {
      deleteWorkspaceMutation.mutate(id)
    }
  }

  const handleEditClick = (ws: any) => {
    setEditingWorkspace(ws)
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Workspace Management</h1>
          <p className="text-muted-foreground mt-1">
            Manage all workspaces in the system
          </p>
        </div>
        <Dialog>
          <DialogTrigger asChild>
            <Button>
              <Plus className="h-4 w-4 mr-2" />
              Create Workspace
            </Button>
          </DialogTrigger>
          <DialogContent className="sm:max-w-lg">
            <DialogHeader>
              <DialogTitle>Create New Workspace</DialogTitle>
            </DialogHeader>
            <WorkspaceForm onSubmit={handleCreateWorkspace} />
          </DialogContent>
        </Dialog>
      </div>

      <div className="relative">
        <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
        <Input
          placeholder="Search workspaces..."
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          className="pl-9 max-w-md"
        />
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Workspaces ({filteredWorkspaces.length})</CardTitle>
        </CardHeader>
        <CardContent>
          {isLoading ? (
            <div className="space-y-4">
              {[1, 2, 3, 4, 5].map((i) => (
                <div key={i} className="h-16 animate-pulse bg-muted rounded-lg" />
              ))}
            </div>
          ) : filteredWorkspaces.length === 0 ? (
            <div className="text-center py-12">
              <Building2 className="h-12 w-12 mx-auto mb-4 text-muted-foreground/50" />
              <h3 className="text-lg font-medium mb-2">No workspaces found</h3>
              <p className="text-muted-foreground">Try adjusting your search</p>
            </div>
          ) : (
            <div className="space-y-3">
              {filteredWorkspaces.map((ws: any) => (
                <WorkspaceRow
                  key={ws.id}
                  workspace={ws}
                  onEdit={handleEditClick}
                  onDelete={handleDeleteWorkspace}
                />
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      {editingWorkspace && (
        <Dialog open onOpenChange={() => setEditingWorkspace(null)}>
          <DialogContent className="sm:max-w-lg">
            <DialogHeader>
              <DialogTitle>Edit Workspace</DialogTitle>
            </DialogHeader>
            <WorkspaceForm
              initialData={editingWorkspace}
              onSubmit={handleUpdateWorkspace}
              isEditing
            />
          </DialogContent>
        </Dialog>
      )}
    </div>
  )
}

function WorkspaceRow({ workspace, onEdit, onDelete }: { workspace: any; onEdit: (ws: any) => void; onDelete: (id: string) => void }) {
  return (
    <div className="flex items-center gap-4 p-3 rounded-lg border border-border hover:bg-accent/50">
      <div className="w-10 h-10 rounded-lg bg-green-500/10 flex items-center justify-center flex-shrink-0">
        <Building2 className="h-5 w-5 text-green-500" />
      </div>

      <div className="flex-1 min-w-0">
        <p className="font-medium truncate">{workspace.name}</p>
        <p className="text-sm text-muted-foreground truncate">{workspace.description ?? "No description"}</p>
      </div>

      <div className="flex items-center gap-4 text-sm text-muted-foreground">
        <span>
          <Users className="h-4 w-4 mr-1 inline" />
          {workspace.member_count} members
        </span>
        <span>
          <Building2 className="h-4 w-4 mr-1 inline" />
          {workspace.project_count} projects
        </span>
        <Badge variant={workspace.is_active ? "default" : "secondary"}>
          {workspace.is_active ? "Active" : "Inactive"}
        </Badge>
      </div>

      <div className="flex items-center gap-2">
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="ghost" size="icon" className="h-8 w-8">
              <MoreVertical className="h-4 w-4" />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" side="right">
            <DropdownMenuItem onClick={() => onEdit(workspace)} inset>
              <Edit2 className="h-4 w-4 mr-2" />
              Edit
            </DropdownMenuItem>
            <DropdownMenuSeparator />
            <DropdownMenuItem onClick={() => onDelete(workspace.id)} inset className="text-destructive">
              <Trash2 className="h-4 w-4 mr-2" />
              Delete
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </div>
  )
}

function WorkspaceForm({ initialData, onSubmit, isEditing = false }: { initialData?: any; onSubmit: (data: any) => void; isEditing?: boolean }) {
  const form = useForm({
    resolver: zodResolver(workspaceSchema),
    defaultValues: {
      name: initialData?.name ?? "",
      description: initialData?.description ?? "",
      is_active: initialData?.is_active ?? true,
    },
  })

  const handleSubmit = (data: any) => {
    onSubmit(data)
  }

  return (
    <form onSubmit={form.handleSubmit(handleSubmit)}>
      <div className="grid gap-4 py-4">
        <div className="grid gap-2">
          <Label htmlFor="name">Name</Label>
          <Input
            id="name"
            placeholder="My Workspace"
            {...form.register("name")}
          />
          {form.formState.errors.name && (
            <p className="text-sm text-destructive">{form.formState.errors.name.message}</p>
          )}
        </div>

        <div className="grid gap-2">
          <Label htmlFor="description">Description (optional)</Label>
          <Textarea
            id="description"
            placeholder="Describe this workspace..."
            {...form.register("description")}
            rows={3}
          />
        </div>

        <div className="flex items-center gap-2">
          <Input
            id="is_active"
            type="checkbox"
            {...form.register("is_active")}
          />
          <Label htmlFor="is_active">Active</Label>
        </div>
      </div>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={() => {}}>
          Cancel
        </Button>
        <Button type="submit" disabled={form.formState.isSubmitting}>
          {form.formState.isSubmitting ? "Saving..." : isEditing ? "Update" : "Create"}
        </Button>
      </DialogFooter>
    </form>
  )
}

import { DialogFooter } from "@/components/ui/dialog"