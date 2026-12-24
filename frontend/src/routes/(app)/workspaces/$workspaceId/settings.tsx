import { createFileRoute } from "@tanstack/react-router"
import { useRouteLoaderData } from "@tanstack/react-router"
import { Save, Loader2, Building2, Users, Trash2, Mail, Shield, UserCheck, UserMinus, Plus, Search, MoreVertical } from "lucide-react"
import { useWorkspace } from "@/lib/hooks/useWorkspace"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import { Separator } from "@/components/ui/separator"
import { Switch } from "@/components/ui/switch"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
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
  DropdownMenuLabel,
} from "@/components/ui/dropdown-menu"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { useState } from "react"
import { useCustomToast } from "@/hooks/useCustomToast"
import { cn, getInitials, formatRelativeTime } from "@/lib/utils"
import type { WorkspacePublic, WorkspaceMember } from "@/types/workspace"

const ROLES = [
  { value: "owner", label: "Owner", description: "Full access including billing and deletion" },
  { value: "admin", label: "Admin", description: "Manage members, projects, and settings" },
  { value: "member", label: "Member", description: "Create and manage projects" },
  { value: "viewer", label: "Viewer", description: "Read-only access to projects" },
] as const

export const Route = createFileRoute("/(app)/workspaces/$workspaceId/settings")({
  component: WorkspaceSettings,
  head: () => ({
    meta: [
      {
        title: "Workspace Settings - NexaAI Workspace",
      },
    ],
  }),
})

