"use client"

import { cn } from "@/lib/utils"
import { ReactMarkdown } from "react-markdown"
import { remarkGfm } from "remark-gfm"
import { rehypeHighlight } from "rehype-highlight"
import { rehypeRaw } from "rehype-raw"
import type { ChatMessage } from "@/lib/hooks/useChat"

const markdownComponents = {
  code: ({ node, children, ...props }: React.HTMLAttributes<HTMLElement> & { node: any }) => {
    const isInline = !node.children?.some((c: any) => c.type === "text" && c.value.includes("\n"))
    if (isInline) {
      return <code className="bg-muted px-1.5 py-0.5 rounded text-sm font-mono text-primary" {...props}>{children}</code>
    }
    return (
      <pre className="bg-muted/50 border border-border rounded-lg p-4 overflow-x-auto my-2">
        <code className="text-sm font-mono text-foreground" {...props}>{children}</code>
      </pre>
    )
  },
  a: ({ href, children, ...props }: React.AnchorHTMLAttributes<HTMLAnchorElement>) => (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className="text-primary underline underline-offset-2 hover:text-primary/80 flex items-center gap-1"
      {...props}
    >
      {children}
      <ExternalLink className="h-3 w-3" />
    </a>
  ),
}

import { ExternalLink } from "lucide-react"

interface StreamingMessageProps {
  message: ChatMessage
  isLast: boolean
}

export function StreamingMessage({ message, isLast }: StreamingMessageProps) {
  return (
    <div className="flex w-full gap-3 px-4 py-2 justify-start">
      <div className="flex-shrink-0 w-8 h-8 rounded-full bg-primary/10 flex items-center justify-center text-primary text-sm font-medium">
        AI
      </div>

      <div className={cn("message-bubble message-bubble-streaming max-w-[85%] relative")}>
        <div className="prose prose-sm dark:prose-invert max-w-none">
          <ReactMarkdown
            components={markdownComponents}
            remarkPlugins={[remarkGfm]}
            rehypePlugins={[rehypeHighlight, rehypeRaw]}
          >
            {message.content}
            {isLast && <span className="streaming-cursor" />}
          </ReactMarkdown>
        </div>

        <div className="flex items-center gap-2 mt-2 text-xs text-muted-foreground/60">
          <span className="typing-indicator">
            <span />
            <span />
            <span />
          </span>
          <span>Streaming...</span>
        </div>
      </div>
    </div>
  )
}