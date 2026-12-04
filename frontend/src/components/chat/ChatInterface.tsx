"use client"

import { useState, useRef, useEffect, useCallback } from "react"
import { X, Send, Mic, Paperclip, Settings, Loader2 } from "lucide-react"
import { useChat } from "@/lib/hooks/useChat"
import { MessageList } from "./MessageList"
import { Composer } from "./Composer"
import { ConversationSidebar } from "./ConversationSidebar"
import { ModelSelector } from "./ModelSelector"
import { Button } from "@/components/ui/button"
import { ScrollArea } from "@/components/ui/scroll-area"
import { Separator } from "@/components/ui/separator"
import { cn } from "@/lib/utils"

interface ChatInterfaceProps {
  projectId: string
  className?: string
}

export function ChatInterface({ projectId, className }: ChatInterfaceProps) {
  const [showSidebar, setShowSidebar] = useState(true)
  const [showModelSelector, setShowModelSelector] = useState(false)
  const messagesEndRef = useRef<HTMLDivElement>(null)
  const composerRef = useRef<HTMLDivElement>(null)

  const {
    messages,
    isStreaming,
    currentConversationId,
    currentModel,
    currentProvider,
    temperature,
    maxTokens,
    setCurrentModel,
    setCurrentProvider,
    setTemperature,
    setMaxTokens,
    sendMessage,
    stopStreaming,
    clearMessages,
    loadConversation,
    createNewConversation,
    sendMessageMutation,
  } = useChat({ projectId })

  const scrollToBottom = useCallback(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" })
  }, [])

  useEffect(() => {
    scrollToBottom()
  }, [messages, isStreaming, scrollToBottom])

  const handleNewConversation = async () => {
    await createNewConversation()
    clearMessages()
    setShowSidebar(true)
  }

  const handleConversationSelect = async (conversationId: string) => {
    await loadConversation(conversationId)
    setShowSidebar(false)
  }

  const handleSendMessage = (content: string) => {
    sendMessage(content)
  }

  const handleStopStreaming = () => {
    stopStreaming()
  }

  const handleModelChange = (model: string, provider: string) => {
    setCurrentModel(model)
    setCurrentProvider(provider)
    setShowModelSelector(false)
  }

  return (
    <div className={cn("flex h-full flex-col bg-background", className)}>
      <header className="flex h-16 shrink-0 items-center justify-between border-b bg-card px-4">
        <div className="flex items-center gap-4">
          <Button
            variant="ghost"
            size="icon"
            onClick={() => setShowSidebar(!showSidebar)}
            className="lg:hidden"
            aria-label="Toggle conversations"
          >
            <MessageSquare className="h-5 w-5" />
          </Button>
          <div className="flex items-center gap-2">
            <h1 className="text-lg font-semibold truncate max-w-[300px]">
              {currentConversationId ? "Conversation" : "New Chat"}
            </h1>
            {currentConversationId && (
              <Button
                variant="ghost"
                size="sm"
                onClick={handleNewConversation}
                className="hidden sm:flex"
              >
                <Plus className="h-4 w-4 mr-1" />
                New
              </Button>
            )}
          </div>
        </div>

        <div className="flex items-center gap-2">
          <ModelSelector
            currentModel={currentModel}
            currentProvider={currentProvider}
            onSelect={handleModelChange}
            isOpen={showModelSelector}
            onClose={() => setShowModelSelector(false)}
          />
          <Button
            variant="ghost"
            size="icon"
            onClick={() => setShowModelSelector(!showModelSelector)}
            aria-label="Select model"
          >
            <Settings className="h-5 w-5" />
          </Button>
        </div>
      </header>

      <div className="flex-1 flex overflow-hidden">
        {showSidebar && (
          <aside className="hidden lg:block w-80 border-r bg-card flex flex-col">
            <ConversationSidebar
              projectId={projectId}
              currentConversationId={currentConversationId}
              onSelect={handleConversationSelect}
              onNew={handleNewConversation}
            />
          </aside>
        )}

        <div className="flex-1 flex flex-col min-w-0">
          <ScrollArea className="flex-1 overflow-hidden">
            <MessageList
              messages={messages}
              isStreaming={isStreaming}
              onScrollToBottom={scrollToBottom}
            />
            <div ref={messagesEndRef} />
          </ScrollArea>

          <Separator />
          <Composer
            ref={composerRef}
            onSend={handleSendMessage}
            onStop={handleStopStreaming}
            isStreaming={isStreaming}
            disabled={sendMessageMutation.isPending}
            placeholder={isStreaming ? "Streaming..." : "Type a message..."}
          />
        </div>
      </div>

      {showSidebar && (
        <div
          className="fixed inset-0 z-40 lg:hidden bg-background/80 backdrop-blur-sm"
          onClick={() => setShowSidebar(false)}
        />
      )}
    </div>
  )
}

import { MessageSquare, Plus } from "lucide-react"