function WorkspaceSettings() {
  const { workspaceId } = useRouteLoaderData("/(app)/workspaces/$workspaceId") as { workspaceId: string }
  const { workspace, members, updateWorkspace, deleteWorkspace, inviteMember, removeMember, updateMemberRole } = useWorkspace(workspaceId)
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const [isSaving, setIsSaving] = useState(false)
  const [isDeleteOpen, setIsDeleteOpen] = useState(false)
  const [inviteEmail, setInviteEmail] = useState("")
  const [inviteRole, setInviteRole] = useState("member")
  const [isInviteOpen, setIsInviteOpen] = useState(false)
  const [inviteLoading, setInviteLoading] = useState(false)

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault()
    setIsSaving(true)
    try {
      await updateWorkspace({
        name: formData.name,
        description: formData.description,
      })
      showSuccessToast("Workspace settings saved")
    } catch (error) {
      showErrorToast("Failed to save settings")
    } finally {
      setIsSaving(false)
    }
  }

  const [formData, setFormData] = useState({
    name: workspace?.name ?? "",
    description: workspace?.description ?? "",
  })

  const handleInvite = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!inviteEmail.trim()) return

    setInviteLoading(true)
    try {
      await inviteMember(inviteEmail.trim(), inviteRole)
      setInviteEmail("")
      setIsInviteOpen(false)
      showSuccessToast("Invitation sent")
    } catch (error) {
      showErrorToast("Failed to send invitation")
    } finally {
      setInviteLoading(false)
    }
  }

  const handleRemoveMember = async (userId: string) => {
    if (confirm("Remove this member from the workspace?")) {
      try {
        await removeMember(userId)
        showSuccessToast("Member removed")
      } catch (error) {
        showErrorToast("Failed to remove member")
      }
    }
  }

  const handleRoleChange = async (userId: string, role: string) => {
    try {
      await updateMemberRole(userId, role)
      showSuccessToast("Role updated")
    } catch (error) {
      showErrorToast("Failed to update role")
    }
  }

  const handleDeleteWorkspace = async () => {
    try {
      await deleteWorkspace()
    } catch (error) {
      showErrorToast("Failed to delete workspace")
    }
  }

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h1 className="text-3xl font-bold tracking-tight">Workspace Settings</h1>
        <p className="text-muted-foreground mt-1">
          Manage your workspace configuration and members
        </p>
      </div>

      <Tabs defaultValue="general" className="space-y-6">
        <TabsList>
          <TabsTrigger value="general">
            <Building2 className="h-4 w-4 mr-2" />
            General
          </TabsTrigger>
          <TabsTrigger value="members">
            <Users className="h-4 w-4 mr-2" />
            Members ({members.length})
          </TabsTrigger>
          <TabsTrigger value="danger">
            <Trash2 className="h-4 w-4 mr-2" />
            Danger Zone
          </TabsTrigger>
        </TabsList>

        <TabsContent value="general">
          <Card>
            <CardHeader>
              <CardTitle>General Settings</CardTitle>
            </CardHeader>
            <form onSubmit={handleSave}>
              <CardContent className="space-y-6">
                <div className="grid gap-4 md:grid-cols-2">
                  <div className="grid gap-2">
                    <Label htmlFor="name">Workspace Name</Label>
                    <Input
                      id="name"
                      value={formData.name}
                      onChange={(e) => setFormData({ ...formData, name: e.target.value })}
                    />
                  </div>
                </div>

                <div className="grid gap-2">
                  <Label htmlFor="description">Description</Label>
                  <Textarea
                    id="description"
                    value={formData.description}
                    onChange={(e) => setFormData({ ...formData, description: e.target.value })}
                    rows={3}
                    placeholder="Describe your workspace..."
                  />
                </div>

                <div className="flex justify-end">
                  <Button type="submit" disabled={isSaving}>
                    {isSaving ? (
                      <>
                        <Loader2 className="h-4 w-4 animate-spin mr-2" />
                        Saving...
                      </>
                    ) : (
                      <>
                        <Save className="h-4 w-4 mr-2" />
                        Save Changes
                      </>
                    )}
                  </Button>
                </div>
              </CardContent>
            </form>
          </Card>
        </TabsContent>

        <TabsContent value="members">
          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <CardTitle>Members</CardTitle>
              <Dialog>
                <DialogTrigger asChild>
                  <Button size="sm">
                    <Plus className="h-4 w-4 mr-2" />
                    Invite Member
                  </Button>
                </DialogTrigger>
                <DialogContent className="sm:max-w-md">
                  <DialogHeader>
                    <DialogTitle>Invite Member</DialogTitle>
                    <DialogDescription>
                      Enter the email address of the person you want to invite
                    </DialogDescription>
                  </DialogHeader>
                  <form onSubmit={handleInvite}>
                    <div className="grid gap-4 py-4">
                      <div className="grid gap-2">
                        <Label htmlFor="email">Email</Label>
                        <Input
                          id="email"
                          type="email"
                          placeholder="user@example.com"
                          value={inviteEmail}
                          onChange={(e) => setInviteEmail(e.target.value)}
                          required
                          autoFocus
                        />
                      </div>
                      <div className="grid gap-2">
                        <Label htmlFor="invite-role">Role</Label>
                        <Select value={inviteRole} onValueChange={setInviteRole}>
                          <SelectTrigger id="invite-role">
                            <SelectValue placeholder="Select role" />
                          </SelectTrigger>
                          <SelectContent>
                            {ROLES.filter(r => r.value !== "owner").map((role) => (
                              <SelectItem key={role.value} value={role.value}>
                                <div className="flex flex-col">
                                  <span className="font-medium">{role.label}</span>
                                  <span className="text-xs text-muted-foreground">{role.description}</span>
                                </div>
                              </SelectItem>
                            ))}
                          </SelectContent>
                        </Select>
                      </div>
                    </div>
                    <DialogFooter>
                      <Button type="button" variant="outline" onClick={() => setIsInviteOpen(false)}>
                        Cancel
                      </Button>
                      <Button type="submit" disabled={inviteLoading || !inviteEmail.trim()}>
                        {inviteLoading ? "Sending..." : "Send Invitation"}
                      </Button>
                    </DialogFooter>
                  </form>
                </DialogContent>
              </Dialog>
            </CardHeader>
            <CardContent>
              <div className="space-y-3">
                {members.map((member) => (
                  <MemberRow
                    key={member.user_id}
                    member={member}
                    onRemove={handleRemoveMember}
                    onRoleChange={handleRoleChange}
                  />
                ))}

                {members.length === 0 && (
                  <div className="text-center py-8 text-muted-foreground">
                    <Users className="h-12 w-12 mx-auto mb-4 opacity-50" />
                    <p className="text-sm">No members yet</p>
                    <p className="text-xs">Invite team members to collaborate</p>
                  </div>
                )}
              </div>
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="danger">
          <Card className="border-destructive/50">
            <CardHeader>
              <CardTitle className="text-destructive">Danger Zone</CardTitle>
              <p className="text-sm text-muted-foreground">
                Irreversible actions. Please be careful.
              </p>
            </CardHeader>
            <CardContent>
              <div className="flex items-center justify-between p-4 bg-destructive/5 border border-destructive/20 rounded-lg">
                <div>
                  <p className="font-medium text-destructive">Delete Workspace</p>
                  <p className="text-sm text-muted-foreground">
                    Permanently delete this workspace and all its data including projects, conversations, files, and members.
                    This action cannot be undone.
                  </p>
                </div>
                <Button variant="destructive" onClick={() => setIsDeleteOpen(true)}>
                  <Trash2 className="h-4 w-4 mr-2" />
                  Delete Workspace
                </Button>
              </div>
            </CardContent>
          </Card>

          <Dialog open={isDeleteOpen} onOpenChange={setIsDeleteOpen}>
            <DialogContent className="sm:max-w-lg">
              <DialogHeader>
                <DialogTitle className="text-destructive">Delete Workspace</DialogTitle>
                <DialogDescription>
                  Are you sure you want to delete "{workspace?.name}"? This action is irreversible and will permanently delete all projects, conversations, files, and members associated with this workspace.
                </DialogDescription>
              </DialogHeader>
              <DialogFooter>
                <Button variant="outline" onClick={() => setIsDeleteOpen(false)}>
                  Cancel
                </Button>
                <Button variant="destructive" onClick={handleDeleteWorkspace}>
                  <Trash2 className="h-4 w-4 mr-2" />
                  Delete Workspace
                </Button>
              </DialogFooter>
            </DialogContent>
          </Dialog>
        </TabsContent>
      </Tabs>
    </div>
  )
}

