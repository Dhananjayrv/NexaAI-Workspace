"use client"

import { useState } from "react"
import { ChevronDown, ChevronUp, FileText, ExternalLink, Copy, Check } from "lucide-react"
import { cn } from "@/lib/utils"
import { Button } from "@/components/ui/button"
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible"
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip"
import type { Citation } from "@/types/chat"

interface SourceCitationsProps {
  citations: Citation[]
  initiallyExpanded?: boolean
  className?: string
}

export function SourceCitations({ citations, initiallyExpanded = false, className }: SourceCitationsProps) {
  const [expanded, setExpanded] = useState(initiallyExpanded)
  const [copiedIndex, setCopiedIndex] = useState<number | null>(null)

  if (!citations || citations.length === 0) return null

  const handleCopy = async (content: string, index: number) => {
    await navigator.clipboard.writeText(content)
    setCopiedIndex(index)
    setTimeout(() => setCopiedIndex(null), 2000)
  }

  const formatScore = (score: number) => {
    return `${Math.round(score * 100)}%`
  }

  return (
    <div className={cn("mt-3 border-t border-border/30 pt-3", className)}>
      <Collapsible open={expanded} onOpenChange={setExpanded}>
        <CollapsibleTrigger className="flex items-center gap-2 text-sm font-medium text-muted-foreground hover:text-foreground cursor-pointer px-2 py-1 rounded transition-colors">
          <FileText className="h-4 w-4" />
          <span>Sources ({citations.length})</span>
          <span className="ml-auto">
            {expanded ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
          </span>
        </CollapsibleTrigger>

        <CollapsibleContent className="mt-2 space-y-2 overflow-hidden transition-all">
          <div className="space-y-2">
            {citations.map((citation, index) => (
              <div
                key={citation.id}
                className="citation-card relative group"
              >
                <div className="flex items-start gap-3">
                  <div className="flex-shrink-0 w-8 h-8 rounded-lg bg-muted flex items-center justify-center">
                    <FileText className="h-4 w-4 text-muted-foreground" />
                  </div>

                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2">
                      <h4 className="font-medium text-sm truncate">{citation.document_name}</h4>
                      <span className="text-xs px-2 py-0.5 rounded-full bg-primary/10 text-primary">
                        Chunk {citation.chunk_index + 1}
                      </span>
                      <span className="text-xs px-2 py-0.5 rounded-full bg-green-100 text-green-700 dark:bg-green-900 dark:text-green-300">
                        {formatScore(citation.score)}
                      </span>
                    </div>

                    <p className="text-sm text-muted-foreground mt-1 line-clamp-3">{citation.content}</p>

                    {citation.metadata && Object.keys(citation.metadata).length > 0 && (
                      <div className="mt-2 flex flex-wrap gap-1">
                        {Object.entries(citation.metadata).map(([key, value]) => (
                          <span
                            key={key}
                            className="text-xs px-2 py-0.5 rounded bg-muted/50 text-muted-foreground"
                          >
                            {key}: {String(value)}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>

                  <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
                    <TooltipProvider>
                      <Tooltip>
                        <TooltipTrigger asChild>
                          <Button
                            variant="ghost"
                            size="icon"
                            className="h-7 w-7"
                            onClick={() => handleCopy(citation.content, index)}
                            aria-label="Copy citation content"
                          >
                            {copiedIndex === index ? (
                              <Check className="h-4 w-4 text-green-500" />
                            ) : (
                              <Copy className="h-4 w-4" />
                            )}
                          </Button>
                        </TooltipTrigger>
                        <TooltipContent side="top" align="center">
                          {copiedIndex === index ? "Copied!" : "Copy content"}
                        </TooltipContent>
                      </Tooltip>
                    </TooltipProvider>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </CollapsibleContent>
      </Collapsible>
    </div>
  )
}