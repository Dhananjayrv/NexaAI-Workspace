"use client"

import { useState } from "react"
import { Mail, MoreVertical, UserX, Shield, UserCheck, UserMinus, Search, Plus } from "lucide-react"
import { cn, getInitials } from "@/lib/utils"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
  DropdownMenuSeparator,
  DropdownMenuLabel,
} from "@/components/ui/dropdown-menu"
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
  DialogTrigger,
} from "@/components/ui/dialog"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import type { WorkspaceMember, UserPublic } from "@/types/workspace"

interface MemberListProps {
  members: WorkspaceMember[]
  currentUserId: string
  onInvite: (email: string, role: string) => Promise<void>
  onRemove: (userId: string) => Promise<void>
  onUpdateRole: (userId: string, role: string) => Promise<void>
  className?: string
}

const ROLES = [
  { value: "owner", label: "Owner", description: "Full access including billing and deletion" },
  { value: "admin", label: "Admin", description: "Manage members, projects, and settings" },
  { value: "member", label: "Member", description: "Create and manage projects" },
  { value: "viewer", label: "Viewer", description: "Read-only access to projects" },
] as const

export function MemberList({
  members,
  currentUserId,
  onInvite,
  onRemove,
  onUpdateRole,
  className,
}: MemberListProps) {
  const [searchQuery, setSearchQuery] = useState("")
  const [inviteEmail, setInviteEmail] = useState("")
  const [inviteRole, setInviteRole] = useState("member")
  const [isInviteOpen, setIsInviteOpen] = useState(false)
  const [inviteLoading, setInviteLoading] = useState(false)

  const filteredMembers = members.filter((member) =>
    member.user.email.toLowerCase().includes(searchQuery.toLowerCase()) ||
    member.user.full_name?.toLowerCase().includes(searchQuery.toLowerCase())
  )

  const isCurrentUser = (userId: string) => userId === currentUserId
  const isOwner = (member: WorkspaceMember) => member.role === "owner"

  const handleInvite = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!inviteEmail.trim()) return

    setInviteLoading(true)
    try {
      await onInvite(inviteEmail.trim(), inviteRole)
      setInviteEmail("")
      setIsInviteOpen(false)
    } finally {
      setInviteLoading(false)
    }
  }

  const handleRemove = async (userId: string) => {
    if (confirm("Are you sure you want to remove this member?")) {
      await onRemove(userId)
    }
  }

  const handleRoleChange = async (userId: string, role: string) => {
    await onUpdateRole(userId, role)
  }

  return (
    <div className={cn("space-y-4", className)}>
      <div className="flex items-center justify-between">
        <h3 className="text-lg font-semibold">Members ({members.length})</h3>
        <Button size="sm" onClick={() => setIsInviteOpen(true)}>
          <Plus className="h-4 w-4 mr-2" />
          Invite Member
        </Button>
      </div>

      <div className="relative">
        <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
        <Input
          placeholder="Search members..."
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          className="pl-9"
        />
      </div>

      <div className="space-y-2">
        {filteredMembers.map((member) => (
          <MemberItem
            key={member.user_id}
            member={member}
            isCurrentUser={isCurrentUser(member.user_id)}
            isOwner={isOwner(member)}
            onRemove={handleRemove}
            onRoleChange={handleRoleChange}
          />
        ))}

        {filteredMembers.length === 0 && (
          <div className="text-center py-8 text-muted-foreground">
            <Mail className="h-12 w-12 mx-auto mb-4 opacity-50" />
            <p className="text-sm">No members found</p>
          </div>
        )}
      </div>

      <Dialog open={isInviteOpen} onOpenChange={setIsInviteOpen}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Invite Member</DialogTitle>
            <DialogDescription>
              Enter the email address of the person you want to invite to this workspace.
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
                <Label htmlFor="role">Role</Label>
                <Select value={inviteRole} onValueChange={setInviteRole}>
                  <SelectTrigger id="role">
                    <SelectValue placeholder="Select role" />
                  </SelectTrigger>
                  <SelectContent>
                    {ROLES.map((role) => (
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
    </div>
  )
}

interface MemberItemProps {
  member: WorkspaceMember
  isCurrentUser: boolean
  isOwner: boolean
  onRemove: (userId: string) => Promise<void>
  onRoleChange: (userId: string, role: string) => Promise<void>
}

function MemberItem({ member, isCurrentUser, isOwner, onRemove, onRoleChange }: MemberItemProps) {
  const user = member.user
  const canManage = !isCurrentUser && !isOwner

  return (
    <div className="flex items-center gap-4 p-3 bg-card border border-border rounded-lg">
      <div className="w-10 h-10 rounded-full bg-primary/10 flex items-center justify-center text-primary font-medium flex-shrink-0">
        {getInitials(user.full_name ?? user.email)}
      </div>

      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2">
          <p className="font-medium truncate">{user.full_name ?? user.email}</p>
          {isCurrentUser && (
            <span className="text-xs px-2 py-0.5 rounded-full bg-primary/10 text-primary">You</span>
          )}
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
          disabled={!canManage}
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

        {canManage && (
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant="ghost" size="icon" className="h-8 w-8">
                <MoreVertical className="h-4 w-4" />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" side="right">
              <DropdownMenuLabel>Member Actions</DropdownMenuLabel>
              <DropdownMenuSeparator />
              <DropdownMenuItem
                onClick={() => onRemove(member.user_id)}
                className="text-destructive"
                inset
              >
                <UserX className="h-4 w-4 mr-2" />
                Remove from workspace
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        )}
      </div>
    </div>
  )
}