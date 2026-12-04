"use client"

import { useState, useEffect, useRef } from "react"
import { Check, ChevronRight, Sparkles, Zap, Brain, Eye, FunctionSquare } from "lucide-react"
import { cn } from "@/lib/utils"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Separator } from "@/components/ui/separator"
import type { ModelInfo, ProviderInfo } from "@/types/chat"

interface ModelSelectorProps {
  currentModel: string
  currentProvider: string
  onSelect: (model: string, provider: string) => void
  isOpen?: boolean
  onClose?: () => void
  className?: string
}

const PROVIDERS: ProviderInfo[] = [
  {
    id: "openai",
    name: "OpenAI",
    description: "GPT models from OpenAI",
    is_configured: true,
    api_key_required: true,
    models: [
      {
        id: "gpt-4o",
        name: "GPT-4o",
        provider: "openai",
        description: "Most capable multimodal model",
        context_window: 128000,
        max_output_tokens: 4096,
        supports_streaming: true,
        supports_functions: true,
        supports_vision: true,
        pricing: { input: 5.0, output: 15.0, currency: "USD", unit: "1M tokens" },
      },
      {
        id: "gpt-4o-mini",
        name: "GPT-4o Mini",
        provider: "openai",
        description: "Fast, affordable multimodal model",
        context_window: 128000,
        max_output_tokens: 16384,
        supports_streaming: true,
        supports_functions: true,
        supports_vision: true,
        pricing: { input: 0.15, output: 0.6, currency: "USD", unit: "1M tokens" },
      },
      {
        id: "gpt-4-turbo",
        name: "GPT-4 Turbo",
        provider: "openai",
        description: "Previous generation GPT-4",
        context_window: 128000,
        max_output_tokens: 4096,
        supports_streaming: true,
        supports_functions: true,
        supports_vision: true,
        pricing: { input: 10.0, output: 30.0, currency: "USD", unit: "1M tokens" },
      },
      {
        id: "gpt-3.5-turbo",
        name: "GPT-3.5 Turbo",
        provider: "openai",
        description: "Fast, cost-effective model",
        context_window: 16385,
        max_output_tokens: 4096,
        supports_streaming: true,
        supports_functions: true,
        supports_vision: false,
        pricing: { input: 0.5, output: 1.5, currency: "USD", unit: "1M tokens" },
      },
    ],
  },
  {
    id: "anthropic",
    name: "Anthropic",
    description: "Claude models from Anthropic",
    is_configured: true,
    api_key_required: true,
    models: [
      {
        id: "claude-3-5-sonnet-20241022",
        name: "Claude 3.5 Sonnet",
        provider: "anthropic",
        description: "Most intelligent Claude model",
        context_window: 200000,
        max_output_tokens: 8192,
        supports_streaming: true,
        supports_functions: true,
        supports_vision: true,
        pricing: { input: 3.0, output: 15.0, currency: "USD", unit: "1M tokens" },
      },
      {
        id: "claude-3-5-haiku-20241022",
        name: "Claude 3.5 Haiku",
        provider: "anthropic",
        description: "Fast, efficient model",
        context_window: 200000,
        max_output_tokens: 8192,
        supports_streaming: true,
        supports_functions: true,
        supports_vision: true,
        pricing: { input: 0.8, output: 4.0, currency: "USD", unit: "1M tokens" },
      },
      {
        id: "claude-3-opus-20240229",
        name: "Claude 3 Opus",
        provider: "anthropic",
        description: "Previous flagship model",
        context_window: 200000,
        max_output_tokens: 4096,
        supports_streaming: true,
        supports_functions: true,
        supports_vision: true,
        pricing: { input: 15.0, output: 75.0, currency: "USD", unit: "1M tokens" },
      },
    ],
  },
  {
    id: "google",
    name: "Google",
    description: "Gemini models from Google",
    is_configured: true,
    api_key_required: true,
    models: [
      {
        id: "gemini-1.5-pro",
        name: "Gemini 1.5 Pro",
        provider: "google",
        description: "Advanced reasoning model",
        context_window: 2000000,
        max_output_tokens: 8192,
        supports_streaming: true,
        supports_functions: true,
        supports_vision: true,
        pricing: { input: 3.5, output: 10.5, currency: "USD", unit: "1M tokens" },
      },
      {
        id: "gemini-1.5-flash",
        name: "Gemini 1.5 Flash",
        provider: "google",
        description: "Fast, efficient model",
        context_window: 1000000,
        max_output_tokens: 8192,
        supports_streaming: true,
        supports_functions: true,
        supports_vision: true,
        pricing: { input: 0.075, output: 0.3, currency: "USD", unit: "1M tokens" },
      },
    ],
  },
]

