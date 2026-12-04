"use client"

import { useVirtualizer } from "@tanstack/react-virtual"
import { useRef, useEffect } from "react"
import { MessageBubble } from "./MessageBubble"
import { StreamingMessage } from "./StreamingMessage"
import { TypingIndicator } from "./TypingIndicator"
import { cn } from "@/lib/utils"
import type { ChatMessage } from "@/lib/hooks/useChat"

interface MessageListProps {
  messages: ChatMessage[]
  isStreaming: boolean
  onScrollToBottom: () => void
  className?: string
}

export function MessageList({ messages, isStreaming, onScrollToBottom, className }: MessageListProps) {
  const parentRef = useRef<HTMLDivElement>(null)
  const scrollAreaRef = useRef<HTMLDivElement>(null)
  const isUserScrollingRef = useRef(false)

  const virtualizer = useVirtualizer({
    count: messages.length,
    getScrollElement: () => parentRef.current,
    estimateSize: () => 120,
    overscan: 5,
    paddingStart: 24,
    paddingEnd: 24,
  })

  useEffect(() => {
    if (!isUserScrollingRef.current && (isStreaming || messages.length > 0)) {
      onScrollToBottom()
    }
  }, [messages.length, isStreaming, onScrollToBottom])

  const handleScroll = () => {
    if (!parentRef.current) return
    const { scrollTop, scrollHeight, clientHeight } = parentRef.current
    isUserScrollingRef.current = scrollTop + clientHeight < scrollHeight - 100
  }

  if (messages.length === 0) {
    return (
      <div
        ref={parentRef}
        className={cn("flex h-full items-center justify-center p-8", className)}
        onScroll={handleScroll}
      >
        <div className="text-center text-muted-foreground">
          <p className="text-lg font-medium">Start a conversation</p>
          <p className="text-sm mt-1">Send a message to begin chatting with the AI</p>
        </div>
      </div>
    )
  }

  return (
    <div
      ref={parentRef}
      className={cn("relative h-full w-full", className)}
      onScroll={handleScroll}
    >
      <div
        ref={scrollAreaRef}
        style={{
          height: `${virtualizer.getTotalSize()}px`,
          width: "100%",
          position: "relative",
        }}
      >
        {virtualizer.getVirtualItems().map((virtualRow) => (
          <div
            key={messages[virtualRow.index].id}
            style={{
              position: "absolute",
              top: 0,
              left: 0,
              width: "100%",
              height: `${virtualRow.size}px`,
              transform: `translateY(${virtualRow.start}px)`,
            }}
          >
            {(() => {
              const message = messages[virtualRow.index]
              if (message.isStreaming) {
                return (
                  <StreamingMessage
                    message={message}
                    isLast={virtualRow.index === messages.length - 1}
                  />
                )
              }
              return <MessageBubble message={message} />
            })()}
          </div>
        ))}
      </div>
      {isStreaming && <TypingIndicator />}
    </div>
  )
}