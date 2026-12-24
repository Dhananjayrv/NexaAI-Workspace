"use client"

import { useState } from "react"
import { Copy, Check, ChevronDown, ChevronUp, FileText, Link2, ExternalLink } from "lucide-react"
import ReactMarkdown from "react-markdown"
import { remarkGfm } from "remark-gfm"
import { rehypeHighlight } from "rehype-highlight"
import { rehypeRaw } from "rehype-raw"
import { cn } from "@/lib/utils"
import { Button } from "@/components/ui/button"
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible"
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip"
import { SourceCitations } from "./SourceCitations"
import type { ChatMessage } from "@/lib/hooks/useChat"

interface MessageBubbleProps {
  message: ChatMessage
}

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
  blockquote: ({ children, ...props }: React.HTMLAttributes<HTMLElement>) => (
    <blockquote className="border-l-4 border-primary pl-4 italic text-muted-foreground my-4" {...props}>
      {children}
    </blockquote>
  ),
  ul: ({ children, ...props }: React.HTMLAttributes<HTMLUListElement>) => (
    <ul className="list-disc list-inside my-3 space-y-1" {...props}>{children}</ul>
  ),
  ol: ({ children, ...props }: React.HTMLAttributes<HTMLOListElement>) => (
    <ol className="list-decimal list-inside my-3 space-y-1" {...props}>{children}</ol>
  ),
  li: ({ children, ...props }: React.HTMLAttributes<HTMLLIElement>) => (
    <li className="leading-relaxed" {...props}>{children}</li>
  ),
  p: ({ children, ...props }: React.HTMLAttributes<HTMLParagraphElement>) => (
    <p className="my-3 leading-relaxed" {...props}>{children}</p>
  ),
  h1: ({ children, ...props }: React.HTMLAttributes<HTMLHeadingElement>) => (
    <h1 className="text-2xl font-bold text-foreground mt-6 mb-4" {...props}>{children}</h1>
  ),
  h2: ({ children, ...props }: React.HTMLAttributes<HTMLHeadingElement>) => (
    <h2 className="text-xl font-semibold text-foreground mt-5 mb-3" {...props}>{children}</h2>
  ),
  h3: ({ children, ...props }: React.HTMLAttributes<HTMLHeadingElement>) => (
    <h3 className="text-lg font-semibold text-foreground mt-4 mb-2" {...props}>{children}</h3>
  ),
  table: ({ children, ...props }: React.HTMLAttributes<HTMLTableElement>) => (
    <div className="overflow-x-auto my-4">
      <table className="w-full border-collapse" {...props}>{children}</table>
    </div>
  ),
  th: ({ children, ...props }: React.HTMLAttributes<HTMLTableCellElement>) => (
    <th className="border border-border px-3 py-2 text-left bg-muted font-semibold" {...props}>{children}</th>
  ),
  td: ({ children, ...props }: React.HTMLAttributes<HTMLTableCellElement>) => (
    <td className="border border-border px-3 py-2 text-left" {...props}>{children}</td>
  ),
}

export function MessageBubble({ message }: MessageBubbleProps) {
  const [copied, setCopied] = useState(false)
  const [showCitations, setShowCitations] = useState(false)

  const isUser = message.role === "user"
  const isAssistant = message.role === "assistant"
  const hasCitations = message.citations && message.citations.length > 0

  const handleCopy = async () => {
    await navigator.clipboard.writeText(message.content)
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }

  const formatTime = (date: Date) => {
    return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
  }

  return (
    <div
      className={cn(
        "flex w-full gap-3 px-4 py-2",
        isUser && "justify-end",
        isAssistant && "justify-start"
      )}
    >
      {!isUser && (
        <div className="flex-shrink-0 w-8 h-8 rounded-full bg-primary/10 flex items-center justify-center text-primary text-sm font-medium">
          AI
        </div>
      )}

      <div
        className={cn(
          "message-bubble max-w-[85%] relative",
          isUser ? "message-bubble-user" : "message-bubble-assistant"
        )}
      >
        {isAssistant && (
          <div className="flex items-end gap-1 mb-1">
            {message.model && (
              <span className="model-badge text-xs">
                {message.provider}: {message.model}
              </span>
            )}
            {message.tokensUsed && (
              <span className="text-xs text-muted-foreground/70 px-2 py-0.5 rounded bg-muted/50">
                {message.tokensUsed} tokens
              </span>
            )}
          </div>
        )}

        <div className="prose prose-sm dark:prose-invert max-w-none">
          <ReactMarkdown
            components={markdownComponents}
            remarkPlugins={[remarkGfm]}
            rehypePlugins={[rehypeHighlight, rehypeRaw]}
          >
            {message.content}
          </ReactMarkdown>
        </div>

        {hasCitations && (
          <SourceCitations
            citations={message.citations!}
            initiallyExpanded={false}
          />
        )}

        <div className="flex items-center justify-between mt-2 pt-2 border-t border-border/30">
          <span className="text-xs text-muted-foreground/60">
            {formatTime(message.timestamp)}
          </span>

          <div className="flex items-center gap-1">
            <TooltipProvider>
              <Tooltip>
                <TooltipTrigger asChild>
                  <Button
                    variant="ghost"
                    size="icon"
                    className="h-7 w-7"
                    onClick={handleCopy}
                    aria-label="Copy message"
                  >
                    {copied ? <Check className="h-4 w-4 text-green-500" /> : <Copy className="h-4 w-4" />}
                  </Button>
                </TooltipTrigger>
                <TooltipContent side="top" align="center">
                  {copied ? "Copied!" : "Copy"}
                </TooltipContent>
              </Tooltip>
            </TooltipProvider>

            {isAssistant && hasCitations && (
              <Button
                variant="ghost"
                size="icon"
                className="h-7 w-7"
                onClick={() => setShowCitations(!showCitations)}
                aria-label={showCitations ? "Hide sources" : "Show sources"}
              >
                {showCitations ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
              </Button>
            )}
          </div>
        </div>
      </div>

      {isUser && (
        <div className="flex-shrink-0 w-8 h-8 rounded-full bg-muted flex items-center justify-center text-muted-foreground text-sm font-medium">
          U
        </div>
      )}
    </div>
  )
}