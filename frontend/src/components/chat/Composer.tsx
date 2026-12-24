"use client"

import { useRef, useState, useImperativeHandle, forwardRef } from "react"
import { Send, Mic, Paperclip, X, Smile } from "lucide-react"
import { cn } from "@/lib/utils"
import { Button } from "@/components/ui/button"
import { Textarea } from "@/components/ui/textarea"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
  DropdownMenuSeparator,
} from "@/components/ui/dropdown-menu"
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip"

interface ComposerProps {
  onSend: (content: string) => void
  onStop: () => void
  isStreaming: boolean
  disabled?: boolean
  placeholder?: string
}

interface ComposerRef {
  focus: () => void
  clear: () => void
}

export const Composer = forwardRef<ComposerRef, ComposerProps>(
  ({ onSend, onStop, isStreaming, disabled, placeholder = "Type a message..." }, ref) => {
    const [value, setValue] = useState("")
    const [showAttachments, setShowAttachments] = useState(false)
    const [attachments, setAttachments] = useState<File[]>([])
    const textareaRef = useRef<HTMLTextAreaElement>(null)
    const fileInputRef = useRef<HTMLInputElement>(null)

    useImperativeHandle(ref, () => ({
      focus: () => textareaRef.current?.focus(),
      clear: () => setValue(""),
    }))

    const handleSubmit = (e: React.FormEvent) => {
      e.preventDefault()
      if (!value.trim() && attachments.length === 0) return
      if (disabled) return

      onSend(value)
      setValue("")
      setAttachments([])
      setShowAttachments(false)
    }

    const handleKeyDown = (e: React.KeyboardEvent) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault()
        handleSubmit(e)
      }
    }

    const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
      const files = Array.from(e.target.files ?? [])
      const validFiles = files.filter((file) => {
        const maxSize = 10 * 1024 * 1024 // 10MB
        return file.size <= maxSize
      })
      setAttachments((prev) => [...prev, ...validFiles])
      setShowAttachments(true)
      if (fileInputRef.current) {
        fileInputRef.current.value = ""
      }
    }

    const removeAttachment = (index: number) => {
      setAttachments((prev) => prev.filter((_, i) => i !== index))
    }

    const formatFileSize = (bytes: number) => {
      if (bytes < 1024) return `${bytes} B`
      if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
      return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
    }

    const getFileIcon = (file: File) => {
      if (file.type.startsWith("image/")) return "🖼️"
      if (file.type === "application/pdf") return "📄"
      if (file.type.startsWith("text/")) return "📝"
      if (file.type.startsWith("video/")) return "🎥"
      if (file.type.startsWith("audio/")) return "🎵"
      return "📎"
    }

    return (
      <form onSubmit={handleSubmit} className="w-full">
        {attachments.length > 0 && (
          <div className="flex flex-wrap gap-2 p-3 bg-muted/30 rounded-lg border border-border mb-3">
            {attachments.map((file, index) => (
              <div
                key={`${file.name}-${index}`}
                className="flex items-center gap-2 px-3 py-1 bg-background rounded border border-border/50"
              >
                <span>{getFileIcon(file)}</span>
                <span className="text-sm truncate max-w-[200px]">{file.name}</span>
                <span className="text-xs text-muted-foreground">{formatFileSize(file.size)}</span>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  className="h-5 w-5"
                  onClick={() => removeAttachment(index)}
                  aria-label="Remove attachment"
                >
                  <X className="h-3 w-3" />
                </Button>
              </div>
            ))}
          </div>
        )}

        <div className="flex items-end gap-2">
          <TooltipProvider>
            <Tooltip>
              <TooltipTrigger asChild>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  className="h-10 w-10 shrink-0"
                  onClick={() => fileInputRef.current?.click()}
                  disabled={disabled || isStreaming}
                  aria-label="Attach files"
                >
                  <Paperclip className="h-5 w-5" />
                </Button>
              </TooltipTrigger>
              <TooltipContent side="top" align="center">
                Attach files
              </TooltipContent>
            </Tooltip>
          </TooltipProvider>
          <input
            ref={fileInputRef}
            type="file"
            multiple
            onChange={handleFileSelect}
            className="hidden"
            accept=".pdf,.txt,.md,.json,.csv,.doc,.docx,.xls,.xlsx,.png,.jpg,.jpeg,.gif,.webp"
            disabled={disabled || isStreaming}
          />

          <div className="flex-1 relative">
            <Textarea
              ref={textareaRef}
              value={value}
              onChange={(e) => setValue(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder={placeholder}
              disabled={disabled || isStreaming}
              className="min-h-[44px] max-h-[200px] resize-none pr-12"
              rows={1}
              style={{
                height: "44px",
              }}
            />
            <div className="absolute bottom-2 right-2 flex items-center gap-1">
              <TooltipProvider>
                <Tooltip>
                  <TooltipTrigger asChild>
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon"
                      className="h-8 w-8"
                      disabled={disabled}
                      aria-label="Add emoji"
                    >
                      <Smile className="h-4 w-4" />
                    </Button>
                  </TooltipTrigger>
                  <TooltipContent side="top" align="center">
                    Add emoji
                  </TooltipContent>
                </Tooltip>
              </TooltipProvider>

              <TooltipProvider>
                <Tooltip>
                  <TooltipTrigger asChild>
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon"
                      className="h-8 w-8"
                      disabled={disabled}
                      aria-label="Voice input"
                    >
                      <Mic className="h-4 w-4" />
                    </Button>
                  </TooltipTrigger>
                  <TooltipContent side="top" align="center">
                    Voice input (coming soon)
                  </TooltipContent>
                </Tooltip>
              </TooltipProvider>
            </div>
          </div>

          {isStreaming ? (
            <TooltipProvider>
              <Tooltip>
                <TooltipTrigger asChild>
                  <Button
                    type="button"
                    variant="destructive"
                    size="icon"
                    className="h-10 w-10 shrink-0"
                    onClick={onStop}
                    aria-label="Stop generation"
                  >
                    <X className="h-5 w-5" />
                  </Button>
                </TooltipTrigger>
                <TooltipContent side="top" align="center">
                  Stop generation
                </TooltipContent              </Tooltip>
            </TooltipProvider>
          ) : (
            <TooltipProvider>
              <Tooltip>
                <TooltipTrigger asChild>
                  <Button
                    type="submit"
                    size="icon"
                    className="h-10 w-10 shrink-0"
                    disabled={disabled || !value.trim() || isStreaming}
                    aria-label="Send message"
                  >
                    <Send className="h-5 w-5" />
                  </Button>
                </TooltipTrigger>
                <TooltipContent side="top" align="center">
                  Send message (Enter)
                </TooltipContent>
              </Tooltip>
            </TooltipProvider>
          )}
        </div>

        <p className="text-xs text-muted-foreground text-center mt-2">
          Press <kbd className="px-1.5 py-0.5 bg-muted rounded text-[10px] font-mono">Enter</kbd> to send, <kbd className="px-1.5 py-0.5 bg-muted rounded text-[10px] font-mono">Shift+Enter</kbd> for new line
        </p>
      </form>
    )
  }
)

Composer.displayName = "Composer"