"use client"

import { useState } from "react"
import { Plus, MessageSquare, Search, MoreVertical, Trash2, Edit2, X } from "lucide-react"
import { cn, formatRelativeTime } from "@/lib/utils"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { ScrollArea } from "@/components/ui/scroll-area"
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
import { useConversations } from "@/lib/hooks/useConversation"
import type { ConversationPublic } from "@/types/chat"

interface ConversationSidebarProps {
  projectId: string
  currentConversationId?: string
  onSelect: (conversationId: string) => void
  onNew: () => void
  className?: string
}

export function ConversationSidebar({
  projectId,
  currentConversationId,
  onSelect,
  onNew,
  className,
}: ConversationSidebarProps) {
  const [searchQuery, setSearchQuery] = useState("")
  const [editingId, setEditingId] = useState<string | null>(null)
  const [editTitle, setEditTitle] = useState("")

  const { conversations, isLoading, createConversation, deleteConversation, updateConversation } =
    useConversations(projectId)

  const filteredConversations = conversations.filter((conv) =>
    conv.title.toLowerCase().includes(searchQuery.toLowerCase())
  )

  const handleNewConversation = async () => {
    const title = prompt("Enter conversation title:", "New Conversation")
    if (title) {
      const conv = await createConversation(title)
      onSelect(conv.id)
    }
  }

  const handleDelete = async (id: string, e: React.MouseEvent) => {
    e.stopPropagation()
    if (confirm("Are you sure you want to delete this conversation?")) {
      await deleteConversation(id)
      if (currentConversationId === id) {
        onNew()
      }
    }
  }

  const handleEditClick = (conv: ConversationPublic) => {
    setEditingId(conv.id)
    setEditTitle(conv.title)
  }

  const handleSaveEdit = async (id: string) => {
    if (editTitle.trim()) {
      await updateConversation({ id, title: editTitle.trim() })
    }
    setEditingId(null)
    setEditTitle("")
  }

  const handleCancelEdit = () => {
    setEditingId(null)
    setEditTitle("")
  }

  return (
    <div className={cn("flex flex-col h-full border-r bg-card", className)}>
      <div className="flex h-16 items-center justify-between border-b px-4">
        <h2 className="text-lg font-semibold">Conversations</h2>
        <Button variant="ghost" size="icon" onClick={handleNewConversation} aria-label="New conversation">
          <Plus className="h-5 w-5" />
        </Button>
      </div>

      <div className="p-3 border-b">
        <div className="relative">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
          <Input
            placeholder="Search conversations..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="pl-9 h-9 text-sm"
          />
        </div>
      </div>

      <ScrollArea className="flex-1">
        {isLoading ? (
          <div className="p-4 space-y-3">
            {[1, 2, 3, 4, 5].map((i) => (
              <div key={i} className="h-16 animate-pulse bg-muted rounded-lg" />
            ))}
          </div>
        ) : filteredConversations.length === 0 ? (
          <div className="p-8 text-center text-muted-foreground">
            <MessageSquare className="h-12 w-12 mx-auto mb-4 opacity-50" />
            <p className="text-sm">No conversations yet</p>
            <p className="text-xs mt-1">Start a new conversation to begin chatting</p>
            <Button variant="outline" className="mt-4" size="sm" onClick={handleNewConversation}>
              <Plus className="h-4 w-4 mr-1" />
              New Conversation
            </Button>
          </div>
        ) : (
          <div className="p-2 space-y-1">
            {filteredConversations.map((conversation) => (
              <ConversationItem
                key={conversation.id}
                conversation={conversation}
                isActive={conversation.id === currentConversationId}
                onSelect={() => onSelect(conversation.id)}
                onEdit={handleEditClick}
                onDelete={handleDelete}
                editingId={editingId}
                editTitle={editTitle}
                setEditTitle={setEditTitle}
                handleSaveEdit={handleSaveEdit}
                handleCancelEdit={handleCancelEdit}
              />
            ))}
          </div>
        )}
      </ScrollArea>

      <div className="p-3 border-t">
        <Button variant="outline" className="w-full" size="sm" onClick={handleNewConversation}>
          <Plus className="h-4 w-4 mr-2" />
          New Conversation
        </Button>
      </div>
    </div>
  )
}

interface ConversationItemProps {
  conversation: ConversationPublic
  isActive: boolean
  onSelect: () => void
  onEdit: (conv: ConversationPublic) => void
  onDelete: (id: string, e: React.MouseEvent) => void
  editingId: string | null
  editTitle: string
  setEditTitle: (title: string) => void
  handleSaveEdit: (id: string) => void
  handleCancelEdit: () => void
}

function ConversationItem({
  conversation,
  isActive,
  onSelect,
  onEdit,
  onDelete,
  editingId,
  editTitle,
  setEditTitle,
  handleSaveEdit,
  handleCancelEdit,
}: ConversationItemProps) {
  const isEditing = editingId === conversation.id

  return (
    <div className="relative">
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <button
            onClick={onSelect}
            className={cn(
              "conversation-item w-full text-left",
              isActive && "conversation-item-active"
            )}
          >
            <MessageSquare className="h-5 w-5 flex-shrink-0 text-muted-foreground" />
            <div className="flex-1 min-w-0">
              {isEditing ? (
                <Input
                  value={editTitle}
                  onChange={(e) => setEditTitle(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") handleSaveEdit(conversation.id)
                    if (e.key === "Escape") handleCancelEdit()
                  }}
                  onBlur={() => handleSaveEdit(conversation.id)}
                  className="h-8 text-sm bg-transparent py-0"
                  autoFocus
                />
              ) : (
                <p className="font-medium text-sm truncate">{conversation.title}</p>
              )}
              <p className="text-xs text-muted-foreground truncate">
                {conversation.message_count} messages · {formatRelativeTime(conversation.updated_at)}
              </p>
            </div>
          </button>
        </DropdownMenuTrigger>

        <DropdownMenuContent align="end" side="right">
          <DropdownMenuItem onClick={() => onEdit(conversation)} inset>
            <Edit2 className="h-4 w-4 mr-2" />
            Rename
          </DropdownMenuItem>
          <DropdownMenuSeparator />
          <DropdownMenuItem onClick={(e) => onDelete(conversation.id, e)} inset className="text-destructive">
            <Trash2 className="h-4 w-4 mr-2" />
            Delete
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </div>
  )
}