export function ModelSelector({
  currentModel,
  currentProvider,
  onSelect,
  isOpen,
  onClose,
  className,
}: ModelSelectorProps) {
  const [selectedProvider, setSelectedProvider] = useState(currentProvider)
  const [searchQuery, setSearchQuery] = useState("")
  const dropdownRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    setSelectedProvider(currentProvider)
  }, [currentProvider])

  const filteredProviders = PROVIDERS.filter((p) =>
    p.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
    p.models.some((m) => m.name.toLowerCase().includes(searchQuery.toLowerCase()))
  )

  const handleModelClick = (model: ModelInfo, provider: ProviderInfo) => {
    onSelect(model.id, provider.id)
    onClose?.()
  }

  const getModelIcon = (model: ModelInfo) => {
    if (model.supports_vision && model.supports_functions) return <Sparkles className="h-4 w-4" />
    if (model.supports_vision) return <Eye className="h-4 w-4" />
    if (model.supports_functions) return <FunctionSquare className="h-4 w-4" />
    return <Brain className="h-4 w-4" />
  }

  const currentProviderInfo = PROVIDERS.find((p) => p.id === currentProvider)
  const currentModelInfo = currentProviderInfo?.models.find((m) => m.id === currentModel)

  return (
    <DropdownMenu open={isOpen} onOpenChange={(open) => !open && onClose?.()}>
      <DropdownMenuTrigger asChild>
        <Button
          variant="outline"
          size="sm"
          className={cn("gap-2 min-w-[180px] justify-between", className)}
          ref={dropdownRef}
        >
          <div className="flex items-center gap-2">
            {currentModelInfo && getModelIcon(currentModelInfo)}
            <span className="truncate font-medium">{currentModelInfo?.name ?? currentModel}</span>
          </div>
          <ChevronRight className="h-4 w-4 opacity-50" />
        </Button>
      </DropdownMenuTrigger>

      <DropdownMenuContent
        className="w-96 max-h-[600px] overflow-hidden"
        side="bottom"
        align="end"
      >
        <div className="p-2 border-b">
          <input
            type="text"
            placeholder="Search models..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full px-3 py-2 text-sm rounded-lg border border-input bg-background focus:outline-none focus:ring-2 focus:ring-ring"
          />
        </div>

        <DropdownMenuContent className="max-h-[400px] overflow-y-auto p-2">
          {filteredProviders.map((provider) => (
            <DropdownMenuGroup key={provider.id}>
              <DropdownMenuLabel className="flex items-center gap-2 px-2 py-1">
                <span className="font-medium">{provider.name}</span>
                <span className="text-xs px-2 py-0.5 rounded-full bg-muted text-muted-foreground">
                  {provider.models.length} models
                </span>
              </DropdownMenuLabel>

              {provider.models.map((model) => (
                <DropdownMenuItem
                  key={model.id}
                  className={cn(
                    "flex items-start gap-3 px-2 py-2",
                    model.id === currentModel && provider.id === currentProvider
                      ? "bg-accent"
                      : ""
                  )}
                  onClick={() => handleModelClick(model, provider)}
                  inset
                >
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2">
                      {getModelIcon(model)}
                      <span className="font-medium truncate">{model.name}</span>
                      {model.id === currentModel && provider.id === currentProvider && (
                        <Check className="h-4 w-4 text-primary flex-shrink-0" />
                      )}
                    </div>
                    <p className="text-xs text-muted-foreground truncate mt-0.5">
                      {model.description}
                    </p>
                    <div className="flex items-center gap-3 mt-1 text-xs text-muted-foreground">
                      <span className="flex items-center gap-1">
                        <Zap className="h-3 w-3" />
                        {model.context_window.toLocaleString()} ctx
                      </span>
                      {model.pricing && (
                        <span className="flex items-center gap-1">
                          ${model.pricing.input}/${model.pricing.output} per 1M
                        </span>
                      )}
                    </div>
                    <div className="flex items-center gap-2 mt-1">
                      {model.supports_streaming && (
                        <span className="text-xs px-1.5 py-0.5 rounded bg-blue-100 text-blue-700 dark:bg-blue-900 dark:text-blue-300">
                          Streaming
                        </span>
                      )}
                      {model.supports_functions && (
                        <span className="text-xs px-1.5 py-0.5 rounded bg-purple-100 text-purple-700 dark:bg-purple-900 dark:text-purple-300">
                          Functions
                        </span>
                      )}
                      {model.supports_vision && (
                        <span className="text-xs px-1.5 py-0.5 rounded bg-green-100 text-green-700 dark:bg-green-900 dark:text-green-300">
                          Vision
                        </span>
                      )}
                    </div>
                  </div>
                </DropdownMenuItem>
              ))}
            </DropdownMenuGroup>
          ))}

          {filteredProviders.length === 0 && (
            <div className="px-4 py-8 text-center text-muted-foreground">
              No models found matching "{searchQuery}"
            </div>
          )}
        </DropdownMenuContent>

        <DropdownMenuSeparator className="my-2" />
        <DropdownMenuItem
          className="px-2 py-2 text-center text-sm text-muted-foreground"
          onClick={() => onClose?.()}
        >
          Close
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}