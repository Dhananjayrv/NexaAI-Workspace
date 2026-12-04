"use client"

import { FolderOpen, MoreVertical, Trash2, Edit2, Settings, FileText, MessageSquare, Key } from "lucide-react"
import { cn, formatRelativeTime } from "@/lib/utils"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
  DropdownMenuSeparator,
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
import { useProject } from "@/lib/hooks/useWorkspace"
import type { ProjectPublic } from "@/types/workspace"

interface ProjectCardProps {
  project: ProjectPublic
  onSelect?: (projectId: string) => void
  onEdit?: (project: ProjectPublic) => void
  onDelete?: (projectId: string) => void
  onOpenChat?: (projectId: string) => void
  onOpenFiles?: (projectId: string) => void
  onOpenSettings?: (projectId: string) => void
  onManageApiKeys?: (projectId: string) => void
  className?: string
}

export function ProjectCard({
  project,
  onSelect,
  onEdit,
  onDelete,
  onOpenChat,
  onOpenFiles,
  onOpenSettings,
  onManageApiKeys,
  className,
}: ProjectCardProps) {
  return (
    <div className={cn("project-card group", className)}>
      <div className="flex items-start justify-between">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-lg bg-primary/10 flex items-center justify-center flex-shrink-0">
            <FolderOpen className="h-5 w-5 text-primary" />
          </div>
          <div className="min-w-0">
            <h3 className="font-semibold truncate">{project.name}</h3>
            {project.description && (
              <p className="text-sm text-muted-foreground truncate mt-0.5">{project.description}</p>
            )}
          </div>
        </div>

        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="ghost" size="icon" className="h-8 w-8 opacity-0 group-hover:opacity-100 transition-opacity">
              <MoreVertical className="h-4 w-4" />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" side="right">
            <DropdownMenuItem onClick={() => onOpenChat?.(project.id)} inset>
              <MessageSquare className="h-4 w-4 mr-2" />
              Open Chat
            </DropdownMenuItem>
            <DropdownMenuItem onClick={() => onOpenFiles?.(project.id)} inset>
              <FileText className="h-4 w-4 mr-2" />
              Manage Files
            </DropdownMenuItem>
            <DropdownMenuItem onClick={() => onManageApiKeys?.(project.id)} inset>
              <Key className="h-4 w-4 mr-2" />
              API Keys
            </DropdownMenuItem>
            <DropdownMenuSeparator />
            <DropdownMenuItem onClick={() => onOpenSettings?.(project.id)} inset>
              <Settings className="h-4 w-4 mr-2" />
              Settings
            </DropdownMenuItem>
            {onEdit && (
              <DropdownMenuItem onClick={() => onEdit(project)} inset>
                <Edit2 className="h-4 w-4 mr-2" />
                Rename
              </DropdownMenuItem>
            )}
            {onDelete && (
              <DropdownMenuSeparator />
            )}
            {onDelete && (
              <DropdownMenuItem onClick={() => onDelete(project.id)} inset className="text-destructive">
                <Trash2 className="h-4 w-4 mr-2" />
                Delete
              </DropdownMenuItem>
            )}
          </DropdownMenuContent>
        </DropdownMenu>
      </div>

      <div className="flex items-center gap-4 text-xs text-muted-foreground">
        <span>{project.file_count} files</span>
        <span>{project.conversation_count} conversations</span>
        <span>{project.api_key_count} API keys</span>
        <span className="ml-auto">{formatRelativeTime(project.updated_at)}</span>
      </div>

      <div className="flex items-center gap-2 pt-2 border-t">
        <Button
          variant="outline"
          size="sm"
          className="flex-1"
          onClick={() => onOpenChat?.(project.id)}
        >
          <MessageSquare className="h-4 w-4 mr-1" />
          Chat
        </Button>
        <Button
          variant="outline"
          size="sm"
          className="flex-1"
          onClick={() => onOpenFiles?.(project.id)}
        >
          <FileText className="h-4 w-4 mr-1" />
          Files
        </Button>
      </div>
    </div>
  )
}