function MemberRow({
  member,
  onRemove,
  onRoleChange,
}: {
  member: WorkspaceMember
  onRemove: (userId: string) => void
  onRoleChange: (userId: string, role: string) => void
}) {
  const user = member.user
  const isOwner = member.role === "owner"

  return (
    <div className="flex items-center gap-4 p-3 bg-muted/50 rounded-lg">
      <div className="w-10 h-10 rounded-full bg-primary/10 flex items-center justify-center text-primary font-medium flex-shrink-0">
        {getInitials(user.full_name ?? user.email)}
      </div>

      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2">
          <p className="font-medium truncate">{user.full_name ?? user.email}</p>
          {isOwner && (
            <span className="text-xs px-2 py-0.5 rounded-full bg-yellow-100 text-yellow-700 dark:bg-yellow-900 dark:text-yellow-300">
              Owner
            </span>
          )}
        </div>
        <p className="text-sm text-muted-foreground truncate">{user.email}</p>
      </div>

      <div className="flex items-center gap-2">
        <Select
          value={member.role}
          onValueChange={(role) => onRoleChange(member.user_id, role)}
          disabled={isOwner}
        >
          <SelectTrigger className="w-[140px]">
            <SelectValue placeholder="Role" />
          </SelectTrigger>
          <SelectContent>
            {ROLES.map((role) => (
              <SelectItem key={role.value} value={role.value} disabled={role.value === "owner" && !isOwner}>
                {role.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>

        {!isOwner && (
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant="ghost" size="icon" className="h-8 w-8">
                <MoreVertical className="h-4 w-4" />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" side="right">
              <DropdownMenuLabel>Member Actions</DropdownMenuLabel>
              <DropdownMenuSeparator />
              <DropdownMenuItem onClick={() => onRemove(member.user_id)} className="text-destructive" inset>
                <UserMinus className="h-4 w-4 mr-2" />
                Remove from workspace
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        )}
      </div>
    </div>
  )
}