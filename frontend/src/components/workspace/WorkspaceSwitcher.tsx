"use client"

import { useState, useRef, useEffect } from "react"
import { ChevronDown, Plus, Building2, Search, Settings, LogOut } from "lucide-react"
import { cn } from "@/lib/utils"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { ScrollArea } from "@/components/ui/scroll-area"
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
import { useWorkspaces } from "@/lib/hooks/useWorkspace"
import type { WorkspacePublic } from "@/types/workspace"

interface WorkspaceSwitcherProps {
  currentWorkspace?: WorkspacePublic
  onSelect: (workspaceId: string) => void
  className?: string
}

export function WorkspaceSwitcher({ currentWorkspace, onSelect, className }: WorkspaceSwitcherProps) {
  const [searchQuery, setSearchQuery] = useState("")
  const [isOpen, setIsOpen] = useState(false)
  const dropdownRef = useRef<HTMLDivElement>(null)

  const { workspaces, isLoading, createWorkspace, switchWorkspace } = useWorkspaces()

  const filteredWorkspaces = workspaces.filter((ws) =>
    ws.name.toLowerCase().includes(searchQuery.toLowerCase())
  )

  const handleCreateWorkspace = async () => {
    const name = prompt("Enter workspace name:")
    if (name) {
      const ws = await createWorkspace({ name })
      onSelect(ws.id)
    }
  }

  const handleSwitch = async (workspaceId: string) => {
    await switchWorkspace(workspaceId)
    onSelect(workspaceId)
    setIsOpen(false)
  }

  return (
    <DropdownMenu open={isOpen} onOpenChange={setIsOpen}>
      <DropdownMenuTrigger asChild>
        <Button
          ref={dropdownRef}
          variant="outline"
          className={cn("w-full justify-between gap-2", className)}
          onClick={() => setIsOpen(!isOpen)}
        >
          <div className="flex items-center gap-2 truncate">
            <Building2 className="h-5 w-5 flex-shrink-0" />
            <span className="truncate font-medium">
              {currentWorkspace?.name ?? "Select Workspace"}
            </span>
          </div>
          <ChevronDown className="h-4 w-4 opacity-50 flex-shrink-0" />
        </Button>
      </DropdownMenuTrigger>

      <DropdownMenuContent
        className="w-80 max-h-[500px]"
        side="bottom"
        align="end"
      >
        <div className="p-2 border-b">
          <div className="relative mb-2">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
            <Input
              placeholder="Search workspaces..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="pl-9 h-9 text-sm"
            />
          </div>
          <Button variant="outline" size="sm" className="w-full" onClick={handleCreateWorkspace}>
            <Plus className="h-4 w-4 mr-2" />
            Create Workspace
          </Button>
        </div>

        <ScrollArea className="max-h-[300px]">
          {isLoading ? (
            <div className="p-4 space-y-2">
              {[1, 2, 3].map((i) => (
                <div key={i} className="h-12 animate-pulse bg-muted rounded-lg" />
              ))}
            </div>
          ) : filteredWorkspaces.length === 0 ? (
            <div className="p-8 text-center text-muted-foreground">
              <Building2 className="h-12 w-12 mx-auto mb-4 opacity-50" />
              <p className="text-sm">No workspaces found</p>
              <Button variant="outline" className="mt-4" size="sm" onClick={handleCreateWorkspace}>
                <Plus className="h-4 w-4 mr-1" />
                Create Workspace
              </Button>
            </div>
          ) : (
            <div className="py-1">
              {filteredWorkspaces.map((workspace) => (
                <DropdownMenuItem
                  key={workspace.id}
                  className={cn(
                    "flex items-center gap-3 px-3 py-2 rounded-lg",
                    workspace.id === currentWorkspace?.id && "bg-accent"
                  )}
                  onClick={() => handleSwitch(workspace.id)}
                  inset
                >
                  <div className="w-8 h-8 rounded-lg bg-primary/10 flex items-center justify-center flex-shrink-0">
                    <Building2 className="h-4 w-4 text-primary" />
                  </div>
                  <div className="flex-1 min-w-0">
                    <p className="font-medium text-sm truncate">{workspace.name}</p>
                    <p className="text-xs text-muted-foreground truncate">
                      {workspace.member_count} members · {workspace.project_count} projects
                    </p>
                  </div>
                  {workspace.id === currentWorkspace?.id && (
                    <span className="text-xs px-2 py-0.5 rounded-full bg-primary/10 text-primary">
                      Active
                    </span>
                  )}
                </DropdownMenuItem>
              ))}
            </div>
          )}
        </ScrollArea>

        <DropdownMenuSeparator className="my-2" />
        <DropdownMenuItem className="px-3 py-2 text-center text-sm text-muted-foreground">
          Manage workspaces
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}