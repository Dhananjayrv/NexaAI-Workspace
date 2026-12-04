import { createFileRoute } from "@tanstack/react-router"
import { useRouteLoaderData } from "@tanstack/react-router"
import { Plus, MessageSquare, Search, MoreVertical, Trash2, Edit2, Clock } from "lucide-react"
import { Link } from "@tanstack/react-router"
import { useConversations } from "@/lib/hooks/useConversation"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { formatRelativeTime } from "@/lib/utils"
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from "@/components/ui/dialog"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
  DropdownMenuSeparator,
} from "@/components/ui/dropdown-menu"
import { Label } from "@/components/ui/label"
import { useState } from "react"
import type { ConversationPublic } from "@/types/chat"

export const Route = createFileRoute("/(app)/workspaces/$workspaceId/projects/$projectId/conversations")({
  component: Conversations,
  head: () => ({
    meta: [
      {
        title: "Conversations - NexaAI Workspace",
      },
    ],
  }),
})

function Conversations() {
  const { projectId } = useRouteLoaderData("/(app)/workspaces/$workspaceId/projects/$projectId") as {
    projectId: string
  }
  const { conversations, isLoading, createConversation, deleteConversation, updateConversation } = useConversations(projectId)

  const [isCreateOpen, setIsCreateOpen] = useState(false)
  const [newTitle, setNewTitle] = useState("")
  const [editingId, setEditingId] = useState<string | null>(null)
  const [editTitle, setEditTitle] = useState("")

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!newTitle.trim()) return

    try {
      await createConversation(newTitle.trim())
      setNewTitle("")
      setIsCreateOpen(false)
    } catch (error) {
      console.error("Failed to create conversation:", error)
    }
  }

  const handleEdit = (conv: ConversationPublic) => {
    setEditingId(conv.id)
    setEditTitle(conv.title)
  }

  const handleSaveEdit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!editingId || !editTitle.trim()) return

    try {
      await updateConversation({ id: editingId, title: editTitle.trim() })
      setEditingId(null)
      setEditTitle("")
    } catch (error) {
      console.error("Failed to update conversation:", error)
    }
  }

  const handleDelete = async (id: string) => {
    if (confirm("Are you sure you want to delete this conversation?")) {
      try {
        await deleteConversation(id)
      } catch (error) {
        console.error("Failed to delete conversation:", error)
      }
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Conversations</h1>
          <p className="text-muted-foreground mt-1">
            View and manage your chat history
          </p>
        </div>
        <Button onClick={() => setIsCreateOpen(true)}>
          <Plus className="h-4 w-4 mr-2" />
          New Conversation
        </Button>
      </div>

      <div className="relative mb-6">
        <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
        <Input
          placeholder="Search conversations..."
          className="pl-9 max-w-md"
        />
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Conversation History ({conversations.length})</CardTitle>
        </CardHeader>
        <CardContent>
          {isLoading ? (
            <div className="space-y-4">
              {[1, 2, 3, 4, 5].map((i) => (
                <div key={i} className="h-16 animate-pulse bg-muted rounded-lg" />
              ))}
            </div>
          ) : conversations.length === 0 ? (
            <div className="text-center py-12">
              <MessageSquare className="h-16 w-16 mx-auto mb-4 text-muted-foreground/50" />
              <h3 className="text-lg font-medium mb-2">No conversations yet</h3>
              <p className="text-muted-foreground mb-6">Start a new conversation to begin chatting</p>
              <Button onClick={() => setIsCreateOpen(true)}>
                <Plus className="h-4 w-4 mr-2" />
                New Conversation
              </Button>
            </div>
          ) : (
            <div className="space-y-2">
              {conversations.map((conversation) => (
                <ConversationRow
                  key={conversation.id}
                  conversation={conversation}
                  editingId={editingId}
                  editTitle={editTitle}
                  setEditTitle={setEditTitle}
                  onEdit={handleEdit}
                  onSave={handleSaveEdit}
                  onCancel={() => setEditingId(null)}
                  onDelete={handleDelete}
                />
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      <Dialog open={isCreateOpen} onOpenChange={setIsCreateOpen}>
        <DialogContent className="sm:max-w-lg">
          <DialogHeader>
            <DialogTitle>New Conversation</DialogTitle>
            <DialogDescription>
              Enter a title for your new conversation
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleCreate}>
            <div className="grid gap-4 py-4">
              <div className="grid gap-2">
                <Label htmlFor="title">Title</Label>
                <Input
                  id="title"
                  placeholder="New Conversation"
                  value={newTitle}
                  onChange={(e) => setNewTitle(e.target.value)}
                  required
                  autoFocus
                />
              </div>
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setIsCreateOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" disabled={!newTitle.trim()}>
                Create
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {editingId && (
        <Dialog open onOpenChange={() => setEditingId(null)}>
          <DialogContent className="sm:max-w-lg">
            <DialogHeader>
              <DialogTitle>Rename Conversation</DialogTitle>
            </DialogHeader>
            <form onSubmit={handleSaveEdit}>
              <div className="grid gap-4 py-4">
                <div className="grid gap-2">
                  <Label htmlFor="edit-title">Title</Label>
                  <Input
                    id="edit-title"
                    placeholder="Conversation title"
                    value={editTitle}
                    onChange={(e) => setEditTitle(e.target.value)}
                    required
                    autoFocus
                  />
                </div>
              </div>
              <DialogFooter>
                <Button type="button" variant="outline" onClick={() => setEditingId(null)}>
                  Cancel
                </Button>
                <Button type="submit" disabled={!editTitle.trim()}>
                  Save
                </Button>
              </DialogFooter>
            </form>
          </DialogContent>
        </Dialog>
      )}
    </div>
  )
}

function ConversationRow({
  conversation,
  editingId,
  editTitle,
  setEditTitle,
  onEdit,
  onSave,
  onCancel,
  onDelete,
}: {
  conversation: ConversationPublic
  editingId: string | null
  editTitle: string
  setEditTitle: (title: string) => void
  onEdit: (conv: ConversationPublic) => void
  onSave: (e: React.FormEvent) => void
  onCancel: () => void
  onDelete: (id: string) => void
}) {
  const isEditing = editingId === conversation.id

  return (
    <div className="flex items-center gap-4 p-3 rounded-lg border border-border hover:bg-accent/50 transition-colors">
      <MessageSquare className="h-5 w-5 text-muted-foreground flex-shrink-0" />
      <div className="flex-1 min-w-0">
        {isEditing ? (
          <form onSubmit={onSave}>
            <Input
              value={editTitle}
              onChange={(e) => setEditTitle(e.target.value)}
              onBlur={onCancel}
              className="bg-transparent py-0"
              autoFocus
            />
          </form>
        ) : (
          <>
            <p className="font-medium truncate">{conversation.title}</p>
            <p className="text-sm text-muted-foreground">
              {conversation.message_count} messages · {formatRelativeTime(conversation.updated_at)}
            </p>
          </>
        )}
      </div>
      <div className="flex items-center gap-2">
        {isEditing ? (
          <>
            <Button type="submit" form={isEditing ? "edit-form" : undefined} size="sm" variant="outline">
              Save
            </Button>
            <Button type="button" onClick={onCancel} size="sm" variant="ghost">
              Cancel
            </Button>
          </>
        ) : (
          <>
            <Link
              to={`/(app)/workspaces/${conversation.project_id}/projects/${conversation.project_id}/chat?conversation=${conversation.id}`}
              className="text-primary hover:underline text-sm"
            >
              Open
            </Link>
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="ghost" size="icon" className="h-8 w-8">
                  <MoreVertical className="h-4 w-4" />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" side="right">
                <DropdownMenuItem onClick={() => onEdit(conversation)} inset>
                  <Edit2 className="h-4 w-4 mr-2" />
                  Rename
                </DropdownMenuItem>
                <DropdownMenuSeparator />
                <DropdownMenuItem onClick={() => onDelete(conversation.id)} inset className="text-destructive">
                  <Trash2 className="h-4 w-4 mr-2" />
                  Delete
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </>
        )}
      </div>
    </div>
  )
}